import pytest
from fastapi.testclient import TestClient

from app import database as db
from app.main import app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    db.init_db()
    with TestClient(app) as c:
        yield c


def _make_room_bed_patient(client, suffix="1"):
    room = client.post("/api/rooms", json={
        "room_code": f"R{suffix}", "display_name": "غرفة اختبار"}).json()
    bed = client.post("/api/beds", json={
        "room_id": room["id"], "bed_code": f"B{suffix}"}).json()
    patient = client.post("/api/patients", json={
        "patient_code": f"P{suffix}", "display_name": "مريض تجريبي",
        "age_years": 40, "sex": "test"}).json()
    return room, bed, patient


def test_health_and_dashboard(client):
    assert client.get("/api/health").json()["status"] == "ok"
    dash = client.get("/api/dashboard").json()
    assert "stats" in dash and "active_admissions" in dash


def test_room_bed_patient_crud(client):
    room, bed, patient = _make_room_bed_patient(client)
    assert client.get(f"/api/rooms/{room['id']}").status_code == 200
    assert client.get(f"/api/beds/{bed['id']}").json()["status"] == "available"
    assert client.get(f"/api/patients/{patient['id']}").json()["patient_code"] == "P1"
    assert client.get("/api/rooms").json()[0]["beds"]


def test_duplicate_room_code_rejected(client):
    client.post("/api/rooms", json={"room_code": "RX", "display_name": "أ"})
    r = client.post("/api/rooms", json={"room_code": "RX", "display_name": "ب"})
    assert r.status_code == 409


def test_admission_flow_and_double_booking(client):
    _, bed, patient = _make_room_bed_patient(client)
    _, bed2, patient2 = _make_room_bed_patient(client, suffix="2")

    adm = client.post("/api/admissions", json={
        "patient_id": patient["id"], "bed_id": bed["id"]})
    assert adm.status_code == 201
    admission_id = adm.json()["id"]

    # Same bed cannot take a second patient while occupied.
    conflict = client.post("/api/admissions", json={
        "patient_id": patient2["id"], "bed_id": bed["id"]})
    assert conflict.status_code == 409

    # Same patient cannot be admitted twice.
    conflict2 = client.post("/api/admissions", json={
        "patient_id": patient["id"], "bed_id": bed2["id"]})
    assert conflict2.status_code == 409

    # Occupancy reflects the admission.
    occ = client.get("/api/occupancy").json()
    assert occ["stats"]["beds_occupied"] == 1
    assert occ["stats"]["active_admissions"] == 1

    # Discharge frees bed and patient.
    assert client.post(f"/api/admissions/{admission_id}/discharge").status_code == 200
    occ = client.get("/api/occupancy").json()
    assert occ["stats"]["beds_occupied"] == 0

    # After discharge, readings/notes are rejected.
    r = client.post(f"/api/admissions/{admission_id}/vitals", json={
        "vital_type": "hr", "value": 80, "unit": "bpm",
        "source_type": "manual", "source_label": "test"})
    assert r.status_code == 400


def test_vitals_and_notes(client):
    _, bed, patient = _make_room_bed_patient(client)
    adm_id = client.post("/api/admissions", json={
        "patient_id": patient["id"], "bed_id": bed["id"]}).json()["id"]

    for source in ("device", "manual", "simulated"):
        r = client.post(f"/api/admissions/{adm_id}/vitals", json={
            "vital_type": "heart_rate", "value": 75.0, "unit": "bpm",
            "source_type": source, "source_label": f"src-{source}"})
        assert r.status_code == 201, r.text

    bad = client.post(f"/api/admissions/{adm_id}/vitals", json={
        "vital_type": "hr", "value": 1, "unit": "bpm",
        "source_type": "fake", "source_label": "x"})
    assert bad.status_code == 422

    vitals = client.get(f"/api/admissions/{adm_id}/vitals").json()
    assert len(vitals) == 3
    assert {v["source_type"] for v in vitals} == {"device", "manual", "simulated"}

    note = client.post(f"/api/admissions/{adm_id}/notes", json={
        "author_role": "nurse", "note_type": "observation",
        "note_text": "ملاحظة تجريبية", "source_type": "manual"})
    assert note.status_code == 201
    notes = client.get(f"/api/admissions/{adm_id}/notes").json()
    assert notes[0]["note_text"] == "ملاحظة تجريبية"


def test_admission_detail_includes_patient_bed_room(client):
    room, bed, patient = _make_room_bed_patient(client)
    adm_id = client.post("/api/admissions", json={
        "patient_id": patient["id"], "bed_id": bed["id"]}).json()["id"]
    detail = client.get(f"/api/admissions/{adm_id}").json()
    assert detail["patient_code"] == "P1"
    assert detail["bed_code"] == "B1"
    assert detail["room_code"] == "R1"


def test_404s(client):
    assert client.get("/api/rooms/999").status_code == 404
    assert client.get("/api/patients/999").status_code == 404
    assert client.get("/api/admissions/999").status_code == 404
    assert client.get("/api/admissions/999/vitals").status_code == 404


def test_existing_demo_endpoints_still_work(client):
    v = client.get("/api/vitals").json()
    assert v["is_simulated"] is True
    assert client.post("/api/demo/vitals").status_code == 200
    assert isinstance(client.get("/api/events").json(), list)
    status = client.get("/api/status").json()
    assert "camera_running" in status
