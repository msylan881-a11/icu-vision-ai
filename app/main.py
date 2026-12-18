from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from pydantic import BaseModel

from app.database import init_db, add_event, get_events
from app.camera import camera
from app.demo_data import demo_vitals
from app.routers.api import router as management_router
from app.routers.visual import router as visual_router
from app.routers.doctor import router as doctor_router

BASE = Path(__file__).resolve().parent.parent

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    add_event("system", "بدأ تشغيل النموذج التجريبي المحلي", "local-demo")
    yield
    camera.stop()

app = FastAPI(title="ICU-Vision AI", version="0.5.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
app.include_router(management_router)
app.include_router(visual_router)
app.include_router(doctor_router)

# Demo deployment: allow the static frontend (Firebase Hosting / local) to
# call this API cross-origin.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/", response_class=HTMLResponse)
def home():
    return (BASE / "static" / "index.html").read_text(encoding="utf-8")

@app.get("/api/health")
def health():
    return {"status": "ok", "mode": "DEMO ONLY", "clinical_use": False}

@app.get("/api/status")
def status():
    return camera.status()

@app.get("/api/vitals")
def vitals():
    return demo_vitals()

@app.post("/api/demo/vitals")
def create_demo_vitals():
    data = demo_vitals()
    add_event("demo-vitals", "تم إنشاء قراءة اصطناعية لاختبار الواجهة", "simulator")
    return data

@app.get("/api/events")
def events():
    return get_events()

class CameraStartIn(BaseModel):
    bed_id: int | None = None


@app.post("/api/camera/start")
def camera_start(payload: CameraStartIn | None = None):
    bed_id = payload.bed_id if payload else None
    ok, message = camera.start(bed_id=bed_id)
    add_event("camera", message, "local-camera")
    return {"ok": ok, "message": message, "bed_id": bed_id}

@app.post("/api/camera/stop")
def camera_stop():
    camera.stop()
    message = "تم إيقاف الكاميرا"
    add_event("camera", message, "local-camera")
    return {"ok": True, "message": message}

@app.get("/api/camera/stream")
def camera_stream():
    if not camera.enabled:
        return {"error": "Camera is not running"}
    return StreamingResponse(
        camera.mjpeg(),
        media_type="multipart/x-mixed-replace; boundary=frame"
    )