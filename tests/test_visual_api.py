"""API tests for the v0.4.0 visual assessment endpoints."""
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import database as db
from app.main import app
from app.visual_engine import VisualClinicalEngine


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    db.init_db()
    with TestClient(app) as c:
        yield c


def _admission(client):
    room = client.post("/api/rooms", json={
        "room_code": "VR", "display_name": "غرفة"}).json()
    bed = client.post("/api/beds", json={
        "room_id": room["id"], "bed_code": "VB"}).json()
    patient = client.post("/api/patients", json={
        "patient_code": "VP", "display_name": "مريض"}).json()
    adm = client.post("/api/admissions", json={
        "patient_id": patient["id"], "bed_id": bed["id"]}).json()
    return bed, adm["id"]


def _feed_observations(adm_id, bed_id, count=3):
    """Run the real engine on synthetic frames and persist via db layer."""
    eng = VisualClinicalEngine()
    rng = np.random.default_rng(42)
    for i in range(count):
        frame = rng.integers(0, 255, (120, 160, 3), dtype=np.uint8)
        obs = eng.observe(frame, [{"box": [40, 20, 120, 110], "score": 0.9}],
                          now=float(i * 2))
        oid = db.add_visual_observation(
            camera_id="cam0", bed_id=bed_id, admission_id=adm_id,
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
        for a in obs["alerts"]:
            db.add_visual_alert(
                admission_id=adm_id, bed_id=bed_id,
                category=a["category"], severity=a["severity"],
                message=a["message"], observation_id=oid)


def test_visual_status_endpoint(client):
    r = client.get("/api/visual/status")
    assert r.status_code == 200
    body = r.json()
    assert "engine" in body and "observations_count" in body
    assert "disclaimer" in body["engine"]


def test_visual_observations_and_alerts_flow(client):
    bed, adm_id = _admission(client)
    _feed_observations(adm_id, bed["id"], count=3)

    obs = client.get("/api/visual/observations", params={"admission_id": adm_id})
    assert obs.status_code == 200
    assert len(obs.json()) == 3

    alerts = client.get("/api/visual/alerts", params={"admission_id": adm_id})
    assert alerts.status_code == 200

    summary = client.get(f"/api/visual/admissions/{adm_id}/summary")
    assert summary.status_code == 200
    s = summary.json()
    assert s["observations_total"] == 3
    assert s["observations_with_person"] == 3
    assert "disclaimer" in s
    assert "recent_observations" in s and "recent_alerts" in s


def test_visual_alert_acknowledge(client):
    bed, adm_id = _admission(client)
    _feed_observations(adm_id, bed["id"], count=1)
    # force an alert directly
    aid = db.add_visual_alert(
        admission_id=adm_id, bed_id=bed["id"], category="test",
        severity="review", message="تنبيه اختبار")

    pending = client.get("/api/visual/alerts",
                         params={"admission_id": adm_id, "pending_only": True})
    assert any(a["id"] == aid for a in pending.json())

    r = client.post(f"/api/visual/alerts/{aid}/acknowledge")
    assert r.status_code == 200
    assert r.json()["acknowledged"] is True

    pending = client.get("/api/visual/alerts",
                         params={"admission_id": adm_id, "pending_only": True})
    assert not any(a["id"] == aid for a in pending.json())

    assert client.post("/api/visual/alerts/99999/acknowledge").status_code == 404


def test_visual_summary_404(client):
    assert client.get("/api/visual/admissions/9999/summary").status_code == 404


def test_camera_start_accepts_bed_id(client):
    bed, adm_id = _admission(client)
    # camera hardware may be absent; we only assert the endpoint accepts the
    # payload shape and returns the documented response keys.
    r = client.post("/api/camera/start", json={"bed_id": bed["id"]})
    assert r.status_code == 200
    body = r.json()
    assert "ok" in body and "message" in body and body["bed_id"] == bed["id"]
    client.post("/api/camera/stop")
