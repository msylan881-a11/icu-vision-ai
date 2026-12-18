// AI Doctor engine — static port of app/doctor/engine.py (v0.5.0).
// Rule-based adaptive interview + weighted differential. No LLM in static mode.

const DR_MAX_QUESTIONS = 14;
const DR_MIN_QUESTIONS = 5;
const DR_ANSWERS = ["yes", "no", "unknown"];

function drNewSession(age, sex, chiefComplaint) {
  return {
    age: age ?? null, sex: sex ?? null,
    chief_complaint: chiefComplaint ?? null,
    answers: {}, asked: [],
    status: "interview", created_at: Date.now() / 1000,
  };
}

function drCandidateSymptoms(session) {
  const answered = new Set(Object.keys(session.answers));
  const out = [];
  for (const c of DR_CONDITIONS) {
    for (const sid of Object.keys(c.symptoms)) {
      if (!answered.has(sid) && !out.includes(sid)) out.push(sid);
    }
  }
  return out;
}

function drScoreConditions(session) {
  const answers = session.answers;
  const yes = new Set(), no = new Set();
  for (const [k, v] of Object.entries(answers)) {
    if (v === "yes") yes.add(k); else if (v === "no") no.add(k);
  }
  const scores = {};
  for (const c of DR_CONDITIONS) {
    let pos = 0, neg = 0, maxPossible = 0;
    for (const [sid, w] of Object.entries(c.symptoms)) {
      if (w <= 0) continue;
      maxPossible += w;
      if (yes.has(sid)) pos += w;
      else if (no.has(sid)) neg += w * 0.6;
    }
    scores[c.id] = maxPossible === 0 ? 0
      : Math.max(0, Math.min(1, (pos - neg) / maxPossible));
  }
  return scores;
}

function drNextQuestion(session) {
  const candidates = drCandidateSymptoms(session);
  if (!candidates.length) return null;
  const scores = drScoreConditions(session);
  const topIds = Object.keys(scores).sort((a, b) => scores[b] - scores[a]).slice(0, 6);
  const topSet = new Set(topIds);
  let best = null, bestVal = -1;
  for (const sid of candidates) {
    let val = 0;
    for (const c of DR_CONDITIONS) {
      if (!topSet.has(c.id)) continue;
      const w = c.symptoms[sid] || 0;
      if (w > 0) val += w * (1 + scores[c.id]);
    }
    if (DR_SYMPTOMS[sid] && DR_SYMPTOMS[sid].red_flag) val *= 1.15;
    if (val > bestVal) { best = sid; bestVal = val; }
  }
  return best;
}

function drRedFlagsHit(session) {
  return Object.entries(session.answers)
    .filter(([sid, v]) => v === "yes" && DR_SYMPTOMS[sid] && DR_SYMPTOMS[sid].red_flag)
    .map(([sid]) => sid);
}

function drAgeAdjustment(session, condition) {
  const age = session.age;
  if (age == null) return 0;
  let adj = 0;
  const cid = condition.id;
  if (["influenza-like", "pneumonia", "gastroenteritis", "uti"].includes(cid)) {
    if (age < 5 || age > 65) adj += 0.05;
  }
  if (cid === "angina-acs" && age > 50) adj += 0.05;
  if (cid === "stroke" && age > 60) adj += 0.05;
  return adj;
}

function drAnalyze(session) {
  const scores = drScoreConditions(session);
  const redFlags = drRedFlagsHit(session);

  const ranked = [];
  for (const c of DR_CONDITIONS) {
    const s = scores[c.id] + drAgeAdjustment(session, c);
    if (s <= 0.02) continue;
    const matched = [], ruledOut = [];
    for (const [sid, v] of Object.entries(session.answers)) {
      if (!(sid in c.symptoms)) continue;
      if (v === "yes") matched.push(sid);
      else if (v === "no" && c.symptoms[sid] >= 2) ruledOut.push(sid);
    }
    ranked.push({
      condition_id: c.id, name_ar: c.name_ar,
      score: Math.min(1, Math.round(s * 10000) / 10000),
      matched_symptoms: matched.map(sid => ({id: sid, label: (DR_SYMPTOMS[sid]||{}).label || sid})),
      ruled_out_symptoms: ruledOut.map(sid => ({id: sid, label: (DR_SYMPTOMS[sid]||{}).label || sid})),
      advice_ar: c.advice_ar,
      suggested_checks_ar: c.suggested_checks_ar,
      base_urgency: c.urgency,
    });
  }
  ranked.sort((a, b) => b.score - a.score);

  let urgency = "routine";
  let urgencyReason = "لا توجد مؤشرات خطورة في الأعراض المُبلَّغ عنها.";
  if (redFlags.length) {
    const emergency = DR_CONDITIONS.some(
      c => c.urgency === "emergency" && scores[c.id] > 0.15);
    urgency = emergency ? "emergency" : "urgent";
    const labels = redFlags.map(s => DR_SYMPTOMS[s].label);
    urgencyReason = "أعراض خطيرة مُبلَّغ عنها: " + labels.join("، ") +
      (urgency === "emergency"
        ? " — تتطلب تقييماً طبياً فورياً."
        : " — تتطلب تقييماً طبياً عاجلاً.");
    for (const r of ranked) {
      if (r.base_urgency === "emergency" && r.score > 0.15) r.urgency = "emergency";
      else if (r.base_urgency === "urgent") r.urgency = "urgent";
      else r.urgency = "soon";
    }
  } else {
    const top = ranked[0];
    if (top) {
      urgency = top.base_urgency;
      urgencyReason = `بناءً على أقرب احتمال (${top.name_ar}).`;
    }
    for (const r of ranked) r.urgency = r.base_urgency;
  }

  return {
    differential: ranked.slice(0, 5),
    red_flags: redFlags.map(s => ({id: s, label: DR_SYMPTOMS[s].label})),
    urgency,
    urgency_label_ar: DR_URGENCY_LABELS[urgency],
    urgency_reason_ar: urgencyReason,
    questions_asked: session.asked.length,
    disclaimer_ar: DR_DISCLAIMER,
    engine: "rule-based-v0.5.0-static",
  };
}

function drSessionState(session) {
  if (session.status === "done") return {status: "done", report: session.report || null};
  if (session.asked.length >= DR_MAX_QUESTIONS) return {status: "ready", reason: "max_questions"};
  if (session.asked.length >= DR_MIN_QUESTIONS) {
    const scores = drScoreConditions(session);
    const vals = Object.values(scores).sort((a, b) => b - a);
    if (vals.length && vals[0] >= 0.55 && (vals[0] - (vals[1] || 0)) >= 0.25) {
      return {status: "ready", reason: "confident_match"};
    }
  }
  const sid = drNextQuestion(session);
  if (!sid) return {status: "ready", reason: "no_more_symptoms"};
  const meta = DR_SYMPTOMS[sid] || {label: sid, category: "أخرى", red_flag: false};
  return {
    status: "interview",
    question: {
      symptom_id: sid, label_ar: meta.label,
      category: meta.category, is_red_flag: !!meta.red_flag,
    },
    progress: {asked: session.asked.length, max: DR_MAX_QUESTIONS},
  };
}

function drAnswer(session, symptomId, value) {
  if (!DR_ANSWERS.includes(value)) throw new Error("answer must be yes|no|unknown");
  if (!DR_SYMPTOMS[symptomId]) throw new Error("unknown symptom_id");
  session.answers[symptomId] = value;
  if (!session.asked.includes(symptomId)) session.asked.push(symptomId);
  return drSessionState(session);
}

function drFinish(session) {
  session.status = "done";
  session.report = drAnalyze(session);
  return session.report;
}

function drParseFreeText(text) {
  const t = (text || "").trim().toLowerCase();
  if (!t) return [];
  const found = [];
  for (const [sid, meta] of Object.entries(DR_SYMPTOMS)) {
    for (const kw of meta.keywords) {
      if (kw && t.includes(kw.toLowerCase())) {
        found.push({symptom_id: sid, confidence: 0.6, source: "keyword"});
        break;
      }
    }
  }
  return found;
}
