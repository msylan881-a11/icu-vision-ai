"""AI Doctor API — v0.5.0.

Triage-style symptom interview. All outputs are educational guidance,
never medical diagnoses. See app/doctor/knowledge.py DISCLAIMER_AR.
"""
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app import database as db
from app.doctor import engine
from app.doctor.knowledge import SYMPTOMS, CONDITIONS, DISCLAIMER_AR
from app.doctor.llm import get_client as get_llm_client

router = APIRouter(prefix="/api/doctor", tags=["ai-doctor"])


def _load_engine_session(row):
    """Rebuild engine session dict from DB row."""
    answers = row.get("answers") or {}
    return {
        "age": row.get("age"),
        "sex": row.get("sex"),
        "chief_complaint": row.get("chief_complaint"),
        "answers": answers,
        "asked": list(answers.keys()),
        "status": row.get("status", "interview"),
        "report": row.get("report"),
    }


def _persist(session_id, eng_session):
    db.update_doctor_session(
        session_id,
        answers=eng_session["answers"],
        status=eng_session["status"],
        report=eng_session.get("report"),
    )


def _get_or_404(session_id):
    row = db.get_doctor_session(session_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return row


class SessionIn(BaseModel):
    age: Optional[int] = Field(default=None, ge=0, le=120)
    sex: Optional[str] = Field(default=None, max_length=20)
    chief_complaint: Optional[str] = Field(default=None, max_length=500)


class AnswerIn(BaseModel):
    symptom_id: str = Field(min_length=1, max_length=60)
    value: str = Field(pattern="^(yes|no|unknown)$")


class TextIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


@router.get("/meta")
def meta():
    return {
        "disclaimer_ar": DISCLAIMER_AR,
        "engine": "rule-based-v0.5.0",
        "llm_enabled": get_llm_client().available,
        "max_questions": engine.MAX_QUESTIONS,
        "symptoms_count": len(SYMPTOMS),
        "conditions_count": len(CONDITIONS),
    }


@router.get("/symptoms")
def list_symptoms():
    return [
        {"id": sid, "label_ar": m["label"], "category": m["category"],
         "red_flag": m["red_flag"]}
        for sid, m in SYMPTOMS.items()
    ]


@router.get("/conditions")
def list_conditions():
    return [
        {"id": c["id"], "name_ar": c["name_ar"], "urgency": c["urgency"],
         "advice_ar": c["advice_ar"], "suggested_checks_ar": c["suggested_checks_ar"]}
        for c in CONDITIONS
    ]


@router.post("/sessions", status_code=201)
def create_session(payload: SessionIn):
    sid = db.create_doctor_session(
        age=payload.age, sex=payload.sex,
        chief_complaint=payload.chief_complaint,
    )
    db.add_event("ai-doctor", f"بدء جلسة فحص ذكي #{sid}", "ai-doctor")
    row = _get_or_404(sid)
    eng = _load_engine_session(row)
    return {"session_id": sid, "state": engine.session_state(eng)}


@router.get("/sessions")
def list_sessions(limit: int = 50):
    return db.list_doctor_sessions(limit=limit)


@router.get("/sessions/{session_id}")
def get_session(session_id: int):
    row = _get_or_404(session_id)
    eng = _load_engine_session(row)
    state = engine.session_state(eng)
    return {
        "session_id": session_id,
        "age": row["age"], "sex": row["sex"],
        "chief_complaint": row["chief_complaint"],
        "answers": row["answers"],
        "state": state,
    }


@router.post("/sessions/{session_id}/answer")
def post_answer(session_id: int, payload: AnswerIn):
    row = _get_or_404(session_id)
    eng = _load_engine_session(row)
    if eng["status"] == "done":
        raise HTTPException(status_code=400, detail="Session already finished")
    try:
        state = engine.answer(eng, payload.symptom_id, payload.value)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    _persist(session_id, eng)
    return {"session_id": session_id, "state": state}


@router.post("/sessions/{session_id}/text")
def post_text(session_id: int, payload: TextIn):
    """Free-text symptom description -> matched symptoms auto-answered 'yes'."""
    row = _get_or_404(session_id)
    eng = _load_engine_session(row)
    if eng["status"] == "done":
        raise HTTPException(status_code=400, detail="Session already finished")
    matches = engine.parse_free_text(payload.text, get_llm_client())
    matched_ids = []
    for m in matches:
        sid = m["symptom_id"]
        if sid not in eng["answers"]:
            engine.answer(eng, sid, "yes")
            matched_ids.append(sid)
    _persist(session_id, eng)
    return {
        "session_id": session_id,
        "matched_symptoms": [
            {"id": sid, "label_ar": SYMPTOMS[sid]["label"]}
            for sid in matched_ids
        ],
        "state": engine.session_state(eng),
    }


@router.post("/sessions/{session_id}/finish")
def finish_session(session_id: int):
    row = _get_or_404(session_id)
    eng = _load_engine_session(row)
    report = engine.finish(eng)
    _persist(session_id, eng)
    db.add_event("ai-doctor", f"اكتمال فحص ذكي #{session_id}", "ai-doctor")
    return {"session_id": session_id, "report": report}
