from ..security import json_body
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt, get_jwt_identity
from sqlalchemy.exc import IntegrityError
from ..extensions import db
from ..models import Notification, NotificationPref, utcnow
from ..notify import KINDS, wants_email, discard_pending
from .appointments import create_reminders

notifications_bp = Blueprint("notifications", __name__)


def me():
    return int(get_jwt_identity())


@notifications_bp.get("/notifications")
@jwt_required()
def list_notifications():
    if get_jwt().get("role") in ("patient", "doctor"):
        create_reminders()
        try:
            db.session.commit()
        except IntegrityError:          # another request made the same reminder at the same moment
            db.session.rollback()
            discard_pending()
    rows = (Notification.query.filter_by(user_id=me())
            .order_by(Notification.created_at.desc()).limit(30).all())
    unread = Notification.query.filter_by(user_id=me(), read_at=None).count()
    return jsonify(unread=unread, items=[{
        "id": n.id, "kind": n.kind, "title": n.title, "body": n.body, "link": n.link,
        "created_at": n.created_at.isoformat(), "read": n.read_at is not None} for n in rows])


@notifications_bp.post("/notifications/<int:nid>/read")
@jwt_required()
def mark_read(nid):
    n = db.session.get(Notification, nid)
    if not n or n.user_id != me():
        return jsonify(error="Not found"), 404
    n.read_at = n.read_at or utcnow()
    db.session.commit()
    return jsonify(message="Done")


@notifications_bp.post("/notifications/read-all")
@jwt_required()
def read_all():
    Notification.query.filter_by(user_id=me(), read_at=None).update({"read_at": utcnow()})
    db.session.commit()
    return jsonify(message="Done")


@notifications_bp.get("/notifications/prefs")
@jwt_required()
def get_prefs():
    return jsonify([{"kind": k, "label": v[0], "hint": v[1], "email": wants_email(me(), k)}
                    for k, v in KINDS.items()])


@notifications_bp.put("/notifications/prefs")
@jwt_required()
def set_pref():
    d = json_body()
    kind, value = d.get("kind"), d.get("email")
    if kind not in KINDS or not isinstance(value, bool):
        return jsonify(error="Invalid choice"), 400
    p = NotificationPref.query.filter_by(user_id=me(), kind=kind).first()
    if p:
        p.email = value
    else:
        db.session.add(NotificationPref(user_id=me(), kind=kind, email=value))
    db.session.commit()
    return jsonify(message="Saved")