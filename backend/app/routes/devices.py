import hmac
import math
import os
import secrets
from datetime import datetime, timedelta, timezone
from flask import Blueprint, request, jsonify
from ..extensions import db
from ..models import WearableDevice, HealthMeasurement, utcnow
from ..metrics import METRICS, DEVICE_METRICS
from ..security import role_required, current_patient

devices_bp = Blueprint("devices", __name__)
MAX_BATCH = 10000


def device_dict(d):
    connected = bool(d.last_sync and utcnow() - d.last_sync < timedelta(seconds=60))
    return {
        "id": d.id, "provider": d.provider, "device_name": d.device_name,
        "last_sync": d.last_sync.isoformat() if d.last_sync else None,
        "connected": connected,
    }


# ---------- Patient manages their devices ----------

@devices_bp.get("/devices")
@role_required("patient")
def list_devices():
    ds = (WearableDevice.query.filter_by(patient_id=current_patient().id)
          .order_by(WearableDevice.created_at).all())
    return jsonify([device_dict(d) for d in ds])


@devices_bp.post("/devices/demo")
@role_required("patient")
def connect_demo():
    patient = current_patient()
    if WearableDevice.query.filter_by(patient_id=patient.id, provider="simulator").first():
        return jsonify(error="A demo device is already connected"), 409
    d = WearableDevice(patient_id=patient.id, provider="simulator",
                       device_name="Demo smart ring", device_key=secrets.token_urlsafe(32))
    db.session.add(d)
    db.session.commit()
    return jsonify(device_dict(d)), 201


@devices_bp.delete("/devices/<int:device_id>")
@role_required("patient")
def disconnect(device_id):
    d = db.session.get(WearableDevice, device_id)
    if not d or d.patient_id != current_patient().id:
        return jsonify(error="Device not found"), 404
    db.session.delete(d)  # stops new readings; existing health data is kept
    db.session.commit()
    return jsonify(message="Device disconnected")


# ---------- Device ingestion (simulator now, real ring later) ----------

def _parse_time(value):
    if not value:
        return utcnow()
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


@devices_bp.post("/devices/ingest")
def ingest():
    key = request.headers.get("X-Device-Key", "")
    device = WearableDevice.query.filter_by(device_key=key).first() if key else None
    if not device:
        return jsonify(error="Invalid device key"), 401

    payload = request.get_json(silent=True)
    items = payload if isinstance(payload, list) else [payload] if isinstance(payload, dict) else None
    if not items or len(items) > MAX_BATCH:
        return jsonify(error=f"Send 1 to {MAX_BATCH} measurements"), 400

    rows = []
    for m in items:
        if not isinstance(m, dict) or m.get("metric_type") not in DEVICE_METRICS:
            return jsonify(error="Unsupported or missing metric_type"), 400
        try:
            value = float(m["value"])
            recorded_at = _parse_time(m.get("recorded_at"))
        except (KeyError, TypeError, ValueError):
            return jsonify(error="Each item needs a numeric value and an ISO recorded_at"), 400
        if not math.isfinite(value):
            return jsonify(error="Invalid value"), 400
        rows.append(HealthMeasurement(
            patient_id=device.patient_id, metric_type=m["metric_type"], value=value,
            unit=METRICS[m["metric_type"]]["unit"], recorded_at=recorded_at, source=device.provider))

    db.session.add_all(rows)
    device.last_sync = utcnow()
    db.session.commit()
    return jsonify(saved=len(rows)), 201


# ---------- Internal: lets the simulator discover devices ----------

def _last(patient_id, metric):
    return (HealthMeasurement.query.filter_by(patient_id=patient_id, metric_type=metric)
            .order_by(HealthMeasurement.recorded_at.desc()).first())


@devices_bp.get("/devices/internal/active")
def internal_active():
    secret = os.environ.get("SIMULATOR_SECRET", "")
    given = request.headers.get("X-Simulator-Secret", "")
    if not secret or not hmac.compare_digest(given.encode(), secret.encode()):
        return jsonify(error="Unauthorized"), 401

    out = []
    for d in WearableDevice.query.filter_by(provider="simulator").all():
        hb, steps = _last(d.patient_id, "heartbeat"), _last(d.patient_id, "steps")
        cal, sleep = _last(d.patient_id, "calories"), _last(d.patient_id, "sleep_hours")
        out.append({
            "device_key": d.device_key,
            "has_history": hb is not None,
            "last_steps": steps.value if steps else None,
            "last_steps_at": steps.recorded_at.isoformat() if steps else None,
            "last_calories": cal.value if cal else None,
            "last_calories_at": cal.recorded_at.isoformat() if cal else None,
            "last_sleep_at": sleep.recorded_at.isoformat() if sleep else None,
        })
    return jsonify(out)