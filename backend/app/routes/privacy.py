from datetime import timedelta
from flask import Blueprint, request, jsonify
from ..extensions import db
from ..models import CareRelationship, AccessLog, EmergencyAccess, StaffLog, Hospital, utcnow
from ..security import role_required, current_patient, current_doctor, doctor_can_access
from ..access import doctor_permissions, emergency_until
from ..notify import notify, patient_uid

privacy_bp = Blueprint("privacy", __name__)

SWITCHES = {"live": "perm_live", "sugar": "perm_sugar", "safety": "perm_safety"}


# ---------- Patient ----------

@privacy_bp.get("/privacy/doctors")
@role_required("patient")
def privacy_doctors():
    rels = CareRelationship.query.filter_by(patient_id=current_patient().id, status="accepted").all()
    return jsonify([{
        "relationship_id": r.id, "doctor_name": r.doctor.user.full_name,
        "specialization": r.doctor.specialization,
        "live": r.perm_live, "sugar": r.perm_sugar, "safety": r.perm_safety,
    } for r in rels])


@privacy_bp.put("/privacy/doctors/<int:rel_id>")
@role_required("patient")
def set_permissions(rel_id):
    rel = db.session.get(CareRelationship, rel_id)
    if not rel or rel.patient_id != current_patient().id or rel.status != "accepted":
        return jsonify(error="Doctor not found"), 404
    data = request.get_json(silent=True) or {}
    for key, attr in SWITCHES.items():
        if key in data:
            if not isinstance(data[key], bool):
                return jsonify(error="Invalid value"), 400
            setattr(rel, attr, data[key])
    db.session.commit()
    return jsonify(message="Updated")


STAFF_SEEN = {"lookup_patient": "Looked up your contact details", "book": "Booked an appointment for you",
              "move": "Moved an appointment", "cancel": "Cancelled an appointment",
              "referral": "Suggested a doctor", "waiting_add": "Added you to the waiting list"}


@privacy_bp.get("/privacy/log")
@role_required("patient")
def access_log():
    pid = current_patient().id
    rows = (AccessLog.query.filter_by(patient_id=pid)
            .order_by(AccessLog.created_at.desc()).limit(100).all())
    out = [{"id": r.id, "doctor_name": r.doctor.user.full_name, "actor": f"Dr. {r.doctor.user.full_name}",
            "area": r.area, "detail": None, "emergency": r.emergency, "reason": r.reason,
            "created_at": r.created_at.isoformat()} for r in rows]
    staff = (StaffLog.query.filter(StaffLog.patient_id == pid, StaffLog.action.in_(list(STAFF_SEEN)))
             .order_by(StaffLog.created_at.desc()).limit(100).all())
    for r in staff:
        h = db.session.get(Hospital, r.hospital_id)
        out.append({"id": f"s{r.id}", "doctor_name": "", "actor": f"Help desk, {h.name if h else 'hospital'}",
                    "area": "helpdesk", "detail": STAFF_SEEN[r.action], "emergency": False,
                    "reason": None, "created_at": r.created_at.isoformat()})
    out.sort(key=lambda x: x["created_at"], reverse=True)
    return jsonify(out[:100])

@privacy_bp.get("/privacy/alerts")
@role_required("patient")
def alerts():
    rows = (AccessLog.query.filter(AccessLog.patient_id == current_patient().id,
                                   AccessLog.emergency.is_(True),
                                   AccessLog.created_at >= utcnow() - timedelta(hours=24))
            .order_by(AccessLog.created_at.desc()).all())
    return jsonify([{"id": r.id, "doctor_name": r.doctor.user.full_name, "reason": r.reason,
                     "created_at": r.created_at.isoformat()} for r in rows])


# ---------- Doctor ----------

@privacy_bp.get("/doctor/patients/<int:pid>/access")
@role_required("doctor")
def my_access(pid):
    p = doctor_permissions(current_doctor().id, pid)
    if not p:
        return jsonify(error="Patient not found"), 404
    until = p["emergency_until"]
    return jsonify(live=p["live"], sugar=p["sugar"], safety=p["safety"],
                   emergency_until=until.isoformat() if until else None)


@privacy_bp.post("/doctor/patients/<int:pid>/emergency")
@role_required("doctor")
def emergency(pid):
    doctor = current_doctor()
    if not doctor_can_access(doctor.id, pid):
        return jsonify(error="Patient not found"), 404

    reason = ((request.get_json(silent=True) or {}).get("reason") or "").strip()[:300]
    if len(reason) < 10:
        return jsonify(error="Describe the emergency (at least 10 characters)"), 400
    if emergency_until(doctor.id, pid):
        return jsonify(error="Emergency access is already active"), 409

    p = doctor_permissions(doctor.id, pid)
    if p["live"] and p["safety"]:
        return jsonify(error="You already have access to live data and safety information"), 400

    used = AccessLog.query.filter(AccessLog.doctor_id == doctor.id, AccessLog.patient_id == pid,
                                  AccessLog.emergency.is_(True),
                                  AccessLog.created_at >= utcnow() - timedelta(hours=24)).count()
    if used >= 3:
        return jsonify(error="Emergency access was already used 3 times in 24 hours"), 429

    until = utcnow() + timedelta(hours=2)
    db.session.add(EmergencyAccess(patient_id=pid, doctor_id=doctor.id, reason=reason, expires_at=until))
    db.session.add(AccessLog(patient_id=pid, doctor_id=doctor.id, area="emergency",
                             emergency=True, reason=reason))
    
    notify(patient_uid(pid), "access", "Emergency access to your live data",
           f"Dr. {doctor.user.full_name} used emergency access. Open Privacy to see the reason.", "/patient/privacy")    
    db.session.commit()
    return jsonify(emergency_until=until.isoformat()), 201