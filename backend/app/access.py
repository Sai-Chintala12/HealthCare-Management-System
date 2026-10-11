from datetime import timedelta
from sqlalchemy import or_
from .extensions import db
from .models import CareRelationship, EmergencyAccess, AccessLog, HistoryGrant, utcnow

LOG_WINDOW = timedelta(minutes=30)   # one log entry per viewing session


def emergency_until(did, pid):
    row = (EmergencyAccess.query
           .filter(EmergencyAccess.doctor_id == did, EmergencyAccess.patient_id == pid,
                   EmergencyAccess.expires_at > utcnow())
           .order_by(EmergencyAccess.expires_at.desc()).first())
    return row.expires_at if row else None


def doctor_permissions(did, pid):
    """What a CONNECTED doctor may see. None if not connected."""
    rel = CareRelationship.query.filter_by(doctor_id=did, patient_id=pid, status="accepted").first()
    if not rel:
        return None
    until = emergency_until(did, pid)
    return {"live": rel.perm_live or bool(until), "sugar": rel.perm_sugar,
            "safety": rel.perm_safety or bool(until), "emergency_until": until}


def allowed(did, pid, key):
    p = doctor_permissions(did, pid)
    return bool(p and p[key])


def active_grants(did, pid):
    """Shared-history grants that are not revoked and not expired."""
    return (HistoryGrant.query
            .filter(HistoryGrant.doctor_id == did, HistoryGrant.patient_id == pid,
                    HistoryGrant.revoked_at.is_(None),
                    or_(HistoryGrant.expires_at.is_(None), HistoryGrant.expires_at > utcnow()))
            .all())


def log_access(did, pid, area):
    """Log a view, at most once per 30 minutes per doctor, patient and area."""
    recent = (AccessLog.query
              .filter(AccessLog.doctor_id == did, AccessLog.patient_id == pid, AccessLog.area == area,
                      AccessLog.emergency.is_(False), AccessLog.created_at >= utcnow() - LOG_WINDOW)
              .first())
    if recent:
        return
    db.session.add(AccessLog(doctor_id=did, patient_id=pid, area=area))
    db.session.commit()