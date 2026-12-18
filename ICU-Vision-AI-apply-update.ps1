$ErrorActionPreference = "Stop"

# Run this script from the ICU-Vision-AI project folder.
$Project = (Get-Location).Path
if (!(Test-Path (Join-Path $Project "app\camera.py")) -or !(Test-Path (Join-Path $Project "static\index.html"))) {
    throw "Open CMD/PowerShell in the ICU-Vision-AI project folder before running this script."
}

function Write-Utf8File([string]$RelativePath, [string]$Content) {
    $FullPath = Join-Path $Project $RelativePath
    $Parent = Split-Path $FullPath -Parent
    if (!(Test-Path $Parent)) { New-Item -ItemType Directory -Path $Parent -Force | Out-Null }
    [System.IO.File]::WriteAllText($FullPath, $Content, [System.Text.UTF8Encoding]::new($false))
}

Write-Utf8File "app\person_detector.py" @'
from pathlib import Path
import threading
import cv2
import numpy as np
import onnxruntime as ort

PROJECT_DIR = Path(__file__).resolve().parent.parent
MODEL_PATH = PROJECT_DIR / "models" / "ssd_mobilenet_v1_10.onnx"
CONFIDENCE_THRESHOLD = 0.40

class PersonDetector:
    """Local SSD MobileNet person detector. Frames are processed in memory only."""
    def __init__(self):
        self.session = None
        self.input_name = None
        self.output_names = None
        self.lock = threading.Lock()
        self.error = None

    def load(self):
        with self.lock:
            if self.session is not None:
                return True
            if not MODEL_PATH.is_file():
                self.error = f"Model file not found: {MODEL_PATH.name}"
                return False
            try:
                session = ort.InferenceSession(
                    str(MODEL_PATH),
                    providers=["CPUExecutionProvider"]
                )
                inputs = session.get_inputs()
                if len(inputs) != 1:
                    raise RuntimeError("Unexpected model input count")
                self.input_name = inputs[0].name
                self.output_names = [item.name for item in session.get_outputs()]
                required = {
                    "detection_boxes:0", "detection_classes:0",
                    "detection_scores:0", "num_detections:0"
                }
                if not required.issubset(set(self.output_names)):
                    raise RuntimeError("Model output names do not match the expected SSD format")
                self.session = session
                self.error = None
                return True
            except Exception as exc:
                self.error = f"{type(exc).__name__}: {exc}"
                self.session = None
                return False

    def detect(self, frame, threshold=CONFIDENCE_THRESHOLD):
        if self.session is None and not self.load():
            return [], self.error
        try:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            tensor = np.expand_dims(np.ascontiguousarray(rgb, dtype=np.uint8), axis=0)
            with self.lock:
                raw = self.session.run(self.output_names, {self.input_name: tensor})
            outputs = dict(zip(self.output_names, raw))
            boxes = np.asarray(outputs["detection_boxes:0"])[0]
            classes = np.asarray(outputs["detection_classes:0"])[0]
            scores = np.asarray(outputs["detection_scores:0"])[0]
            count = int(np.asarray(outputs["num_detections:0"]).reshape(-1)[0])
            height, width = frame.shape[:2]
            detections = []
            for index in range(min(count, len(scores), len(boxes), len(classes))):
                score = float(scores[index])
                class_id = int(classes[index])
                if class_id != 1 or score < threshold:
                    continue
                ymin, xmin, ymax, xmax = [float(v) for v in boxes[index]]
                x1 = max(0, min(width - 1, int(xmin * width)))
                y1 = max(0, min(height - 1, int(ymin * height)))
                x2 = max(0, min(width - 1, int(xmax * width)))
                y2 = max(0, min(height - 1, int(ymax * height)))
                if x2 > x1 and y2 > y1:
                    detections.append({
                        "box": [x1, y1, x2, y2],
                        "score": round(score, 4)
                    })
            return detections, None
        except Exception as exc:
            self.error = f"{type(exc).__name__}: {exc}"
            return [], self.error
'@

Write-Utf8File "app\camera.py" @'
import threading
import time
import cv2
from config import CAMERA_INDEX, CAMERA_WIDTH, CAMERA_HEIGHT
from app.person_detector import PersonDetector
from app.database import add_event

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

    def start(self):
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
        self.detector_ready = self.detector.load()
        self.detector_error = self.detector.error
        self.detections = []
        self.person_count = 0
        self.last_inference = 0.0
        self._last_logged_count = None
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
        self.detections = []
        self.person_count = 0
        self.last_inference = 0.0
        self._last_logged_count = None
        return True

    def frame(self):
        with self.lock:
            if not self.enabled or self.cap is None:
                return None
            ok, frame = self.cap.read()
        if not ok:
            return None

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
        self.last_frame = frame
        return frame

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
            "clinical_alarm_enabled": False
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
        return

camera = CameraService()
'@

Write-Utf8File "app\main.py" @'
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from app.database import init_db, add_event, get_events
from app.camera import camera
from app.demo_data import demo_vitals

BASE = Path(__file__).resolve().parent.parent

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    add_event("system", "بدأ تشغيل النموذج التجريبي المحلي", "local-demo")
    yield
    camera.stop()

app = FastAPI(title="ICU-Vision AI Demo", version="0.2.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")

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

@app.post("/api/camera/start")
def camera_start():
    ok, message = camera.start()
    add_event("camera", message, "local-camera")
    return {"ok": ok, "message": message}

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
'@

Write-Utf8File "static\app.js" @'
const $ = id => document.getElementById(id);

async function api(path, options = {}) {
  const response = await fetch(path, options);
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}

function showVitals(v) {
  $("hr").textContent = v.heart_rate_bpm;
  $("spo2").textContent = v.spo2_percent;
  $("bp").textContent = `${v.systolic_mmhg}/${v.diastolic_mmhg}`;
  $("temp").textContent = v.temperature_c;
  $("vital-source").textContent = `المصدر: ${v.source} — بيانات اصطناعية`;
}

async function refreshStatus() {
  try {
    const s = await api("/api/status");
    $("camstate").textContent = s.camera_running ? "تعمل" : "متوقفة";
    $("motion").textContent = s.camera_running
      ? (s.motion_detected ? "حركة مرصودة" : "لا توجد حركة ملحوظة")
      : "غير نشط";
    $("person-count").textContent = s.camera_running ? s.person_count : "--";
    $("detector-state").textContent = s.person_detection_enabled
      ? "يعمل"
      : (s.camera_running ? "غير متاح" : "بانتظار تشغيل الكاميرا");
    const scores = s.person_confidences || [];
    $("person-scores").textContent = scores.length
      ? scores.map(x => `${(x * 100).toFixed(1)}%`).join("، ")
      : "لا توجد نتائج حالية";
    $("detector-note").textContent = s.detector_error
      ? `ملاحظة فنية: ${s.detector_error}`
      : "درجة الثقة ناتج النموذج وليست مقياساً للدقة الطبية.";
    $("connection").textContent = "الخادم المحلي متصل";
  } catch (error) {
    $("connection").textContent = "تعذر الاتصال بالخادم";
  }
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, c => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  }[c]));
}

async function refreshEvents() {
  try {
    const items = await api("/api/events");
    $("events").innerHTML = items.length
      ? items.map(e => `<div class="event"><b>${escapeHtml(e.category)}</b> · ${escapeHtml(e.message)}<time>${new Date(e.created_at).toLocaleString()}</time></div>`).join("")
      : "لا توجد أحداث بعد";
  } catch (error) {}
}

$("start").onclick = async () => {
  try {
    const result = await api("/api/camera/start", { method: "POST" });
    $("camera-status").textContent = result.message;
    if (result.ok) {
      $("stream").src = `/api/camera/stream?t=${Date.now()}`;
      $("stream").hidden = false;
      $("camera-placeholder").hidden = true;
    }
  } catch (error) {
    $("camera-status").textContent = `تعذر تشغيل الكاميرا: ${error.message}`;
  }
  await refreshStatus();
  await refreshEvents();
};

$("stop").onclick = async () => {
  try {
    const result = await api("/api/camera/stop", { method: "POST" });
    $("stream").hidden = true;
    $("stream").removeAttribute("src");
    $("camera-placeholder").hidden = false;
    $("camera-status").textContent = result.message;
    await refreshStatus();
    await refreshEvents();
  } catch (error) {
    $("camera-status").textContent = `تعذر إيقاف الكاميرا: ${error.message}`;
  }
};

$("refresh").onclick = async () => {
  try {
    showVitals(await api("/api/demo/vitals", { method: "POST" }));
    await refreshEvents();
  } catch (error) {}
};

(async () => {
  try { showVitals(await api("/api/vitals")); } catch (error) {}
  await refreshStatus();
  await refreshEvents();
  setInterval(refreshStatus, 1200);
  setInterval(refreshEvents, 4000);
})();
'@

Write-Utf8File "static\index.html" @'
<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ICU-Vision AI</title>
<link rel="stylesheet" href="/static/style.css">
</head>
<body>
<header>
  <div>
    <div class="eyebrow">INTENSIVE CARE · DEMONSTRATION SYSTEM</div>
    <h1>ICU-Vision AI</h1>
    <p>نموذج تجريبي للمراقبة البصرية وعرض بيانات توضيحية</p>
  </div>
  <div class="pill">وضع تجريبي فقط</div>
</header>
<main>
  <div class="warning">
    تنبيه مهم: هذا نموذج أولي غير معتمد طبياً. اكتشاف الأشخاص والحركة تجريبي ولا يثبت حالة المريض أو سقوطه. العلامات الحيوية المعروضة اصطناعية وليست قراءات من جهاز طبي. لا تستخدم النظام لرعاية المرضى أو لاتخاذ قرارات سريرية.
  </div>
  <section class="topline">
    <h2>غرفة تجريبية · السرير DEMO-01</h2>
    <span id="connection">جارٍ الاتصال...</span>
  </section>
  <section class="grid">
    <article class="panel camera-panel">
      <div class="panel-head"><h3>المراقبة البصرية</h3><span class="tag">كاميرا محلية اختيارية</span></div>
      <div class="video">
        <img id="stream" alt="بث الكاميرا" hidden>
        <div id="camera-placeholder">الكاميرا متوقفة<br><small>لا يتم حفظ الفيديو</small></div>
      </div>
      <div class="actions">
        <button id="start">تشغيل الكاميرا</button>
        <button class="secondary" id="stop">إيقاف الكاميرا</button>
      </div>
      <p id="camera-status" class="muted">لم يتم تشغيل الكاميرا</p>
    </article>
    <article class="panel">
      <div class="panel-head"><h3>مؤشرات حيوية تجريبية</h3><span class="tag amber">بيانات اصطناعية</span></div>
      <div class="metrics">
        <div class="metric"><span>النبض</span><strong id="hr">--</strong><small>bpm</small></div>
        <div class="metric"><span>تشبع الأكسجين</span><strong id="spo2">--</strong><small>%</small></div>
        <div class="metric"><span>ضغط الدم</span><strong id="bp">--</strong><small>mmHg</small></div>
        <div class="metric"><span>الحرارة</span><strong id="temp">--</strong><small>°C</small></div>
      </div>
      <p class="muted" id="vital-source">المصدر: محاكاة محلية فقط</p>
      <button class="secondary" id="refresh">توليد قراءة تجريبية</button>
    </article>
  </section>
  <section class="grid lower">
    <article class="panel">
      <div class="panel-head"><h3>حالة النظام والكشف</h3></div>
      <p>الكاميرا: <b id="camstate">متوقفة</b></p>
      <p>الحركة: <b id="motion">غير نشط</b></p>
      <div class="detector-card">
        <span>الأشخاص المكتشفون في الإطار</span>
        <strong id="person-count">--</strong>
        <small>حالة كاشف الأشخاص: <b id="detector-state">بانتظار تشغيل الكاميرا</b></small>
        <p>درجات الثقة: <b id="person-scores">لا توجد نتائج حالية</b></p>
        <small id="detector-note">درجة الثقة ناتج النموذج وليست مقياساً للدقة الطبية.</small>
      </div>
      <p>اتصال جهاز طبي: <b>غير متصل — التكامل غير منفذ</b></p>
      <p>التنبيهات السريرية: <b>معطلة</b></p>
    </article>
    <article class="panel">
      <div class="panel-head"><h3>سجل الأحداث</h3><span class="tag">محلي</span></div>
      <div id="events" class="events">لا توجد أحداث بعد</div>
    </article>
  </section>
</main>
<footer>ICU-Vision AI v0.2.0 · Prototype · Local-only · Not for clinical use</footer>
<script src="/static/app.js"></script>
</body>
</html>
'@

Write-Utf8File "requirements.txt" @'
fastapi>=0.115,<1
uvicorn[standard]>=0.30,<1
opencv-python>=4.10,<5
numpy>=1.26
onnxruntime>=1.32,<2
'@

$CssPath = Join-Path $Project "static\style.css"
$ExtraCss = @'

.detector-card{margin-top:14px;padding:16px;background:#0c1626;border:1px solid var(--line);border-radius:12px}
.detector-card>span,.detector-card small{display:block;color:var(--muted);font-size:12px;line-height:1.8}
.detector-card>strong{display:block;font-size:38px;color:var(--teal);margin:8px 0;direction:ltr;text-align:right}
.detector-card p{line-height:1.8;overflow-wrap:anywhere}
#detector-note{overflow-wrap:anywhere}
'@
[System.IO.File]::AppendAllText($CssPath, $ExtraCss, [System.Text.UTF8Encoding]::new($false))

Write-Host ""
Write-Host "Patch files written successfully." -ForegroundColor Green
Write-Host "Next: run the verification commands shown in the instructions."
