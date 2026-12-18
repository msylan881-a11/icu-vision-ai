"""Tests for the v0.5.0 AI Doctor engine and API."""
import pytest
from fastapi.testclient import TestClient

from app import database as db
from app.main import app
from app.doctor import engine
from app.doctor.knowledge import SYMPTOMS, CONDITIONS


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    db.init_db()
    with TestClient(app) as c:
        yield c


# ---------------- engine unit tests ----------------

def _session():
    return engine._new_session(age=30, sex="test")


def test_knowledge_base_integrity():
    assert len(SYMPTOMS) > 30
    assert len(CONDITIONS) >= 10
    # every symptom referenced by a condition exists
    for c in CONDITIONS:
        for sid in c["symptoms"]:
            assert sid in SYMPTOMS, f"{c['id']} references missing {sid}"
        for sid in c.get("red_flags", []):
            assert sid in SYMPTOMS


def test_interview_flow_reaches_ready():
    s = _session()
    for _ in range(engine.MAX_QUESTIONS + 2):
        st = engine.session_state(s)
        if st["status"] != "interview":
            break
        sid = st["question"]["symptom_id"]
        engine.answer(s, sid, "yes" if sid in ("fever", "cough") else "no")
    assert engine.session_state(s)["status"] in ("ready", "done")


def test_flu_pattern_scores_influenza():
    s = _session()
    for sid in ("fever", "chills", "cough", "dry_cough", "fatigue",
                "muscle_ache", "headache", "sore_throat"):
        engine.answer(s, sid, "yes")
    for sid in ("diarrhea", "dysuria", "rash", "joint_pain"):
        engine.answer(s, sid, "no")
    report = engine.analyze(s)
    top = report["differential"][0]
    assert top["condition_id"] in ("influenza-like", "pneumonia", "common-cold")
    assert top["score"] > 0.3
    assert report["disclaimer_ar"]


def test_red_flag_forces_urgent_or_emergency():
    s = _session()
    engine.answer(s, "chest_pain", "yes")
    engine.answer(s, "chest_tightness", "yes")
    engine.answer(s, "shortness_breath", "yes")
    engine.answer(s, "palpitations", "yes")
    report = engine.analyze(s)
    assert report["urgency"] in ("urgent", "emergency")
    assert report["red_flags"]


def test_stroke_red_flags_emergency():
    s = _session()
    engine.answer(s, "facial_droop", "yes")
    engine.answer(s, "speech_difficulty", "yes")
    engine.answer(s, "numbness", "yes")
    report = engine.analyze(s)
    assert report["urgency"] == "emergency"
    assert any(d["condition_id"] == "stroke" for d in report["differential"])


def test_free_text_parsing_keywords():
    matches = engine.parse_free_text("عندي حمى وسعال وصداع منذ يومين")
    ids = {m["symptom_id"] for m in matches}
    assert "fever" in ids and "cough" in ids and "headache" in ids


def test_answer_validation():
    s = _session()
    with pytest.raises(ValueError):
        engine.answer(s, "fever", "maybe")
    with pytest.raises(ValueError):
        engine.answer(s, "nonexistent", "yes")


# ---------------- API tests ----------------

def test_doctor_meta(client):
    r = client.get("/api/doctor/meta")
    assert r.status_code == 200
    body = r.json()
    assert "disclaimer_ar" in body and body["conditions_count"] >= 10


def test_doctor_full_flow(client):
    # create
    r = client.post("/api/doctor/sessions", json={"age": 35, "sex": "test"})
    assert r.status_code == 201
    sid = r.json()["session_id"]
    assert r.json()["state"]["status"] == "interview"

    # answer until ready (cap iterations)
    for _ in range(engine.MAX_QUESTIONS + 2):
        st = client.get(f"/api/doctor/sessions/{sid}").json()["state"]
        if st["status"] != "interview":
            break
        q = st["question"]
        val = "yes" if q["symptom_id"] in ("fever", "cough", "headache") else "no"
        r = client.post(f"/api/doctor/sessions/{sid}/answer",
                        json={"symptom_id": q["symptom_id"], "value": val})
        assert r.status_code == 200

    # finish -> report
    r = client.post(f"/api/doctor/sessions/{sid}/finish")
    assert r.status_code == 200
    report = r.json()["report"]
    assert "differential" in report and "urgency" in report
    assert report["disclaimer_ar"]

    # session persisted
    s = client.get(f"/api/doctor/sessions/{sid}").json()
    assert s["state"]["status"] == "done"
    assert s["state"]["report"]["differential"]


def test_doctor_text_endpoint(client):
    sid = client.post("/api/doctor/sessions", json={}).json()["session_id"]
    r = client.post(f"/api/doctor/sessions/{sid}/text",
                    json={"text": "عندي حمى وسعال"})
    assert r.status_code == 200
    matched = {m["id"] for m in r.json()["matched_symptoms"]}
    assert "fever" in matched and "cough" in matched


def test_doctor_answer_validation(client):
    sid = client.post("/api/doctor/sessions", json={}).json()["session_id"]
    r = client.post(f"/api/doctor/sessions/{sid}/answer",
                    json={"symptom_id": "fever", "value": "maybe"})
    assert r.status_code == 422
    r = client.post(f"/api/doctor/sessions/{sid}/answer",
                    json={"symptom_id": "bogus", "value": "yes"})
    assert r.status_code == 422


def test_doctor_404(client):
    assert client.get("/api/doctor/sessions/9999").status_code == 404
    assert client.post("/api/doctor/sessions/9999/finish").status_code == 404


def test_doctor_sessions_list(client):
    client.post("/api/doctor/sessions", json={"age": 20})
    items = client.get("/api/doctor/sessions").json()
    assert len(items) == 1
    assert items[0]["has_report"] is False
