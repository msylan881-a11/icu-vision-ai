"""AI Doctor consultation engine — v0.5.0.

Adaptive symptom interview + weighted differential scoring.

Design rules:
- Pure local rule engine; optional LLM only assists free-text parsing.
- Sessions are dicts persisted as JSON in doctor_sessions.answers_json.
- Answers: "yes" / "no" / "unknown" per symptom id.
- Question selection: greedy information gain over candidate conditions.
- Scoring: weighted symptom match + penalties for absent key symptoms,
  normalized to 0..1 "match score". Red-flag symptoms force urgency.
- Output is ALWAYS framed as guidance, never diagnosis.
"""
import re
import time

from .knowledge import (
    SYMPTOMS, CONDITIONS, CONDITION_MAP, URGENCY_LABELS_AR, DISCLAIMER_AR,
)

MAX_QUESTIONS = 14
MIN_QUESTIONS = 5
ANSWERS = ("yes", "no", "unknown")


def _new_session(age=None, sex=None, chief_complaint=None):
    return {
        "age": age,
        "sex": sex,
        "chief_complaint": chief_complaint,
        "answers": {},          # symptom_id -> "yes"|"no"|"unknown"
        "asked": [],            # ordered symptom ids asked
        "status": "interview",  # interview | done
        "created_at": time.time(),
    }


def _answered(session):
    return {k for k, v in session["answers"].items() if v in ("yes", "no")}


def _candidate_symptoms(session):
    """Symptoms worth asking: appear in >=1 condition, not yet answered."""
    answered = set(session["answers"].keys())
    out = []
    for c in CONDITIONS:
        for sid, w in c["symptoms"].items():
            if sid not in answered and sid not in out:
                out.append(sid)
    return out


def _score_conditions(session):
    """Return {condition_id: score 0..1} using answered symptoms only."""
    answers = session["answers"]
    yes = {s for s, v in answers.items() if v == "yes"}
    no = {s for s, v in answers.items() if v == "no"}
    scores = {}
    for c in CONDITIONS:
        pos = neg = 0.0
        max_possible = 0.0
        for sid, w in c["symptoms"].items():
            if w <= 0:
                continue
            max_possible += w
            if sid in yes:
                pos += w
            elif sid in no:
                neg += w * 0.6  # penalize contradicted key symptoms
        if max_possible == 0:
            scores[c["id"]] = 0.0
            continue
        raw = (pos - neg) / max_possible
        scores[c["id"]] = round(max(0.0, min(1.0, raw)), 4)
    return scores


def _next_question(session):
    """Pick the unanswered symptom with max discriminative value."""
    candidates = _candidate_symptoms(session)
    if not candidates:
        return None
    scores = _score_conditions(session)
    # weight each candidate by how many top conditions it appears in
    top_ids = sorted(scores, key=scores.get, reverse=True)[:6]
    top_set = set(top_ids)
    best, best_val = None, -1.0
    for sid in candidates:
        val = 0.0
        for c in CONDITIONS:
            if c["id"] not in top_set:
                continue
            w = c["symptoms"].get(sid, 0)
            if w > 0:
                val += w * (1.0 + scores[c["id"]])
        # slight preference for red-flag symptoms early (safety first)
        if SYMPTOMS.get(sid, {}).get("red_flag"):
            val *= 1.15
        if val > best_val:
            best, best_val = sid, val
    return best


def _red_flags_hit(session):
    """Red-flag symptom ids answered 'yes'."""
    return [
        sid for sid, v in session["answers"].items()
        if v == "yes" and SYMPTOMS.get(sid, {}).get("red_flag")
    ]


def _age_adjustment(session, condition):
    """Small modifiers: children/elderly shift urgency for some conditions."""
    age = session.get("age")
    if age is None:
        return 0.0
    adj = 0.0
    cid = condition["id"]
    if cid in ("influenza-like", "pneumonia", "gastroenteritis", "uti"):
        if age < 5 or age > 65:
            adj += 0.05
    if cid == "angina-acs" and age > 50:
        adj += 0.05
    if cid == "stroke" and age > 60:
        adj += 0.05
    return adj


def analyze(session):
    """Compute differential + urgency + report payload."""
    scores = _score_conditions(session)
    red_flags = _red_flags_hit(session)

    ranked = []
    for c in CONDITIONS:
        s = scores[c["id"]] + _age_adjustment(session, c)
        if s <= 0.02:
            continue
        matched = [sid for sid, v in session["answers"].items()
                   if v == "yes" and sid in c["symptoms"]]
        ruled_out = [sid for sid, v in session["answers"].items()
                     if v == "no" and sid in c["symptoms"]
                     and c["symptoms"][sid] >= 2]
        ranked.append({
            "condition_id": c["id"],
            "name_ar": c["name_ar"],
            "score": round(min(1.0, s), 4),
            "matched_symptoms": [
                {"id": sid, "label": SYMPTOMS.get(sid, {}).get("label", sid)}
                for sid in matched
            ],
            "ruled_out_symptoms": [
                {"id": sid, "label": SYMPTOMS.get(sid, {}).get("label", sid)}
                for sid in ruled_out
            ],
            "advice_ar": c["advice_ar"],
            "suggested_checks_ar": c["suggested_checks_ar"],
            "base_urgency": c["urgency"],
        })
    ranked.sort(key=lambda r: r["score"], reverse=True)

    # ---- urgency resolution ----
    urgency = "routine"
    urgency_reason = "لا توجد مؤشرات خطورة في الأعراض المُبلَّغ عنها."
    if red_flags:
        # any red flag -> at least urgent; condition-level emergency wins
        emergency = any(
            c["urgency"] == "emergency" and scores[c["id"]] > 0.15
            for c in CONDITIONS
        )
        urgency = "emergency" if emergency else "urgent"
        labels = [SYMPTOMS[s]["label"] for s in red_flags]
        urgency_reason = (
            "أعراض خطيرة مُبلَّغ عنها: " + "، ".join(labels) +
            (" — تتطلب تقييماً طبياً فورياً." if urgency == "emergency"
             else " — تتطلب تقييماً طبياً عاجلاً.")
        )
        for r in ranked:
            if r["base_urgency"] == "emergency" and r["score"] > 0.15:
                r["urgency"] = "emergency"
            elif r["base_urgency"] == "urgent":
                r["urgency"] = "urgent"
            else:
                r["urgency"] = "soon"
    else:
        top = ranked[0] if ranked else None
        if top:
            urgency = top["base_urgency"]
            urgency_reason = f"بناءً على أقرب احتمال ({top['name_ar']})."
        for r in ranked:
            r["urgency"] = r["base_urgency"]

    return {
        "differential": ranked[:5],
        "red_flags": [
            {"id": s, "label": SYMPTOMS[s]["label"]} for s in red_flags
        ],
        "urgency": urgency,
        "urgency_label_ar": URGENCY_LABELS_AR[urgency],
        "urgency_reason_ar": urgency_reason,
        "questions_asked": len(session["asked"]),
        "disclaimer_ar": DISCLAIMER_AR,
        "engine": "rule-based-v0.5.0",
    }


def session_state(session):
    """Return API-facing state: next question or ready-for-analysis."""
    if session["status"] == "done":
        return {"status": "done", "report": session.get("report")}
    if len(session["asked"]) >= MAX_QUESTIONS:
        return {"status": "ready", "reason": "max_questions"}
    # stop early if top condition is dominant and enough data collected
    if len(session["asked"]) >= MIN_QUESTIONS:
        scores = _score_conditions(session)
        if scores:
            top = max(scores.values())
            second = sorted(scores.values(), reverse=True)
            second = second[1] if len(second) > 1 else 0.0
            if top >= 0.55 and (top - second) >= 0.25:
                return {"status": "ready", "reason": "confident_match"}
    sid = _next_question(session)
    if sid is None:
        return {"status": "ready", "reason": "no_more_symptoms"}
    return {
        "status": "interview",
        "question": {
            "symptom_id": sid,
            "label_ar": SYMPTOMS[sid]["label"],
            "category": SYMPTOMS[sid]["category"],
            "is_red_flag": SYMPTOMS[sid]["red_flag"],
        },
        "progress": {
            "asked": len(session["asked"]),
            "max": MAX_QUESTIONS,
        },
    }


def answer(session, symptom_id, value):
    """Record an answer. Returns updated state."""
    if value not in ANSWERS:
        raise ValueError(f"answer must be one of {ANSWERS}")
    if symptom_id not in SYMPTOMS:
        raise ValueError("unknown symptom_id")
    session["answers"][symptom_id] = value
    if symptom_id not in session["asked"]:
        session["asked"].append(symptom_id)
    return session_state(session)


def finish(session):
    """Finalize: run analysis, mark done, return report."""
    session["status"] = "done"
    session["report"] = analyze(session)
    return session["report"]


def parse_free_text(text, llm_client=None):
    """Map free-text Arabic/English symptom description to symptom ids.

    Uses LLM if provided and enabled; otherwise keyword matching.
    Returns list of {symptom_id, confidence}.
    """
    text = (text or "").strip().lower()
    if not text:
        return []

    # LLM path (optional)
    if llm_client is not None:
        try:
            ids = llm_client.extract_symptoms(text)
            if ids:
                return [{"symptom_id": i, "confidence": 0.8,
                         "source": "llm"} for i in ids if i in SYMPTOMS]
        except Exception:
            pass  # fall back to keywords

    # keyword path
    found = []
    for sid, meta in SYMPTOMS.items():
        for kw in meta["keywords"]:
            if kw and kw.lower() in text:
                found.append({"symptom_id": sid, "confidence": 0.6,
                              "source": "keyword"})
                break
    return found
