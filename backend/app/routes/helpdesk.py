from datetime import date, datetime, time, timedelta
from flask import Blueprint, request, jsonify
from flask_jwt_extended import get_jwt_identity
from ..extensions import db
from ..models import (HospitalMember, Hospital, Staff, StaffLog, Appointment, TimeOff, User, Patient,
                      CareRelationship, WaitingEntry, Referral, utcnow)
from ..security import role_required, current_patient
from ..codes import pretty
from .appointments import (blocks_on, zone, local_dt, approved_hospital_ids, SLOT, slots_for, slot_error,
                           patient_busy, save, appt_dict, clip, parse_when, release_unsettled,
                           ACTIVE, MIN_NOTICE, LATE_CANCEL, tell)
from ..notify import notify, patient_uid, doctor_uid

helpdesk_bp = Blueprint("helpdesk", __name__)

LOOKUP_LIMIT = 30                      # lookups per staff member per hour
SEEN_WINDOW = timedelta(hours=24)
MAX_WAITING = 100


# ---------- helpers ----------

def staff_ctx():
    s = Staff.query.filter_by(user_id=int(get_jwt_identity())).first()
    if not s:
        return None, (jsonify(error="No help desk account found"), 403)
    return s, None


def admin_ctx():
    s, err = staff_ctx()
    if err:
        return None, err
    if not s.is_admin:
        return None, (jsonify(error="Only the help desk admin can do this"), 403)
    return s, None


def log(staff, action, doctor_id=None, patient_id=None, detail=None):
    db.session.add(StaffLog(staff_id=staff.id, hospital_id=staff.hospital_id, action=action,
                            doctor_id=doctor_id, patient_id=patient_id, detail=detail))


def hospital_dict(h):
    return {"id": h.id, "name": h.name, "code": pretty(h.code), "address": h.address, "city": h.city,
            "state": h.state, "phone": h.phone, "timezone": h.timezone,
            "patient_visible": h.patient_visible, "is_clinic": h.is_clinic}


def member_for(s, mid):
    m = db.session.get(HospitalMember, mid)
    return m if m and m.hospital_id == s.hospital_id and m.status == "approved" else None


def known_patient(s, pid):
    """Staff may only act on patients they looked up recently, or who already have a booking
    or waiting entry at this hospital."""
    if StaffLog.query.filter(StaffLog.hospital_id == s.hospital_id, StaffLog.patient_id == pid,
                             StaffLog.action == "lookup_patient",
                             StaffLog.created_at >= utcnow() - SEEN_WINDOW).first():
        return True
    if Appointment.query.filter_by(hospital_id=s.hospital_id, patient_id=pid).first():
        return True
    return WaitingEntry.query.filter_by(hospital_id=s.hospital_id, patient_id=pid).first() is not None


def patient_card(p):
    return {"patient_id": p.id, "name": p.user.full_name, "phone": p.user.phone, "email": p.user.email}


def int_or_none(raw):
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


# ---------- Hospital and doctors ----------

@helpdesk_bp.get("/helpdesk/me")
@role_required("helpdesk")
def me():
    s, err = staff_ctx()
    if err:
        return err
    return jsonify(name=s.user.full_name, is_admin=s.is_admin, hospital=hospital_dict(s.hospital))


@helpdesk_bp.put("/helpdesk/hospital")
@role_required("helpdesk")
def set_hospital():
    s, err = admin_ctx()
    if err:
        return err
    value = (request.get_json(silent=True) or {}).get("patient_visible")
    if not isinstance(value, bool):
        return jsonify(error="Invalid value"), 400
    s.hospital.patient_visible = value
    log(s, "set_patient_visible", detail="yes" if value else "no")
    db.session.commit()
    return jsonify(message="Saved")


@helpdesk_bp.put("/helpdesk/hospital/details")
@role_required("helpdesk")
def set_details():
    s, err = admin_ctx()
    if err:
        return err
    d = request.get_json(silent=True) or {}
    h = s.hospital
    h.address = clip(d.get("address"), 255) or None
    h.city = clip(d.get("city"), 80) or None
    h.state = clip(d.get("state"), 40) or None
    h.phone = clip(d.get("phone"), 30) or None
    log(s, "set_details")
    db.session.commit()
    return jsonify(message="Saved")


@helpdesk_bp.get("/helpdesk/doctors")
@role_required("helpdesk")
def doctors():
    s, err = staff_ctx()
    if err:
        return err
    rows = (HospitalMember.query
            .filter(HospitalMember.hospital_id == s.hospital_id,
                    HospitalMember.status.in_(("pending", "approved")))
            .order_by(HospitalMember.requested_at).all())

    def item(m):
        d, u = m.doctor, m.doctor.user
        out = {"id": m.id, "status": m.status, "listed": m.listed, "doctor_id": d.id,
               "requested_at": m.requested_at.isoformat() if m.requested_at else None,
               "name": u.full_name, "specialization": d.specialization,
               "years_of_experience": d.years_of_experience, "qualifications": d.qualifications,
               "phone": u.phone, "email": u.email}
        if s.is_admin:
            out["license_number"] = d.license_number
        return out

    return jsonify(pending=[item(m) for m in rows if m.status == "pending"],
                   approved=[item(m) for m in rows if m.status == "approved"])


@helpdesk_bp.post("/helpdesk/doctors/<int:mid>/respond")
@role_required("helpdesk")
def respond(mid):
    s, err = admin_ctx()
    if err:
        return err
    action = (request.get_json(silent=True) or {}).get("action")
    m = db.session.get(HospitalMember, mid)
    if not m or m.hospital_id != s.hospital_id:
        return jsonify(error="Not found"), 404

    if action in ("approve", "decline") and m.status == "pending":
        m.status = "approved" if action == "approve" else "declined"
    elif action == "remove" and m.status == "approved":
        if s.hospital.owner_doctor_id == m.doctor_id:
            return jsonify(error="The owner of a clinic cannot be removed"), 400
        m.status = "removed"
    else:
        return jsonify(error="That action is not possible right now"), 400
    if action in ("approve", "decline"):
        notify(m.doctor.user_id, "request", f"{s.hospital.name} {'approved' if action == 'approve' else 'declined'} your request",
               None, "/doctor/hospitals")
    m.responded_at = utcnow()
    log(s, f"doctor_{action}", doctor_id=m.doctor_id)
    db.session.commit()
    return jsonify(message="Done")


@helpdesk_bp.get("/helpdesk/doctors/<int:mid>/where")
@role_required("helpdesk")
def where(mid):
    """Where is the doctor now? Only the current place and whether they are free."""
    s, err = staff_ctx()
    if err:
        return err
    m = member_for(s, mid)
    if not m:
        return jsonify(error="Not found"), 404
    d, now = m.doctor, utcnow()

    found = None            # (hospital id, end of session, zone)
    for hid in set(approved_hospital_ids(d.id)) | {None}:
        z = zone(hid)
        day = now.astimezone(z).date()
        if TimeOff.query.filter_by(doctor_id=d.id, day=day).first():
            continue
        for bh, st, en in blocks_on(d.id, day.weekday(), day):
            if bh == hid and local_dt(day, st, z) <= now < local_dt(day, en, z):
                found = (bh, en, z)
                break
        if found:
            break

    busy = (Appointment.query
            .filter(Appointment.doctor_id == d.id, Appointment.status == "approved",
                    Appointment.start_at <= now, Appointment.start_at > now - SLOT).first() is not None)

    result = {"state": "off_shift", "location": None, "until": None, "free": None}
    if found:
        hid, end, z = found
        until = f"{end.strftime('%-I:%M %p')} ({z.key})"
        if hid == s.hospital_id:
            result = {"state": "here", "location": s.hospital.name, "until": until, "free": not busy}
        elif hid is None:
            result = {"state": "working", "location": None, "until": until, "free": not busy}
        elif d.share_location:
            result = {"state": "elsewhere", "location": db.session.get(Hospital, hid).name,
                      "until": until, "free": not busy}
        else:
            result = {"state": "hidden", "location": None, "until": None, "free": None}

    log(s, "where_is", doctor_id=d.id, detail=result["state"])
    db.session.commit()
    return jsonify(result)


# ---------- Patients (contact details only, never medical data) ----------

@helpdesk_bp.post("/helpdesk/patients/lookup")
@role_required("helpdesk")
def lookup():
    s, err = staff_ctx()
    if err:
        return err
    email = ((request.get_json(silent=True) or {}).get("email") or "").strip().lower()
    used = StaffLog.query.filter(StaffLog.staff_id == s.id,
                                 StaffLog.action.in_(("lookup_patient", "lookup_failed")),
                                 StaffLog.created_at >= utcnow() - timedelta(hours=1)).count()
    if used >= LOOKUP_LIMIT:
        return jsonify(error="Too many lookups this hour. Please try again later."), 429
    u = User.query.filter_by(email=email, role="patient").first() if email else None
    if not u or not u.patient:
        log(s, "lookup_failed")
        db.session.commit()
        return jsonify(error="No patient account has that exact email"), 404
    log(s, "lookup_patient", patient_id=u.patient.id)
    db.session.commit()
    return jsonify(patient_card(u.patient))


@helpdesk_bp.get("/helpdesk/patients")
@role_required("helpdesk")
def patients():
    s, err = staff_ctx()
    if err:
        return err
    hid, now = s.hospital_id, utcnow()
    ids = {r[0] for r in db.session.query(Appointment.patient_id).filter(Appointment.hospital_id == hid)}
    ids |= {r[0] for r in db.session.query(WaitingEntry.patient_id)
            .filter(WaitingEntry.hospital_id == hid, WaitingEntry.status == "waiting")}
    rows = Patient.query.filter(Patient.id.in_(ids)).all() if ids else []

    upcoming = {}
    for a in (Appointment.query.filter(Appointment.hospital_id == hid, Appointment.status.in_(ACTIVE),
                                       Appointment.start_at > now).order_by(Appointment.start_at)):
        upcoming.setdefault(a.patient_id, a)
    z = zone(hid)
    out = []
    for p in sorted(rows, key=lambda p: p.user.full_name.lower()):
        card = patient_card(p)
        a = upcoming.get(p.id)
        card["next"] = ({"when": a.start_at.astimezone(z).strftime("%b %d, %-I:%M %p"),
                         "doctor": a.doctor.user.full_name} if a else None)
        out.append(card)
    return jsonify(out)


# ---------- Booking ----------

@helpdesk_bp.get("/helpdesk/doctors/<int:mid>/slots")
@role_required("helpdesk")
def slots(mid):
    s, err = staff_ctx()
    if err:
        return err
    m = member_for(s, mid)
    if not m:
        return jsonify(error="Doctor not found"), 404
    release_unsettled()
    try:
        day = date.fromisoformat(request.args.get("date"))
    except (TypeError, ValueError):
        return jsonify(error="Choose a date"), 400
    notice = timedelta(0) if request.args.get("urgent") == "1" else MIN_NOTICE
    out, message = slots_for(m.doctor_id, day, notice, False, s.hospital_id, False)
    return jsonify(date=day.isoformat(), message=message, slots=out,
                   hospital_name=s.hospital.name, hospital_id=s.hospital_id)


@helpdesk_bp.post("/helpdesk/appointments")
@role_required("helpdesk")
def book():
    s, err = staff_ctx()
    if err:
        return err
    d = request.get_json(silent=True) or {}
    pid, mid = int_or_none(d.get("patient_id")), int_or_none(d.get("member_id"))
    if not pid or not mid:
        return jsonify(error="Choose a patient and a doctor"), 400
    if not known_patient(s, pid):
        return jsonify(error="Look the patient up by email first"), 403
    m = member_for(s, mid)
    patient = db.session.get(Patient, pid)
    if not m or not patient:
        return jsonify(error="Doctor or patient not found"), 404
    when = parse_when(d, zone(s.hospital_id))
    if not when:
        return jsonify(error="Choose a date and time"), 400
    urgent = d.get("urgent") is True
    msg = slot_error(m.doctor_id, when, s.hospital_id, notice=timedelta(0) if urgent else MIN_NOTICE)
    if msg:
        return jsonify(error=msg), 400
    if patient_busy(pid, when):
        return jsonify(error="The patient already has an appointment at that time"), 409

    when_txt = when.astimezone(zone(s.hospital_id)).strftime("%a %b %d, %-I:%M %p")
    notify(patient.user_id, "appointment", "An appointment was booked for you",
           f"{when_txt} with Dr. {m.doctor.user.full_name} at {s.hospital.name}.", "/patient/appointments")
    notify(m.doctor.user_id, "appointment", "The help desk booked a patient",
           f"{when_txt} with {patient.user.full_name}.", "/doctor/appointments")

    db.session.add(Appointment(
        patient_id=pid, doctor_id=m.doctor_id, hospital_id=s.hospital_id, start_at=when, status="approved",
        reason=clip(d.get("reason"), 300) or None, booked_by_role="helpdesk",
        booked_by_name=s.user.full_name, urgent=urgent, acknowledged_at=utcnow()))   # agreed by phone

    invited = False
    rel = CareRelationship.query.filter_by(patient_id=pid, doctor_id=m.doctor_id).first()
    if not rel:
        db.session.add(CareRelationship(
            patient_id=pid, doctor_id=m.doctor_id, status="invited",
            message=f"Invited by {s.hospital.name} after a phone booking"))
        invited = True
    elif rel.status in ("rejected", "removed"):
        rel.status, rel.created_at, rel.responded_at = "invited", utcnow(), None
        rel.message = f"Invited by {s.hospital.name} after a phone booking"
        invited = True

    for w in WaitingEntry.query.filter_by(hospital_id=s.hospital_id, patient_id=pid, status="waiting"):
        w.status, w.closed_at = "booked", utcnow()
    if invited:
        notify(patient.user_id, "request", "Invitation to connect with a doctor",
               f"{s.hospital.name} booked you with Dr. {m.doctor.user.full_name}. Confirm to share your health information.",
               "/patient/doctors")
    log(s, "book", doctor_id=m.doctor_id, patient_id=pid, detail="urgent" if urgent else None)
    bad = save()

    return bad or (jsonify(message="Appointment booked", invited=invited), 201)


def staff_appt(a, members):
    out = appt_dict(a, "doctor")
    out["doctor_name"] = a.doctor.user.full_name
    out["member_id"] = members.get(a.doctor_id)
    return out


@helpdesk_bp.get("/helpdesk/appointments")
@role_required("helpdesk")
def appointments():
    s, err = staff_ctx()
    if err:
        return err
    release_unsettled()
    z = zone(s.hospital_id)
    q = Appointment.query.filter(Appointment.hospital_id == s.hospital_id)
    raw = request.args.get("date")
    if raw:
        try:
            lo = local_dt(date.fromisoformat(raw), time(0, 0), z)
        except ValueError:
            return jsonify(error="Invalid date"), 400
        q = q.filter(Appointment.start_at >= lo, Appointment.start_at < lo + timedelta(days=1))
    else:
        q = q.filter(Appointment.start_at >= local_dt(datetime.now(z).date(), time(0, 0), z))
    members = {m.doctor_id: m.id for m in HospitalMember.query.filter_by(hospital_id=s.hospital_id,
                                                                          status="approved")}
    rows = q.order_by(Appointment.start_at).limit(300).all()
    return jsonify([staff_appt(a, members) for a in rows])


def hospital_appt(s, aid):
    a = db.session.get(Appointment, aid)
    if not a or a.hospital_id != s.hospital_id or a.status not in ACTIVE or a.start_at <= utcnow():
        return None
    return a


@helpdesk_bp.post("/helpdesk/appointments/<int:aid>/cancel")
@role_required("helpdesk")
def cancel(aid):
    s, err = staff_ctx()
    if err:
        return err
    a = hospital_appt(s, aid)
    if not a:
        return jsonify(error="Appointment not found"), 404
    a.late_cancel = a.status == "approved" and a.start_at - utcnow() < LATE_CANCEL
    a.status, a.cancelled_by = "cancelled", "helpdesk"
    a.cancel_reason = clip((request.get_json(silent=True) or {}).get("reason"), 300) or None
    a.reschedule_requested_at = None
    tell(a, "patient", "Your appointment was cancelled by the hospital")
    tell(a, "doctor", "An appointment was cancelled by the help desk")
    log(s, "cancel", doctor_id=a.doctor_id, patient_id=a.patient_id)
    db.session.commit()
    return jsonify(message="Appointment cancelled")


@helpdesk_bp.post("/helpdesk/appointments/<int:aid>/move")
@role_required("helpdesk")
def move(aid):
    s, err = staff_ctx()
    if err:
        return err
    a = hospital_appt(s, aid)
    if not a:
        return jsonify(error="Appointment not found"), 404
    d = request.get_json(silent=True) or {}
    when = parse_when(d, zone(s.hospital_id))
    if not when:
        return jsonify(error="Choose a date and time"), 400
    if when == a.start_at:
        return jsonify(error="That is the current time"), 400
    msg = slot_error(a.doctor_id, when, s.hospital_id, exclude_id=a.id, notice=MIN_NOTICE)
    if msg:
        return jsonify(error=msg), 400
    clash = Appointment.query.filter(Appointment.patient_id == a.patient_id, Appointment.start_at == when,
                                     Appointment.status.in_(ACTIVE), Appointment.id != a.id).first()
    if clash:
        return jsonify(error="The patient already has an appointment at that time"), 409
    a.original_start_at, a.start_at, a.status = a.start_at, when, "approved"
    a.acknowledged_at, a.reschedule_requested_at, a.reschedule_note = utcnow(), None, None   # agreed by phone
    tell(a, "patient", "Your appointment was moved by the hospital")
    tell(a, "doctor", "An appointment was moved by the help desk")
    log(s, "move", doctor_id=a.doctor_id, patient_id=a.patient_id)
    bad = save()
    return bad or jsonify(message="Appointment moved")


# ---------- Referrals ----------

@helpdesk_bp.post("/helpdesk/referrals")
@role_required("helpdesk")
def refer():
    s, err = staff_ctx()
    if err:
        return err
    d = request.get_json(silent=True) or {}
    pid, mid = int_or_none(d.get("patient_id")), int_or_none(d.get("member_id"))
    m = member_for(s, mid) if mid else None
    if not pid or not m:
        return jsonify(error="Choose a patient and a doctor"), 400
    if not known_patient(s, pid):
        return jsonify(error="Look the patient up by email first"), 403
    if Referral.query.filter_by(patient_id=pid, doctor_id=m.doctor_id, status="open").first():
        return jsonify(error="That doctor was already suggested to this patient"), 409
    notify(patient_uid(pid), "request", "A doctor was suggested to you",
           f"{s.hospital.name} suggested Dr. {m.doctor.user.full_name}.", "/patient/doctors")
    db.session.add(Referral(hospital_id=s.hospital_id, patient_id=pid, doctor_id=m.doctor_id, staff_id=s.id))
    log(s, "referral", doctor_id=m.doctor_id, patient_id=pid)
    db.session.commit()
    return jsonify(message="Suggestion sent to the patient"), 201


# ---------- Waiting list ----------

@helpdesk_bp.get("/helpdesk/waiting")
@role_required("helpdesk")
def waiting():
    s, err = staff_ctx()
    if err:
        return err
    rows = (WaitingEntry.query.filter_by(hospital_id=s.hospital_id, status="waiting")
            .order_by(WaitingEntry.created_at).all())
    z = zone(s.hospital_id)
    return jsonify([{
        "id": w.id, "patient": patient_card(w.patient), "note": w.note,
        "doctor_name": w.doctor.user.full_name if w.doctor else None,
        "since": w.created_at.astimezone(z).strftime("%b %d, %-I:%M %p"), "position": i + 1,
    } for i, w in enumerate(rows)])


@helpdesk_bp.post("/helpdesk/waiting")
@role_required("helpdesk")
def add_waiting():
    s, err = staff_ctx()
    if err:
        return err
    d = request.get_json(silent=True) or {}
    pid = int_or_none(d.get("patient_id"))
    if not pid or not known_patient(s, pid):
        return jsonify(error="Look the patient up by email first"), 403
    doctor_id = None
    if d.get("member_id"):
        m = member_for(s, int_or_none(d.get("member_id")))
        if not m:
            return jsonify(error="Doctor not found"), 404
        doctor_id = m.doctor_id
    if WaitingEntry.query.filter_by(hospital_id=s.hospital_id, patient_id=pid, doctor_id=doctor_id,
                                    status="waiting").first():
        return jsonify(error="That patient is already waiting"), 409
    if WaitingEntry.query.filter_by(hospital_id=s.hospital_id, status="waiting").count() >= MAX_WAITING:
        return jsonify(error="The waiting list is full"), 400
    db.session.add(WaitingEntry(hospital_id=s.hospital_id, patient_id=pid, doctor_id=doctor_id,
                                note=clip(d.get("note"), 200) or None, created_by=s.id))
    log(s, "waiting_add", doctor_id=doctor_id, patient_id=pid)
    db.session.commit()
    return jsonify(message="Added to the waiting list"), 201


@helpdesk_bp.post("/helpdesk/waiting/<int:wid>/close")
@role_required("helpdesk")
def close_waiting(wid):
    s, err = staff_ctx()
    if err:
        return err
    w = db.session.get(WaitingEntry, wid)
    outcome = (request.get_json(silent=True) or {}).get("outcome")
    if not w or w.hospital_id != s.hospital_id or w.status != "waiting":
        return jsonify(error="Not found"), 404
    if outcome not in ("left", "removed", "booked"):
        return jsonify(error="Invalid outcome"), 400
    w.status, w.closed_at = outcome, utcnow()
    db.session.commit()

    nxt = None
    if outcome in ("left", "removed"):   # who is next for the same doctor (or anyone, if no doctor was chosen)
        q = WaitingEntry.query.filter_by(hospital_id=s.hospital_id, status="waiting")
        if w.doctor_id:
            q = q.filter(WaitingEntry.doctor_id.in_((w.doctor_id, None)))
        n = q.order_by(WaitingEntry.created_at).first()
        nxt = n.patient.user.full_name if n else None
    return jsonify(message="Updated", next=nxt)


# ---------- Patient side: invitations and suggested doctors ----------

@helpdesk_bp.get("/care/invitations")
@role_required("patient")
def invitations():
    rows = (CareRelationship.query.filter_by(patient_id=current_patient().id, status="invited")
            .order_by(CareRelationship.created_at.desc()).all())
    return jsonify([{"id": r.id, "doctor_name": r.doctor.user.full_name,
                     "specialization": r.doctor.specialization, "message": r.message,
                     "created_at": r.created_at.isoformat()} for r in rows])


@helpdesk_bp.post("/care/invitations/<int:rid>/respond")
@role_required("patient")
def respond_invitation(rid):
    r = db.session.get(CareRelationship, rid)
    action = (request.get_json(silent=True) or {}).get("action")
    if not r or r.patient_id != current_patient().id or r.status != "invited":
        return jsonify(error="Invitation not found"), 404
    if action == "accept":
        r.status, r.created_at, r.responded_at = "pending", utcnow(), None   # the doctor now accepts as usual
    elif action == "decline":
        r.status, r.responded_at = "rejected", utcnow()
    else:
        return jsonify(error="Choose accept or decline"), 400
    db.session.commit()
    return jsonify(message="Updated")


@helpdesk_bp.get("/referrals")
@role_required("patient")
def my_referrals():
    rows = (Referral.query.filter_by(patient_id=current_patient().id, status="open")
            .order_by(Referral.created_at.desc()).all())
    return jsonify([{"id": r.id, "doctor_id": r.doctor_id, "name": r.doctor.user.full_name,
                     "specialization": r.doctor.specialization,
                     "years_of_experience": r.doctor.years_of_experience,
                     "hospital": r.hospital.name, "hospital_phone": r.hospital.phone} for r in rows])


@helpdesk_bp.post("/referrals/<int:rid>/dismiss")
@role_required("patient")
def dismiss_referral(rid):
    r = db.session.get(Referral, rid)
    if not r or r.patient_id != current_patient().id:
        return jsonify(error="Not found"), 404
    r.status = "done"
    db.session.commit()
    return jsonify(message="Done")