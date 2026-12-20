from ..security import json_body
from datetime import date
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from ..extensions import db, limiter
from ..models import User, utcnow
from ..deletion import blocker, GRACE
from ..mailer import send_mail
from .auth import clean, GENDERS, BLOOD_GROUPS

account_bp = Blueprint("account", __name__)


def num(raw, lo, hi):
    """Empty -> None. Not a number or out of range -> ValueError."""
    if raw in (None, ""):
        return None
    x = float(raw)
    if not lo <= x <= hi:        # also rejects NaN
        raise ValueError
    return x


def text(d, key, n):
    return (d.get(key) or "").strip()[:n] or None


@account_bp.put("/profile")
@jwt_required()
def update_profile():
    user = db.session.get(User, int(get_jwt_identity()))
    d = json_body()
    name = (d.get("full_name") or "").strip()
    if not 2 <= len(name) <= 120:
        return jsonify(error="Enter your full name"), 400

    fields = {}
    try:
        if user.role == "patient":
            raw = d.get("date_of_birth")
            dob = date.fromisoformat(raw) if raw else None
            if dob and (dob > date.today() or dob.year < 1900):
                raise ValueError
            gender, blood = clean(d.get("gender")), clean(d.get("blood_group"))
            if (gender and gender not in GENDERS) or (blood and blood not in BLOOD_GROUPS):
                raise ValueError
            fields = {"date_of_birth": dob, "gender": gender, "blood_group": blood,
                      "height_cm": num(d.get("height_cm"), 30, 260), "weight_kg": num(d.get("weight_kg"), 2, 500)}
        elif user.role == "doctor":
            years = num(d.get("years_of_experience"), 0, 70)
            fields = {"specialization": text(d, "specialization", 120), "license_number": text(d, "license_number", 60),
                      "location": text(d, "location", 255), "qualifications": text(d, "qualifications", 255),
                      "bio": text(d, "bio", 2000), "availability": text(d, "availability", 255),
                      "years_of_experience": int(years) if years is not None else None}
    except (TypeError, ValueError):
        return jsonify(error="Please check the values you entered (dates, height, weight, experience)"), 400

    user.full_name, user.phone = name, text(d, "phone", 30)
    profile = user.patient if user.role == "patient" else user.doctor
    for key, value in fields.items():
        setattr(profile, key, value)
    db.session.commit()
    return jsonify(user.to_dict())


@account_bp.post("/profile/delete-request")
@limiter.limit("5 per 10 minutes")
@jwt_required()
def request_delete():
    user = db.session.get(User, int(get_jwt_identity()))
    d = json_body()
    if not user.check_password(d.get("password") or ""):
        return jsonify(error="Your password is not correct"), 400
    if d.get("confirm") != "DELETE":
        return jsonify(error="Type DELETE to confirm"), 400
    why = blocker(user)
    if why:
        return jsonify(error=why), 409

    user.deletion_requested_at = utcnow()
    user.password_changed_at = utcnow()          # signs out every session
    db.session.commit()
    on = (utcnow() + GRACE).strftime("%B %d, %Y")
    send_mail(user.email, "Your account will be deleted",
              f"Hello {user.full_name},\n\nYour account is scheduled for deletion on {on}.\n"
              "To keep it, just sign in before then. Signing in cancels the deletion.\n\n"
              "If you did not ask for this, sign in now and change your password.")
    return jsonify(message=f"Deletion scheduled for {on}. Sign in before then to cancel it.")