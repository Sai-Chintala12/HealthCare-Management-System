from datetime import datetime, timedelta
from flask import Blueprint, jsonify
from ..extensions import db
from ..models import (Appointment, Episode, Visit, Patient, CareRelationship, HospitalMember,
                      HistoryRequest, Referral, Notification, WearableDevice, HealthMeasurement, utcnow)
from ..security import role_required, current_patient, current_doctor, doctor_can_access

from .appointments import appt_dict, zone, release_unsettled, ACTIVE, local_dt
from .health import latest_for
from .history import REQUEST_TTL

dashboard_bp = Blueprint("dashboard", __name__)
FOLLOW_UP_WINDOW = timedelta(days=7)
REQUEST_TTL = timedelta(days=7)


def today():
    return datetime.now(zone(None)).date()


def iso(d):
    return d.isoformat() if d else None


@dashboard_bp.get("/dashboard")
@role_required("patient")
def patient_dashboard():
    release_unsettled()
    p, now = current_patient(), utcnow()

    nxt = (Appointment.query.filter(Appointment.patient_id == p.id, Appointment.status.in_(ACTIVE),
                                    Appointment.start_at > now).order_by(Appointment.start_at).first())
    future = [Appointment.patient_id == p.id, Appointment.start_at > now]
    to_ack = Appointment.query.filter(*future, Appointment.status == "approved",
                                      Appointment.acknowledged_at.is_(None)).count()
    proposed = Appointment.query.filter(*future, Appointment.status == "proposed").count()

    follow_ups = []
    for ep in Episode.query.filter_by(patient_id=p.id, status="active").all():
        visits = sorted(ep.visits, key=lambda v: (v.visit_date, v.id))
        if visits and visits[-1].follow_up_date:
            due = visits[-1].follow_up_date
            follow_ups.append({"title": ep.title, "date": iso(due), "overdue": due < today()})
    follow_ups.sort(key=lambda f: f["date"])

    sugar = (HealthMeasurement.query.filter_by(patient_id=p.id, metric_type="sugar_level")
             .order_by(HealthMeasurement.recorded_at.desc()).first())
    last_sync = (WearableDevice.query.filter_by(patient_id=p.id)
                 .order_by(WearableDevice.last_sync.desc().nullslast()).first())
    live = latest_for(p.id)

    return jsonify(
        name=p.user.full_name,
        next_appointment=appt_dict(nxt, "patient") if nxt else None,
        attention={
            "to_acknowledge": to_ack,
            "proposed": proposed,
            "invitations": CareRelationship.query.filter_by(patient_id=p.id, status="invited").count(),
            "referrals": Referral.query.filter_by(patient_id=p.id, status="open").count(),
            "history_requests": HistoryRequest.query.filter(
                HistoryRequest.patient_id == p.id, HistoryRequest.status == "pending",
                HistoryRequest.created_at > now - REQUEST_TTL).count(),
            "unread": Notification.query.filter_by(user_id=p.user_id, read_at=None).count(),
        },
        metrics=live["metrics"], last_update=live["last_update"],
        sugar={"value": sugar.value, "context": sugar.context, "recorded_at": sugar.recorded_at.isoformat()} if sugar else None,
        device={"has_device": last_sync is not None,
                "connected": bool(last_sync and last_sync.last_sync and now - last_sync.last_sync < timedelta(seconds=60))},
        care_team=CareRelationship.query.filter_by(patient_id=p.id, status="accepted").count(),
        follow_ups=follow_ups[:5],
    )


@dashboard_bp.get("/doctor/dashboard")
@role_required("doctor")
def doctor_dashboard():
    release_unsettled()
    d, now = current_doctor(), utcnow()

    z = zone(None)
    midnight = local_dt(today(), datetime.min.time(), z)
    todays = (Appointment.query.filter(Appointment.doctor_id == d.id, Appointment.status == "approved",
                                       Appointment.start_at >= midnight,
                                       Appointment.start_at < midnight + timedelta(days=1))
              .order_by(Appointment.start_at).all())

    mine = [Appointment.doctor_id == d.id, Appointment.start_at > now]
    connected = {r.patient_id for r in CareRelationship.query.filter_by(doctor_id=d.id, status="accepted")
                 if doctor_can_access(d.id, r.patient_id)}

    latest = {}                      # this doctor's most recent visit in each active problem
    rows = (Visit.query.join(Episode, Visit.episode_id == Episode.id)
            .filter(Visit.doctor_id == d.id, Episode.status == "active",
                    Visit.patient_id.in_(connected or {0}))
            .order_by(Visit.visit_date, Visit.id).all())
    for v in rows:
        latest[v.episode_id] = v
    soon, follow_ups = today() + FOLLOW_UP_WINDOW, []
    for v in latest.values():
        if v.follow_up_date and v.follow_up_date <= soon:
            patient = db.session.get(Patient, v.patient_id)
            follow_ups.append({"patient_id": v.patient_id, "patient": patient.user.full_name,
                               "title": v.episode.title, "date": iso(v.follow_up_date),
                               "overdue": v.follow_up_date < today()})
    follow_ups.sort(key=lambda f: f["date"])

    return jsonify(
        name=d.user.full_name,
        today=[appt_dict(a, "doctor") for a in todays],
        attention={
            "appointment_requests": Appointment.query.filter(*mine, Appointment.status == "pending").count(),
            "reschedules": Appointment.query.filter(*mine, Appointment.status == "approved",
                                                    Appointment.reschedule_requested_at.isnot(None)).count(),
            "not_acknowledged": Appointment.query.filter(*mine, Appointment.status == "approved",
                                                         Appointment.acknowledged_at.is_(None)).count(),
            "patient_requests": CareRelationship.query.filter_by(doctor_id=d.id, status="pending").count(),
            "hospital_approvals": HospitalMember.query.filter_by(doctor_id=d.id, status="pending").count(),
            "unread": Notification.query.filter_by(user_id=d.user_id, read_at=None).count(),
        },
        patients=len(connected),
        follow_ups=follow_ups[:8],
    )