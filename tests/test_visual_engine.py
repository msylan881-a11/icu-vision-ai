"""Tests for the v0.4.0 AI Visual Clinical Assessment Engine."""
import numpy as np
import pytest

from app.visual_engine import VisualClinicalEngine


def make_frame(seed=0, h=240, w=320):
    rng = np.random.default_rng(seed)
    return rng.integers(0, 255, (h, w, 3), dtype=np.uint8)


def det(box, score=0.9):
    return {"box": list(box), "score": score}

class TestFeatureExtraction:
    def test_no_person_observation(self):
        eng = VisualClinicalEngine()
        obs = eng.observe(make_frame(1), [], now=100.0)
        assert obs["person_count"] == 0
        assert obs["posture_label"] == "no_person"
        assert obs["mean_confidence"] is None
        assert obs["image_quality"] is not None

    def test_person_observation_features(self):
        eng = VisualClinicalEngine()
        frame = make_frame(2)
        obs = eng.observe(frame, [det((50, 40, 150, 220))], now=100.0)
        assert obs["person_count"] == 1
        assert obs["mean_confidence"] == pytest.approx(0.9)
        assert obs["posture_label"] in ("tall_vertical", "unclear", "wide_horizontal")
        assert obs["bbox_aspect"] is not None
        assert obs["bbox_area_ratio"] is not None

    def test_wide_box_label(self):
        eng = VisualClinicalEngine()
        frame = make_frame(3)
        # very wide, short box -> horizontal layout
        obs = eng.observe(frame, [det((10, 100, 300, 160))], now=100.0)
        assert obs["posture_label"] == "wide_horizontal"

    def test_motion_score_changes_with_movement(self):
        eng = VisualClinicalEngine()
        f1 = np.zeros((120, 160, 3), dtype=np.uint8)
        f2 = np.zeros((120, 160, 3), dtype=np.uint8)
        f2[40:80, 40:80] = 255  # big change
        eng.observe(f1, [], now=0.0)
        obs = eng.observe(f2, [], now=1.0)
        assert obs["motion_score"] is not None
        assert obs["motion_score"] > 0.01

    def test_quality_label_values(self):
        eng = VisualClinicalEngine()
        obs = eng.observe(make_frame(4), [], now=0.0)
        assert obs["quality_label"] in ("good", "fair", "poor")


class TestStillnessAndAbsence:
    def test_stillness_accumulates_on_static_scene(self):
        eng = VisualClinicalEngine()
        eng.STILLNESS_ALERT_SECONDS = 5.0
        frame = np.zeros((120, 160, 3), dtype=np.uint8)
        dets = [det((40, 20, 120, 110))]
        eng.observe(frame, dets, now=0.0)
        eng.observe(frame, dets, now=5.0)
        obs = eng.observe(frame, dets, now=10.0)
        assert obs["stillness_seconds"] >= 4.9
        assert any(a["category"] == "prolonged-stillness" for a in obs["alerts"])

    def test_stillness_resets_on_motion(self):
        eng = VisualClinicalEngine()
        frame_a = np.zeros((120, 160, 3), dtype=np.uint8)
        frame_b = np.zeros((120, 160, 3), dtype=np.uint8)
        frame_b[:, :] = 30
        dets = [det((40, 20, 120, 110))]
        eng.observe(frame_a, dets, now=0.0)
        eng.observe(frame_a, dets, now=1.0)
        obs = eng.observe(frame_b, dets, now=2.0)
        assert obs["stillness_seconds"] == 0.0

    def test_absence_alert_after_timeout(self):
        eng = VisualClinicalEngine()
        eng.ABSENCE_ALERT_SECONDS = 3.0
        eng.observe(make_frame(5), [], now=0.0)
        obs = eng.observe(make_frame(6), [], now=10.0)
        assert obs["absence_seconds"] >= 9.0
        assert any(a["category"] == "person-absent" for a in obs["alerts"])

    def test_absence_resets_when_person_returns(self):
        eng = VisualClinicalEngine()
        eng.observe(make_frame(7), [], now=0.0)
        obs = eng.observe(make_frame(8), [det((10, 10, 60, 100))], now=5.0)
        assert obs["absence_seconds"] == 0.0


class TestBaselineDeviation:
    def test_baseline_builds_and_deviation_detected(self):
        eng = VisualClinicalEngine()
        eng.BASELINE_MIN_SAMPLES = 5
        eng.DEVIATION_Z = 2.0
        eng.MOTION_ALERT_COOLDOWN = 0.0
        dets = [det((40, 20, 120, 110))]
        # stable low-motion baseline
        base = np.zeros((120, 160, 3), dtype=np.uint8)
        for i in range(8):
            eng.observe(base, dets, now=float(i))
        # sudden large motion
        moved = np.zeros((120, 160, 3), dtype=np.uint8)
        moved[::2, ::2] = 255
        obs = eng.observe(moved, dets, now=20.0)
        assert obs["baseline_deviation"] is not None
        assert any(a["category"] == "motion-deviation" for a in obs["alerts"])

    def test_no_deviation_before_min_samples(self):
        eng = VisualClinicalEngine()
        eng.BASELINE_MIN_SAMPLES = 50
        dets = [det((40, 20, 120, 110))]
        obs1 = eng.observe(make_frame(9), dets, now=0.0)
        obs2 = eng.observe(make_frame(10), dets, now=1.0)
        assert obs1["baseline_deviation"] is None
        assert obs2["baseline_deviation"] is None


class TestReset:
    def test_reset_clears_state(self):
        eng = VisualClinicalEngine()
        eng.observe(make_frame(11), [det((1, 1, 50, 90))], now=0.0)
        eng.reset()
        st = eng.status()
        assert st["baseline_samples"] == 0
        assert st["last_observation"] is None
