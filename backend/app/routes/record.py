import math
from datetime import date, datetime, time, timedelta, timezone
from io import BytesIO
from xml.sax.saxutils import escape
from flask import Blueprint, request, jsonify, send_file
from flask_jwt_extended import get_jwt_identity
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from ..extensions import db
from ..models import (Episode, Visit, VisitMedication, VisitAddendum, VisitRevision, PatientEntry,
                      Patient, CareRelationship, MedicalDocument, HealthMeasurement, utcnow)
from ..security import role_required, current_patient, current_doctor, doctor_record_access, json_body
from ..access import allowed, log_access

record_bp = Blueprint("record", __name__)

ENTRY_TYPES = {"symptom", "medication", "allergy", "condition"}
SAFETY = {"allergy", "medication"}
SUGAR_CONTEXTS = {"fasting", "before_meal", "after_meal", "bedtime"}
EDIT_HOURS = 24


# ---------- helpers ----------

def clip(value, n):
    return (value or "").strip()[:n]


def parse_date(raw):
    return date.fromisoformat(raw) if raw else None


def iso(d):
    return d.isoformat() if d else None


def to_int(raw):
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def to_number(raw, lo, hi):
    """Empty -> None. Out of range or not a number -> ValueError."""
    if raw in (None, ""):
        return None
    x = float(raw)
    if not math.isfinite(x) or not lo <= x <= hi:
        raise ValueError
    return x


def visit_snapshot(v):
    return {
        "reported_symptoms": v.reported_symptoms, "diagnosis": v.diagnosis, "advice": v.advice,
        "follow_up_date": iso(v.follow_up_date), "weight_kg": v.weight_kg,
        "sugar_value": v.sugar_value, "sugar_context": v.sugar_context,
        "medications": [{"name": m.name, "dose": m.dose, "frequency": m.frequency,
                         "duration": m.duration} for m in v.medications],
    }


def visit_dict(v, viewer=None):
    did, mode = viewer or (None, None)
    editable = bool(did and v.doctor_id == did and mode == "full" and v.episode.status == "active"
                    and utcnow() - v.created_at < timedelta(hours=EDIT_HOURS))
    return {
        "id": v.id, "visit_date": iso(v.visit_date), **visit_snapshot(v),
        "doctor_name": v.doctor.user.full_name + (" (former doctor)" if v.doctor.user.deleted_at else ""),        
        "doctor_specialization": v.doctor.specialization,
        "created_at": v.created_at.isoformat(),
        "edited_at": v.edited_at.isoformat() if v.edited_at else None,
        "can_edit": editable,
        "edit_until": (v.created_at + timedelta(hours=EDIT_HOURS)).isoformat() if editable else None,
        "addenda": [{"id": a.id, "text": a.text, "doctor_name": a.doctor.user.full_name,
                     "created_at": a.created_at.isoformat()} for a in v.addenda],
        "revisions": [{"id": r.id, "edited_at": r.edited_at.isoformat(), "snapshot": r.snapshot}
                      for r in v.revisions],
    }


def entry_dict(e):
    return {"id": e.id, "entry_type": e.entry_type, "title": e.title, "details": e.details,
            "start_date": iso(e.start_date), "episode_id": e.episode_id,
            "safety_visible": e.safety_visible, "created_at": e.created_at.isoformat()}


def episode_dict(ep, visits, entries, viewer=None):
    visits = sorted(visits, key=lambda v: (v.visit_date, v.id), reverse=True)
    entries = sorted(entries, key=lambda e: e.created_at, reverse=True)
    follow_up = None
    if ep.status == "active" and visits and visits[0].follow_up_date:
        due = visits[0].follow_up_date
        follow_up = {"date": iso(due), "overdue": due < date.today()}
    return {"id": ep.id, "title": ep.title, "status": ep.status, "started_on": iso(ep.started_on),
            "resolved_at": ep.resolved_at.isoformat() if ep.resolved_at else None,
            "follow_up": follow_up,
            "visits": [visit_dict(v, viewer) for v in visits],
            "entries": [entry_dict(e) for e in entries]}


def patient_record(pid):
    eps = Episode.query.filter_by(patient_id=pid).order_by(Episode.created_at.desc()).all()
    loose = (PatientEntry.query.filter_by(patient_id=pid, episode_id=None)
             .order_by(PatientEntry.created_at.desc()).all())
    return {"episodes": [episode_dict(e, e.visits, e.entries) for e in eps],
            "other_entries": [entry_dict(e) for e in loose]}


def hidden_from_doctor(e):
    return e.entry_type in SAFETY and not e.safety_visible


def doctor_record(did, pid, mode):
    show_safety = allowed(did, pid, "safety")

    def visible(x):
        return not hidden_from_doctor(x) and (show_safety or x.entry_type not in SAFETY)

    mine = (Visit.query.join(Episode, Visit.episode_id == Episode.id)
            .filter(Visit.doctor_id == did, Visit.patient_id == pid, Episode.status == "active").all())
    ep_ids = {v.episode_id for v in mine}
    eps = Episode.query.filter(Episode.id.in_(ep_ids)).all() if ep_ids else []
    out = [episode_dict(e, [v for v in mine if v.episode_id == e.id],
                        [x for x in e.entries if visible(x)], viewer=(did, mode))
           for e in eps]
    safety = []
    if mode == "full" and show_safety:
        rows = PatientEntry.query.filter(
            PatientEntry.patient_id == pid, PatientEntry.entry_type.in_(SAFETY),
            PatientEntry.safety_visible.is_(True)).order_by(PatientEntry.created_at.desc()).all()
        safety = [entry_dict(e) for e in rows if e.episode_id not in ep_ids]
    p = db.session.get(Patient, pid)
    return {"patient_name": p.user.full_name, "mode": mode, "episodes": out,
            "safety": safety, "safety_shared": show_safety}


def parse_visit(d, visit_date):
    """Validate the editable parts of a visit. Returns (fields, medication_rows, error_response)."""
    def bad(msg):
        return None, None, (jsonify(error=msg), 400)

    symptoms, diagnosis = clip(d.get("reported_symptoms"), 5000), clip(d.get("diagnosis"), 5000)
    if not symptoms or not diagnosis:
        return bad("Describe what the patient reported and your diagnosis")
    try:
        follow_up = parse_date(d.get("follow_up_date"))
    except ValueError:
        return bad("Invalid follow-up date")
    if follow_up and follow_up < visit_date:
        return bad("Follow-up can't be before the visit")
    try:
        weight = to_number(d.get("weight_kg"), 20, 400)
    except (TypeError, ValueError):
        return bad("Weight must be between 20 and 400 kg")
    try:
        sugar = to_number(d.get("sugar_value"), 20, 600)
    except (TypeError, ValueError):
        return bad("Blood sugar must be between 20 and 600 mg/dL")
    context = d.get("sugar_context") or None
    if sugar is not None and context not in SUGAR_CONTEXTS:
        return bad("Say when the sugar reading was taken")
    if sugar is None:
        context = None

    meds = d.get("medications") or []
    if not isinstance(meds, list) or len(meds) > 20:
        return bad("Up to 20 medications per visit")
    rows = []
    for m in meds:
        name = clip(m.get("name") if isinstance(m, dict) else None, 120)
        if not name:
            return bad("Every medication needs a name")
        rows.append(VisitMedication(name=name, dose=clip(m.get("dose"), 60) or None,
                                    frequency=clip(m.get("frequency"), 80) or None,
                                    duration=clip(m.get("duration"), 60) or None))
    fields = {"reported_symptoms": symptoms, "diagnosis": diagnosis,
              "advice": clip(d.get("advice"), 5000) or None, "follow_up_date": follow_up,
              "weight_kg": weight, "sugar_value": sugar, "sugar_context": context}
    return fields, rows, None


def sync_sugar(v):
    """Keep the clinic sugar reading in the sugar chart in step with the visit."""
    row = HealthMeasurement.query.filter_by(visit_id=v.id, metric_type="sugar_level").first()
    if v.sugar_value is None:
        if row:
            db.session.delete(row)
        return
    when = utcnow() if v.visit_date == date.today() else datetime.combine(
        v.visit_date, time(12, 0), tzinfo=timezone.utc)
    if not row:
        row = HealthMeasurement(patient_id=v.patient_id, metric_type="sugar_level", unit="mg/dL",
                                source="clinic", visit_id=v.id, value=v.sugar_value, recorded_at=when)
        db.session.add(row)
    row.value, row.context, row.recorded_at = v.sugar_value, v.sugar_context, when


def refresh_weight(pid):
    latest = (Visit.query.filter(Visit.patient_id == pid, Visit.weight_kg.isnot(None))
              .order_by(Visit.visit_date.desc(), Visit.id.desc()).first())
    if latest:
        db.session.get(Patient, pid).weight_kg = latest.weight_kg


# ---------- Patient ----------

@record_bp.get("/record")
@role_required("patient")
def my_record():
    return jsonify(patient_record(current_patient().id))


@record_bp.post("/record/episodes")
@role_required("patient")
def add_episode():
    title = clip((json_body()).get("title"), 150)
    if not title:
        return jsonify(error="Give the episode a name, e.g. 'Skin rash'"), 400
    ep = Episode(patient_id=current_patient().id, title=title, created_by=int(get_jwt_identity()))
    db.session.add(ep)
    db.session.commit()
    return jsonify(id=ep.id), 201


@record_bp.post("/record/entries")
@role_required("patient")
def add_entry():
    d = json_body()
    p = current_patient()
    if d.get("entry_type") not in ENTRY_TYPES:
        return jsonify(error="Choose what you are adding"), 400
    title = clip(d.get("title"), 150)
    if not title:
        return jsonify(error="Add a short title"), 400
    try:
        start = parse_date(d.get("start_date"))
    except ValueError:
        return jsonify(error="Invalid date"), 400
    if start and start > date.today():
        return jsonify(error="The start date can't be in the future"), 400
    episode_id = None
    if d.get("episode_id") not in (None, ""):
        ep = db.session.get(Episode, to_int(d["episode_id"]) or 0)
        if not ep or ep.patient_id != p.id:
            return jsonify(error="Episode not found"), 404
        episode_id = ep.id
    row = PatientEntry(patient_id=p.id, episode_id=episode_id, entry_type=d["entry_type"],
                       title=title, details=clip(d.get("details"), 2000) or None, start_date=start,
                       safety_visible=bool(d.get("safety_visible", True)))
    db.session.add(row)
    db.session.commit()
    return jsonify(entry_dict(row)), 201


@record_bp.delete("/record/entries/<int:entry_id>")
@role_required("patient")
def delete_entry(entry_id):
    e = db.session.get(PatientEntry, entry_id)
    if not e or e.patient_id != current_patient().id:
        return jsonify(error="Entry not found"), 404
    db.session.delete(e)
    db.session.commit()
    return jsonify(message="Deleted")


# ---------- Doctor ----------

@record_bp.get("/doctor/patients/<int:pid>/record")
@role_required("doctor")
def doc_record(pid):
    did = current_doctor().id
    mode = doctor_record_access(did, pid)
    if not mode:
        return jsonify(error="Patient not found"), 404
    log_access(did, pid, "record")
    return jsonify(doctor_record(did, pid, mode))


@record_bp.get("/doctor/former-patients")
@role_required("doctor")
def former_patients():
    did = current_doctor().id
    rows = (db.session.query(Patient).join(Visit, Visit.patient_id == Patient.id)
            .join(Episode, Visit.episode_id == Episode.id)
            .filter(Visit.doctor_id == did, Episode.status == "active").distinct().all())
    connected = {r.patient_id for r in CareRelationship.query.filter_by(doctor_id=did, status="accepted")}
    return jsonify([{"patient_id": p.id, "full_name": p.user.full_name}
                    for p in rows if p.id not in connected])


@record_bp.post("/doctor/patients/<int:pid>/visits")
@role_required("doctor")
def add_visit(pid):
    doctor = current_doctor()
    if doctor_record_access(doctor.id, pid) != "full":
        return jsonify(error="Patient not found"), 404
    d = json_body()

    try:
        visit_date = parse_date(d.get("visit_date"))
    except ValueError:
        return jsonify(error="Invalid date"), 400
    if not visit_date or visit_date > date.today():
        return jsonify(error="Visit date is required and can't be in the future"), 400
    fields, meds, err = parse_visit(d, visit_date)
    if err:
        return err

        if d.get("episode_id") not in (None, ""):
            ep = db.session.get(Episode, to_int(d["episode_id"]) or 0)
        owns = ep and ep.patient_id == pid and ep.status == "active" and any(
            v.doctor_id == doctor.id for v in ep.visits)
        if not owns:
            return jsonify(error="Episode not found or already resolved"), 404
    else:
        title = clip(d.get("new_episode_title"), 150)
        if not title:
            return jsonify(error="Name the new episode, e.g. 'Skin rash'"), 400
        ep = Episode(patient_id=pid, title=title, created_by=int(get_jwt_identity()))
        db.session.add(ep)
        db.session.flush()

    visit = Visit(patient_id=pid, doctor_id=doctor.id, episode_id=ep.id, visit_date=visit_date,
                  medications=meds, **fields)
    db.session.add(visit)
    db.session.flush()
    sync_sugar(visit)
    refresh_weight(pid)
    db.session.commit()
    return jsonify(message="Visit saved"), 201


@record_bp.put("/doctor/visits/<int:visit_id>")
@role_required("doctor")
def edit_visit(visit_id):
    doctor = current_doctor()
    v = db.session.get(Visit, visit_id)
    if (not v or v.doctor_id != doctor.id or v.episode.status != "active"
            or doctor_record_access(doctor.id, v.patient_id) != "full"):
        return jsonify(error="Visit not found"), 404
    if utcnow() - v.created_at >= timedelta(hours=EDIT_HOURS):
        return jsonify(error="The 24-hour edit window has passed. Add an addendum instead."), 403

    fields, meds, err = parse_visit(json_body(), v.visit_date)
    if err:
        return err

    db.session.add(VisitRevision(visit_id=v.id, edited_by=doctor.id, snapshot=visit_snapshot(v)))
    for key, value in fields.items():
        setattr(v, key, value)
    v.medications = meds
    v.edited_at = utcnow()
    db.session.flush()
    sync_sugar(v)
    refresh_weight(v.patient_id)
    db.session.commit()
    return jsonify(message="Visit updated. The original version is kept in its history.")


@record_bp.post("/doctor/visits/<int:visit_id>/addenda")
@role_required("doctor")
def add_addendum(visit_id):
    doctor = current_doctor()
    v = db.session.get(Visit, visit_id)
    if (not v or v.doctor_id != doctor.id or v.episode.status != "active"
            or doctor_record_access(doctor.id, v.patient_id) != "full"):
        return jsonify(error="Visit not found"), 404
    text = clip((json_body()).get("text"), 3000)
    if not text:
        return jsonify(error="Write the correction or addition"), 400
    db.session.add(VisitAddendum(visit_id=v.id, doctor_id=doctor.id, text=text))
    db.session.commit()
    return jsonify(message="Addendum added"), 201


@record_bp.post("/doctor/episodes/<int:episode_id>/resolve")
@role_required("doctor")
def resolve_episode(episode_id):
    doctor = current_doctor()
    ep = db.session.get(Episode, episode_id)
    if (not ep or ep.status != "active" or not any(v.doctor_id == doctor.id for v in ep.visits)
            or doctor_record_access(doctor.id, ep.patient_id) != "full"):
        return jsonify(error="Episode not found"), 404
    ep.status, ep.resolved_at, ep.resolved_by = "resolved", utcnow(), doctor.id
    db.session.commit()
    return jsonify(message="Episode resolved. It now stays with the patient only.")


# ---------- PDF ----------

def build_pdf(patient, record, docs):
    buf = BytesIO()
    pdf = SimpleDocTemplate(buf, pagesize=letter, leftMargin=48, rightMargin=48,
                            topMargin=48, bottomMargin=48, title="Medical record")
    ss = getSampleStyleSheet()
    body = ss["BodyText"]
    small = ParagraphStyle("small", parent=body, fontSize=8, textColor=colors.grey)

    def P(text, style=body):
        return Paragraph(escape(str(text or "")).replace("\n", "<br/>"), style)

    def table(rows, widths):
        t = Table([[P(c, small if i == 0 else body) for c in r] for i, r in enumerate(rows)],
                  colWidths=widths, repeatRows=1)
        t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.25, colors.lightgrey),
                               ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
                               ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        return t

    s = [P("Medical record", ss["Title"]),
         P(f"Generated {utcnow():%B %d, %Y} by CareConnect. Academic project, not an official medical record.", small),
         Spacer(1, 12), P("Patient", ss["Heading2"]), P(patient.user.full_name),
         P(f"Date of birth: {iso(patient.date_of_birth) or '-'}   Gender: {patient.gender or '-'}   "
           f"Blood group: {patient.blood_group or '-'}"),
         P(f"Height: {patient.height_cm or '-'} cm   Weight: {patient.weight_kg or '-'} kg")]

    all_entries = record["other_entries"] + [e for ep in record["episodes"] for e in ep["entries"]]
    if all_entries:
        s += [Spacer(1, 10), P("Patient-reported information (not verified by a doctor)", ss["Heading2"]),
              table([["Type", "Item", "Details"]] + [[e["entry_type"].title(), e["title"], e["details"] or ""]
                                                     for e in all_entries], [70, 170, 270])]

    for ep in record["episodes"]:
        s += [Spacer(1, 14), P(f"{ep['title']}  ({ep['status']})", ss["Heading2"]),
              P(f"Started {ep['started_on'] or '-'}" +
                (f", resolved {ep['resolved_at'][:10]}" if ep["resolved_at"] else ""), small)]
        for v in ep["visits"]:
            spec = f" ({v['doctor_specialization']})" if v["doctor_specialization"] else ""
            edited = f"  [edited {v['edited_at'][:10]}]" if v["edited_at"] else ""
            s += [Spacer(1, 6), P(f"Visit {v['visit_date']}: Dr. {v['doctor_name']}{spec}{edited}", ss["Heading3"]),
                  P(f"Patient reported: {v['reported_symptoms']}"), P(f"Diagnosis: {v['diagnosis']}")]
            vitals = []
            if v["weight_kg"] is not None:
                vitals.append(f"Weight {v['weight_kg']:g} kg")
            if v["sugar_value"] is not None:
                vitals.append(f"Blood sugar {v['sugar_value']:g} mg/dL ({(v['sugar_context'] or '').replace('_', ' ')})")
            if vitals:
                s.append(P("Recorded at visit: " + "; ".join(vitals)))
            if v["medications"]:
                s.append(table([["Medication", "Dose", "How often", "For how long"]] +
                               [[m["name"], m["dose"] or "", m["frequency"] or "", m["duration"] or ""]
                                for m in v["medications"]], [170, 90, 130, 120]))
            if v["advice"]:
                s.append(P(f"Advice: {v['advice']}"))
            if v["follow_up_date"]:
                s.append(P(f"Follow-up: {v['follow_up_date']}"))
            for a in v["addenda"]:
                s.append(P(f"Addendum {a['created_at'][:10]} (Dr. {a['doctor_name']}): {a['text']}", small))

    if docs:
        s += [Spacer(1, 14), P("Uploaded documents (files not included)", ss["Heading2"]),
              table([["Date", "Type", "Title"]] +
                    [[iso(d.document_date) or d.created_at.date().isoformat(),
                      d.doc_type.replace("_", " "), d.title] for d in docs], [90, 100, 320])]
    pdf.build(s)
    buf.seek(0)
    return buf


@record_bp.get("/record/pdf")
@role_required("patient")
def my_pdf():
    p = current_patient()
    docs = (MedicalDocument.query.filter_by(patient_id=p.id)
            .order_by(MedicalDocument.created_at.desc()).all())
    buf = build_pdf(p, patient_record(p.id), docs)
    resp = send_file(buf, mimetype="application/pdf", as_attachment=True,
                     download_name=f"medical-record-{date.today().isoformat()}.pdf")
    resp.headers["Cache-Control"] = "private, no-store"
    return resp