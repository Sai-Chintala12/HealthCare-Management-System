from flask import Blueprint, request, jsonify, current_app
from ..extensions import db
from zoneinfo import ZoneInfo
from flask import Blueprint, request, jsonify, current_app
from sqlalchemy import and_, exists, or_
from ..extensions import db
from ..models import Hospital, HospitalMember, CareRelationship, Doctor, utcnow
from ..security import role_required, current_patient, current_doctor, doctor_can_access
from ..codes import new_code, normalize_code, pretty

hospitals_bp = Blueprint("hospitals", __name__)
MAX_PENDING = 5


def clip(value, n):
    return (value or "").strip()[:n]


def valid_zone(name):
    try:
        ZoneInfo(name)
        return True
    except Exception:
        return False


def member_dict(m, did):
    h = m.hospital
    hospital = {"id": h.id, "name": h.name, "address": h.address, "phone": h.phone,
                "is_clinic": h.is_clinic, "timezone": h.timezone, "patient_visible": h.patient_visible}
    if h.owner_doctor_id == did:          # only a clinic's owner sees its join code
        hospital["code"] = pretty(h.code)
    return {"id": m.id, "status": m.status, "listed": m.listed, "hospital": hospital}


# ---------- Doctor ----------

@hospitals_bp.get("/doctor/hospitals")
@role_required("doctor")
def my_hospitals():
    did = current_doctor().id
    rows = (HospitalMember.query
            .filter(HospitalMember.doctor_id == did, HospitalMember.status != "removed")
            .order_by(HospitalMember.requested_at).all())
    return jsonify([member_dict(m, did) for m in rows])


@hospitals_bp.get("/doctor/settings")
@role_required("doctor")
def get_settings():
    d = current_doctor()
    return jsonify(share_location=d.share_location, multi_location=d.multi_location)


@hospitals_bp.put("/doctor/settings")
@role_required("doctor")
def set_settings():
    value = (request.get_json(silent=True) or {}).get("share_location")
    if not isinstance(value, bool):
        return jsonify(error="Invalid value"), 400
    current_doctor().share_location = value
    db.session.commit()
    return jsonify(message="Saved")


@hospitals_bp.put("/doctor/hospitals/<int:mid>/listing")
@role_required("doctor")
def set_listing(mid):
    m = db.session.get(HospitalMember, mid)
    value = (request.get_json(silent=True) or {}).get("listed")
    if not m or m.doctor_id != current_doctor().id or m.status != "approved":
        return jsonify(error="Not found"), 404
    if not isinstance(value, bool):
        return jsonify(error="Invalid value"), 400
    m.listed = value
    db.session.commit()
    return jsonify(message="Saved")


@hospitals_bp.post("/doctor/hospitals/join")
@role_required("doctor")
def join():
    doctor = current_doctor()
    code = normalize_code((request.get_json(silent=True) or {}).get("code"))
    hospital = Hospital.query.filter_by(code=code).first() if len(code) == 8 else None
    if not hospital:
        return jsonify(error="Hospital code not recognised"), 404

    m = HospitalMember.query.filter_by(hospital_id=hospital.id, doctor_id=doctor.id).first()
    if m and m.status in ("pending", "approved"):
        return jsonify(error="You already belong to, or have asked to join, this hospital"), 409
    pending = HospitalMember.query.filter_by(doctor_id=doctor.id, status="pending").count()
    if pending >= MAX_PENDING:
        return jsonify(error="You already have 5 requests waiting for approval"), 429

    if m:
        m.status, m.requested_at, m.responded_at = "pending", utcnow(), None
    else:
        db.session.add(HospitalMember(hospital_id=hospital.id, doctor_id=doctor.id))
    db.session.commit()
    return jsonify(message=f"Request sent to {hospital.name}. The hospital's help desk will approve it."), 201


@hospitals_bp.post("/doctor/hospitals/clinic")
@role_required("doctor")
def create_clinic():
    """A doctor's own clinic is a hospital the doctor owns, so the same rules apply everywhere."""
    doctor = current_doctor()
    d = request.get_json(silent=True) or {}
    name = clip(d.get("name"), 150)
    if len(name) < 3:
        return jsonify(error="Give your clinic a name"), 400
    if Hospital.query.filter_by(owner_doctor_id=doctor.id).first():
        return jsonify(error="You already have a clinic"), 409
    tzname = clip(d.get("timezone"), 40) or current_app.config["APP_TZ"]
    if not valid_zone(tzname):
        return jsonify(error="Unknown time zone. Use a name like America/Chicago"), 400

    code = new_code()
    while Hospital.query.filter_by(code=code).first():
        code = new_code()
    h = Hospital(name=name, code=code, address=clip(d.get("address"), 255) or None,
                 city=clip(d.get("city"), 80) or None, state=clip(d.get("state"), 40) or None,
                 phone=clip(d.get("phone"), 30) or None, is_clinic=True,
                 owner_doctor_id=doctor.id, timezone=tzname)
    
    db.session.add(h)
    db.session.flush()
    db.session.add(HospitalMember(hospital_id=h.id, doctor_id=doctor.id, status="approved",
                                  responded_at=utcnow()))
    db.session.commit()
    return jsonify(message="Clinic created"), 201


@hospitals_bp.delete("/doctor/hospitals/<int:mid>")
@role_required("doctor")
def leave(mid):
    doctor = current_doctor()
    m = db.session.get(HospitalMember, mid)
    if not m or m.doctor_id != doctor.id or m.status == "removed":
        return jsonify(error="Not found"), 404
    if m.hospital.owner_doctor_id == doctor.id:
        return jsonify(error="You cannot leave your own clinic"), 400
    m.status, m.responded_at = "removed", utcnow()
    db.session.commit()
    return jsonify(message="Removed")


# ---------- Patient: browse by hospital ----------

def listed_members(hid):
    return (HospitalMember.query
            .filter(HospitalMember.hospital_id == hid, HospitalMember.status == "approved",
                    HospitalMember.listed.is_(True)).all())


def doctor_card(m, pid, here):
    d = m.doctor
    rel = CareRelationship.query.filter_by(patient_id=pid, doctor_id=d.id).first()
    others = (HospitalMember.query.join(Hospital, Hospital.id == HospitalMember.hospital_id)
              .filter(HospitalMember.doctor_id == d.id, HospitalMember.status == "approved",
                      HospitalMember.listed.is_(True), Hospital.patient_visible.is_(True),
                      HospitalMember.hospital_id != here).all())
    return {"doctor_id": d.id, "full_name": d.user.full_name, "specialization": d.specialization,
            "years_of_experience": d.years_of_experience, "qualifications": d.qualifications,
            "relationship_status": rel.status if rel else None,
            "also_at": [{"id": o.hospital_id, "name": o.hospital.name} for o in others]}


PAGE_SIZE = 10


def like(text):
    return "%" + text.replace("%", "").replace("_", "") + "%"


@hospitals_bp.get("/hospitals")
@role_required("patient")
def browse_hospitals():
    """Search hospitals visible to patients that have at least one listed doctor."""
    name = clip(request.args.get("q"), 100)
    area = clip(request.args.get("area"), 100)
    try:
        page = max(1, int(request.args.get("page", 1)))
    except ValueError:
        page = 1

    has_doctor = exists().where(and_(HospitalMember.hospital_id == Hospital.id,
                                     HospitalMember.status == "approved",
                                     HospitalMember.listed.is_(True)))
    query = Hospital.query.filter(Hospital.patient_visible.is_(True), has_doctor)
    if name:
        query = query.filter(Hospital.name.ilike(like(name)))
    if area:
        query = query.filter(or_(Hospital.city.ilike(like(area)), Hospital.state.ilike(like(area)),
                                 Hospital.address.ilike(like(area))))
    total = query.count()
    rows = query.order_by(Hospital.name, Hospital.id).offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE).all()
    return jsonify(
        items=[{"id": h.id, "name": h.name, "address": h.address, "city": h.city, "state": h.state,
                "phone": h.phone, "is_clinic": h.is_clinic, "doctors": len(listed_members(h.id))}
               for h in rows],
        total=total, page=page, pages=max(1, -(-total // PAGE_SIZE)))


@hospitals_bp.get("/hospitals/<int:hid>/doctors")
@role_required("patient")
def hospital_doctors(hid):
    h = db.session.get(Hospital, hid)
    if not h or not h.patient_visible:
        return jsonify(error="Hospital not found"), 404
    spec = clip(request.args.get("specialization"), 120).lower()
    pid = current_patient().id
    cards = [doctor_card(m, pid, hid) for m in listed_members(hid)]
    if spec:
        cards = [c for c in cards if spec in (c["specialization"] or "").lower()]
    cards.sort(key=lambda c: c["full_name"])
    return jsonify(hospital={"id": h.id, "name": h.name, "address": h.address, "city": h.city, "state": h.state},
                   doctors=cards)

@hospitals_bp.get("/doctors/<int:did>/locations")
@role_required("patient")
def doctor_locations(did):
    """The locations a connected patient may book at (hospital allows it and the doctor lists it)."""
    if not doctor_can_access(did, current_patient().id):
        return jsonify(error="Doctor not found"), 404
    from .appointments import visible_locations
    doc = db.session.get(Doctor, did)
    if not doc.multi_location:
        return jsonify([])
    rows = [db.session.get(Hospital, i) for i in visible_locations(did)]
    return jsonify([{"hospital_id": h.id, "name": h.name, "address": h.address} for h in rows])


@hospitals_bp.get("/doctors/<int:did>/alternatives")
@role_required("patient")
def alternatives(did):
    """When a doctor has no free time: other doctors with the same specialty at the same hospital."""
    try:
        hid = int(request.args.get("hospital_id"))
    except (TypeError, ValueError):
        return jsonify(error="Choose a hospital"), 400
    h = db.session.get(Hospital, hid)
    me = db.session.get(Doctor, did)
    if not h or not h.patient_visible or not me or not me.specialization:
        return jsonify([])
    pid = current_patient().id
    cards = [doctor_card(m, pid, hid) for m in listed_members(hid)
             if m.doctor_id != did and (m.doctor.specialization or "").lower() == me.specialization.lower()]
    return jsonify(cards)