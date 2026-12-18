"""AI Visual Clinical Assessment Engine — v0.4.0.

Heuristic computer-vision analysis of camera frames for posture and motion
summaries. This module produces *descriptive visual estimates only*:

- it does NOT measure heart rate, blood pressure, oxygen saturation, or
  temperature;
- it does NOT estimate respiratory rate (planned for a later validated
  version);
- it does NOT diagnose disease, falls, or loss of consciousness;
- every output is a review aid for clinicians, never a medical measurement.

Inputs are raw BGR frames plus person detections from the existing
SSD-MobileNet detector. Outputs are numeric features, coarse descriptive
labels, baseline-deviation scores, and review alerts. No frames are stored.
"""
import time

import cv2
import numpy as np


class VisualClinicalEngine:
    """Stateful per-camera visual analysis engine.

    ``observe(frame, detections, now=None)`` consumes one frame and returns
    an observation dict. ``now`` is a monotonic timestamp (seconds) and can
    be injected for deterministic tests.
    """

    # --- tunable thresholds (heuristic, not clinically validated) ---
    STILL_MOTION_MAX = 0.012        # motion_score below => "still"
    STILLNESS_ALERT_SECONDS = 60.0  # sustained stillness -> review alert
    ABSENCE_ALERT_SECONDS = 30.0    # no person visible -> info alert
    BASELINE_MIN_SAMPLES = 10       # samples before deviation is meaningful
    DEVIATION_Z = 2.5               # |z| above baseline -> review alert
    MOTION_ALERT_COOLDOWN = 300.0   # seconds between motion-deviation alerts
    QUALITY_MIN = 0.35              # below => poor image quality info alert
    QUALITY_COOLDOWN = 600.0

    def __init__(self):
        self.reset()

    def reset(self):
        self._prev_gray = None
        self._still_since = None      # monotonic ts when stillness began
        self._absence_since = None    # monotonic ts when person vanished
        self._absence_alerted = False
        self._still_alerted = False
        self._last_motion_alert = 0.0
        self._last_quality_alert = 0.0
        # Welford baseline for motion_score while a person is present
        self._baseline_n = 0
        self._baseline_mean = 0.0
        self._baseline_m2 = 0.0
        self.last_observation = None

    # ---------------- feature extraction ----------------

    @staticmethod
    def _largest_detection(detections):
        if not detections:
            return None
        def area(d):
            x1, y1, x2, y2 = d["box"]
            return max(0, x2 - x1) * max(0, y2 - y1)
        return max(detections, key=area)

    @staticmethod
    def _posture_features(frame_shape, detection):
        """Coarse geometry of the largest person box. Descriptive only."""
        if detection is None:
            return None, None, "no_person"
        h, w = frame_shape[:2]
        x1, y1, x2, y2 = detection["box"]
        bw = max(1, x2 - x1)
        bh = max(1, y2 - y1)
        aspect = round(bh / bw, 3)          # tall vs wide box
        area_ratio = round((bw * bh) / float(h * w), 4)
        center_y = round(((y1 + y2) / 2.0) / h, 3)
        # Heuristic labels — geometry hints, NOT posture diagnosis.
        if aspect < 0.55 and area_ratio > 0.08:
            label = "wide_horizontal"       # box wider than tall
        elif aspect > 1.6:
            label = "tall_vertical"         # box taller than wide
        else:
            label = "unclear"
        return aspect, area_ratio, label

    @staticmethod
    def _image_quality(gray):
        """Blur (Laplacian variance) + brightness -> 0..1 quality score."""
        blur = cv2.Laplacian(gray, cv2.CV_64F).var()
        blur_norm = min(1.0, blur / 250.0)
        brightness = float(gray.mean()) / 255.0
        bright_norm = min(1.0, brightness / 0.55)
        score = round(0.6 * blur_norm + 0.4 * bright_norm, 3)
        label = "good" if score >= 0.6 else ("fair" if score >= 0.35 else "poor")
        return score, label

    def _motion_score(self, gray, detections):
        """Mean absolute frame difference, focused on person ROI if present."""
        if self._prev_gray is None:
            self._prev_gray = gray
            return None
        diff = cv2.absdiff(self._prev_gray, gray)
        self._prev_gray = gray
        h, w = gray.shape[:2]
        if detections:
            # union of person boxes, clipped to frame
            x1 = min(d["box"][0] for d in detections)
            y1 = min(d["box"][1] for d in detections)
            x2 = max(d["box"][2] for d in detections)
            y2 = max(d["box"][3] for d in detections)
            pad = 8
            x1, y1 = max(0, x1 - pad), max(0, y1 - pad)
            x2, y2 = min(w, x2 + pad), min(h, y2 + pad)
            if x2 > x1 and y2 > y1:
                roi = diff[y1:y2, x1:x2]
                if roi.size:
                    return round(float(roi.mean()) / 255.0, 5)
        return round(float(diff.mean()) / 255.0, 5)

    # ---------------- baseline ----------------

    def _baseline_update(self, motion_score):
        self._baseline_n += 1
        delta = motion_score - self._baseline_mean
        self._baseline_mean += delta / self._baseline_n
        self._baseline_m2 += delta * (motion_score - self._baseline_mean)

    def _baseline_deviation(self, motion_score):
        if self._baseline_n < self.BASELINE_MIN_SAMPLES:
            return None
        variance = self._baseline_m2 / (self._baseline_n - 1)
        std = max(variance ** 0.5, 0.002)  # floor: constant baseline still flags change
        return round((motion_score - self._baseline_mean) / std, 3)

    # ---------------- main entry ----------------

    def observe(self, frame, detections, now=None):
        """Analyze one frame. Returns an observation dict (also stored on
        ``self.last_observation``). ``detections`` items need ``box`` and
        ``score`` keys as produced by PersonDetector."""
        if now is None:
            now = time.monotonic()
        if frame is None:
            return None

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.GaussianBlur(gray, (9, 9), 0)

        detections = detections or []
        person_count = len(detections)
        mean_conf = round(
            float(np.mean([d.get("score", 0.0) for d in detections])), 4
        ) if detections else None

        motion_score = self._motion_score(gray, detections)
        quality, quality_label = self._image_quality(gray)
        largest = self._largest_detection(detections)
        aspect, area_ratio, posture_label = self._posture_features(
            frame.shape, largest
        )

        # --- stillness tracking (person present but barely moving) ---
        stillness_seconds = 0.0
        if person_count > 0 and motion_score is not None:
            if motion_score < self.STILL_MOTION_MAX:
                if self._still_since is None:
                    self._still_since = now
                stillness_seconds = now - self._still_since
            else:
                self._still_since = None
                self._still_alerted = False
        else:
            self._still_since = None
            self._still_alerted = False

        # --- absence tracking (no person in view) ---
        if person_count == 0:
            if self._absence_since is None:
                self._absence_since = now
            absence_seconds = now - self._absence_since
        else:
            self._absence_since = None
            self._absence_alerted = False
            absence_seconds = 0.0

        # --- baseline + deviation ---
        deviation = None
        if person_count > 0 and motion_score is not None:
            deviation = self._baseline_deviation(motion_score)
            self._baseline_update(motion_score)

        observation = {
            "person_count": person_count,
            "mean_confidence": mean_conf,
            "motion_score": motion_score,
            "stillness_seconds": round(stillness_seconds, 1),
            "absence_seconds": round(absence_seconds, 1),
            "posture_label": posture_label,
            "bbox_aspect": aspect,
            "bbox_area_ratio": area_ratio,
            "image_quality": quality,
            "quality_label": quality_label,
            "baseline_deviation": deviation,
            "alerts": [],
        }

        # --- review alerts (descriptive, never diagnostic) ---
        if (person_count > 0 and not self._still_alerted
                and stillness_seconds >= self.STILLNESS_ALERT_SECONDS):
            self._still_alerted = True
            observation["alerts"].append({
                "category": "prolonged-stillness",
                "severity": "review",
                "message": (
                    f"لا حركة تُذكر لمدة ~{int(stillness_seconds)} ثانية "
                    "ضمن مجال الكاميرا — يستحق مراجعة الطاقم."
                ),
            })

        if (deviation is not None
                and abs(deviation) >= self.DEVIATION_Z
                and now - self._last_motion_alert >= self.MOTION_ALERT_COOLDOWN):
            self._last_motion_alert = now
            direction = "أعلى" if deviation > 0 else "أقل"
            observation["alerts"].append({
                "category": "motion-deviation",
                "severity": "review",
                "message": (
                    f"درجة الحركة {direction} من خط الأساس للمريض "
                    f"(z={deviation}) — يستحق المراجعة."
                ),
            })

        if (person_count == 0 and not self._absence_alerted
                and absence_seconds >= self.ABSENCE_ALERT_SECONDS):
            self._absence_alerted = True
            observation["alerts"].append({
                "category": "person-absent",
                "severity": "info",
                "message": (
                    f"لا يوجد شخص ظاهر في مجال الكاميرا منذ "
                    f"~{int(absence_seconds)} ثانية."
                ),
            })

        if (quality_label == "poor"
                and now - self._last_quality_alert >= self.QUALITY_COOLDOWN):
            self._last_quality_alert = now
            observation["alerts"].append({
                "category": "image-quality",
                "severity": "info",
                "message": "جودة الصورة منخفضة — قد تؤثر على دقة التحليل البصري.",
            })

        self.last_observation = observation
        return observation

    def status(self):
        return {
            "baseline_samples": self._baseline_n,
            "baseline_motion_mean": (
                round(self._baseline_mean, 5) if self._baseline_n else None
            ),
            "stillness_tracking": self._still_since is not None,
            "last_observation": self.last_observation,
            "disclaimer": (
                "VISUAL HEURISTICS ONLY — not medical measurements, "
                "not diagnoses, not treatment decisions."
            ),
        }
