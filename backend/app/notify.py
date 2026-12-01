from flask import g, current_app
from .extensions import db
from .models import Notification, NotificationPref, User, Patient, Doctor
from .mailer import send_mail

# kind: (label, hint, email on by default)
KINDS = {
    "appointment": ("Appointments", "Requests, answers, new times and cancellations", True),
    "reminder": ("Reminders", "A confirmed appointment within the next 24 hours", True),
    "access": ("Privacy alerts", "Emergency access to your health data", True),
    "request": ("Requests and invitations", "Patient requests, invitations, suggested doctors, hospital approvals", False),
    "share": ("Sharing", "Documents and older history shared with you or by you", False),
}


def patient_uid(pid):
    with db.session.no_autoflush:
        p = db.session.get(Patient, pid)
        return p.user_id if p else None


def doctor_uid(did):
    with db.session.no_autoflush:
        d = db.session.get(Doctor, did)
        return d.user_id if d else None


def wants_email(user_id, kind):
    p = NotificationPref.query.filter_by(user_id=user_id, kind=kind).first()
    return p.email if p else KINDS[kind][2]


def notify(user_id, kind, title, body=None, link=None, ref=None):
    """Save a notification. The email is queued and sent only after the request succeeds.
    Never put free text such as reasons or notes in `body`."""
    if not user_id or kind not in KINDS:
        return
    with db.session.no_autoflush:
        user = db.session.get(User, user_id)
        if not user or user.deleted_at:
            return
        db.session.add(Notification(user_id=user_id, kind=kind, title=title[:150],
                                    body=(body or None) and body[:400], link=link, ref=ref))
        if user.email_verified_at and wants_email(user_id, kind):
            g.setdefault("pending_mail", []).append((user.email, user.full_name, title, body, link))


def deliver_pending():
    for to, name, title, body, link in g.pop("pending_mail", []):
        text = f"Hello {name},\n\n{title}\n{body or ''}\n\n"
        if link:
            text += f"Open it here: {current_app.config['APP_URL']}{link}\n\n"
        text += "You can choose which emails you get in Settings."
        send_mail(to, title, text)


def discard_pending():
    g.pop("pending_mail", None)