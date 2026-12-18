"""Management API for ICU-Vision AI v0.3.0.

All endpoints operate on the local SQLite database. This is a demonstration
system: no endpoint performs diagnosis, clinical alarms, or treatment
recommendations. Vital readings must declare their source
(device / manual / simulated) and simulated data is always labelled.
"""
import sqlite3
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

from app import database as db

router = APIRouter(prefix="/api", tags=["management"])


# ---------------- Schemas ----------------

class RoomIn(BaseModel):
    room_code: str = Field(min_length=1, max_length=40)
    display_name: str = Field(min_length=1, max_length=120)


class BedIn(BaseModel):
    room_id: int = Field(gt=0)
    bed_code: str = Field(min_length=1, max_length=40)


class BedStatusIn(BaseModel):
    status: str

    @field_validator("status")
    @classmethod
    def valid_status(cls, v):
        if v not in ("available", "occupied", "maintenance"):
            raise ValueError("status must be available|occupied|maintenance")
        return v


class PatientIn(BaseModel):
    patient_code: str = Field(min_length=1, max_length=40)
    display_name: str = Field(min_length=1, max_length=120)
    age_years: Optional[int] = Field(default=None, ge=0, le=120)
    sex: Optional[str] = Field(default=None, max_length=20)


class AdmissionIn(BaseModel):
    patient_id: int = Field(gt=0)
    bed_id: int = Field(gt=0)
    notes: Optional[str] = Field(default=None, max_length=2000)


class VitalReadingIn(BaseModel):
    vital_type: str = Field(min_length=1, max_length=40)
    value: float
    unit: str = Field(min_length=1, max_length=20)
    source_type: str
    source_label: str = Field(min_length=1, max_length=120)
    observed_at: Optional[str] = None
    notes: Optional[str] = Field(default=None, max_length=2000)

    @field_validator("source_type")
    @classmethod
    def valid_source(cls, v):
        if v not in ("device", "manual", "simulated"):
            raise ValueError("source_type must be device|manual|simulated")
        return v


class NoteIn(BaseModel):
    author_role: str
    note_type: str = Field(min_length=1, max_length=40)
    note_text: str = Field(min_length=1, max_length=5000)
    source_type: str = "manual"

    @field_validator("author_role")
    @classmethod
    def valid_role(cls, v):
        if v not in ("doctor", "nurse", "system"):
            raise ValueError("author_role must be doctor|nurse|system")
        return v

    @field_validator("source_type")
    @classmethod
    def valid_note_source(cls, v):
        if v not in ("manual", "simulated", "imported"):
            raise ValueError("source_type must be manual|simulated|imported")
        return v


# ---------------- Helpers ----------------

def _db_call(fn, *args, **kwargs):
    """Run a DB function, translating expected errors to HTTP responses."""
    try:
        return fn(*args, **kwargs)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail=f"Constraint violation: {exc}")


def _get_or_404(fetcher, entity_id, label):
    item = fetcher(entity_id)
    if item is None:
        raise HTTPException(status_code=404, detail=f"{label} not found")
    return item


# ---------------- Dashboard / occupancy ----------------

@router.get("/dashboard")
def dashboard():
    stats = db.get_occupancy_stats()
    return {
        "stats": stats,
        "active_admissions": db.get_admissions(status="active"),
        "disclaimer": "DEMONSTRATION SYSTEM — not for clinical use",
    }


@router.get("/occupancy")
def occupancy():
    return {
        "stats": db.get_occupancy_stats(),
        "beds": db.get_beds(),
        "active_admissions": db.get_admissions(status="active"),
    }


# ---------------- Rooms ----------------

@router.get("/rooms")
def list_rooms():
    rooms = db.get_rooms()
    beds = db.get_beds()
    by_room = {}
    for b in beds:
        by_room.setdefault(b["room_id"], []).append(b)
    for r in rooms:
        r["beds"] = by_room.get(r["id"], [])
    return rooms


@router.post("/rooms", status_code=201)
def create_room(payload: RoomIn):
    room_id = _db_call(db.create_room, payload.room_code.strip(), payload.display_name.strip())
    db.add_event("room", f"تم إنشاء غرفة {payload.room_code}", "api")
    return {"id": room_id, "room_code": payload.room_code, "display_name": payload.display_name}


@router.get("/rooms/{room_id}")
def get_room(room_id: int):
    return _get_or_404(db.get_room, room_id, "Room")


# ---------------- Beds ----------------

@router.get("/beds")
def list_beds(room_id: Optional[int] = Query(default=None)):
    return db.get_beds(room_id=room_id)


@router.post("/beds", status_code=201)
def create_bed(payload: BedIn):
    _get_or_404(db.get_room, payload.room_id, "Room")
    bed_id = _db_call(db.create_bed, payload.room_id, payload.bed_code.strip())
    db.add_event("bed", f"تم إنشاء سرير {payload.bed_code}", "api")
    return {"id": bed_id, "room_id": payload.room_id, "bed_code": payload.bed_code, "status": "available"}


@router.get("/beds/{bed_id}")
def get_bed(bed_id: int):
    return _get_or_404(db.get_bed, bed_id, "Bed")


@router.patch("/beds/{bed_id}/status")
def set_bed_status(bed_id: int, payload: BedStatusIn):
    bed = _get_or_404(db.get_bed, bed_id, "Bed")
    if payload.status == "available" and bed["status"] == "occupied":
        active = db.get_active_admission_for_bed(bed_id)
        if active is not None:
            raise HTTPException(
                status_code=409,
                detail="Bed has an active admission; discharge it first",
            )
    _db_call(db.update_bed_status, bed_id, payload.status)
    db.add_event("bed", f"تم تحديث حالة السرير {bed['bed_code']} إلى {payload.status}", "api")
    return {"id": bed_id, "status": payload.status}


# ---------------- Patients ----------------

@router.get("/patients")
def list_patients():
    return db.get_patients()


@router.post("/patients", status_code=201)
def create_patient(payload: PatientIn):
    patient_id = _db_call(
        db.create_patient,
        payload.patient_code.strip(), payload.display_name.strip(),
        payload.age_years, payload.sex,
    )
    db.add_event("patient", f"تم تسجيل مريض تجريبي {payload.patient_code}", "api")
    return {"id": patient_id, **payload.model_dump()}


@router.get("/patients/{patient_id}")
def get_patient(patient_id: int):
    patient = _get_or_404(db.get_patient, patient_id, "Patient")
    patient["admissions"] = db.get_admissions_by_patient(patient_id)
    return patient


# ---------------- Admissions ----------------

@router.get("/admissions")
def list_admissions(status: Optional[str] = Query(default=None)):
    if status is not None and status not in ("active", "discharged"):
        raise HTTPException(status_code=400, detail="status must be active|discharged")
    return db.get_admissions(status=status)


@router.post("/admissions", status_code=201)
def create_admission(payload: AdmissionIn):
    patient = _get_or_404(db.get_patient, payload.patient_id, "Patient")
    bed = _get_or_404(db.get_bed, payload.bed_id, "Bed")
    if bed["status"] != "available":
        raise HTTPException(status_code=409, detail="Bed is not available")
    if patient["status"] == "admitted":
        raise HTTPException(status_code=409, detail="Patient already has an active admission")
    admission_id = _db_call(
        db.create_admission, payload.patient_id, payload.bed_id, payload.notes
    )
    db.add_event(
        "admission",
        f"إدخال {patient['patient_code']} في السرير {bed['bed_code']}",
        "api",
    )
    return {"id": admission_id, "status": "active"}


@router.get("/admissions/{admission_id}")
def get_admission(admission_id: int):
    return _get_or_404(db.get_admission, admission_id, "Admission")


@router.post("/admissions/{admission_id}/discharge")
def discharge_admission(admission_id: int):
    admission = _get_or_404(db.get_admission, admission_id, "Admission")
    if admission["status"] != "active":
        raise HTTPException(status_code=409, detail="Admission is not active")
    _db_call(db.discharge_admission, admission_id)
    db.add_event(
        "discharge",
        f"إخراج {admission['patient_code']} من السرير {admission['bed_code']}",
        "api",
    )
    return {"id": admission_id, "status": "discharged"}


# ---------------- Vital readings ----------------

@router.get("/admissions/{admission_id}/vitals")
def list_vitals(admission_id: int, limit: int = Query(default=200, ge=1, le=1000)):
    _get_or_404(db.get_admission, admission_id, "Admission")
    return db.get_vital_readings(admission_id, limit=limit)


@router.post("/admissions/{admission_id}/vitals", status_code=201)
def add_vital(admission_id: int, payload: VitalReadingIn):
    reading_id = _db_call(
        db.add_vital_reading,
        admission_id, payload.vital_type.strip(), payload.value,
        payload.unit.strip(), payload.source_type, payload.source_label.strip(),
        payload.observed_at, payload.notes,
    )
    label = "قراءة محاكاة" if payload.source_type == "simulated" else "قراءة"
    db.add_event(
        "vital-reading",
        f"{label} {payload.vital_type} ({payload.source_type}) سُجلت للإدخال {admission_id}",
        "api",
    )
    return {"id": reading_id, "admission_id": admission_id}


# ---------------- Clinical notes ----------------

@router.get("/admissions/{admission_id}/notes")
def list_notes(admission_id: int):
    _get_or_404(db.get_admission, admission_id, "Admission")
    return db.get_clinical_notes(admission_id)


@router.post("/admissions/{admission_id}/notes", status_code=201)
def add_note(admission_id: int, payload: NoteIn):
    note_id = _db_call(
        db.add_clinical_note,
        admission_id, payload.author_role, payload.note_type.strip(),
        payload.note_text, payload.source_type,
    )
    db.add_event(
        "clinical-note",
        f"ملاحظة {payload.author_role} ({payload.note_type}) للإدخال {admission_id}",
        "api",
    )
    return {"id": note_id, "admission_id": admission_id}
