// Local in-browser backend — static port of the FastAPI + SQLite layer.
// Persists to localStorage so the app works fully on Firebase Hosting
// with zero server. Data lives in THIS browser only (per-device demo).

const DB_KEY = "icuvision_db_v1";

function dbLoad() {
  try {
    const raw = localStorage.getItem(DB_KEY);
    if (raw) return JSON.parse(raw);
  } catch (e) {}
  return {
    rooms: [], beds: [], patients: [], admissions: [],
    vital_readings: [], clinical_notes: [],
    visual_observations: [], visual_alerts: [],
    doctor_sessions: [], events: [],
    counters: {}, demo_vitals: null,
  };
}

function dbSave(db) {
  localStorage.setItem(DB_KEY, JSON.stringify(db));
}

function nextId(db, table) {
  db.counters[table] = (db.counters[table] || 0) + 1;
  return db.counters[table];
}

function nowIso() { return new Date().toISOString(); }

function addEvent(db, category, message, source = "local") {
  db.events.unshift({
    id: nextId(db, "events"), created_at: nowIso(),
    category, message, source,
  });
  if (db.events.length > 500) db.events.length = 500;
}

function err(status, detail) {
  const e = new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  e.status = status;
  return e;
}

function findRoom(db, id) { return db.rooms.find(r => r.id === Number(id)); }
function findBed(db, id) { return db.beds.find(b => b.id === Number(id)); }
function findPatient(db, id) { return db.patients.find(p => p.id === Number(id)); }
function findAdmission(db, id) { return db.admissions.find(a => a.id === Number(id)); }

function bedJoined(db, b) {
  const r = findRoom(db, b.room_id) || {};
  return { ...b, room_code: r.room_code || "", room_name: r.display_name || "" };
}

function admissionJoined(db, a) {
  const p = findPatient(db, a.patient_id) || {};
  const b = findBed(db, a.bed_id) || {};
  const r = findRoom(db, b.room_id) || {};
  return {
    ...a,
    patient_code: p.patient_code || "", patient_name: p.display_name || "",
    bed_code: b.bed_code || "", room_code: r.room_code || "",
    room_name: r.display_name || "", bed_id: a.bed_id,
  };
}

function patientStatus(db, p) {
  return db.admissions.some(a => a.patient_id === p.id && a.status === "active")
    ? "admitted" : "registered";
}

// ---------------- route handler ----------------
// Returns {status, data} or throws err(status, detail).

async function handleLocalApi(method, path, body) {
  const db = dbLoad();
  const url = new URL(path, "http://local");
  const p = url.pathname;
  const seg = p.split("/").filter(Boolean); // ["api", ...]
  const m = method.toUpperCase();

  const json = data => ({ status: 200, data });

  // ---- meta / health ----
  if (p === "/api/health") return json({status:"ok", mode:"DEMO ONLY", clinical_use:false});

  if (p === "/api/status") {
    return json({
      camera_running: false, motion_detected: false,
      person_count: 0, person_detection_enabled: false,
      person_confidences: [], detector_error: null,
      visual_engine: {bed_id: null, observations_count: 0,
        engine: {last_observation: null, baseline_samples: 0, baseline_motion_mean: null}},
      mode: "static-local",
    });
  }

  // ---- dashboard ----
  if (p === "/api/dashboard" && m === "GET") {
    const beds = db.beds;
    const active = db.admissions.filter(a => a.status === "active");
    return json({
      stats: {
        rooms: db.rooms.length,
        beds_total: beds.length,
        beds_occupied: beds.filter(b => b.status === "occupied").length,
        beds_available: beds.filter(b => b.status === "available").length,
        beds_maintenance: beds.filter(b => b.status === "maintenance").length,
        patients_total: db.patients.length,
        patients_admitted: db.patients.filter(p => patientStatus(db, p) === "admitted").length,
        active_admissions: active.length,
        vital_readings_total: db.vital_readings.length,
        clinical_notes_total: db.clinical_notes.length,
      },
      active_admissions: active.map(a => admissionJoined(db, a)),
    });
  }

  // ---- rooms ----
  if (p === "/api/rooms" && m === "GET")
    return json(db.rooms.map(r => ({...r})));
  if (p === "/api/rooms" && m === "POST") {
    if (!body.room_code || !body.display_name) throw err(422, "room_code and display_name required");
    if (db.rooms.some(r => r.room_code === body.room_code)) throw err(409, "room_code exists");
    const row = {id: nextId(db,"rooms"), room_code: body.room_code,
      display_name: body.display_name, created_at: nowIso()};
    db.rooms.push(row); addEvent(db,"room",`إنشاء غرفة ${row.room_code}`,"local"); dbSave(db);
    return json(row);
  }

  // ---- beds ----
  if (p === "/api/beds" && m === "GET")
    return json(db.beds.map(b => bedJoined(db, b)));
  if (p === "/api/beds" && m === "POST") {
    const room = findRoom(db, body.room_id);
    if (!room) throw err(404, "Room not found");
    if (!body.bed_code) throw err(422, "bed_code required");
    if (db.beds.some(b => b.room_id === room.id && b.bed_code === body.bed_code))
      throw err(409, "bed_code exists in room");
    const row = {id: nextId(db,"beds"), room_id: room.id, bed_code: body.bed_code,
      status: "available", created_at: nowIso()};
    db.beds.push(row); addEvent(db,"bed",`إنشاء سرير ${room.room_code}/${row.bed_code}`,"local"); dbSave(db);
    return json(bedJoined(db, row));
  }
  const bedStatusMatch = p.match(/^\/api\/beds\/(\d+)\/status$/);
  if (bedStatusMatch && m === "PATCH") {
    const b = findBed(db, bedStatusMatch[1]);
    if (!b) throw err(404, "Bed not found");
    if (!["available","occupied","maintenance"].includes(body.status))
      throw err(422, "invalid status");
    b.status = body.status; dbSave(db);
    return json(bedJoined(db, b));
  }

  // ---- patients ----
  if (p === "/api/patients" && m === "GET")
    return json(db.patients.map(p => ({...p, status: patientStatus(db, p)})));
  if (p === "/api/patients" && m === "POST") {
    if (!body.patient_code || !body.display_name) throw err(422, "patient_code and display_name required");
    if (db.patients.some(p => p.patient_code === body.patient_code))
      throw err(409, "patient_code exists");
    const row = {id: nextId(db,"patients"), patient_code: body.patient_code,
      display_name: body.display_name, age_years: body.age_years ?? null,
      sex: body.sex ?? null, created_at: nowIso()};
    db.patients.push(row); addEvent(db,"patient",`تسجيل مريض ${row.patient_code}`,"local"); dbSave(db);
    return json({...row, status: patientStatus(db, row)});
  }
  const patientMatch = p.match(/^\/api\/patients\/(\d+)$/);
  if (patientMatch && m === "GET") {
    const pat = findPatient(db, patientMatch[1]);
    if (!pat) throw err(404, "Patient not found");
    const admissions = db.admissions.filter(a => a.patient_id === pat.id)
      .map(a => admissionJoined(db, a));
    return json({...pat, status: patientStatus(db, pat), admissions});
  }

  // ---- admissions ----
  if (p === "/api/admissions" && m === "POST") {
    const pat = findPatient(db, body.patient_id);
    if (!pat) throw err(404, "Patient not found");
    const bed = findBed(db, body.bed_id);
    if (!bed) throw err(404, "Bed not found");
    if (bed.status !== "available") throw err(409, "Bed is not available");
    if (db.admissions.some(a => a.patient_id === pat.id && a.status === "active"))
      throw err(409, "Patient already has an active admission");
    const row = {id: nextId(db,"admissions"), patient_id: pat.id, bed_id: bed.id,
      status: "active", admitted_at: nowIso(), discharged_at: null,
      notes: body.notes ?? null};
    db.admissions.push(row);
    bed.status = "occupied";
    addEvent(db,"admission",`إدخال ${pat.patient_code} في ${findRoom(db,bed.room_id).room_code}/${bed.bed_code}`,"local");
    dbSave(db);
    return json({id: row.id});
  }
  const admMatch = p.match(/^\/api\/admissions\/(\d+)$/);
  if (admMatch && m === "GET") {
    const a = findAdmission(db, admMatch[1]);
    if (!a) throw err(404, "Admission not found");
    return json(admissionJoined(db, a));
  }
  const dischargeMatch = p.match(/^\/api\/admissions\/(\d+)\/discharge$/);
  if (dischargeMatch && m === "POST") {
    const a = findAdmission(db, dischargeMatch[1]);
    if (!a) throw err(404, "Admission not found");
    if (a.status !== "active") throw err(409, "Already discharged");
    a.status = "discharged"; a.discharged_at = nowIso();
    const bed = findBed(db, a.bed_id);
    if (bed) bed.status = "available";
    addEvent(db,"discharge",`خروج إدخال #${a.id}`,"local");
    dbSave(db);
    return json(admissionJoined(db, a));
  }

  // ---- vitals ----
  const vitalsMatch = p.match(/^\/api\/admissions\/(\d+)\/vitals$/);
  if (vitalsMatch) {
    const admId = Number(vitalsMatch[1]);
    if (!findAdmission(db, admId)) throw err(404, "Admission not found");
    if (m === "GET") {
      const limit = Number(url.searchParams.get("limit") || 100);
      return json(db.vital_readings.filter(v => v.admission_id === admId)
        .slice(-limit).reverse());
    }
    if (m === "POST") {
      if (findAdmission(db, admId).status !== "active")
        throw err(409, "Admission is not active");
      const row = {id: nextId(db,"vitals"), admission_id: admId,
        vital_type: body.vital_type, value: body.value, unit: body.unit,
        source_type: body.source_type || "manual",
        source_label: body.source_label || "",
        observed_at: nowIso(), notes: body.notes ?? null};
      db.vital_readings.push(row); addEvent(db,"vitals",`قراءة ${row.vital_type} لإدخال #${admId}`,"local"); dbSave(db);
      return json(row);
    }
  }

  // ---- notes ----
  const notesMatch = p.match(/^\/api\/admissions\/(\d+)\/notes$/);
  if (notesMatch) {
    const admId = Number(notesMatch[1]);
    if (!findAdmission(db, admId)) throw err(404, "Admission not found");
    if (m === "GET")
      return json(db.clinical_notes.filter(n => n.admission_id === admId).reverse());
    if (m === "POST") {
      if (findAdmission(db, admId).status !== "active")
        throw err(409, "Admission is not active");
      const row = {id: nextId(db,"notes"), admission_id: admId,
        author_role: body.author_role || "nurse", note_type: body.note_type || "general",
        note_text: body.note_text, source_type: body.source_type || "manual",
        created_at: nowIso()};
      db.clinical_notes.push(row); addEvent(db,"note",`ملاحظة سريرية لإدخال #${admId}`,"local"); dbSave(db);
      return json(row);
    }
  }

  // ---- visual (static mode: no camera -> empty summaries) ----
  const visSummaryMatch = p.match(/^\/api\/visual\/admissions\/(\d+)\/summary$/);
  if (visSummaryMatch && m === "GET") {
    const admId = Number(visSummaryMatch[1]);
    if (!findAdmission(db, admId)) throw err(404, "Admission not found");
    const obs = db.visual_observations.filter(o => o.admission_id === admId);
    const alerts = db.visual_alerts.filter(a => a.admission_id === admId);
    const motions = obs.map(o => o.motion_score).filter(x => x != null);
    const quals = obs.map(o => o.quality_score).filter(x => x != null);
    return json({
      admission_id: admId,
      observations_total: obs.length,
      observations_with_person: obs.filter(o => o.person_count > 0).length,
      avg_motion_score: motions.length ? +(motions.reduce((a,b)=>a+b,0)/motions.length).toFixed(3) : null,
      max_stillness_seconds: obs.reduce((mx,o)=>Math.max(mx,o.stillness_seconds||0),0),
      avg_image_quality: quals.length ? +(quals.reduce((a,b)=>a+b,0)/quals.length).toFixed(3) : null,
      alerts_pending: alerts.filter(a => !a.acknowledged).length,
      alerts_review: alerts.filter(a => a.severity === "review" && !a.acknowledged).length,
      first_observation_at: obs.length ? obs[obs.length-1].created_at : null,
      last_observation_at: obs.length ? obs[0].created_at : null,
      recent_observations: obs.slice(0, 50),
      recent_alerts: alerts.slice(0, 50),
      disclaimer: "AI VISUAL ESTIMATES ONLY — heuristic summaries, not medical measurements.",
    });
  }
  const visAckMatch = p.match(/^\/api\/visual\/alerts\/(\d+)\/acknowledge$/);
  if (visAckMatch && m === "POST") {
    const al = db.visual_alerts.find(a => a.id === Number(visAckMatch[1]));
    if (!al) throw err(404, "Alert not found");
    al.acknowledged = true; al.acknowledged_at = nowIso(); dbSave(db);
    return json({ok: true});
  }

  // ---- camera (unavailable in static mode) ----
  if (p === "/api/camera/start" && m === "POST") {
    return json({ok: false, message: "الكاميرا غير متاحة في الوضع الثابت (Firebase) — تتطلب خادماً محلياً"});
  }
  if (p === "/api/camera/stop" && m === "POST") return json({ok: true, message: "متوقفة"});

  // ---- demo vitals ----
  if (p === "/api/vitals" && m === "GET") {
    if (!db.demo_vitals) {
      db.demo_vitals = {
        heart_rate_bpm: 72, spo2_percent: 98,
        systolic_mmhg: 120, diastolic_mmhg: 80,
        temperature_c: 36.8, source: "محاكاة محلية", simulated: true,
      };
      dbSave(db);
    }
    return json(db.demo_vitals);
  }
  if (p === "/api/demo/vitals" && m === "POST") {
    db.demo_vitals = {
      heart_rate_bpm: 68 + Math.floor(Math.random() * 20),
      spo2_percent: 96 + Math.floor(Math.random() * 4),
      systolic_mmhg: 110 + Math.floor(Math.random() * 25),
      diastolic_mmhg: 70 + Math.floor(Math.random() * 15),
      temperature_c: +(36.5 + Math.random() * 1.2).toFixed(1),
      source: "محاكاة محلية", simulated: true,
    };
    dbSave(db);
    return json(db.demo_vitals);
  }

  // ---- events ----
  if (p === "/api/events" && m === "GET")
    return json(db.events.slice(0, 100));

  // ---- AI Doctor ----
  if (p === "/api/doctor/meta" && m === "GET") {
    return json({
      disclaimer_ar: DR_DISCLAIMER,
      engine: "rule-based-v0.5.0-static",
      llm_enabled: false,
      max_questions: DR_MAX_QUESTIONS,
      symptoms_count: Object.keys(DR_SYMPTOMS).length,
      conditions_count: DR_CONDITIONS.length,
    });
  }
  if (p === "/api/doctor/symptoms" && m === "GET") {
    return json(Object.entries(DR_SYMPTOMS).map(([sid, m2]) => ({
      id: sid, label_ar: m2.label, category: m2.category, red_flag: m2.red_flag,
    })));
  }
  if (p === "/api/doctor/conditions" && m === "GET") {
    return json(DR_CONDITIONS.map(c => ({
      id: c.id, name_ar: c.name_ar, urgency: c.urgency,
      advice_ar: c.advice_ar, suggested_checks_ar: c.suggested_checks_ar,
    })));
  }
  if (p === "/api/doctor/sessions" && m === "GET") {
    const limit = Number(url.searchParams.get("limit") || 50);
    return json(db.doctor_sessions.slice(-limit).reverse().map(s => ({
      id: s.id, created_at: s.created_at, updated_at: s.updated_at,
      age: s.age, sex: s.sex, chief_complaint: s.chief_complaint,
      status: s.status, has_report: !!s.report,
    })));
  }
  if (p === "/api/doctor/sessions" && m === "POST") {
    const eng = drNewSession(body.age ?? null, body.sex ?? null, body.chief_complaint ?? null);
    const row = {
      id: nextId(db, "doctor_sessions"),
      created_at: new Date().toISOString(), updated_at: new Date().toISOString(),
      age: eng.age, sex: eng.sex, chief_complaint: eng.chief_complaint,
      status: eng.status, answers: eng.answers, asked: eng.asked,
      report: null, engine_session: eng,
    };
    db.doctor_sessions.push(row);
    addEvent(db, "ai-doctor", `بدء جلسة فحص ذكي #${row.id}`, "ai-doctor");
    dbSave(db);
    return {status: 201, data: {session_id: row.id, state: drSessionState(eng)}};
  }
  const drSessMatch = p.match(/^\/api\/doctor\/sessions\/(\d+)$/);
  if (drSessMatch && m === "GET") {
    const s = db.doctor_sessions.find(x => x.id === Number(drSessMatch[1]));
    if (!s) throw err(404, "Session not found");
    const eng = s.engine_session || {
      age: s.age, sex: s.sex, chief_complaint: s.chief_complaint,
      answers: s.answers || {}, asked: s.asked || [],
      status: s.status, report: s.report,
    };
    return json({
      session_id: s.id, age: s.age, sex: s.sex,
      chief_complaint: s.chief_complaint, answers: s.answers || {},
      state: drSessionState(eng),
    });
  }
  const drAnswerMatch = p.match(/^\/api\/doctor\/sessions\/(\d+)\/answer$/);
  if (drAnswerMatch && m === "POST") {
    const s = db.doctor_sessions.find(x => x.id === Number(drAnswerMatch[1]));
    if (!s) throw err(404, "Session not found");
    const eng = s.engine_session;
    if (eng.status === "done") throw err(400, "Session already finished");
    let state;
    try { state = drAnswer(eng, body.symptom_id, body.value); }
    catch (e) { throw err(422, e.message); }
    s.answers = eng.answers; s.asked = eng.asked; s.updated_at = new Date().toISOString();
    dbSave(db);
    return json({session_id: s.id, state});
  }
  const drTextMatch = p.match(/^\/api\/doctor\/sessions\/(\d+)\/text$/);
  if (drTextMatch && m === "POST") {
    const s = db.doctor_sessions.find(x => x.id === Number(drTextMatch[1]));
    if (!s) throw err(404, "Session not found");
    const eng = s.engine_session;
    if (eng.status === "done") throw err(400, "Session already finished");
    const matches = drParseFreeText(body.text);
    const matchedIds = [];
    for (const mt of matches) {
      if (!(mt.symptom_id in eng.answers)) {
        drAnswer(eng, mt.symptom_id, "yes");
        matchedIds.push(mt.symptom_id);
      }
    }
    s.answers = eng.answers; s.asked = eng.asked; s.updated_at = new Date().toISOString();
    dbSave(db);
    return json({
      session_id: s.id,
      matched_symptoms: matchedIds.map(sid => ({id: sid, label_ar: DR_SYMPTOMS[sid].label})),
      state: drSessionState(eng),
    });
  }
  const drFinishMatch = p.match(/^\/api\/doctor\/sessions\/(\d+)\/finish$/);
  if (drFinishMatch && m === "POST") {
    const s = db.doctor_sessions.find(x => x.id === Number(drFinishMatch[1]));
    if (!s) throw err(404, "Session not found");
    const eng = s.engine_session;
    const report = drFinish(eng);
    s.status = "done"; s.report = report; s.answers = eng.answers; s.asked = eng.asked;
    s.updated_at = new Date().toISOString();
    addEvent(db, "ai-doctor", `اكتمال فحص ذكي #${s.id}`, "ai-doctor");
    dbSave(db);
    return json({session_id: s.id, report});
  }

  throw err(404, `No local route: ${m} ${p}`);
}
