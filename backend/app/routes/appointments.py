from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo
from flask import Blueprint, request, jsonify, current_app
from flask_jwt_extended import jwt_required, get_jwt
from sqlalchemy.exc import IntegrityError
from ..extensions import db
from ..models import Appointment, DoctorSchedule, TimeOff, Episode, utcnow
from ..security import role_required, current_patient, current_doctor, doctor_can_access

appointments_bp = Blueprint("appointments", __name__)

SLOT = timedelta(minutes=30)
ACTIVE = ("pending", "proposed", "approved")
MIN_NOTICE = timedelta(hours=1)
MAX_AHEAD = timedelta(days=60)
LATE_CANCEL = timedelta(hours=2)
DEFAULT_DAYS = {0, 1, 2, 3, 4}                      # Monday to Friday
DEFAULT_START, DEFAULT_END = time(9, 0), time(17, 30)
LAST_END = time(23, 30)
MAX_OPEN_WITH_DOCTOR = 3


# ---------- helpers ----------

def tz():
    return ZoneInfo(current_app.config["APP_TZ"])


def clip(value, n):
    return (value or "").strip()[:n]


def local_dt(day, t):
    return datetime.combine(day, t, tzinfo=tz())


def parse_when(d):
    """{'date': 'YYYY-MM-DD', 'time': 'HH:MM'} in clinic time -> aware datetime, or None."""
    try:
        return local_dt(date.fromisoformat(d.get("date")), time.fromisoformat(d.get("time")))
    except (TypeError, ValueError):
        return None


def parse_half_hour(raw):
    t = time.fromisoformat(raw)                      # raises ValueError / TypeError if bad
    if t.minute not in (0, 30) or t.second:
        raise ValueError
    return t


def schedule_for(did):
    rows = {r.weekday: r for r in DoctorSchedule.query.filter_by(doctor_id=did)}
    out = {}
    for wd in range(7):
        r = rows.get(wd)
        out[wd] = ((r.enabled, r.start_time, r.end_time) if r
                   else (wd in DEFAULT_DAYS, DEFAULT_START, DEFAULT_END))
    return out


def slot_error(did, when, exclude_id=None):
    """None when the doctor can take this slot, otherwise a message."""
    if when.second or when.microsecond or when.minute not in (0, 30):
        return "Times are in 30-minute steps"
    now = datetime.now(tz())
    if when < now + MIN_NOTICE:
        return "Choose a time at least 1 hour from now"
    if when > now + MAX_AHEAD:
        return "You can book up to 60 days ahead"
    enabled, start, end = schedule_for(did)[when.weekday()]
    if not enabled:
        return "The doctor does not work on this day"
    if when < local_dt(when.date(), start) or when + SLOT > local_dt(when.date(), end):
        return "That time is outside the doctor's working hours"
    if TimeOff.query.filter_by(doctor_id=did, day=when.date()).first():
        return "The doctor is off on this day"
    taken = Appointment.query.filter(Appointment.doctor_id == did, Appointment.start_at == when,
                                     Appointment.status.in_(ACTIVE))
    if exclude_id:
        taken = taken.filter(Appointment.id != exclude_id)
    if taken.first():
        return "That time is already taken"
    return None


def slots_for(did, day):
    enabled, start, end = schedule_for(did)[day.weekday()]
    if not enabled:
        return [], "The doctor does not work on this day"
    if TimeOff.query.filter_by(doctor_id=did, day=day).first():
        return [], "The doctor is off on this day"
    out, cur, stop = [], local_dt(day, start), local_dt(day, end)
    while cur + SLOT <= stop:
        out.append({"time": cur.strftime("%H:%M"), "available": slot_error(did, cur) is None})
        cur += SLOT
    return out, None


def slots_response(did):
    try:
        day = date.fromisoformat(request.args.get("date"))
    except (TypeError, ValueError):
        return jsonify(error="Choose a date"), 400
    slots, message = slots_for(did, day)
    return jsonify(date=day.isoformat(), message=message, slots=slots)


def patient_busy(pid, when):
    return Appointment.query.filter(Appointment.patient_id == pid, Appointment.start_at == when,
                                    Appointment.status.in_(ACTIVE)).first() is not None


def save():
    """Commit. The database's unique slot index is the final guard against double booking."""
    try:
        db.session.commit()
        return None
    except IntegrityError:
        db.session.rollback()
        return jsonify(error="That time was just taken. Please pick another."), 409


def appt_dict(a, role):
    local = a.start_at.astimezone(tz())
    status = a.status
    if status in ("pending", "proposed") and a.start_at < utcnow():
        status = "expired"
    out = {
        "id": a.id, "status": status, "start_at": a.start_at.isoformat(),
        "date": local.date().isoformat(), "time": local.strftime("%H:%M"),
        "end_time": (local + SLOT).strftime("%H:%M"),
        "reason": a.reason, "doctor_note": a.doctor_note, "cancel_reason": a.cancel_reason,
        "cancelled_by": a.cancelled_by, "booked_by_role": a.booked_by_role, "late_cancel": a.late_cancel,
        "episode_title": a.episode.title if a.episode else None,
        "original": ({"date": a.original_start_at.astimezone(tz()).date().isoformat(),
                      "time": a.original_start_at.astimezone(tz()).strftime("%H:%M")}
                     if a.original_start_at else None),
    }
    if role == "patient":
        out["doctor"] = {"doctor_id": a.doctor_id, "name": a.doctor.user.full_name,
                         "specialization": a.doctor.specialization}
    else:
        out["patient"] = {"patient_id": a.patient_id, "name": a.patient.user.full_name,
                          "phone": a.patient.user.phone}
    return out


# ---------- Patient ----------

@appointments_bp.get("/doctors/<int:did>/slots")
@role_required("patient")
def patient_slots(did):
    if not doctor_can_access(did, current_patient().id):
        return jsonify(error="You can only book doctors on your care team"), 404
    return slots_response(did)


@appointments_bp.get("/appointments/followups")
@role_required("patient")
def followups():
    """Active problems the patient can book a follow-up for, only with the doctor who treats them."""
    p = current_patient()
    out = []
    for ep in Episode.query.filter_by(patient_id=p.id, status="active").all():
        latest = {}
        for v in sorted(ep.visits, key=lambda v: (v.visit_date, v.id)):
            latest[v.doctor_id] = v
        for did, v in latest.items():
            if doctor_can_access(did, p.id):
                out.append({"episode_id": ep.id, "title": ep.title, "doctor_id": did,
                            "follow_up_date": v.follow_up_date.isoformat() if v.follow_up_date else None})
    return jsonify(out)


@appointments_bp.get("/appointments")
@role_required("patient")
def patient_list():
    rows = (Appointment.query.filter_by(patient_id=current_patient().id)
            .order_by(Appointment.start_at.desc()).limit(200).all())
    return jsonify([appt_dict(a, "patient") for a in rows])


@appointments_bp.post("/appointments")
@role_required("patient")
def book():
    p = current_patient()
    d = request.get_json(silent=True) or {}
    try:
        did = int(d.get("doctor_id"))
    except (TypeError, ValueError):
        return jsonify(error="Choose a doctor"), 400
    if not doctor_can_access(did, p.id):
        return jsonify(error="You can only book doctors on your care team"), 400
    when = parse_when(d)
    if not when:
        return jsonify(error="Choose a date and time"), 400
    reason = clip(d.get("reason"), 300)
    if len(reason) < 3:
        return jsonify(error="Give a short reason for the visit"), 400

    ep = None
    if d.get("episode_id"):
        try:
            ep = db.session.get(Episode, int(d["episode_id"]))
        except (TypeError, ValueError):
            ep = None
        if not (ep and ep.patient_id == p.id and ep.status == "active"
                and any(v.doctor_id == did for v in ep.visits)):
            return jsonify(error="That follow-up is not available with this doctor"), 400

    open_count = Appointment.query.filter(
        Appointment.patient_id == p.id, Appointment.doctor_id == did,
        Appointment.status.in_(ACTIVE), Appointment.start_at > utcnow()).count()
    if open_count >= MAX_OPEN_WITH_DOCTOR:
        return jsonify(error="You already have 3 open appointments with this doctor"), 409
    err = slot_error(did, when)
    if err:
        return jsonify(error=err), 400
    if patient_busy(p.id, when):
        return jsonify(error="You already have an appointment at that time"), 409

    db.session.add(Appointment(patient_id=p.id, doctor_id=did, start_at=when, reason=reason,
                               episode_id=ep.id if ep else None, booked_by_role="patient"))
    bad = save()
    return bad or (jsonify(message="Request sent. The doctor will confirm."), 201)


@appointments_bp.post("/appointments/<int:aid>/respond")
@role_required("patient")
def respond(aid):
    """Accept or decline a new time proposed by the doctor."""
    a = db.session.get(Appointment, aid)
    if not a or a.patient_id != current_patient().id or a.status != "proposed" or a.start_at < utcnow():
        return jsonify(error="Appointment not found"), 404
    action = (request.get_json(silent=True) or {}).get("action")
    if action == "accept":
        a.status = "approved"
    elif action == "decline":
        a.status, a.cancelled_by, a.cancel_reason = "cancelled", "patient", "Declined the proposed time"
    else:
        return jsonify(error="Choose accept or decline"), 400
    db.session.commit()
    return jsonify(message="Updated")


# ---------- Cancel (either side) ----------

@appointments_bp.post("/appointments/<int:aid>/cancel")
@jwt_required()
def cancel(aid):
    role = get_jwt().get("role")
    a = db.session.get(Appointment, aid)
    if role == "patient":
        me = current_patient()
        mine = a and me and a.patient_id == me.id
    elif role == "doctor":
        me = current_doctor()
        mine = a and me and a.doctor_id == me.id
    else:
        mine = False
    if not mine or a.status not in ACTIVE or a.start_at <= utcnow():
        return jsonify(error="Appointment not found"), 404
    a.late_cancel = a.status == "approved" and a.start_at - utcnow() < LATE_CANCEL
    a.status, a.cancelled_by = "cancelled", role
    a.cancel_reason = clip((request.get_json(silent=True) or {}).get("reason"), 300) or None
    db.session.commit()
    return jsonify(message="Appointment cancelled")


# ---------- Doctor ----------

def mine(aid):
    doctor = current_doctor()
    a = db.session.get(Appointment, aid)
    if not a or a.doctor_id != doctor.id or not doctor_can_access(doctor.id, a.patient_id):
        return None
    return a


@appointments_bp.get("/doctor/slots")
@role_required("doctor")
def doctor_slots():
    return slots_response(current_doctor().id)


@appointments_bp.get("/doctor/appointments")
@role_required("doctor")
def doctor_list():
    rows = (Appointment.query.filter_by(doctor_id=current_doctor().id)
            .order_by(Appointment.start_at.desc()).limit(200).all())
    return jsonify([appt_dict(a, "doctor") for a in rows])


@appointments_bp.post("/doctor/appointments")
@role_required("doctor")
def doctor_book():
    doctor = current_doctor()
    d = request.get_json(silent=True) or {}
    try:
        pid = int(d.get("patient_id"))
    except (TypeError, ValueError):
        return jsonify(error="Choose a patient"), 400
    if not doctor_can_access(doctor.id, pid):
        return jsonify(error="Patient not found"), 404
    when = parse_when(d)
    if not when:
        return jsonify(error="Choose a date and time"), 400
    err = slot_error(doctor.id, when)
    if err:
        return jsonify(error=err), 400
    if patient_busy(pid, when):
        return jsonify(error="The patient already has an appointment at that time"), 409
    db.session.add(Appointment(patient_id=pid, doctor_id=doctor.id, start_at=when, status="approved",
                               reason=clip(d.get("reason"), 300) or None, booked_by_role="doctor"))
    bad = save()
    return bad or (jsonify(message="Appointment booked"), 201)


@appointments_bp.post("/doctor/appointments/<int:aid>/approve")
@role_required("doctor")
def approve(aid):
    a = mine(aid)
    if not a or a.status != "pending" or a.start_at < utcnow():
        return jsonify(error="Appointment not found"), 404
    a.status = "approved"
    db.session.commit()
    return jsonify(message="Approved")


@appointments_bp.post("/doctor/appointments/<int:aid>/decline")
@role_required("doctor")
def decline(aid):
    a = mine(aid)
    if not a or a.status != "pending" or a.start_at < utcnow():
        return jsonify(error="Appointment not found"), 404
    a.status = "declined"
    a.doctor_note = clip((request.get_json(silent=True) or {}).get("note"), 300) or None
    db.session.commit()
    return jsonify(message="Declined")


@appointments_bp.post("/doctor/appointments/<int:aid>/propose")
@role_required("doctor")
def propose(aid):
    a = mine(aid)
    if not a or a.status != "pending" or a.start_at < utcnow():
        return jsonify(error="Appointment not found"), 404
    d = request.get_json(silent=True) or {}
    when = parse_when(d)
    if not when:
        return jsonify(error="Choose a date and time"), 400
    if when == a.start_at.astimezone(tz()):
        return jsonify(error="That is the time the patient asked for. Approve it instead."), 400
    err = slot_error(a.doctor_id, when)
    if err:
        return jsonify(error=err), 400
    if patient_busy(a.patient_id, when):
        return jsonify(error="The patient already has an appointment at that time"), 409
    a.original_start_at, a.start_at, a.status = a.start_at, when, "proposed"
    a.doctor_note = clip(d.get("note"), 300) or None
    bad = save()
    return bad or jsonify(message="New time sent to the patient")


@appointments_bp.post("/doctor/appointments/<int:aid>/complete")
@role_required("doctor")
def complete(aid):
    a = mine(aid)
    if not a or a.status != "approved" or a.start_at > utcnow():
        return jsonify(error="Only a past, confirmed appointment can be completed"), 404
    a.status = "completed"
    db.session.commit()
    return jsonify(message="Completed")


# ---------- Doctor schedule and time off ----------

@appointments_bp.get("/doctor/schedule")
@role_required("doctor")
def get_schedule():
    did = current_doctor().id
    sched = schedule_for(did)
    off = (TimeOff.query.filter(TimeOff.doctor_id == did, TimeOff.day >= datetime.now(tz()).date())
           .order_by(TimeOff.day).all())
    return jsonify(
        days=[{"weekday": wd, "enabled": e, "start": s.strftime("%H:%M"), "end": en.strftime("%H:%M")}
              for wd, (e, s, en) in sched.items()],
        time_off=[{"id": t.id, "day": t.day.isoformat(), "note": t.note} for t in off])


@appointments_bp.put("/doctor/schedule")
@role_required("doctor")
def save_schedule():
    did = current_doctor().id
    days = (request.get_json(silent=True) or {}).get("days")
    if not isinstance(days, list) or len(days) != 7:
        return jsonify(error="Send all 7 days"), 400
    parsed, seen = [], set()
    try:
        for x in days:
            wd = int(x["weekday"])
            if wd not in range(7) or wd in seen or not isinstance(x["enabled"], bool):
                raise ValueError
            seen.add(wd)
            start, end = parse_half_hour(x["start"]), parse_half_hour(x["end"])
            if start >= end or end > LAST_END:
                raise ValueError
            parsed.append((wd, x["enabled"], start, end))
    except (KeyError, TypeError, ValueError):
        return jsonify(error="Each day needs a start before its end, in 30-minute steps, ending by 11:30 PM"), 400

    existing = {r.weekday: r for r in DoctorSchedule.query.filter_by(doctor_id=did)}
    for wd, enabled, start, end in parsed:
        row = existing.get(wd) or DoctorSchedule(doctor_id=did, weekday=wd)
        row.enabled, row.start_time, row.end_time = enabled, start, end
        db.session.add(row)
    db.session.commit()
    return jsonify(message="Schedule saved. Appointments already booked are not changed.")


@appointments_bp.post("/doctor/time-off")
@role_required("doctor")
def add_time_off():
    did = current_doctor().id
    d = request.get_json(silent=True) or {}
    try:
        day = date.fromisoformat(d.get("day"))
    except (TypeError, ValueError):
        return jsonify(error="Choose a date"), 400
    today = datetime.now(tz()).date()
    if day < today or day > today + timedelta(days=365):
        return jsonify(error="Choose a date within the next year"), 400
    if TimeOff.query.filter_by(doctor_id=did, day=day).first():
        return jsonify(error="That day is already blocked"), 409
    db.session.add(TimeOff(doctor_id=did, day=day, note=clip(d.get("note"), 150) or None))
    db.session.commit()
    clashes = Appointment.query.filter(
        Appointment.doctor_id == did, Appointment.status.in_(ACTIVE),
        Appointment.start_at >= local_dt(day, time(0, 0)),
        Appointment.start_at < local_dt(day, time(0, 0)) + timedelta(days=1)).count()
    return jsonify(message="Day blocked", clashes=clashes), 201


@appointments_bp.delete("/doctor/time-off/<int:tid>")
@role_required("doctor")
def remove_time_off(tid):
    row = db.session.get(TimeOff, tid)
    if not row or row.doctor_id != current_doctor().id:
        return jsonify(error="Not found"), 404
    db.session.delete(row)
    db.session.commit()
    return jsonify(message="Removed")


# ---------- Reminder banner (both roles) ----------

@appointments_bp.get("/appointments/soon")
@jwt_required()
def soon():
    role = get_jwt().get("role")
    now = utcnow()
    if role == "patient":
        me, col = current_patient(), Appointment.patient_id
    elif role == "doctor":
        me, col = current_doctor(), Appointment.doctor_id
    else:
        return jsonify(next=None, pending=0)
    nxt = (Appointment.query.filter(col == me.id, Appointment.status == "approved",
                                    Appointment.start_at > now, Appointment.start_at <= now + timedelta(hours=24))
           .order_by(Appointment.start_at).first())
    pending = 0
    if role == "doctor":
        pending = Appointment.query.filter(Appointment.doctor_id == me.id, Appointment.status == "pending",
                                           Appointment.start_at > now).count()
    return jsonify(next=appt_dict(nxt, role) if nxt else None, pending=pending)