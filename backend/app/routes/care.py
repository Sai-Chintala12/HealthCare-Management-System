from datetime import date
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt
from ..extensions import db
from ..models import User, Doctor, Patient, CareRelationship, utcnow
from ..security import role_required, current_patient, current_doctor, doctor_can_access
from ..notify import notify

care_bp = Blueprint("care", __name__)


def doctor_public(d):
    """What a patient may see about a doctor. No email or phone."""
    return {
        "doctor_id": d.id,
        "full_name": d.user.full_name,
        "specialization": d.specialization,
        "location": d.location,
        "years_of_experience": d.years_of_experience,
        "qualifications": d.qualifications,
        "bio": d.bio,
        "availability": d.availability,
    }


def patient_card(p):
    age = None
    if p.date_of_birth:
        t = date.today()
        age = t.year - p.date_of_birth.year - ((t.month, t.day) < (p.date_of_birth.month, p.date_of_birth.day))
    return {
        "patient_id": p.id,
        "full_name": p.user.full_name,
        "email": p.user.email,
        "phone": p.user.phone,
        "gender": p.gender,
        "blood_group": p.blood_group,
        "age": age,
    }


# ---------- Patient side ----------

@care_bp.get("/doctors/search")
@role_required("patient")
def search_doctors():
    q = (request.args.get("q") or "").strip()
    spec = (request.args.get("specialization") or "").strip()
    patient = current_patient()

    query = Doctor.query.join(User, Doctor.user_id == User.id)
    if q:
        query = query.filter(User.full_name.ilike(f"%{q}%"))
    if spec:
        query = query.filter(Doctor.specialization.ilike(f"%{spec}%"))
    doctors = query.order_by(User.full_name).limit(20).all()

    rels = {r.doctor_id: r.status for r in CareRelationship.query.filter_by(patient_id=patient.id)}
    return jsonify([{**doctor_public(d), "relationship_status": rels.get(d.id)} for d in doctors])



@care_bp.post("/care-requests")
@role_required("patient")
def send_request():
    data = request.get_json(silent=True) or {}

    try:
        doctor = db.session.get(Doctor, int(data.get("doctor_id")))
    except (TypeError, ValueError):
        doctor = None

    if not doctor:
        return jsonify(error="Doctor not found"), 404

    patient = current_patient()
    message = (data.get("message") or "").strip()[:500] or None

    rel = CareRelationship.query.filter_by(
        patient_id=patient.id,
        doctor_id=doctor.id
    ).first()

    if rel and rel.status == "pending":
        return jsonify(
            error="You already have a pending request with this doctor"
        ), 409

    if rel and rel.status == "accepted":
        return jsonify(
            error="This doctor is already on your care team"
        ), 409

    if rel:
        # Allow a patient to send the request again.
        rel.status = "pending"
        rel.message = message
        rel.created_at = utcnow()
        rel.responded_at = None
    else:
        rel = CareRelationship(
            patient_id=patient.id,
            doctor_id=doctor.id,
            message=message
        )
        db.session.add(rel)

    # Notify the doctor for both new and renewed requests.
    notify(
        doctor.user_id,
        "request",
        "New patient request",
        f"{patient.user.full_name} would like to be your patient.",
        "/doctor/requests"
    )

    db.session.commit()

    return jsonify(message="Request sent"), 201


@care_bp.get("/care-requests")
@role_required("patient")
def my_requests():
    rels = (CareRelationship.query.filter_by(patient_id=current_patient().id)
            .order_by(CareRelationship.created_at.desc()).all())
    return jsonify([{
        "id": r.id, "status": r.status, "message": r.message,
        "created_at": r.created_at.isoformat(), "doctor": doctor_public(r.doctor),
    } for r in rels])


@care_bp.get("/my-doctors")
@role_required("patient")
def my_doctors():
    rels = CareRelationship.query.filter_by(patient_id=current_patient().id, status="accepted").all()
    return jsonify([{
        "relationship_id": r.id, "since": r.responded_at.isoformat() if r.responded_at else None,
        "doctor": doctor_public(r.doctor),
    } for r in rels])


# ---------- Doctor side ----------

@care_bp.get("/doctor/requests")
@role_required("doctor")
def doctor_requests():
    rels = (CareRelationship.query.filter_by(doctor_id=current_doctor().id, status="pending")
            .order_by(CareRelationship.created_at).all())
    return jsonify([{
        "id": r.id, "message": r.message, "created_at": r.created_at.isoformat(),
        "patient": patient_card(r.patient),
    } for r in rels])


@care_bp.patch("/doctor/requests/<int:rel_id>")
@role_required("doctor")
def respond_to_request(rel_id):
    action = (request.get_json(silent=True) or {}).get("action")
    if action not in ("accept", "reject"):
        return jsonify(error="action must be 'accept' or 'reject'"), 400

    rel = db.session.get(CareRelationship, rel_id)
    if not rel or rel.doctor_id != current_doctor().id or rel.status != "pending":
        return jsonify(error="Request not found"), 404

    rel.status = "accepted" if action == "accept" else "rejected"
    rel.responded_at = utcnow()
    if action == "accept":   # a fresh connection starts from the default switches
        rel.perm_live, rel.perm_sugar, rel.perm_safety = True, False, True
    notify(rel.patient.user_id, "request", f"Your request was {rel.status}",
           f"Dr. {rel.doctor.user.full_name} {rel.status} your request.", "/patient/doctors")    
    db.session.commit()
    return jsonify(message=f"Request {rel.status}")


@care_bp.get("/doctor/patients")
@role_required("doctor")
def doctor_patients():
    rels = CareRelationship.query.filter_by(doctor_id=current_doctor().id, status="accepted").all()
    return jsonify([{
        "relationship_id": r.id, "since": r.responded_at.isoformat() if r.responded_at else None,
        **patient_card(r.patient),
    } for r in rels])


# ---------- Either side ----------

@care_bp.delete("/care-relationships/<int:rel_id>")
@jwt_required()
def end_relationship(rel_id):
    role = get_jwt().get("role")
    rel = db.session.get(CareRelationship, rel_id)
    me = current_patient() if role == "patient" else current_doctor()
    mine = rel and me and (rel.patient_id == me.id if role == "patient" else rel.doctor_id == me.id)

    if not mine or rel.status != "accepted":
        return jsonify(error="Relationship not found"), 404

    rel.status, rel.responded_at = "removed", utcnow()
    db.session.commit()
    return jsonify(message="Relationship ended")

@care_bp.get("/doctor/patients/<int:pid>")
@role_required("doctor")
def doctor_patient_detail(pid):
    if not doctor_can_access(current_doctor().id, pid):
        return jsonify(error="Patient not found"), 404
    p = db.session.get(Patient, pid)
    return jsonify({**patient_card(p), "height_cm": p.height_cm, "weight_kg": p.weight_kg})