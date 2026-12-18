
import sqlite3
from datetime import datetime, timezone
from config import DB_PATH


def now_utc():
    return datetime.now(timezone.utc).isoformat()


def connect():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con


def init_db():
    # CREATE TABLE IF NOT EXISTS preserves all existing tables and data.
    with connect() as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                category TEXT NOT NULL,
                message TEXT NOT NULL,
                source TEXT NOT NULL DEFAULT 'demo'
            )
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS rooms(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                room_code TEXT NOT NULL UNIQUE,
                display_name TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS beds(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                room_id INTEGER NOT NULL REFERENCES rooms(id),
                bed_code TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'available'
                    CHECK(status IN ('available','occupied','maintenance')),
                created_at TEXT NOT NULL,
                UNIQUE(room_id, bed_code)
            )
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS patients(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_code TEXT NOT NULL UNIQUE,
                display_name TEXT NOT NULL,
                age_years INTEGER,
                sex TEXT,
                status TEXT NOT NULL DEFAULT 'registered'
                    CHECK(status IN ('registered','admitted','discharged')),
                created_at TEXT NOT NULL,
                CHECK(age_years IS NULL OR age_years BETWEEN 0 AND 120)
            )
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS admissions(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL REFERENCES patients(id),
                bed_id INTEGER NOT NULL REFERENCES beds(id),
                admitted_at TEXT NOT NULL,
                discharged_at TEXT,
                status TEXT NOT NULL DEFAULT 'active'
                    CHECK(status IN ('active','discharged')),
                notes TEXT
            )
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS vital_readings(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                admission_id INTEGER NOT NULL REFERENCES admissions(id),
                vital_type TEXT NOT NULL,
                value REAL NOT NULL,
                unit TEXT NOT NULL,
                source_type TEXT NOT NULL
                    CHECK(source_type IN ('device','manual','simulated')),
                source_label TEXT NOT NULL,
                observed_at TEXT NOT NULL,
                recorded_at TEXT NOT NULL,
                notes TEXT
            )
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS clinical_notes(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                admission_id INTEGER NOT NULL REFERENCES admissions(id),
                author_role TEXT NOT NULL
                    CHECK(author_role IN ('doctor','nurse','system')),
                note_type TEXT NOT NULL,
                note_text TEXT NOT NULL,
                source_type TEXT NOT NULL DEFAULT 'manual',
                created_at TEXT NOT NULL
            )
        """)
        con.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_one_active_admission_per_bed
            ON admissions(bed_id) WHERE status='active'
        """)
        con.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_one_active_admission_per_patient
            ON admissions(patient_id) WHERE status='active'
        """)
        con.execute("""
            CREATE INDEX IF NOT EXISTS idx_readings_admission_time
            ON vital_readings(admission_id, observed_at)
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS visual_observations(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                camera_id TEXT NOT NULL DEFAULT 'cam0',
                bed_id INTEGER,
                admission_id INTEGER,
                person_count INTEGER NOT NULL DEFAULT 0,
                mean_confidence REAL,
                motion_score REAL,
                stillness_seconds REAL NOT NULL DEFAULT 0,
                posture_label TEXT,
                bbox_aspect REAL,
                bbox_area_ratio REAL,
                image_quality REAL,
                quality_label TEXT,
                baseline_deviation REAL,
                notes TEXT
            )
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS visual_alerts(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                admission_id INTEGER,
                bed_id INTEGER,
                category TEXT NOT NULL,
                severity TEXT NOT NULL
                    CHECK(severity IN ('info','review')),
                message TEXT NOT NULL,
                observation_id INTEGER,
                acknowledged INTEGER NOT NULL DEFAULT 0
            )
        """)
        con.execute("""
            CREATE INDEX IF NOT EXISTS idx_visual_obs_admission
            ON visual_observations(admission_id, created_at)
        """)
        con.execute("""
            CREATE INDEX IF NOT EXISTS idx_visual_alerts_admission
            ON visual_alerts(admission_id, acknowledged)
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS doctor_sessions(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                age INTEGER,
                sex TEXT,
                chief_complaint TEXT,
                status TEXT NOT NULL DEFAULT 'interview',
                answers_json TEXT NOT NULL DEFAULT '{}',
                report_json TEXT
            )
        """)
        con.execute("""
            CREATE INDEX IF NOT EXISTS idx_doctor_sessions_status
            ON doctor_sessions(status)
        """)


# ---------------- ROOMS ----------------

def create_room(room_code, display_name):
    with connect() as con:
        cur = con.execute(
            "INSERT INTO rooms(room_code, display_name, created_at) VALUES(?,?,?)",
            (room_code, display_name, now_utc())
        )
        return cur.lastrowid


def get_rooms():
    with connect() as con:
        rows = con.execute(
            "SELECT * FROM rooms ORDER BY id DESC"
        ).fetchall()
        return [dict(r) for r in rows]


def get_room(room_id):
    with connect() as con:
        row = con.execute(
            "SELECT * FROM rooms WHERE id=?", (room_id,)
        ).fetchone()
        return dict(row) if row else None


# ---------------- BEDS ----------------

def create_bed(room_id, bed_code):
    with connect() as con:
        cur = con.execute(
            """INSERT INTO beds(room_id, bed_code, status, created_at)
               VALUES(?, ?, 'available', ?)""",
            (room_id, bed_code, now_utc())
        )
        return cur.lastrowid


def get_beds(room_id=None):
    with connect() as con:
        if room_id is None:
            rows = con.execute("""
                SELECT beds.*, rooms.room_code, rooms.display_name AS room_name
                FROM beds JOIN rooms ON rooms.id = beds.room_id
                ORDER BY beds.id DESC
            """).fetchall()
        else:
            rows = con.execute("""
                SELECT beds.*, rooms.room_code, rooms.display_name AS room_name
                FROM beds JOIN rooms ON rooms.id = beds.room_id
                WHERE beds.room_id = ?
                ORDER BY beds.id DESC
            """, (room_id,)).fetchall()
        return [dict(r) for r in rows]


def get_bed(bed_id):
    with connect() as con:
        row = con.execute("""
            SELECT beds.*, rooms.room_code, rooms.display_name AS room_name
            FROM beds JOIN rooms ON rooms.id = beds.room_id
            WHERE beds.id=?
        """, (bed_id,)).fetchone()
        return dict(row) if row else None


def update_bed_status(bed_id, status):
    if status not in ("available", "occupied", "maintenance"):
        raise ValueError("Invalid bed status")
    with connect() as con:
        cur = con.execute(
            "UPDATE beds SET status=? WHERE id=?", (status, bed_id)
        )
        if cur.rowcount == 0:
            raise ValueError("Bed not found")
        return True


# ---------------- PATIENTS ----------------

def create_patient(patient_code, display_name, age_years=None, sex=None):
    with connect() as con:
        cur = con.execute("""
            INSERT INTO patients(
                patient_code, display_name, age_years, sex, status, created_at
            ) VALUES(?, ?, ?, ?, 'registered', ?)
        """, (patient_code, display_name, age_years, sex, now_utc()))
        return cur.lastrowid


def get_patients():
    with connect() as con:
        rows = con.execute(
            "SELECT * FROM patients ORDER BY id DESC"
        ).fetchall()
        return [dict(r) for r in rows]


def get_patient(patient_id):
    with connect() as con:
        row = con.execute(
            "SELECT * FROM patients WHERE id=?", (patient_id,)
        ).fetchone()
        return dict(row) if row else None


# ---------------- ADMISSIONS ----------------

def create_admission(patient_id, bed_id, notes=None):
    timestamp = now_utc()

    with connect() as con:
        bed = con.execute(
            "SELECT status FROM beds WHERE id=?", (bed_id,)
        ).fetchone()

        patient = con.execute(
            "SELECT status FROM patients WHERE id=?", (patient_id,)
        ).fetchone()

        if bed is None:
            raise ValueError("Bed not found")

        if patient is None:
            raise ValueError("Patient not found")

        if bed["status"] != "available":
            raise ValueError("Bed is not available")

        if patient["status"] != "registered":
            raise ValueError("Patient is not available for admission")

        cur = con.execute("""
            INSERT INTO admissions(
                patient_id, bed_id, admitted_at, status, notes
            ) VALUES(?, ?, ?, 'active', ?)
        """, (patient_id, bed_id, timestamp, notes))

        con.execute(
            "UPDATE beds SET status='occupied' WHERE id=?", (bed_id,)
        )

        con.execute(
            "UPDATE patients SET status='admitted' WHERE id=?", (patient_id,)
        )

        return cur.lastrowid


def get_admissions(status=None):
    with connect() as con:
        query = """
            SELECT admissions.*,
                   patients.patient_code,
                   patients.display_name AS patient_name,
                   beds.bed_code,
                   rooms.room_code
            FROM admissions
            JOIN patients ON patients.id = admissions.patient_id
            JOIN beds ON beds.id = admissions.bed_id
            JOIN rooms ON rooms.id = beds.room_id
        """

        if status is not None:
            rows = con.execute(
                query + " WHERE admissions.status=? ORDER BY admissions.id DESC",
                (status,)
            ).fetchall()
        else:
            rows = con.execute(
                query + " ORDER BY admissions.id DESC"
            ).fetchall()

        return [dict(r) for r in rows]


def get_admission(admission_id):
    with connect() as con:
        row = con.execute("""
            SELECT admissions.*,
                   patients.patient_code,
                   patients.display_name AS patient_name,
                   patients.age_years, patients.sex,
                   beds.bed_code, beds.status AS bed_status,
                   rooms.room_code, rooms.display_name AS room_name
            FROM admissions
            JOIN patients ON patients.id = admissions.patient_id
            JOIN beds ON beds.id = admissions.bed_id
            JOIN rooms ON rooms.id = beds.room_id
            WHERE admissions.id=?
        """, (admission_id,)).fetchone()
        return dict(row) if row else None


def get_admissions_by_patient(patient_id):
    with connect() as con:
        rows = con.execute("""
            SELECT admissions.*,
                   beds.bed_code, rooms.room_code, rooms.display_name AS room_name
            FROM admissions
            JOIN beds ON beds.id = admissions.bed_id
            JOIN rooms ON rooms.id = beds.room_id
            WHERE admissions.patient_id=?
            ORDER BY admissions.id DESC
        """, (patient_id,)).fetchall()
        return [dict(r) for r in rows]


def get_active_admission_for_bed(bed_id):
    with connect() as con:
        row = con.execute("""
            SELECT id FROM admissions
            WHERE bed_id=? AND status='active'
        """, (bed_id,)).fetchone()
        return row["id"] if row else None


def get_occupancy_stats():
    with connect() as con:
        rooms = con.execute("SELECT COUNT(*) AS c FROM rooms").fetchone()["c"]
        beds_total = con.execute("SELECT COUNT(*) AS c FROM beds").fetchone()["c"]
        beds_occupied = con.execute(
            "SELECT COUNT(*) AS c FROM beds WHERE status='occupied'"
        ).fetchone()["c"]
        beds_available = con.execute(
            "SELECT COUNT(*) AS c FROM beds WHERE status='available'"
        ).fetchone()["c"]
        beds_maintenance = con.execute(
            "SELECT COUNT(*) AS c FROM beds WHERE status='maintenance'"
        ).fetchone()["c"]
        patients_total = con.execute(
            "SELECT COUNT(*) AS c FROM patients"
        ).fetchone()["c"]
        patients_admitted = con.execute(
            "SELECT COUNT(*) AS c FROM patients WHERE status='admitted'"
        ).fetchone()["c"]
        active_admissions = con.execute(
            "SELECT COUNT(*) AS c FROM admissions WHERE status='active'"
        ).fetchone()["c"]
        readings_total = con.execute(
            "SELECT COUNT(*) AS c FROM vital_readings"
        ).fetchone()["c"]
        notes_total = con.execute(
            "SELECT COUNT(*) AS c FROM clinical_notes"
        ).fetchone()["c"]
        return {
            "rooms": rooms,
            "beds_total": beds_total,
            "beds_occupied": beds_occupied,
            "beds_available": beds_available,
            "beds_maintenance": beds_maintenance,
            "patients_total": patients_total,
            "patients_admitted": patients_admitted,
            "active_admissions": active_admissions,
            "vital_readings_total": readings_total,
            "clinical_notes_total": notes_total,
        }


def discharge_admission(admission_id):
    timestamp = now_utc()

    with connect() as con:
        admission = con.execute("""
            SELECT patient_id, bed_id, status
            FROM admissions WHERE id=?
        """, (admission_id,)).fetchone()

        if admission is None:
            raise ValueError("Admission not found")

        if admission["status"] != "active":
            raise ValueError("Admission is not active")

        con.execute("""
            UPDATE admissions
            SET status='discharged', discharged_at=?
            WHERE id=?
        """, (timestamp, admission_id))

        con.execute(
            "UPDATE beds SET status='available' WHERE id=?",
            (admission["bed_id"],)
        )

        con.execute(
            "UPDATE patients SET status='discharged' WHERE id=?",
            (admission["patient_id"],)
        )

        return True


# ---------------- VITAL READINGS ----------------

def add_vital_reading(
    admission_id, vital_type, value, unit,
    source_type, source_label, observed_at=None, notes=None
):
    if source_type not in ("device", "manual", "simulated"):
        raise ValueError("Invalid source_type")

    with connect() as con:
        admission = con.execute(
            "SELECT id, status FROM admissions WHERE id=?", (admission_id,)
        ).fetchone()
        if admission is None:
            raise ValueError("Admission not found")
        if admission["status"] != "active":
            raise ValueError("Cannot add readings to a discharged admission")

        cur = con.execute("""
            INSERT INTO vital_readings(
                admission_id, vital_type, value, unit,
                source_type, source_label, observed_at,
                recorded_at, notes
            ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            admission_id, vital_type, value, unit,
            source_type, source_label,
            observed_at or now_utc(), now_utc(), notes
        ))
        return cur.lastrowid


def get_vital_readings(admission_id, limit=200):
    with connect() as con:
        rows = con.execute("""
            SELECT * FROM vital_readings
            WHERE admission_id=?
            ORDER BY observed_at DESC
            LIMIT ?
        """, (admission_id, limit)).fetchall()
        return [dict(r) for r in rows]


# ---------------- CLINICAL NOTES ----------------

def add_clinical_note(
    admission_id, author_role, note_type,
    note_text, source_type="manual"
):
    if author_role not in ("doctor", "nurse", "system"):
        raise ValueError("Invalid author_role")

    with connect() as con:
        admission = con.execute(
            "SELECT id, status FROM admissions WHERE id=?", (admission_id,)
        ).fetchone()
        if admission is None:
            raise ValueError("Admission not found")
        if admission["status"] != "active":
            raise ValueError("Cannot add notes to a discharged admission")

        cur = con.execute("""
            INSERT INTO clinical_notes(
                admission_id, author_role, note_type,
                note_text, source_type, created_at
            ) VALUES(?, ?, ?, ?, ?, ?)
        """, (
            admission_id, author_role, note_type,
            note_text, source_type, now_utc()
        ))
        return cur.lastrowid


def get_clinical_notes(admission_id):
    with connect() as con:
        rows = con.execute("""
            SELECT * FROM clinical_notes
            WHERE admission_id=?
            ORDER BY id DESC
        """, (admission_id,)).fetchall()
        return [dict(r) for r in rows]


# ---------------- EVENTS ----------------

def add_event(category, message, source="demo"):
    with connect() as con:
        cur = con.execute("""
            INSERT INTO events(created_at, category, message, source)
            VALUES(?, ?, ?, ?)
        """, (now_utc(), category, message, source))
        return cur.lastrowid


def get_events(limit=30):
    with connect() as con:
        rows = con.execute("""
            SELECT id, created_at, category, message, source
            FROM events ORDER BY id DESC LIMIT ?
        """, (limit,)).fetchall()
        return [dict(row) for row in rows]


# ---------------- VISUAL OBSERVATIONS (v0.4.0) ----------------
# Stores analysis summaries only. No video frames or images are persisted.

def add_visual_observation(
    camera_id="cam0", bed_id=None, admission_id=None,
    person_count=0, mean_confidence=None, motion_score=None,
    stillness_seconds=0.0, posture_label=None,
    bbox_aspect=None, bbox_area_ratio=None,
    image_quality=None, quality_label=None,
    baseline_deviation=None, notes=None
):
    with connect() as con:
        cur = con.execute("""
            INSERT INTO visual_observations(
                created_at, camera_id, bed_id, admission_id,
                person_count, mean_confidence, motion_score,
                stillness_seconds, posture_label, bbox_aspect,
                bbox_area_ratio, image_quality, quality_label,
                baseline_deviation, notes
            ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            now_utc(), camera_id, bed_id, admission_id,
            int(person_count), mean_confidence, motion_score,
            float(stillness_seconds or 0.0), posture_label,
            bbox_aspect, bbox_area_ratio, image_quality,
            quality_label, baseline_deviation, notes
        ))
        return cur.lastrowid


def get_visual_observations(admission_id=None, bed_id=None, limit=100):
    with connect() as con:
        query = """
            SELECT * FROM visual_observations WHERE 1=1
        """
        params = []
        if admission_id is not None:
            query += " AND admission_id=?"
            params.append(admission_id)
        if bed_id is not None:
            query += " AND bed_id=?"
            params.append(bed_id)
        query += " ORDER BY id DESC LIMIT ?"
        params.append(int(limit))
        rows = con.execute(query, params).fetchall()
        return [dict(r) for r in rows]


def get_visual_observation_count():
    with connect() as con:
        return con.execute(
            "SELECT COUNT(*) AS c FROM visual_observations"
        ).fetchone()["c"]


# ---------------- VISUAL ALERTS (v0.4.0) ----------------

def add_visual_alert(
    admission_id=None, bed_id=None, category="",
    severity="info", message="", observation_id=None
):
    if severity not in ("info", "review"):
        raise ValueError("Invalid severity")
    with connect() as con:
        cur = con.execute("""
            INSERT INTO visual_alerts(
                created_at, admission_id, bed_id, category,
                severity, message, observation_id, acknowledged
            ) VALUES(?, ?, ?, ?, ?, ?, ?, 0)
        """, (
            now_utc(), admission_id, bed_id, category,
            severity, message, observation_id
        ))
        return cur.lastrowid


def get_visual_alerts(admission_id=None, pending_only=False, limit=100):
    with connect() as con:
        query = "SELECT * FROM visual_alerts WHERE 1=1"
        params = []
        if admission_id is not None:
            query += " AND admission_id=?"
            params.append(admission_id)
        if pending_only:
            query += " AND acknowledged=0"
        query += " ORDER BY id DESC LIMIT ?"
        params.append(int(limit))
        rows = con.execute(query, params).fetchall()
        return [dict(r) for r in rows]


def acknowledge_visual_alert(alert_id):
    with connect() as con:
        cur = con.execute(
            "UPDATE visual_alerts SET acknowledged=1 WHERE id=?",
            (alert_id,)
        )
        if cur.rowcount == 0:
            raise ValueError("Alert not found")
        return True


def get_visual_summary(admission_id):
    """Aggregate visual observations + alerts for one admission."""
    observations = get_visual_observations(admission_id=admission_id, limit=1000)
    alerts = get_visual_alerts(admission_id=admission_id, limit=200)

    with_person = [o for o in observations if (o["person_count"] or 0) > 0]
    motion_values = [o["motion_score"] for o in observations
                     if o["motion_score"] is not None]
    quality_values = [o["image_quality"] for o in observations
                      if o["image_quality"] is not None]
    posture_counts = {}
    for o in observations:
        label = o["posture_label"] or "unknown"
        posture_counts[label] = posture_counts.get(label, 0) + 1

    def _avg(values):
        return round(sum(values) / len(values), 4) if values else None

    return {
        "admission_id": admission_id,
        "observations_total": len(observations),
        "observations_with_person": len(with_person),
        "avg_motion_score": _avg(motion_values),
        "max_stillness_seconds": max(
            (o["stillness_seconds"] or 0.0) for o in observations
        ) if observations else 0.0,
        "avg_image_quality": _avg(quality_values),
        "posture_label_counts": posture_counts,
        "alerts_total": len(alerts),
        "alerts_pending": sum(1 for a in alerts if not a["acknowledged"]),
        "alerts_review": sum(
            1 for a in alerts if a["severity"] == "review"
        ),
        "first_observation_at": observations[-1]["created_at"] if observations else None,
        "last_observation_at": observations[0]["created_at"] if observations else None,
        "recent_observations": observations[:50],
        "recent_alerts": alerts[:50],
        "disclaimer": (
            "AI VISUAL ESTIMATES ONLY — heuristic computer-vision summaries, "
            "not medical measurements or diagnoses. Physician review required."
        ),
    }


# ---------------- AI DOCTOR SESSIONS (v0.5.0) ----------------

def create_doctor_session(age=None, sex=None, chief_complaint=None,
                          answers=None, status="interview", report=None):
    import json
    now = now_utc()
    with connect() as con:
        cur = con.execute("""
            INSERT INTO doctor_sessions(
                created_at, updated_at, age, sex, chief_complaint,
                status, answers_json, report_json
            ) VALUES(?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            now, now, age, sex, chief_complaint, status,
            json.dumps(answers or {}, ensure_ascii=False),
            json.dumps(report, ensure_ascii=False) if report else None,
        ))
        return cur.lastrowid


def get_doctor_session(session_id):
    import json
    with connect() as con:
        row = con.execute(
            "SELECT * FROM doctor_sessions WHERE id=?", (session_id,)
        ).fetchone()
        if row is None:
            return None
        d = dict(row)
        d["answers"] = json.loads(d.pop("answers_json") or "{}")
        d["report"] = json.loads(d.pop("report_json")) if d.get("report_json") else None
        d.pop("report_json", None)
        return d


def update_doctor_session(session_id, answers=None, status=None, report=None):
    import json
    fields, params = ["updated_at=?"], [now_utc()]
    if answers is not None:
        fields.append("answers_json=?")
        params.append(json.dumps(answers, ensure_ascii=False))
    if status is not None:
        fields.append("status=?")
        params.append(status)
    if report is not None:
        fields.append("report_json=?")
        params.append(json.dumps(report, ensure_ascii=False))
    params.append(session_id)
    with connect() as con:
        cur = con.execute(
            f"UPDATE doctor_sessions SET {', '.join(fields)} WHERE id=?",
            params,
        )
        if cur.rowcount == 0:
            raise ValueError("Session not found")
        return True


def list_doctor_sessions(limit=50):
    with connect() as con:
        rows = con.execute("""
            SELECT id, created_at, updated_at, age, sex, chief_complaint,
                   status, report_json
            FROM doctor_sessions ORDER BY id DESC LIMIT ?
        """, (int(limit),)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["has_report"] = bool(d.pop("report_json"))
            out.append(d)
        return out
