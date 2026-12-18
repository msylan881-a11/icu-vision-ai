const $ = id => document.getElementById(id);
const API_BASE = (window.API_BASE || "").replace(/\/$/, "");
const USE_LOCAL = !!window.USE_LOCAL_BACKEND;

async function api(path, options = {}) {
  if (USE_LOCAL) {
    try {
      const result = await handleLocalApi(
        (options.method || "GET").toUpperCase(), path, options.body || null);
      return result.data;
    } catch (e) {
      throw new Error(e.message || "Local backend error");
    }
  }
  const opts = { ...options };
  if (opts.body && typeof opts.body !== "string") {
    opts.body = JSON.stringify(opts.body);
    opts.headers = { "Content-Type": "application/json", ...(opts.headers || {}) };
  }
  const response = await fetch(API_BASE + path, opts);
  let data = null;
  try { data = await response.json(); } catch (e) {}
  if (!response.ok) {
    const detail = data && data.detail ? data.detail : `HTTP ${response.status}`;
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return data;
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, c => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  }[c]));
}

function fmtTime(iso) {
  try { return new Date(iso).toLocaleString("ar"); } catch (e) { return iso || ""; }
}

const SOURCE_LABELS = { device: "جهاز", manual: "يدوي", simulated: "محاكاة" };
const SOURCE_CLASSES = { device: "tag", manual: "tag", simulated: "tag amber" };
const BED_STATUS_LABELS = { available: "متاح", occupied: "مشغول", maintenance: "صيانة" };
const BED_STATUS_CLASSES = { available: "tag", occupied: "tag red", maintenance: "tag amber" };
const PATIENT_STATUS_LABELS = { registered: "مسجّل", admitted: "مُدخل", discharged: "مُخرَج" };

function toast(message, isError = false) {
  let el = $("toast");
  if (!el) {
    el = document.createElement("div");
    el.id = "toast";
    document.body.appendChild(el);
  }
  el.textContent = message;
  el.className = "toast" + (isError ? " error" : "");
  el.hidden = false;
  clearTimeout(el._t);
  el._t = setTimeout(() => { el.hidden = true; }, 3500);
}

// ---------------- Navigation ----------------

document.querySelectorAll(".nav-btn").forEach(btn => {
  btn.onclick = () => {
    document.querySelectorAll(".nav-btn").forEach(b => b.classList.remove("active"));
    document.querySelectorAll(".section").forEach(s => s.classList.remove("active"));
    btn.classList.add("active");
    $("sec-" + btn.dataset.section).classList.add("active");
    const loaders = {
      dashboard: loadDashboard,
      rooms: loadRooms,
      patients: loadPatients,
      "patient-detail": loadPatientDetail,
      events: loadEvents,
    };
    if (loaders[btn.dataset.section]) loaders[btn.dataset.section]();
  };
});

// ---------------- Dashboard ----------------

async function loadDashboard() {
  try {
    const d = await api("/api/dashboard");
    const s = d.stats;
    const cards = [
      ["الغرف", s.rooms], ["إجمالي الأسرّة", s.beds_total],
      ["أسرّة مشغولة", s.beds_occupied], ["أسرّة متاحة", s.beds_available],
      ["أسرّة في صيانة", s.beds_maintenance], ["المرضى", s.patients_total],
      ["مرضى مُدخلون", s.patients_admitted], ["إدخالات نشطة", s.active_admissions],
      ["قراءات حيوية", s.vital_readings_total], ["ملاحظات سريرية", s.clinical_notes_total],
    ];
    $("stats-grid").innerHTML = cards.map(([label, val]) =>
      `<div class="stat"><span>${label}</span><strong>${val}</strong></div>`).join("");

    $("active-admissions").innerHTML = d.active_admissions.length
      ? d.active_admissions.map(a => `
        <div class="item">
          <div><b>${escapeHtml(a.patient_code)}</b> — ${escapeHtml(a.patient_name)}
            <small> · ${escapeHtml(a.room_code)} / ${escapeHtml(a.bed_code)} · أُدخل ${fmtTime(a.admitted_at)}</small></div>
        </div>`).join("")
      : '<div class="item muted">لا توجد إشغالات حالية</div>';

    const beds = await api("/api/beds");
    $("bed-overview").innerHTML = beds.length
      ? beds.map(b => `
        <div class="item">
          <span class="tag ${BED_STATUS_CLASSES[b.status] || ""}">${BED_STATUS_LABELS[b.status] || b.status}</span>
          <div><b>${escapeHtml(b.room_code)}</b> / ${escapeHtml(b.bed_code)}
            <small> · ${escapeHtml(b.room_name || "")}</small></div>
        </div>`).join("")
      : '<div class="item muted">لا توجد أسرّة</div>';
    $("connection").textContent = "الخادم المحلي متصل";
  } catch (e) {
    $("connection").textContent = "تعذر الاتصال بالخادم";
  }
}
$("dash-refresh").onclick = loadDashboard;

// ---------------- Rooms & Beds ----------------

async function loadRooms() {
  try {
    const [rooms, beds] = await Promise.all([api("/api/rooms"), api("/api/beds")]);
    const sel = $("bed-room-select");
    sel.innerHTML = rooms.map(r =>
      `<option value="${r.id}">${escapeHtml(r.room_code)} — ${escapeHtml(r.display_name)}</option>`).join("");

    $("beds-count").textContent = `${beds.length} سرير`;
    $("beds-list").innerHTML = beds.length
      ? beds.map(b => `
        <div class="item">
          <span class="tag ${BED_STATUS_CLASSES[b.status] || ""}">${BED_STATUS_LABELS[b.status] || b.status}</span>
          <div style="flex:1">
            <b>${escapeHtml(b.room_code)}</b> / ${escapeHtml(b.bed_code)}
            <small> · ${escapeHtml(b.room_name || "")}</small>
          </div>
          <select class="bed-status" data-id="${b.id}">
            ${["available", "occupied", "maintenance"].map(st =>
              `<option value="${st}" ${st === b.status ? "selected" : ""}>${BED_STATUS_LABELS[st]}</option>`).join("")}
          </select>
        </div>`).join("")
      : '<div class="item muted">لا توجد أسرّة بعد</div>';

    document.querySelectorAll(".bed-status").forEach(el => {
      el.onchange = async () => {
        try {
          await api(`/api/beds/${el.dataset.id}/status`, {
            method: "PATCH", body: { status: el.value }
          });
          toast("تم تحديث حالة السرير");
          loadRooms();
        } catch (e) { toast(e.message, true); loadRooms(); }
      };
    });
  } catch (e) { toast(e.message, true); }
}
$("rooms-refresh").onclick = loadRooms;

$("room-form").onsubmit = async e => {
  e.preventDefault();
  const f = new FormData(e.target);
  try {
    await api("/api/rooms", { method: "POST", body: {
      room_code: f.get("room_code"), display_name: f.get("display_name")
    }});
    e.target.reset(); toast("تم إنشاء الغرفة"); loadRooms(); loadDashboard();
  } catch (err) { toast(err.message, true); }
};

$("bed-form").onsubmit = async e => {
  e.preventDefault();
  const f = new FormData(e.target);
  try {
    await api("/api/beds", { method: "POST", body: {
      room_id: Number(f.get("room_id")), bed_code: f.get("bed_code")
    }});
    e.target.reset(); toast("تم إنشاء السرير"); loadRooms(); loadDashboard();
  } catch (err) { toast(err.message, true); }
};

// ---------------- Patients ----------------

async function loadPatients() {
  try {
    const patients = await api("/api/patients");
    $("patients-count").textContent = `${patients.length} مريض`;
    $("patients-list").innerHTML = patients.length
      ? patients.map(p => `
        <div class="item">
          <span class="tag ${p.status === "admitted" ? "amber" : ""}">${PATIENT_STATUS_LABELS[p.status] || p.status}</span>
          <div>
            <b>${escapeHtml(p.patient_code)}</b> — ${escapeHtml(p.display_name)}
            <small>${p.age_years != null ? ` · ${p.age_years} سنة` : ""}${p.sex ? ` · ${escapeHtml(p.sex)}` : ""}</small>
          </div>
        </div>`).join("")
      : '<div class="item muted">لا يوجد مرضى</div>';
  } catch (e) { toast(e.message, true); }
}
$("patients-refresh").onclick = loadPatients;

$("patient-form").onsubmit = async e => {
  e.preventDefault();
  const f = new FormData(e.target);
  const age = f.get("age_years");
  try {
    await api("/api/patients", { method: "POST", body: {
      patient_code: f.get("patient_code"),
      display_name: f.get("display_name"),
      age_years: age === "" ? null : Number(age),
      sex: f.get("sex") || null,
    }});
    e.target.reset(); toast("تم تسجيل المريض التجريبي");
    loadPatients(); loadDashboard(); loadPatientDetail();
  } catch (err) { toast(err.message, true); }
};

// ---------------- Patient detail / admission ----------------

let currentAdmissionId = null;
let currentAdmission = null;

async function loadPatientDetail() {
  try {
    const [patients, beds] = await Promise.all([api("/api/patients"), api("/api/beds")]);
    const psel = $("detail-patient");
    const prev = psel.value;
    psel.innerHTML = '<option value="">— اختر مريضاً —</option>' +
      patients.map(p => `<option value="${p.id}">${escapeHtml(p.patient_code)} — ${escapeHtml(p.display_name)}</option>`).join("");
    if (prev) psel.value = prev;

    const available = beds.filter(b => b.status === "available");
    $("admission-bed").innerHTML = available.length
      ? available.map(b => `<option value="${b.id}">${escapeHtml(b.room_code)} / ${escapeHtml(b.bed_code)}</option>`).join("")
      : '<option value="">لا توجد أسرّة متاحة</option>';

    if (psel.value) await showPatientAdmissions(psel.value);
  } catch (e) { toast(e.message, true); }
}

async function showPatientAdmissions(patientId) {
  try {
    const p = await api(`/api/patients/${patientId}`);
    const list = $("patient-admissions");
    list.innerHTML = p.admissions.length
      ? p.admissions.map(a => `
        <div class="item clickable" data-adm="${a.id}">
          <span class="tag ${a.status === "active" ? "amber" : ""}">${a.status === "active" ? "نشط" : "مُخرَج"}</span>
          <div><b>${escapeHtml(a.room_code)} / ${escapeHtml(a.bed_code)}</b>
            <small> · أُدخل ${fmtTime(a.admitted_at)}${a.discharged_at ? ` · أُخرج ${fmtTime(a.discharged_at)}` : ""}</small>
          </div>
        </div>`).join("")
      : '<div class="item muted">لا توجد إدخالات لهذا المريض</div>';

    list.querySelectorAll(".clickable").forEach(el => {
      el.onclick = () => openAdmission(Number(el.dataset.adm));
    });
  } catch (e) { toast(e.message, true); }
}

$("detail-patient").onchange = e => {
  currentAdmissionId = null;
  $("admission-panel").hidden = true;
  if (e.target.value) showPatientAdmissions(e.target.value);
  else $("patient-admissions").innerHTML = "اختر مريضاً لعرض إدخالاته";
};

async function openAdmission(admissionId) {
  currentAdmissionId = admissionId;
  try {
    const a = await api(`/api/admissions/${admissionId}`);
    currentAdmission = a;
    $("admission-panel").hidden = false;
    $("admission-title").textContent = `إدخال #${a.id} — ${a.patient_code} / ${a.room_code} ${a.bed_code}`;
    $("discharge-btn").disabled = a.status !== "active";
    $("admission-info").innerHTML = `
      <div><span>المريض</span><b>${escapeHtml(a.patient_code)} — ${escapeHtml(a.patient_name)}</b></div>
      <div><span>الغرفة / السرير</span><b>${escapeHtml(a.room_code)} (${escapeHtml(a.room_name || "")}) / ${escapeHtml(a.bed_code)}</b></div>
      <div><span>الحالة</span><b>${a.status === "active" ? "نشط" : "مُخرَج"}</b></div>
      <div><span>تاريخ الإدخال</span><b>${fmtTime(a.admitted_at)}</b></div>
      ${a.discharged_at ? `<div><span>تاريخ الخروج</span><b>${fmtTime(a.discharged_at)}</b></div>` : ""}
      ${a.notes ? `<div><span>ملاحظات</span><b>${escapeHtml(a.notes)}</b></div>` : ""}`;
    await Promise.all([loadVitals(admissionId), loadNotes(admissionId), loadVisualSummary(admissionId)]);
    $("admission-panel").scrollIntoView({ behavior: "smooth", block: "nearest" });
  } catch (e) { toast(e.message, true); }
}

async function loadVitals(admissionId) {
  const items = await api(`/api/admissions/${admissionId}/vitals?limit=100`);
  $("vitals-list").innerHTML = items.length
    ? items.map(v => `
      <div class="item">
        <span class="tag ${SOURCE_CLASSES[v.source_type] || ""}">${SOURCE_LABELS[v.source_type] || v.source_type}</span>
        <div style="flex:1">
          <b>${escapeHtml(v.vital_type)}</b> = <b>${v.value} ${escapeHtml(v.unit)}</b>
          <small> · ${escapeHtml(v.source_label)} · ${fmtTime(v.observed_at)}</small>
          ${v.notes ? `<small> · ${escapeHtml(v.notes)}</small>` : ""}
        </div>
      </div>`).join("")
    : '<div class="item muted">لا توجد قراءات مسجلة</div>';
}

async function loadNotes(admissionId) {
  const items = await api(`/api/admissions/${admissionId}/notes`);
  const roleLabels = { doctor: "طبيب", nurse: "ممرض", system: "نظام" };
  $("notes-list").innerHTML = items.length
    ? items.map(n => `
      <div class="item">
        <span class="tag">${roleLabels[n.author_role] || n.author_role}</span>
        <div style="flex:1">
          <b>${escapeHtml(n.note_type)}</b>
          <small> · ${fmtTime(n.created_at)}</small>
          <p class="note-text">${escapeHtml(n.note_text)}</p>
        </div>
      </div>`).join("")
    : '<div class="item muted">لا توجد ملاحظات</div>';
}

// ---------------- Visual assessment (v0.4.0) ----------------

const POSTURE_LABELS = {
  no_person: "لا يوجد شخص", wide_horizontal: "امتداد أفقي ملحوظ",
  tall_vertical: "امتداد عمودي ملحوظ", unclear: "غير واضح", unknown: "غير معروف",
};
const QUALITY_LABELS = { good: "جيدة", fair: "مقبولة", poor: "ضعيفة" };
const ALERT_CATEGORY_LABELS = {
  "prolonged-stillness": "ثبات مطوّل", "motion-deviation": "انحراف حركة",
  "person-absent": "غياب الشخص", "image-quality": "جودة صورة",
};

async function loadVisualSummary(admissionId) {
  try {
    const s = await api(`/api/visual/admissions/${admissionId}/summary`);
    const cards = [
      ["الملاحظات", s.observations_total],
      ["بوجود شخص", s.observations_with_person],
      ["متوسط الحركة", s.avg_motion_score ?? "—"],
      ["أقصى ثبات (ث)", s.max_stillness_seconds],
      ["جودة الصورة", s.avg_image_quality ?? "—"],
      ["تنبيهات معلّقة", s.alerts_pending],
      ["تنبيهات مراجعة", s.alerts_review],
    ];
    $("visual-stats").innerHTML = cards.map(([l, v]) =>
      `<div class="stat"><span>${l}</span><strong>${v}</strong></div>`).join("");

    $("visual-alerts").innerHTML = s.recent_alerts.length
      ? s.recent_alerts.map(al => `
        <div class="item">
          <span class="tag ${al.severity === "review" ? "red" : "amber"}">${al.severity === "review" ? "مراجعة" : "معلومة"}</span>
          <div style="flex:1">
            <b>${ALERT_CATEGORY_LABELS[al.category] || escapeHtml(al.category)}</b>
            <small> · ${fmtTime(al.created_at)}</small>
            <p class="note-text">${escapeHtml(al.message)}</p>
          </div>
          ${al.acknowledged ? '<span class="tag">تمت المراجعة</span>'
            : `<button class="secondary" style="padding:6px 10px;font-size:12px" onclick="ackVisualAlert(${al.id})">إقرار</button>`}
        </div>`).join("")
      : '<div class="item muted">لا توجد تنبيهات بصرية</div>';

    $("visual-observations").innerHTML = s.recent_observations.length
      ? s.recent_observations.map(o => `
        <div class="item">
          <span class="tag">${o.person_count} شخص</span>
          <div style="flex:1">
            <b>حركة ${o.motion_score ?? "—"}</b> · ثبات ${o.stillness_seconds}ث
            <small> · وضعية: ${POSTURE_LABELS[o.posture_label] || o.posture_label || "—"}
            · جودة: ${QUALITY_LABELS[o.quality_label] || "—"}
            ${o.baseline_deviation != null ? ` · انحراف z=${o.baseline_deviation}` : ""}
            · ${fmtTime(o.created_at)}</small>
          </div>
        </div>`).join("")
      : '<div class="item muted">لا توجد ملاحظات بصرية بعد — شغّل الكاميرا مرتبطة بهذا السرير</div>';
  } catch (e) { /* summary unavailable is non-fatal */ }
}

window.ackVisualAlert = async id => {
  try {
    await api(`/api/visual/alerts/${id}/acknowledge`, { method: "POST" });
    toast("تم الإقرار بالتنبيه");
    if (currentAdmissionId) loadVisualSummary(currentAdmissionId);
    loadEvents();
  } catch (e) { toast(e.message, true); }
};

$("visual-refresh").onclick = () => {
  if (currentAdmissionId) loadVisualSummary(currentAdmissionId);
};

$("link-camera-btn").onclick = async () => {
  if (!currentAdmission || !currentAdmission.bed_id) { toast("لا توجد بيانات سرير", true); return; }
  try {
    const r = await api("/api/camera/start", {
      method: "POST", body: { bed_id: currentAdmission.bed_id }
    });
    toast(r.message || "تم ربط الكاميرا بالسرير");
    document.querySelector('.nav-btn[data-section="camera"]').click();
    await refreshStatus();
    await loadEvents();
  } catch (e) { toast(e.message, true); }
};

$("admission-form").onsubmit = async e => {
  e.preventDefault();
  const pid = $("detail-patient").value;
  if (!pid) { toast("اختر مريضاً أولاً", true); return; }
  const f = new FormData(e.target);
  try {
    const r = await api("/api/admissions", { method: "POST", body: {
      patient_id: Number(pid), bed_id: Number(f.get("bed_id")),
      notes: f.get("notes") || null
    }});
    e.target.reset();
    toast("تم تسجيل الدخول");
    await showPatientAdmissions(pid);
    openAdmission(r.id);
    loadDashboard(); loadRooms(); loadPatients();
  } catch (err) { toast(err.message, true); }
};

$("discharge-btn").onclick = async () => {
  if (!currentAdmissionId) return;
  if (!confirm("تأكيد تسجيل خروج هذا المريض؟")) return;
  try {
    await api(`/api/admissions/${currentAdmissionId}/discharge`, { method: "POST" });
    toast("تم تسجيل الخروج");
    const pid = $("detail-patient").value;
    await showPatientAdmissions(pid);
    openAdmission(currentAdmissionId);
    loadDashboard(); loadRooms(); loadPatients(); loadPatientDetail();
  } catch (err) { toast(err.message, true); }
};

$("vital-form").onsubmit = async e => {
  e.preventDefault();
  if (!currentAdmissionId) return;
  const f = new FormData(e.target);
  try {
    await api(`/api/admissions/${currentAdmissionId}/vitals`, { method: "POST", body: {
      vital_type: f.get("vital_type"),
      value: Number(f.get("value")),
      unit: f.get("unit"),
      source_type: f.get("source_type"),
      source_label: f.get("source_label"),
      notes: f.get("notes") || null,
    }});
    e.target.reset(); toast("تم حفظ القراءة");
    loadVitals(currentAdmissionId); loadDashboard(); loadEvents();
  } catch (err) { toast(err.message, true); }
};

$("note-form").onsubmit = async e => {
  e.preventDefault();
  if (!currentAdmissionId) return;
  const f = new FormData(e.target);
  try {
    await api(`/api/admissions/${currentAdmissionId}/notes`, { method: "POST", body: {
      author_role: f.get("author_role"),
      note_type: f.get("note_type"),
      note_text: f.get("note_text"),
      source_type: "manual",
    }});
    e.target.reset(); toast("تم حفظ الملاحظة");
    loadNotes(currentAdmissionId); loadDashboard(); loadEvents();
  } catch (err) { toast(err.message, true); }
};

// ---------------- Camera (unchanged v0.2.0 behaviour) ----------------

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
    const ve = s.visual_engine || {};
    $("ve-bed").textContent = ve.bed_id ? `سرير #${ve.bed_id}` : "غير مرتبط";
    $("ve-count").textContent = ve.observations_count ?? 0;
    const lo = ve.engine && ve.engine.last_observation;
    $("ve-motion").textContent = lo && lo.motion_score != null ? lo.motion_score : "—";
    $("ve-still").textContent = lo ? `${lo.stillness_seconds} ث` : "—";
    $("ve-quality").textContent = lo && lo.quality_label
      ? (QUALITY_LABELS[lo.quality_label] || lo.quality_label) : "—";
    const bl = ve.engine || {};
    $("ve-baseline").textContent = bl.baseline_samples
      ? `${bl.baseline_samples} عينة (avg ${bl.baseline_motion_mean})` : "قيد التكوين";
    $("detector-note").textContent = s.detector_error
      ? `ملاحظة فنية: ${s.detector_error}`
      : "درجة الثقة ناتج النموذج وليست مقياساً للدقة الطبية.";
    $("connection").textContent = "الخادم المحلي متصل";
  } catch (error) {
    $("connection").textContent = "تعذر الاتصال بالخادم";
  }
}

async function loadEvents() {
  try {
    const items = await api("/api/events");
    $("events").innerHTML = items.length
      ? items.map(e => `<div class="event"><b>${escapeHtml(e.category)}</b> · ${escapeHtml(e.message)}<time>${fmtTime(e.created_at)}</time></div>`).join("")
      : "لا توجد أحداث بعد";
  } catch (error) {}
}
$("events-refresh").onclick = loadEvents;

$("start").onclick = async () => {
  try {
    const result = await api("/api/camera/start", { method: "POST", body: {} });
    $("camera-status").textContent = result.message;
    if (result.ok) {
      $("stream").src = `${API_BASE}/api/camera/stream?t=${Date.now()}`;
      $("stream").hidden = false;
      $("camera-placeholder").hidden = true;
    }
  } catch (error) {
    $("camera-status").textContent = `تعذر تشغيل الكاميرا: ${error.message}`;
  }
  await refreshStatus();
  await loadEvents();
};

$("stop").onclick = async () => {
  try {
    const result = await api("/api/camera/stop", { method: "POST" });
    $("stream").hidden = true;
    $("stream").removeAttribute("src");
    $("camera-placeholder").hidden = false;
    $("camera-status").textContent = result.message;
    await refreshStatus();
    await loadEvents();
  } catch (error) {
    $("camera-status").textContent = `تعذر إيقاف الكاميرا: ${error.message}`;
  }
};

$("refresh").onclick = async () => {
  try {
    showVitals(await api("/api/demo/vitals", { method: "POST" }));
    await loadEvents();
  } catch (error) {}
};

// ---------------- AI Doctor (v0.5.0) ----------------

let doctorSessionId = null;

const URGENCY_STYLES = {
  emergency: "red", urgent: "red", soon: "amber", routine: "green",
};

function renderDoctorState(state) {
  const body = $("doctor-body");
  $("doctor-progress").textContent = state.progress
    ? `سؤال ${state.progress.asked + 1} / ${state.progress.max}` : "";

  if (state.status === "interview" && state.question) {
    const q = state.question;
    body.innerHTML = `
      <div class="item" style="flex-direction:column;align-items:stretch">
        <p style="font-size:16px;margin:0 0 8px"><b>${escapeHtml(q.label_ar)}</b>
          ${q.is_red_flag ? '<span class="tag red">عرض طارئ محتمل</span>' : ""}</p>
        <div class="actions" style="gap:8px">
          <button data-ans="yes">نعم</button>
          <button class="secondary" data-ans="no">لا</button>
          <button class="secondary" data-ans="unknown">لا أعرف</button>
        </div>
      </div>
      <div class="panel-head" style="margin-top:14px"><h3>أو صف أعراضك بكلماتك</h3></div>
      <form id="doctor-text-form" class="form">
        <label>وصف حر<input name="text" required maxlength="2000" placeholder="مثال: عندي حمى وسعال وصداع منذ يومين"></label>
        <button type="submit" class="secondary">تحليل الوصف</button>
      </form>`;
    body.querySelectorAll("[data-ans]").forEach(btn => {
      btn.onclick = () => doctorAnswer(q.symptom_id, btn.dataset.ans);
    });
    $("doctor-text-form").onsubmit = async e => {
      e.preventDefault();
      const text = new FormData(e.target).get("text");
      try {
        const r = await api(`/api/doctor/sessions/${doctorSessionId}/text`, {
          method: "POST", body: { text }
        });
        if (r.matched_symptoms.length) {
          toast(`تم التعرف على: ${r.matched_symptoms.map(m => m.label_ar).join("، ")}`);
        } else {
          toast("لم يتم التعرف على أعراض مطابقة — أكمل الأسئلة أو أعد الصياغة");
        }
        renderDoctorState(r.state);
      } catch (err) { toast(err.message, true); }
    };
    return;
  }

  if (state.status === "ready") {
    body.innerHTML = `
      <p>اكتملت المقابلة (${state.reason === "confident_match" ? "تطابق واضح" : "عدد كافٍ من الأسئلة"}).</p>
      <button id="doctor-finish-btn">إنهاء الفحص وعرض التقرير</button>`;
    $("doctor-finish-btn").onclick = doctorFinish;
    return;
  }

  if (state.status === "done" && state.report) {
    renderDoctorReport(state.report);
    return;
  }

  body.innerHTML = '<p class="muted">لا توجد بيانات.</p>';
}

function renderDoctorReport(r) {
  const urg = URGENCY_STYLES[r.urgency] || "amber";
  const diff = (r.differential || []).map((d, i) => `
    <div class="item" style="flex-direction:column;align-items:stretch">
      <div style="display:flex;justify-content:space-between;align-items:center">
        <b>${i + 1}. ${escapeHtml(d.name_ar)}</b>
        <span class="tag ${urg}">${Math.round(d.score * 100)}%</span>
      </div>
      ${d.matched_symptoms.length ? `<small>أدلة داعمة: ${d.matched_symptoms.map(s => escapeHtml(s.label)).join("، ")}</small>` : ""}
      ${d.ruled_out_symptoms.length ? `<small class="muted">نفي: ${d.ruled_out_symptoms.map(s => escapeHtml(s.label)).join("، ")}</small>` : ""}
      <p class="note-text">${escapeHtml(d.advice_ar)}</p>
      <small class="muted">فحوصات مقترحة: ${escapeHtml(d.suggested_checks_ar)}</small>
    </div>`).join("");

  const flags = (r.red_flags || []).length
    ? `<div class="item"><span class="tag red">راية حمراء</span><div>${r.red_flags.map(f => escapeHtml(f.label)).join("، ")}</div></div>`
    : "";

  $("doctor-body").innerHTML = `
    <div class="item" style="flex-direction:column;align-items:stretch">
      <span class="tag ${urg}" style="font-size:14px;padding:8px 14px">${escapeHtml(r.urgency_label_ar)}</span>
      <small>${escapeHtml(r.urgency_reason_ar)}</small>
    </div>
    ${flags}
    <div class="panel-head" style="margin-top:12px"><h3>الاحتمالات مرتبة (استرشادي)</h3></div>
    ${diff || '<p class="muted">لا توجد احتمالات كافية — راجع الطبيب.</p>'}
    <p class="muted small-note" style="margin-top:10px">${escapeHtml(r.disclaimer_ar)}</p>
    <div class="actions" style="margin-top:10px">
      <button class="secondary" id="doctor-new-btn">فحص جديد</button>
      <button class="secondary" id="doctor-print-btn">طباعة / حفظ PDF</button>
    </div>`;
  $("doctor-new-btn").onclick = () => { doctorSessionId = null; loadDoctorSessions(); renderDoctorIdle(); };
  $("doctor-print-btn").onclick = () => window.print();
}

function renderDoctorIdle() {
  $("doctor-body").innerHTML = '<p class="muted">ابدأ فحصاً جديداً أو اختر جلسة سابقة من القائمة.</p>';
  $("doctor-progress").textContent = "";
  $("doctor-session-title").textContent = "المقابلة";
}

async function doctorAnswer(symptomId, value) {
  try {
    const r = await api(`/api/doctor/sessions/${doctorSessionId}/answer`, {
      method: "POST", body: { symptom_id: symptomId, value }
    });
    renderDoctorState(r.state);
  } catch (e) { toast(e.message, true); }
}

async function doctorFinish() {
  try {
    const r = await api(`/api/doctor/sessions/${doctorSessionId}/finish`, { method: "POST" });
    renderDoctorReport(r.report);
    loadDoctorSessions();
  } catch (e) { toast(e.message, true); }
}

async function openDoctorSession(id) {
  doctorSessionId = id;
  try {
    const s = await api(`/api/doctor/sessions/${id}`);
    $("doctor-session-title").textContent = `جلسة #${id}` +
      (s.age ? ` — عمر ${s.age}` : "") + (s.chief_complaint ? ` — ${s.chief_complaint}` : "");
    renderDoctorState(s.state);
  } catch (e) { toast(e.message, true); }
}

async function loadDoctorSessions() {
  try {
    const items = await api("/api/doctor/sessions?limit=20");
    $("doctor-sessions").innerHTML = items.length
      ? items.map(s => `
        <div class="item">
          <span class="tag ${s.status === "done" ? "green" : "amber"}">${s.status === "done" ? "مكتمل" : "جارٍ"}</span>
          <div style="flex:1">
            <b>#${s.id}</b> · ${fmtTime(s.created_at)}
            <small>${s.age ? `عمر ${s.age} · ` : ""}${escapeHtml(s.chief_complaint || "بدون شكوى")}</small>
          </div>
          <button class="secondary" style="padding:6px 10px;font-size:12px" onclick="openDoctorSession(${s.id})">فتح</button>
        </div>`).join("")
      : '<div class="item muted">لا توجد جلسات</div>';
  } catch (e) {}
}

$("doctor-start-form").onsubmit = async e => {
  e.preventDefault();
  const f = new FormData(e.target);
  try {
    const r = await api("/api/doctor/sessions", { method: "POST", body: {
      age: f.get("age") ? Number(f.get("age")) : null,
      sex: f.get("sex") || null,
      chief_complaint: f.get("chief_complaint") || null,
    }});
    doctorSessionId = r.session_id;
    $("doctor-session-title").textContent = `جلسة #${r.session_id}`;
    e.target.reset();
    renderDoctorState(r.state);
    loadDoctorSessions();
  } catch (err) { toast(err.message, true); }
};

$("doctor-refresh").onclick = () => { loadDoctorSessions(); loadEvents(); };

(async () => {
  try { showVitals(await api("/api/vitals")); } catch (error) {}
  await loadDashboard();
  await loadRooms();
  await loadPatients();
  await loadPatientDetail();
  await loadDoctorSessions();
  await refreshStatus();
  await loadEvents();
  setInterval(refreshStatus, 1200);
  setInterval(loadEvents, 4000);
})();
