from functools import wraps
from flask import jsonify
from flask_jwt_extended import verify_jwt_in_request, get_jwt, get_jwt_identity
from .extensions import db
from .models import Patient, Doctor, CareRelationship, Visit, Episode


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
    """Live access: an ACCEPTED relationship must exist."""
    return CareRelationship.query.filter_by(
        doctor_id=doctor_id, patient_id=patient_id, status="accepted"
    ).first() is not None


def doctor_record_access(doctor_id, patient_id):
    """'full' while connected; 'readonly' if removed but still has own visits in an
    ACTIVE episode; None otherwise (including after the episode is resolved)."""
    if doctor_can_access(doctor_id, patient_id):
        return "full"
    has_active = (db.session.query(Visit.id).join(Episode, Visit.episode_id == Episode.id)
                  .filter(Visit.doctor_id == doctor_id, Visit.patient_id == patient_id,
                          Episode.status == "active").first())
    return "readonly" if has_active else None