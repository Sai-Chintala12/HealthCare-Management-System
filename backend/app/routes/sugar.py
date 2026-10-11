import math
from datetime import datetime, timedelta, timezone
from flask import Blueprint, request, jsonify
from ..extensions import db
from ..models import HealthMeasurement, utcnow
from ..security import role_required, current_patient, current_doctor, doctor_can_access
from ..access import allowed, log_access

sugar_bp = Blueprint("sugar", __name__)

SUGAR = "sugar_level"
CONTEXTS = {"fasting", "before_meal", "after_meal", "bedtime"}
VALID_DAYS = {1, 7, 30, 90}


def sugar_dict(r):
    return {"id": r.id, "value": r.value, "unit": "mg/dL", "source": r.source,
            "context": r.context, "recorded_at": r.recorded_at.isoformat()}


def sugar_payload(patient_id, days):
    base = HealthMeasurement.query.filter_by(patient_id=patient_id, metric_type=SUGAR)
    latest = base.order_by(HealthMeasurement.recorded_at.desc()).first()
    rows = (base.filter(HealthMeasurement.recorded_at >= utcnow() - timedelta(days=days))
            .order_by(HealthMeasurement.recorded_at.desc()).limit(500).all())
    return {"latest": sugar_dict(latest) if latest else None,
            "readings": [sugar_dict(r) for r in rows]}


def _days():
    try:
        days = int(request.args.get("days", 7))
    except ValueError:
        return None
    return days if days in VALID_DAYS else None


@sugar_bp.get("/health/sugar")
@role_required("patient")
def my_sugar():
    days = _days()
    if days is None:
        return jsonify(error="Invalid days"), 400
    return jsonify(sugar_payload(current_patient().id, days))


@sugar_bp.post("/health/sugar")
@role_required("patient")
def log_sugar():
    d = request.get_json(silent=True) or {}
    try:
        value = float(d.get("value"))
        raw = d.get("recorded_at")
        when = datetime.fromisoformat(raw.replace("Z", "+00:00")) if raw else utcnow()
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError, AttributeError):
        return jsonify(error="Enter a valid number and date"), 400

    if not math.isfinite(value) or not 20 <= value <= 600:
        return jsonify(error="Blood sugar must be between 20 and 600 mg/dL"), 400
    if d.get("context") not in CONTEXTS:
        return jsonify(error="Choose when the reading was taken"), 400
    if when > utcnow() + timedelta(minutes=5):
        return jsonify(error="The time can't be in the future"), 400

    row = HealthMeasurement(patient_id=current_patient().id, metric_type=SUGAR, value=value,
                            unit="mg/dL", recorded_at=when, source="manual", context=d["context"])
    db.session.add(row)
    db.session.commit()
    return jsonify(sugar_dict(row)), 201


@sugar_bp.delete("/health/sugar/<int:reading_id>")
@role_required("patient")
def delete_sugar(reading_id):
    row = db.session.get(HealthMeasurement, reading_id)
    if not row or row.metric_type != SUGAR or row.patient_id != current_patient().id:
        return jsonify(error="Reading not found"), 404
    if row.source == "clinic":
        return jsonify(error="This reading belongs to a doctor's visit and can't be deleted"), 403
    db.session.delete(row)
    db.session.commit()
    return jsonify(message="Deleted")


@sugar_bp.get("/doctor/patients/<int:pid>/health/sugar")
@role_required("doctor")
def patient_sugar(pid):
    doctor = current_doctor()
    if not doctor_can_access(doctor.id, pid):
        return jsonify(error="Patient not found"), 404
    if not allowed(doctor.id, pid, "sugar"):
        return jsonify(error="The patient has not shared blood sugar history with you"), 403
    days = _days()
    if days is None:
        return jsonify(error="Invalid days"), 400
    log_access(doctor.id, pid, "sugar")
    return jsonify(sugar_payload(pid, days))