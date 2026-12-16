from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo
from flask import Blueprint, request, jsonify, current_app, g
from flask_jwt_extended import jwt_required, get_jwt
from sqlalchemy import and_, or_
from sqlalchemy.exc import IntegrityError
from ..extensions import db
from ..models import (Appointment, DoctorSchedule, TimeOff, Episode, Doctor, Hospital, HospitalMember,
                      DoctorBlock, BlockOverride, Patient, CareRelationship, Notification, utcnow)
from ..notify import notify, deliver_pending
from ..security import role_required, current_patient, current_doctor, doctor_can_access, json_body

appointments_bp = Blueprint("appointments", __name__)

SLOT = timedelta(minutes=30)
ACTIVE = ("pending", "proposed", "approved")
MIN_NOTICE = timedelta(hours=3)          # patient requests and proposed times
DOCTOR_NOTICE = timedelta(hours=24)      # doctor-booked, unless urgent
NOTICE_CHOICES = {0, 3, 24}
MAX_AHEAD = timedelta(days=60)
LATE_CANCEL = timedelta(hours=2)
RELEASE_WINDOW = timedelta(hours=2)
RELEASE_TEXT = "Not confirmed by both sides 2 hours before the start, so the time was released."
TRAVEL_GAP = timedelta(hours=1)          # between blocks at different locations
BLOCK_CANCEL_NOTICE = timedelta(hours=2)
MAX_LOCATIONS = 3
DEFAULT_DAYS = {0, 1, 2, 3, 4}                      # Monday to Friday
DEFAULT_START, DEFAULT_END = time(9, 0), time(17, 30)
LAST_END = time(23, 30)
MAX_OPEN_WITH_DOCTOR = 3
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def doctor_closing(did):
    d = db.session.get(Doctor, did)
    return bool(d and d.user.deletion_requested_at)

# ---------- helpers ----------

def zone(hid):
    """The time zone of a hospital. No hospital means the clinic default from .env."""
    cache = g.setdefault("_zones", {})
    if hid not in cache:
        name = None
        if hid:
            h = db.session.get(Hospital, hid)
            name = h.timezone if h else None
        try:
            cache[hid] = ZoneInfo(name or current_app.config["APP_TZ"])
        except Exception:
            cache[hid] = ZoneInfo(current_app.config["APP_TZ"])
    return cache[hid]


def clip(value, n):
    return (value or "").strip()[:n]

def local_text(dt, hid):
    return dt.astimezone(zone(hid)).strftime("%a %b %d, %-I:%M %p")


def when_text(a):
    return local_text(a.start_at, a.hospital_id)


def tell(a, who, title, extra=None):
    """Notify the 'patient' or the 'doctor' of an existing appointment. Bodies hold no free text."""
    with db.session.no_autoflush:
        if who == "patient":
            uid, other = a.patient.user_id, f"Dr. {a.doctor.user.full_name}"
        else:
            uid, other = a.doctor.user_id, a.patient.user.full_name
        body = f"{when_text(a)} with {other}." + (f" {extra}" if extra else "")
        notify(uid, "appointment", title, body, f"/{who}/appointments")

def local_dt(day, t, z):
    return datetime.combine(day, t, tzinfo=z)


def parse_when(d, z):
    """{'date': 'YYYY-MM-DD', 'time': 'HH:MM'} in the hospital's time -> aware datetime, or None."""
    try:
        return local_dt(date.fromisoformat(d.get("date")), time.fromisoformat(d.get("time")), z)
    except (TypeError, ValueError):
        return None


def parse_half_hour(raw):
    t = time.fromisoformat(raw)                      # raises ValueError / TypeError if bad
    if t.minute not in (0, 30) or t.second:
        raise ValueError
    return t


def to_hid(raw):
    """-> (hospital id or None, ok)"""
    if raw in (None, "", "null"):
        return None, True
    try:
        return int(raw), True
    except (TypeError, ValueError):
        return None, False


def hospital_name(hid):
    h = db.session.get(Hospital, hid) if hid else None
    return h.name if h else None


def approved_hospital_ids(did):
    return [m.hospital_id for m in HospitalMember.query.filter_by(doctor_id=did, status="approved")]


def single_hospital(did):
    """A doctor who belongs to exactly one hospital works there. Otherwise there is no fixed location."""
    ids = approved_hospital_ids(did)
    return ids[0] if len(ids) == 1 else None


def visible_locations(did):
    """Locations patients may see: the hospital allows it AND the doctor lists it."""
    rows = (HospitalMember.query.join(Hospital, Hospital.id == HospitalMember.hospital_id)
            .filter(HospitalMember.doctor_id == did, HospitalMember.status == "approved",
                    HospitalMember.listed.is_(True), Hospital.patient_visible.is_(True)).all())
    return [m.hospital_id for m in rows]


def resolve_location(did, raw):
    """Which location a PATIENT is booking at. -> (hospital id or None, error response)."""
    doctor = db.session.get(Doctor, did)
    if not doctor.multi_location:
        return single_hospital(did), None
    vis = visible_locations(did)
    if raw in (None, ""):
        if len(vis) == 1:
            return vis[0], None
        if not vis:
            return None, (jsonify(error="This doctor is not taking bookings right now"), 404)
        return None, (jsonify(error="Choose a location"), 400)
    try:
        hid = int(raw)
    except (TypeError, ValueError):
        return None, (jsonify(error="Choose a location"), 400)
    if hid not in vis:
        return None, (jsonify(error="That location is not available"), 404)
    return hid, None


def doctor_hid(doctor, d):
    """Which location a DOCTOR is booking at. -> (hospital id or None, ok)"""
    if "hospital_id" in d:
        return to_hid(d["hospital_id"])
    if doctor.multi_location:
        return None, False
    return single_hospital(doctor.id), True


def notice_arg():
    """Minimum notice chosen by the caller (hours). Only 0, 3 and 24 are accepted."""
    try:
        hours = int(request.args.get("notice", 3))
    except ValueError:
        hours = 3
    return timedelta(hours=hours) if hours in NOTICE_CHOICES else MIN_NOTICE


def release_unsettled():
    """Anything both sides have not agreed to by 2 hours before the start is released,
    so the time can go to a walk-in or a last-minute booking."""
    now = utcnow()
    rows = (Appointment.query
            .filter(Appointment.start_at > now, Appointment.start_at <= now + RELEASE_WINDOW,
                    or_(Appointment.status.in_(("pending", "proposed")),
                        and_(Appointment.status == "approved", Appointment.acknowledged_at.is_(None))))
            .all())
    for a in rows:
        a.status, a.cancelled_by, a.cancel_reason = "cancelled", "system", RELEASE_TEXT
        a.reschedule_requested_at = None
        tell(a, "patient", "Appointment time released", "It was not confirmed by both sides in time.")
        tell(a, "doctor", "Appointment time released", "It was not confirmed by both sides in time.")
    if rows:
        db.session.commit()
        deliver_pending()


def create_reminders():
    """One reminder per person for every confirmed appointment in the next 24 hours.
    Returns how many were created. The caller commits."""
    now, made = utcnow(), 0
    rows = (Appointment.query.filter(Appointment.status == "approved", Appointment.start_at > now,
                                     Appointment.start_at <= now + timedelta(hours=24)).all())
    for a in rows:
        key = f"rem:{a.id}:{int(a.start_at.timestamp())}"      # a moved appointment gets a new reminder
        for uid, other, link in ((a.patient.user_id, f"Dr. {a.doctor.user.full_name}", "/patient/appointments"),
                                 (a.doctor.user_id, a.patient.user.full_name, "/doctor/appointments")):
            if Notification.query.filter_by(user_id=uid, ref=key).first():
                continue
            notify(uid, "reminder", "Appointment reminder", f"{when_text(a)} with {other}.", link, ref=key)
            made += 1

    return made


def schedule_for(did):
    rows = {r.weekday: r for r in DoctorSchedule.query.filter_by(doctor_id=did)}
    out = {}
    for wd in range(7):
        r = rows.get(wd)
        out[wd] = ((r.enabled, r.start_time, r.end_time) if r
                   else (wd in DEFAULT_DAYS, DEFAULT_START, DEFAULT_END))
    return out


def blocks_on(did, weekday, day=None):
    """Working blocks for a weekday as (hospital_id, start, end), minus blocks cancelled on `day`."""
    doctor = db.session.get(Doctor, did)
    if doctor.multi_location:
        rows = DoctorBlock.query.filter_by(doctor_id=did, weekday=weekday).order_by(DoctorBlock.start_time).all()
        out = [(r.hospital_id, r.start_time, r.end_time) for r in rows]
    else:
        enabled, start, end = schedule_for(did)[weekday]
        out = [(single_hospital(did), start, end)] if enabled else []
    if day and out:
        gone = {o.hospital_id for o in BlockOverride.query.filter_by(doctor_id=did, day=day)}
        out = [b for b in out if b[0] not in gone]
    return out


def slot_error(did, when, hid, exclude_id=None, notice=MIN_NOTICE):
    """None when the doctor can take this slot at this location, otherwise a message."""
    if when.second or when.microsecond or when.minute not in (0, 30):
        return "Times are in 30-minute steps"
    now = utcnow()
    if when < now + notice:
        hrs = int(notice.total_seconds() // 3600)
        return (f"Choose a time at least {hrs} hour{'s' if hrs != 1 else ''} from now"
                if hrs else "Choose a time in the future")
    if when > now + MAX_AHEAD:
        return "You can book up to 60 days ahead"
    day = when.date()
    if TimeOff.query.filter_by(doctor_id=did, day=day).first():
        return "The doctor is off on this day"
    every = blocks_on(did, when.weekday(), day)
    if not every:
        return "The doctor does not work on this day"
    here = [b for b in every if b[0] == hid]
    if not here:
        return "The doctor does not work at this location on this day"
    z = zone(hid)
    if not any(when >= local_dt(day, s, z) and when + SLOT <= local_dt(day, e, z) for _, s, e in here):
        return "That time is outside the doctor's working hours"
    taken = Appointment.query.filter(Appointment.doctor_id == did, Appointment.start_at == when,
                                     Appointment.status.in_(ACTIVE))
    if exclude_id:
        taken = taken.filter(Appointment.id != exclude_id)
    if taken.first():
        return "That time is already taken"
    return None


def slots_for(did, day, notice, names, hid, all_locations):
    if TimeOff.query.filter_by(doctor_id=did, day=day).first():
        return [], "The doctor is off on this day"
    blocks = blocks_on(did, day.weekday(), day)
    if not all_locations:
        blocks = [b for b in blocks if b[0] == hid]
    if not blocks:
        return [], "The doctor does not work on this day"
    booked = {}
    if names:   # the doctor sees who is booked at each time
        lo = min(local_dt(day, s, zone(h)) for h, s, _ in blocks)
        hi = max(local_dt(day, e, zone(h)) for h, _, e in blocks)
        rows = Appointment.query.filter(Appointment.doctor_id == did, Appointment.status.in_(ACTIVE),
                                        Appointment.start_at >= lo, Appointment.start_at < hi).all()
        booked = {int(a.start_at.timestamp()): a.patient.user.full_name for a in rows}
    out = []
    for h, start, end in sorted(blocks, key=lambda b: local_dt(day, b[1], zone(b[0]))):
        z = zone(h)
        cur, stop = local_dt(day, start, z), local_dt(day, end, z)
        while cur + SLOT <= stop:
            slot = {"time": cur.strftime("%H:%M"), "hospital_id": h,
                    "available": slot_error(did, cur, h, notice=notice) is None}
            if all_locations:
                slot["hospital_name"] = hospital_name(h)
            if names and int(cur.timestamp()) in booked:
                slot["booked_by"] = booked[int(cur.timestamp())]
            out.append(slot)
            cur += SLOT
    return out, None


def slots_response(did, hid, notice=MIN_NOTICE, names=False, all_locations=False):
    release_unsettled()
    try:
        day = date.fromisoformat(request.args.get("date"))
    except (TypeError, ValueError):
        return jsonify(error="Choose a date"), 400
    slots, message = slots_for(did, day, notice, names, hid, all_locations)
    return jsonify(date=day.isoformat(), message=message, slots=slots,
                   hospital_name=hospital_name(hid), hospital_id=hid)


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
    z = zone(a.hospital_id)
    local = a.start_at.astimezone(z)
    status = a.status
    if status in ("pending", "proposed") and a.start_at < utcnow():
        status = "expired"
    out = {
        "id": a.id, "status": status, "start_at": a.start_at.isoformat(),
        "date": local.date().isoformat(), "time": local.strftime("%H:%M"),
        "end_time": (local + SLOT).strftime("%H:%M"),
        "reason": a.reason, "doctor_note": a.doctor_note, "cancel_reason": a.cancel_reason,
        "cancelled_by": a.cancelled_by, "booked_by_role": a.booked_by_role, "late_cancel": a.late_cancel,
        "emergency_cancel": a.emergency_cancel,
        "booked_by_name": a.booked_by_name,
        "acknowledged": a.acknowledged_at is not None, "urgent": a.urgent,
        "reschedule_requested": a.reschedule_requested_at is not None,
        "reschedule_note": a.reschedule_note,
        "episode_title": a.episode.title if a.episode else None,
        "hospital": ({"id": a.hospital.id, "name": a.hospital.name, "timezone": a.hospital.timezone}
                     if a.hospital else None),
        "original": ({"date": a.original_start_at.astimezone(z).date().isoformat(),
                      "time": a.original_start_at.astimezone(z).strftime("%H:%M")}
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
    if doctor_closing(did):
        return jsonify(error="This doctor is not taking bookings right now"), 404
    hid, err = resolve_location(did, request.args.get("hospital_id"))
    if err:
        return err
    return slots_response(did, hid)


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
    release_unsettled()
    rows = (Appointment.query.filter_by(patient_id=current_patient().id)
            .order_by(Appointment.start_at.desc()).limit(200).all())
    return jsonify([appt_dict(a, "patient") for a in rows])


@appointments_bp.post("/appointments")
@role_required("patient")
def book():
    p = current_patient()
    d = json_body()
    try:
        did = int(d.get("doctor_id"))
    except (TypeError, ValueError):
        return jsonify(error="Choose a doctor"), 400
    if not doctor_can_access(did, p.id):
        return jsonify(error="You can only book doctors on your care team"), 400
    
    if doctor_closing(did):
        return jsonify(error="This doctor is not taking bookings right now"), 404

    hid, err = resolve_location(did, d.get("hospital_id"))
    if err:
        return err
    when = parse_when(d, zone(hid))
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
    msg = slot_error(did, when, hid)
    if msg:
        return jsonify(error=msg), 400
    if patient_busy(p.id, when):
        return jsonify(error="You already have an appointment at that time"), 409


    notify(db.session.get(Doctor, did).user_id, "appointment", "New appointment request",
               f"{p.user.full_name} asked for {local_text(when, hid)}.", "/doctor/appointments")


    db.session.add(Appointment(patient_id=p.id, doctor_id=did, hospital_id=hid, start_at=when, reason=reason,
                               episode_id=ep.id if ep else None, booked_by_role="patient",
                               acknowledged_at=utcnow()))
    bad = save()

    return bad or (jsonify(message="Request sent. The doctor will confirm."), 201)



@appointments_bp.post("/appointments/<int:aid>/respond")
@role_required("patient")
def respond(aid):
    """Accept or decline a new time proposed by the doctor."""
    release_unsettled()
    a = db.session.get(Appointment, aid)
    if not a or a.patient_id != current_patient().id or a.status != "proposed" or a.start_at < utcnow():
        return jsonify(error="Appointment not found"), 404
    action = (json_body()).get("action")
    if action == "accept":
        a.status, a.acknowledged_at = "approved", utcnow()
    elif action == "decline":
        a.status, a.cancelled_by, a.cancel_reason = "cancelled", "patient", "Declined the proposed time"
    else:
        return jsonify(error="Choose accept or decline"), 400

    tell(a, "doctor", "Proposed time accepted" if action == "accept" else "Proposed time declined")

    db.session.commit()
    return jsonify(message="Updated")


@appointments_bp.post("/appointments/<int:aid>/acknowledge")
@role_required("patient")
def acknowledge(aid):
    release_unsettled()
    a = db.session.get(Appointment, aid)
    if (not a or a.patient_id != current_patient().id or a.status != "approved"
            or a.acknowledged_at or a.start_at <= utcnow()):
        return jsonify(error="Appointment not found"), 404
    a.acknowledged_at = utcnow()
    db.session.commit()
    return jsonify(message="Acknowledged")


@appointments_bp.post("/appointments/<int:aid>/reschedule")
@role_required("patient")
def request_reschedule(aid):
    """'I can't make it': the slot stays held while the doctor finds a new time."""
    release_unsettled()
    a = db.session.get(Appointment, aid)
    if (not a or a.patient_id != current_patient().id or a.status != "approved"
            or a.start_at <= utcnow() or a.reschedule_requested_at):
        return jsonify(error="Appointment not found"), 404
    a.reschedule_requested_at = utcnow()
    a.reschedule_note = clip((json_body()).get("note"), 300) or None
    if not a.acknowledged_at:   # they have seen it, so it must not be released while the doctor answers
        a.acknowledged_at = utcnow()

    tell(a, "doctor", "Patient asked to reschedule", "Open it to choose a new time.")

    db.session.commit()
    return jsonify(message="Request sent")


# ---------- Cancel (either side) ----------

@appointments_bp.post("/appointments/<int:aid>/cancel")
@jwt_required()
def cancel(aid):
    role = get_jwt().get("role")
    a = db.session.get(Appointment, aid)
    if role == "patient":
        me = current_patient()
        mine_ = a and me and a.patient_id == me.id
    elif role == "doctor":
        me = current_doctor()
        mine_ = a and me and a.doctor_id == me.id
    else:
        mine_ = False
    if not mine_ or a.status not in ACTIVE or a.start_at <= utcnow():
        return jsonify(error="Appointment not found"), 404
    a.late_cancel = a.status == "approved" and a.start_at - utcnow() < LATE_CANCEL
    a.status, a.cancelled_by = "cancelled", role
    a.cancel_reason = clip((json_body()).get("reason"), 300) or None
    a.reschedule_requested_at = None
    tell(a, "doctor" if role == "patient" else "patient", "Appointment cancelled")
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
    return slots_response(current_doctor().id, None, notice_arg(), names=True, all_locations=True)


@appointments_bp.get("/doctor/appointments")
@role_required("doctor")
def doctor_list():
    release_unsettled()
    did = current_doctor().id
    rows = (Appointment.query.filter_by(doctor_id=did)
    .order_by(Appointment.start_at.desc()).limit(200).all())
    connected = {r.patient_id for r in CareRelationship.query.filter_by(doctor_id=did, status="accepted")}
    out = []
    for a in rows:
        item = appt_dict(a, "doctor")
    if a.patient_id not in connected:
        item["patient"]["phone"] = None
    out.append(item)
    return jsonify(out)


@appointments_bp.post("/doctor/appointments")
@role_required("doctor")
def doctor_book():
    doctor = current_doctor()
    d = json_body()
    try:
        pid = int(d.get("patient_id"))
    except (TypeError, ValueError):
        return jsonify(error="Choose a patient"), 400
    if not doctor_can_access(doctor.id, pid):
        return jsonify(error="Patient not found"), 404
    hid, ok = doctor_hid(doctor, d)
    if not ok:
        return jsonify(error="Choose a time slot (its location is missing)"), 400
    when = parse_when(d, zone(hid))
    if not when:
        return jsonify(error="Choose a date and time"), 400
    urgent = d.get("urgent") is True
    msg = slot_error(doctor.id, when, hid, notice=timedelta(0) if urgent else DOCTOR_NOTICE)
    if msg:
        return jsonify(error=msg), 400
    if patient_busy(pid, when):
        return jsonify(error="The patient already has an appointment at that time"), 409

    notify(db.session.get(Patient, pid).user_id, "appointment",
           "An urgent appointment was booked for you" if urgent else "Please acknowledge your appointment",
           f"Dr. {doctor.user.full_name} booked {local_text(when, hid)}.", "/patient/appointments")

    db.session.add(Appointment(
        patient_id=pid, doctor_id=doctor.id, hospital_id=hid, start_at=when, status="approved",
        reason=clip(d.get("reason"), 300) or None, booked_by_role="doctor", urgent=urgent,
        acknowledged_at=utcnow() if urgent else None))   # urgent means the patient already agreed
    bad = save()
    return bad or (jsonify(message="Appointment booked"), 201)


@appointments_bp.post("/doctor/appointments/<int:aid>/approve")
@role_required("doctor")
def approve(aid):
    release_unsettled()
    a = mine(aid)
    if not a or a.status != "pending" or a.start_at < utcnow():
        return jsonify(error="Appointment not found"), 404
    a.status = "approved"

    tell(a, "patient", "Appointment confirmed")
    db.session.commit()
    return jsonify(message="Approved")


@appointments_bp.post("/doctor/appointments/<int:aid>/decline")
@role_required("doctor")
def decline(aid):
    release_unsettled()
    a = mine(aid)
    if not a or a.status != "pending" or a.start_at < utcnow():
        return jsonify(error="Appointment not found"), 404
    a.status = "declined"
    a.doctor_note = clip((json_body()).get("note"), 300) or None
    tell(a, "patient", "Appointment declined")
    db.session.commit()
    return jsonify(message="Declined")


@appointments_bp.post("/doctor/appointments/<int:aid>/propose")
@role_required("doctor")
def propose(aid):
    """Offer a new time: for a pending request, or for a confirmed one the patient can't attend."""
    release_unsettled()
    a = mine(aid)
    if not (a and a.start_at > utcnow()
            and (a.status == "pending" or (a.status == "approved" and a.reschedule_requested_at))):
        return jsonify(error="Appointment not found"), 404
    d = json_body()
    hid, ok = doctor_hid(current_doctor(), d)
    if not ok:
        return jsonify(error="Choose a time slot (its location is missing)"), 400
    when = parse_when(d, zone(hid))
    if not when:
        return jsonify(error="Choose a date and time"), 400
    if when == a.start_at:
        return jsonify(error="That is the current time. Choose a different one."), 400
    msg = slot_error(a.doctor_id, when, hid)
    if msg:
        return jsonify(error=msg), 400
    if patient_busy(a.patient_id, when):
        return jsonify(error="The patient already has an appointment at that time"), 409
    a.original_start_at, a.start_at, a.status, a.hospital_id = a.start_at, when, "proposed", hid
    a.reschedule_requested_at = a.reschedule_note = None
    a.doctor_note = clip(d.get("note"), 300) or None
    tell(a, "patient", "A new time was proposed", "Please accept or decline it.")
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


# ---------- Doctor weekly hours and time off ----------

@appointments_bp.get("/doctor/schedule")
@role_required("doctor")
def get_schedule():
    did = current_doctor().id
    sched = schedule_for(did)
    off = (TimeOff.query.filter(TimeOff.doctor_id == did, TimeOff.day >= datetime.now(zone(None)).date())
           .order_by(TimeOff.day).all())
    return jsonify(
        days=[{"weekday": wd, "enabled": e, "start": s.strftime("%H:%M"), "end": en.strftime("%H:%M")}
              for wd, (e, s, en) in sched.items()],
        time_off=[{"id": t.id, "day": t.day.isoformat(), "note": t.note} for t in off])


@appointments_bp.put("/doctor/schedule")
@role_required("doctor")
def save_schedule():
    doctor = current_doctor()
    if doctor.multi_location:
        return jsonify(error="You are using location blocks. Turn them off to edit weekly hours."), 409
    days = (json_body()).get("days")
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

    existing = {r.weekday: r for r in DoctorSchedule.query.filter_by(doctor_id=doctor.id)}
    for wd, enabled, start, end in parsed:
        row = existing.get(wd) or DoctorSchedule(doctor_id=doctor.id, weekday=wd)
        row.enabled, row.start_time, row.end_time = enabled, start, end
        db.session.add(row)
    db.session.commit()
    return jsonify(message="Schedule saved. Appointments already booked are not changed.")


@appointments_bp.post("/doctor/time-off")
@role_required("doctor")
def add_time_off():
    did = current_doctor().id
    d = json_body()
    try:
        day = date.fromisoformat(d.get("day"))
    except (TypeError, ValueError):
        return jsonify(error="Choose a date"), 400
    today = datetime.now(zone(None)).date()
    if day < today or day > today + timedelta(days=365):
        return jsonify(error="Choose a date within the next year"), 400
    if TimeOff.query.filter_by(doctor_id=did, day=day).first():
        return jsonify(error="That day is already blocked"), 409
    db.session.add(TimeOff(doctor_id=did, day=day, note=clip(d.get("note"), 150) or None))
    db.session.commit()
    midnight = local_dt(day, time(0, 0), zone(None))
    clashes = Appointment.query.filter(
        Appointment.doctor_id == did, Appointment.status.in_(ACTIVE),
        Appointment.start_at >= midnight, Appointment.start_at < midnight + timedelta(days=1)).count()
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


# ---------- Doctor location blocks (opt-in) ----------

@appointments_bp.get("/doctor/blocks")
@role_required("doctor")
def get_blocks():
    doctor = current_doctor()
    hospitals = [{"id": m.hospital.id, "name": m.hospital.name, "timezone": m.hospital.timezone}
                 for m in HospitalMember.query.filter_by(doctor_id=doctor.id, status="approved").all()]
    if doctor.multi_location:
        rows = DoctorBlock.query.filter_by(doctor_id=doctor.id).order_by(DoctorBlock.weekday, DoctorBlock.start_time).all()
        blocks = [{"weekday": r.weekday, "hospital_id": r.hospital_id,
                   "start": r.start_time.strftime("%H:%M"), "end": r.end_time.strftime("%H:%M")} for r in rows]
    else:   # a starting point built from the weekly hours, not saved until the doctor saves
        where = single_hospital(doctor.id)
        blocks = [{"weekday": wd, "hospital_id": where, "start": s.strftime("%H:%M"), "end": en.strftime("%H:%M")}
                  for wd, (e, s, en) in schedule_for(doctor.id).items() if e]
    return jsonify(multi_location=doctor.multi_location, blocks=blocks, hospitals=hospitals,
                   max_locations=MAX_LOCATIONS, gap_minutes=int(TRAVEL_GAP.total_seconds() // 60))


@appointments_bp.put("/doctor/blocks")
@role_required("doctor")
def save_blocks():
    doctor = current_doctor()
    raw = (json_body()).get("blocks")
    approved = approved_hospital_ids(doctor.id)
    if not approved:
        return jsonify(error="Join a hospital or create your clinic first"), 400
    if not isinstance(raw, list) or not 1 <= len(raw) <= 40:
        return jsonify(error="Add at least one block"), 400
    parsed = []
    try:
        for x in raw:
            wd, hid = int(x["weekday"]), int(x["hospital_id"])
            if wd not in range(7) or hid not in approved:
                raise ValueError
            start, end = parse_half_hour(x["start"]), parse_half_hour(x["end"])
            if start >= end or end > LAST_END:
                raise ValueError
            parsed.append((wd, hid, start, end))
    except (KeyError, TypeError, ValueError):
        return jsonify(error="Each block needs a day, one of your hospitals, and a start before its end "
                             "in 30-minute steps, ending by 11:30 PM"), 400
    if len({p[1] for p in parsed}) > MAX_LOCATIONS:
        return jsonify(error=f"You can work at up to {MAX_LOCATIONS} locations"), 400

    ref = date(2026, 1, 7)   # a plain winter day, only used to compare times of day across time zones
    for wd in range(7):
        day_blocks = sorted((p for p in parsed if p[0] == wd), key=lambda p: local_dt(ref, p[2], zone(p[1])))
        for prev, nxt in zip(day_blocks, day_blocks[1:]):
            need = timedelta(0) if prev[1] == nxt[1] else TRAVEL_GAP
            if local_dt(ref, nxt[2], zone(nxt[1])) < local_dt(ref, prev[3], zone(prev[1])) + need:
                kind = "overlap" if need == timedelta(0) else "need a 1-hour gap between different locations"
                return jsonify(error=f"{DAY_NAMES[wd]}: blocks {kind}"), 400

    DoctorBlock.query.filter_by(doctor_id=doctor.id).delete()
    for wd, hid, start, end in parsed:
        db.session.add(DoctorBlock(doctor_id=doctor.id, hospital_id=hid, weekday=wd, start_time=start, end_time=end))
    doctor.multi_location = True
    db.session.commit()
    return jsonify(message="Locations saved. Appointments already booked are not changed.")


@appointments_bp.delete("/doctor/blocks")
@role_required("doctor")
def turn_off_blocks():
    doctor = current_doctor()
    DoctorBlock.query.filter_by(doctor_id=doctor.id).delete()
    doctor.multi_location = False
    db.session.commit()
    return jsonify(message="Back to simple weekly hours")


@appointments_bp.post("/doctor/blocks/cancel")
@role_required("doctor")
def cancel_block():
    """Cancel one working block on one date, and every appointment in it."""
    doctor = current_doctor()
    d = json_body()
    try:
        day = date.fromisoformat(d.get("date"))
    except (TypeError, ValueError):
        return jsonify(error="Choose a date"), 400
    hid, ok = to_hid(d.get("hospital_id"))
    if not ok:
        return jsonify(error="Choose a location"), 400
    match = [b for b in blocks_on(doctor.id, day.weekday(), day) if b[0] == hid]
    if not match:
        return jsonify(error="No working session there on that day (it may already be cancelled)"), 404

    z, now = zone(hid), utcnow()
    start = min(local_dt(day, b[1], z) for b in match)
    end = max(local_dt(day, b[2], z) for b in match)
    emergency = d.get("emergency") is True
    if end <= now:
        return jsonify(error="That session has already finished"), 400
    if not emergency and start - now < BLOCK_CANCEL_NOTICE:
        return jsonify(error="Cancel at least 2 hours before the session starts. If you are stuck in an "
                             "emergency, tick 'Emergency, unable to attend'."), 400

    reason = "Emergency, unable to attend" if emergency else (
        clip(d.get("reason"), 300) or "The doctor cancelled this session")
    db.session.add(BlockOverride(doctor_id=doctor.id, day=day, hospital_id=hid, emergency=emergency, note=reason))
    where = Appointment.hospital_id == hid if hid else Appointment.hospital_id.is_(None)
    rows = (Appointment.query.filter(Appointment.doctor_id == doctor.id, Appointment.status.in_(ACTIVE),
                                     Appointment.start_at > now, Appointment.start_at >= start,
                                     Appointment.start_at < end, where).all())
    for a in rows:
        a.status, a.cancelled_by, a.cancel_reason = "cancelled", "doctor", reason
        a.emergency_cancel, a.reschedule_requested_at = emergency, None
        tell(a, "patient", "Your appointment was cancelled", "The doctor's session was cancelled.")
    db.session.commit()
    return jsonify(message=f"Session cancelled. {len(rows)} appointment(s) were cancelled.", cancelled=len(rows))


# ---------- Reminder banner (both roles) ----------

@appointments_bp.get("/appointments/soon")
@jwt_required()
def soon():
    release_unsettled()
    role = get_jwt().get("role")
    now = utcnow()
    if role == "patient":
        me, col = current_patient(), Appointment.patient_id
    elif role == "doctor":
        me, col = current_doctor(), Appointment.doctor_id
    else:
        return jsonify(next=None, pending=0, to_acknowledge=0)
    nxt = (Appointment.query.filter(col == me.id, Appointment.status == "approved",
                                    Appointment.start_at > now, Appointment.start_at <= now + timedelta(hours=24))
           .order_by(Appointment.start_at).first())
    pending = to_ack = 0
    if role == "doctor":
        pending = Appointment.query.filter(Appointment.doctor_id == me.id, Appointment.status == "pending",
                                           Appointment.start_at > now).count()
    else:
        to_ack = Appointment.query.filter(Appointment.patient_id == me.id, Appointment.status == "approved",
                                          Appointment.acknowledged_at.is_(None),
                                          Appointment.start_at > now).count()
    return jsonify(next=appt_dict(nxt, role) if nxt else None, pending=pending, to_acknowledge=to_ack)