import threading
import time
import cv2
from config import CAMERA_INDEX, CAMERA_WIDTH, CAMERA_HEIGHT
from app.person_detector import PersonDetector
from app.visual_engine import VisualClinicalEngine
from app.database import (
    add_event, add_visual_observation, add_visual_alert,
    get_active_admission_for_bed,
)

class CameraService:
    def __init__(self):
        self.cap = None
        self.lock = threading.Lock()
        self.enabled = False
        self.last_frame = None
        self.motion = False
        self._previous_gray = None
        self.detector = PersonDetector()
        self.detector_ready = False
        self.detector_error = None
        self.detections = []
        self.person_count = 0
        self.last_inference = 0.0
        self.inference_interval = 0.7
        self._last_logged_count = None
        # v0.4.0 visual assessment engine
        self.engine = VisualClinicalEngine()
        self.bed_id = None
        self.observation_interval = 2.0
        self.last_observation_at = 0.0
        self.observations_count = 0
        self._thread = None
        self._read_failures = 0
        self._read_failure_logged = False

    def start(self, bed_id=None):
        with self.lock:
            if self.enabled and self.cap is not None and self.cap.isOpened():
                return True, "الكاميرا تعمل بالفعل"
            cap = cv2.VideoCapture(CAMERA_INDEX)
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAMERA_WIDTH)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAMERA_HEIGHT)
            if not cap.isOpened():
                cap.release()
                return False, "تعذر فتح الكاميرا. تحقق من التوصيل أو CAMERA_INDEX."
            self.cap = cap
            self.enabled = True
            self.bed_id = bed_id
            self.engine.reset()
            self.last_observation_at = 0.0
            self.observations_count = 0
            self._read_failures = 0
            self._read_failure_logged = False
        self.detector_ready = self.detector.load()
        self.detector_error = self.detector.error
        self.detections = []
        self.person_count = 0
        self.last_inference = 0.0
        self._last_logged_count = None
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        if self.detector_ready:
            return True, "تم تشغيل الكاميرا وكاشف الأشخاص"
        return True, "تم تشغيل الكاميرا؛ كاشف الأشخاص غير متاح: " + str(self.detector_error)

    def stop(self):
        with self.lock:
            self.enabled = False
            if self.cap is not None:
                self.cap.release()
                self.cap = None
            self.last_frame = None
            self._previous_gray = None
        thread = self._thread
        self._thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)
        self.detections = []
        self.person_count = 0
        self.last_inference = 0.0
        self._last_logged_count = None
        return True

    # ---------------- continuous capture + analysis ----------------

    def _loop(self):
        """Capture frames continuously so monitoring works even when no
        browser is watching the stream. Stores only the latest annotated
        frame in memory; the visual engine persists summaries, not video."""
        while True:
            with self.lock:
                if not self.enabled or self.cap is None:
                    return
                ok, frame = self.cap.read()
            if not ok:
                self._read_failures += 1
                if self._read_failures >= 30 and not self._read_failure_logged:
                    self._read_failure_logged = True
                    add_event(
                        "camera",
                        "فشل متكرر في قراءة إطارات الكاميرا — تحقق من الكاميرا أو تعريفاتها",
                        "local-camera",
                    )
                time.sleep(0.1)
                continue
            self._read_failures = 0
            self._read_failure_logged = False

            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            gray = cv2.GaussianBlur(gray, (21, 21), 0)
            if self._previous_gray is not None:
                delta = cv2.absdiff(self._previous_gray, gray)
                self.motion = bool((delta > 25).sum() > 1800)
            self._previous_gray = gray

            now = time.monotonic()
            if self.detector_ready and now - self.last_inference >= self.inference_interval:
                self.last_inference = now
                found, error = self.detector.detect(frame)
                if error:
                    self.detector_ready = False
                    self.detector_error = error
                    self.detections = []
                    self.person_count = 0
                else:
                    self.detections = found
                    self.person_count = len(found)
                    if self._last_logged_count != self.person_count:
                        add_event(
                            "person-detection",
                            f"تغير عدد الأشخاص المكتشفين إلى {self.person_count}",
                            "ssd-mobilenet-onnx"
                        )
                        self._last_logged_count = self.person_count

            # --- v0.4.0 visual assessment (summaries only) ---
            if now - self.last_observation_at >= self.observation_interval:
                self.last_observation_at = now
                self._run_visual_analysis(frame)

            annotated = self._annotate(frame)
            with self.lock:
                self.last_frame = annotated
            time.sleep(0.02)

    def _run_visual_analysis(self, frame):
        try:
            admission_id = None
            if self.bed_id is not None:
                admission_id = get_active_admission_for_bed(self.bed_id)
            obs = self.engine.observe(frame, self.detections)
            if obs is None:
                return
            obs_id = add_visual_observation(
                camera_id="cam0",
                bed_id=self.bed_id,
                admission_id=admission_id,
                person_count=obs["person_count"],
                mean_confidence=obs["mean_confidence"],
                motion_score=obs["motion_score"],
                stillness_seconds=obs["stillness_seconds"],
                posture_label=obs["posture_label"],
                bbox_aspect=obs["bbox_aspect"],
                bbox_area_ratio=obs["bbox_area_ratio"],
                image_quality=obs["image_quality"],
                quality_label=obs["quality_label"],
                baseline_deviation=obs["baseline_deviation"],
            )
            self.observations_count += 1
            for alert in obs["alerts"]:
                add_visual_alert(
                    admission_id=admission_id,
                    bed_id=self.bed_id,
                    category=alert["category"],
                    severity=alert["severity"],
                    message=alert["message"],
                    observation_id=obs_id,
                )
                add_event(
                    "visual-alert",
                    f"[{alert['severity']}] {alert['message']}",
                    "visual-engine",
                )
        except Exception as exc:  # never let analysis crash the capture loop
            add_event("visual-engine", f"خطأ في التحليل البصري: {exc}", "visual-engine")

    def _annotate(self, frame):
        for item in self.detections:
            x1, y1, x2, y2 = item["box"]
            score = item["score"]
            cv2.rectangle(frame, (x1, y1), (x2, y2), (50, 220, 170), 2)
            cv2.putText(
                frame, f"Person {score:.2f}", (x1, max(20, y1 - 8)),
                cv2.FONT_HERSHEY_SIMPLEX, 0.55, (50, 220, 170), 2
            )

        motion_label = "MOTION DETECTED" if self.motion else "NO SIGNIFICANT MOTION"
        cv2.putText(frame, motion_label, (12, 26), cv2.FONT_HERSHEY_SIMPLEX,
                    0.55, (0, 220, 255) if self.motion else (80, 220, 100), 2)
        cv2.putText(frame, f"People detected: {self.person_count}",
                    (12, 52), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (50, 220, 170), 2)
        return frame

    def frame(self):
        with self.lock:
            if self.last_frame is None:
                return None
            return self.last_frame.copy()

    def visual_status(self):
        engine_status = self.engine.status()
        return {
            "enabled": self.enabled,
            "bed_id": self.bed_id,
            "observations_count": self.observations_count,
            "observation_interval_seconds": self.observation_interval,
            "engine": engine_status,
        }

    def status(self):
        scores = [item["score"] for item in self.detections]
        return {
            "camera_running": self.enabled,
            "motion_detected": self.motion if self.enabled else False,
            "person_detection_enabled": bool(self.detector_ready),
            "person_count": self.person_count if self.enabled else 0,
            "person_confidences": scores if self.enabled else [],
            "detector_error": self.detector_error,
            "vitals_source": "SIMULATED ONLY",
            "clinical_alarm_enabled": False,
            "visual_engine": self.visual_status(),
        }

    def mjpeg(self):
        while self.enabled:
            frame = self.frame()
            if frame is None:
                time.sleep(0.1)
                continue
            ok, encoded = cv2.imencode(".jpg", frame)
            if not ok:
                continue
            yield (b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" +
                   encoded.tobytes() + b"\r\n")
            time.sleep(0.05)
        return

camera = CameraService()
