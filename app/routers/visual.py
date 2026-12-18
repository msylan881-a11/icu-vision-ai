"""Visual assessment API — v0.4.0.

Exposes the AI Visual Clinical Assessment Engine outputs: observations,
review alerts, and per-admission visual summaries. Everything returned is a
heuristic computer-vision estimate for clinician review — never a medical
measurement or diagnosis.
"""
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from app import database as db

router = APIRouter(prefix="/api/visual", tags=["visual-assessment"])


@router.get("/status")
def visual_status():
    from app.camera import camera
    return camera.visual_status()


@router.get("/observations")
def list_observations(
    admission_id: Optional[int] = Query(default=None),
    bed_id: Optional[int] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=1000),
):
    return db.get_visual_observations(
        admission_id=admission_id, bed_id=bed_id, limit=limit
    )


@router.get("/alerts")
def list_alerts(
    admission_id: Optional[int] = Query(default=None),
    pending_only: bool = Query(default=False),
    limit: int = Query(default=100, ge=1, le=1000),
):
    return db.get_visual_alerts(
        admission_id=admission_id, pending_only=pending_only, limit=limit
    )


@router.post("/alerts/{alert_id}/acknowledge")
def acknowledge_alert(alert_id: int):
    try:
        db.acknowledge_visual_alert(alert_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Alert not found")
    db.add_event("visual-alert", f"تم الإقرار بالتنبيه البصري #{alert_id}", "api")
    return {"id": alert_id, "acknowledged": True}


@router.get("/admissions/{admission_id}/summary")
def admission_visual_summary(admission_id: int):
    admission = db.get_admission(admission_id)
    if admission is None:
        raise HTTPException(status_code=404, detail="Admission not found")
    return db.get_visual_summary(admission_id)
