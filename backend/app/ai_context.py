from datetime import date, timedelta, timezone
from flask import current_app
from sqlalchemy import func
from .extensions import db
from .metrics import METRICS
from .models import HealthMeasurement, Patient, MedicalDocument, Episode, utcnow
from .access import allowed, active_grants
from .routes.record import patient_record, doctor_record, episode_dict, hidden_from_doctor
from .routes.documents import doctor_sees

MAX_CONTEXT = 24000
SUGAR = "sugar_level"
NAMES = {
    "heartbeat": "Heart rate", "blood_pressure_systolic": "Blood pressure, systolic",
    "blood_pressure_diastolic": "Blood pressure, diastolic", "temperature": "Body temperature",
    "blood_oxygen": "Blood oxygen", "steps": "Steps per day (daily total)",
    "calories": "Calories per day (daily total)", "sleep_hours": "Sleep per night",
}


def ts(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def clip(text):
    if len(text) <= MAX_CONTEXT:
        return text
    return text[:MAX_CONTEXT] + "\n[Truncated: the record is longer than the assistant can read.]"


def profile_block(p):
    age = None
    if p.date_of_birth:
        t = date.today()
        age = t.year - p.date_of_birth.year - ((t.month, t.day) < (p.date_of_birth.month, p.date_of_birth.day))
    bits = [f"age {age}" if age is not None else None, p.gender,
            f"blood group {p.blood_group}" if p.blood_group else None,
            f"height {p.height_cm:g} cm" if p.height_cm else None,
            f"weight {p.weight_kg:g} kg" if p.weight_kg else None]
    return "PATIENT PROFILE (no name or contact details are shared)\n" + (", ".join(b for b in bits if b) or "No details.")


def stats(pid, key, days):
    since = utcnow() - timedelta(days=days)
    v = HealthMeasurement.value
    base = [HealthMeasurement.patient_id == pid, HealthMeasurement.metric_type == key,
            HealthMeasurement.recorded_at >= since]
    if METRICS[key]["agg"] == "max":        # cumulative counters: use each day's total
        local = func.timezone(current_app.config["APP_TZ"], HealthMeasurement.recorded_at)
        rows = (db.session.query(func.max(v)).filter(*base)
                .group_by(func.date_trunc("day", local)).all())
        vals = [r[0] for r in rows]
        return (sum(vals) / len(vals), min(vals), max(vals)) if vals else None
    r = db.session.query(func.avg(v), func.min(v), func.max(v)).filter(*base).one()
    return (float(r[0]), r[1], r[2]) if r[0] is not None else None


def metrics_block(pid):
    lines = []
    for key in METRICS:
        if key == SUGAR:
            continue
        last = (HealthMeasurement.query.filter_by(patient_id=pid, metric_type=key)
                .order_by(HealthMeasurement.recorded_at.desc()).first())
        if not last:
            continue
        line = f"- {NAMES[key]} ({METRICS[key]['unit']}): latest {last.value:g} at {ts(last.recorded_at)}"
        for days in (7, 30):
            s = stats(pid, key, days)
            if s:
                line += f"; last {days} days avg {s[0]:.1f} (min {s[1]:g}, max {s[2]:g})"
        lines.append(line)
    return "WEARABLE METRICS (from the patient's device)\n" + ("\n".join(lines) if lines else "No device data.")


def sugar_block(pid):
    rows = (HealthMeasurement.query
            .filter(HealthMeasurement.patient_id == pid, HealthMeasurement.metric_type == SUGAR,
                    HealthMeasurement.recorded_at >= utcnow() - timedelta(days=30))
            .order_by(HealthMeasurement.recorded_at.desc()).limit(20).all())
    head = "BLOOD SUGAR READINGS (mg/dL, last 30 days, up to 20 most recent)"
    if not rows:
        return head + "\nNo readings."
    return head + "\n" + "\n".join(
        f"- {r.value:g} ({(r.context or 'unspecified').replace('_', ' ')}"
        f"{', taken at a clinic visit' if r.source == 'clinic' else ''}) {ts(r.recorded_at)}" for r in rows)


def entry_line(e):
    s = f"- {e['entry_type']}: {e['title']}"
    if e.get("details"):
        s += f" ({e['details']})"
    if e.get("start_date"):
        s += f", since {e['start_date']}"
    return s + " [patient-reported, not verified]"


def visit_lines(v):
    out = [f"  Visit {v['visit_date']} ({v.get('doctor_specialization') or 'doctor'})"
           f"{' [edited later]' if v.get('edited_at') else ''}",
           f"    Patient reported: {v['reported_symptoms']}", f"    Diagnosis: {v['diagnosis']}"]
    extra = []
    if v.get("weight_kg") is not None:
        extra.append(f"weight {v['weight_kg']:g} kg")
    if v.get("sugar_value") is not None:
        extra.append(f"blood sugar {v['sugar_value']:g} mg/dL ({(v.get('sugar_context') or '').replace('_', ' ')})")
    if extra:
        out.append("    Recorded at the visit: " + ", ".join(extra))
    for m in v["medications"]:
        parts = [m["name"], m.get("dose"), m.get("frequency"), f"for {m['duration']}" if m.get("duration") else None]
        out.append("    Medication: " + " ".join(x for x in parts if x))
    if v.get("advice"):
        out.append(f"    Advice: {v['advice']}")
    if v.get("follow_up_date"):
        out.append(f"    Follow-up planned: {v['follow_up_date']}")
    for a in v.get("addenda", []):
        out.append(f"    Addendum {a['created_at'][:10]}: {a['text']}")
    return out


def episodes_block(title, episodes):
    if not episodes:
        return f"{title}\nNone."
    lines = [title]
    for ep in episodes:
        lines.append(f"Problem: {ep['title']} ({ep['status']}, started {ep['started_on']})")
        for v in ep["visits"]:
            lines += visit_lines(v)
        for e in ep["entries"]:
            lines.append("  " + entry_line(e))
    return "\n".join(lines)


def docs_block(title, docs):
    if not docs:
        return f"{title}\nNone."
    lines = [title]
    for d in docs:
        line = f"- {d.title} ({d.doc_type.replace('_', ' ')}, {d.document_date or d.created_at.date()})"
        notes = [n.note for n in d.notes]
        if notes:
            line += "; doctor notes: " + " | ".join(notes)
        lines.append(line)
    lines.append("(The files themselves, including images and scans, are not available to the assistant.)")
    return "\n".join(lines)


def patient_context(pid):
    p = db.session.get(Patient, pid)
    rec = patient_record(pid)
    parts = [profile_block(p), metrics_block(pid), sugar_block(pid),
             episodes_block("RECORD BOOK (visits grouped by health problem)", rec["episodes"])]
    if rec["other_entries"]:
        parts.append("OTHER NOTES BY THE PATIENT\n" + "\n".join(entry_line(e) for e in rec["other_entries"]))
    docs = MedicalDocument.query.filter_by(patient_id=pid).order_by(MedicalDocument.created_at.desc()).all()
    parts.append(docs_block("DOCUMENTS", docs))
    return clip("\n\n".join(parts))


def doctor_context(doctor, pid):
    """Exactly what this doctor could open on screen today, and nothing more."""
    did = doctor.id
    p = db.session.get(Patient, pid)
    parts = [profile_block(p)]
    parts.append(metrics_block(pid) if allowed(did, pid, "live")
                 else "WEARABLE METRICS\nNot shared with this doctor by the patient.")
    parts.append(sugar_block(pid) if allowed(did, pid, "sugar")
                 else "BLOOD SUGAR READINGS\nNot shared with this doctor by the patient (readings from this doctor's own visits appear in the visits below).")

    rec = doctor_record(did, pid, "full")
    parts.append(episodes_block("VISITS WRITTEN BY THIS DOCTOR", rec["episodes"]))
    if rec["safety"]:
        parts.append("SAFETY INFORMATION (allergies and medications)\n" + "\n".join(entry_line(e) for e in rec["safety"]))
    elif not rec.get("safety_shared"):
        parts.append("SAFETY INFORMATION\nNot shared with this doctor by the patient.")

    visible = [d for d in MedicalDocument.query.filter_by(patient_id=pid).order_by(MedicalDocument.created_at.desc())
               if doctor_sees(d, doctor)]
    parts.append(docs_block("DOCUMENTS THIS DOCTOR CAN OPEN", visible))

    grants = active_grants(did, pid)
    if grants:
        own = {e["id"] for e in rec["episodes"]}
        ep_ids = list({i for g in grants for i in g.episode_ids} - own)
        eps = Episode.query.filter(Episode.id.in_(ep_ids), Episode.patient_id == pid).all() if ep_ids else []
        shared = [episode_dict(e, e.visits, [x for x in e.entries if not hidden_from_doctor(x)]) for e in eps]
        if shared:
            parts.append(episodes_block("OLDER HISTORY SHARED BY THE PATIENT (from other doctors, read-only)", shared))
        seen = {d.id for d in visible}
        doc_ids = list({i for g in grants for i in g.document_ids} - seen)
        docs = MedicalDocument.query.filter(MedicalDocument.id.in_(doc_ids), MedicalDocument.patient_id == pid).all() if doc_ids else []
        if docs:
            parts.append(docs_block("DOCUMENTS SHARED BY THE PATIENT", docs))
    return clip("\n\n".join(parts))