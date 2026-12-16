from functools import wraps
from flask import jsonify, request
from flask_jwt_extended import verify_jwt_in_request, get_jwt, get_jwt_identity
from .extensions import db
from .models import Patient, Doctor, CareRelationship, Visit, Episode


def json_body():
    """The request's JSON as a dict. Anything else (a list, text, nothing) becomes {}."""
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def role_required(role):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            verify_jwt_in_request()
            if get_jwt().get("role") != role:
                return jsonify(error="Forbidden"), 403
            profile = current_doctor() if role == "doctor" else current_patient() if role == "patient" else True
            if not profile:
                return jsonify(error="Session expired, please log in again"), 401
            return fn(*args, **kwargs)
        return wrapper
    return decorator


def current_patient():
    return Patient.query.filter_by(user_id=int(get_jwt_identity())).first()


def current_doctor():
    return Doctor.query.filter_by(user_id=int(get_jwt_identity())).first()


def doctor_can_access(doctor_id, patient_id):
    """Live access: an ACCEPTED relationship, and neither account is deleted or waiting to be deleted."""
    rel = CareRelationship.query.filter_by(
        doctor_id=doctor_id, patient_id=patient_id, status="accepted"
    ).first()
    if not rel:
        return False
    p_user = rel.patient.user if rel.patient else None
    d_user = rel.doctor.user if rel.doctor else None
    if not p_user or not d_user:
        return False
    return (p_user.deletion_requested_at is None and p_user.deleted_at is None
            and d_user.deletion_requested_at is None and d_user.deleted_at is None)


def doctor_record_access(doctor_id, patient_id):
    """'full' while connected. 'readonly' if no longer connected but the doctor has own visits in an
    ACTIVE episode (this includes a patient whose account was closed: the notes stay with their
    author). None otherwise, and also while the patient has a deletion pending."""
    if doctor_can_access(doctor_id, patient_id):
        return "full"
    patient = db.session.get(Patient, patient_id)
    if not patient or not patient.user or patient.user.deletion_requested_at is not None:
        return None
    has_active = (db.session.query(Visit.id).join(Episode, Visit.episode_id == Episode.id)
                  .filter(Visit.doctor_id == doctor_id, Visit.patient_id == patient_id,
                          Episode.status == "active").first())
    return "readonly" if has_active else None