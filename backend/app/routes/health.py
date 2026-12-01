from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from flask import Blueprint, request, jsonify, current_app
from sqlalchemy import and_, func
from ..extensions import db
from ..models import HealthMeasurement, utcnow
from ..metrics import METRICS
from ..security import role_required, current_patient, current_doctor, doctor_can_access
from ..access import allowed, log_access

health_bp = Blueprint("health", __name__)
VALID_DAYS = {0, 1, 7, 30, 90}   # 0 = live (last 60 raw readings), 1 = hourly, others = daily


def latest_for(patient_id, include_sugar=True):
    q = (db.session.query(HealthMeasurement.metric_type.label("m"),
                          func.max(HealthMeasurement.recorded_at).label("t"))
         .filter(HealthMeasurement.patient_id == patient_id))
    if not include_sugar:
        q = q.filter(HealthMeasurement.metric_type != "sugar_level")
    newest = q.group_by(HealthMeasurement.metric_type).subquery()
    rows = (HealthMeasurement.query
            .join(newest, and_(HealthMeasurement.metric_type == newest.c.m,
                               HealthMeasurement.recorded_at == newest.c.t))
            .filter(HealthMeasurement.patient_id == patient_id).all())
    metrics = {r.metric_type: {"value": r.value, "unit": r.unit,
                               "recorded_at": r.recorded_at.isoformat()} for r in rows}
    last = max((r.recorded_at for r in rows), default=None)
    return {"metrics": metrics, "last_update": last.isoformat() if last else None}


def series_for(patient_id, metric, days):
    base = HealthMeasurement.query.filter_by(
        patient_id=patient_id,
        metric_type=metric
    )

    if days == 0:
        rows = base.order_by(
            HealthMeasurement.recorded_at.desc()
        ).limit(60).all()
        rows.reverse()
        return [{"t": r.recorded_at.isoformat(), "value": r.value} for r in rows]

    local = func.timezone(
        current_app.config["APP_TZ"],
        HealthMeasurement.recorded_at
    )

    if days == 1:
        since = utcnow() - timedelta(hours=24)
    else:
        midnight = datetime.now(
            ZoneInfo(current_app.config["APP_TZ"])
        ).replace(hour=0, minute=0, second=0, microsecond=0)
        since = midnight - timedelta(days=days - 1)

    bucket = func.date_trunc("hour" if days == 1 else "day", local)

    agg = (
        func.max(HealthMeasurement.value)
        if METRICS[metric]["agg"] == "max"
        else func.avg(HealthMeasurement.value)
    )

    rows = (
        db.session.query(bucket.label("bucket"), agg.label("val"))
        .filter(
            HealthMeasurement.patient_id == patient_id,
            HealthMeasurement.metric_type == metric,
            HealthMeasurement.recorded_at >= since
        )
        .group_by(bucket)
        .order_by(bucket)
        .all()
    )

    return [
        {"t": r.bucket.isoformat(), "value": round(float(r.val), 1)}
        for r in rows
    ]

def _query_args():
    metric = request.args.get("metric")
    try:
        days = int(request.args.get("days", 0))
    except ValueError:
        return None
    return (metric, days) if metric in METRICS and days in VALID_DAYS else None


# ---------- Patient: own data ----------

@health_bp.get("/health/latest")
@role_required("patient")
def my_latest():
    return jsonify(latest_for(current_patient().id))


@health_bp.get("/health/series")
@role_required("patient")
def my_series():
    args = _query_args()
    if not args:
        return jsonify(error="Invalid metric or days"), 400
    return jsonify(series_for(current_patient().id, *args))


# ---------- Doctor: accepted patients, and only if the patient allows live data ----------

def live_gate(pid):
    doctor = current_doctor()
    if not doctor_can_access(doctor.id, pid):
        return None, (jsonify(error="Patient not found"), 404)
    if not allowed(doctor.id, pid, "live"):
        return None, (jsonify(error="The patient has not shared live data with you"), 403)
    return doctor, None


@health_bp.get("/doctor/patients/<int:pid>/health/latest")
@role_required("doctor")
def patient_latest(pid):
    doctor, err = live_gate(pid)
    if err:
        return err
    log_access(doctor.id, pid, "live")
    return jsonify(latest_for(pid, include_sugar=allowed(doctor.id, pid, "sugar")))


@health_bp.get("/doctor/patients/<int:pid>/health/series")
@role_required("doctor")
def patient_series(pid):
    doctor, err = live_gate(pid)
    if err:
        return err
    args = _query_args()
    if not args:
        return jsonify(error="Invalid metric or days"), 400
    if args[0] == "sugar_level" and not allowed(doctor.id, pid, "sugar"):
        return jsonify(error="The patient has not shared blood sugar history with you"), 403
    return jsonify(series_for(pid, *args))


def patient_series(pid):
    doctor, err = live_gate(pid)
    if err:
        return err
    args = _query_args()
    if not args:
        return jsonify(error="Invalid metric or days"), 400
    if args[0] == "sugar_level" and not allowed(doctor.id, pid, "sugar"):
        return jsonify(error="The patient has not shared blood sugar history with you"), 403
    return jsonify(series_for(pid, *args))