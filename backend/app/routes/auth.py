import hashlib
import re
from datetime import date, timedelta
from flask import Blueprint, request, jsonify, current_app
from flask_jwt_extended import create_access_token, jwt_required, get_jwt_identity
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from ..extensions import db, limiter
from werkzeug.security import check_password_hash, generate_password_hash
from ..models import User, Patient, Doctor, Hospital, HospitalMember, utcnow
from ..codes import normalize_code
from ..passwords import check_password
from ..mailer import send_mail

auth_bp = Blueprint("auth", __name__)

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
GENDERS = {"male", "female", "other"}
BLOOD_GROUPS = {"A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"}
MAX_FAILS = 5
LOCK_TIME = timedelta(minutes=15)
MAIL_GAP = timedelta(seconds=60)
VERIFY_TTL = 48 * 3600
RESET_TTL = 3600

DUMMY_HASH = generate_password_hash("dummy-password")

def to_int(value):
    try:
        return int(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def to_date(value):
    try:
        return date.fromisoformat(value) if value else None
    except (TypeError, ValueError):
        return None


def clean(value):
    value = (value or "").strip() if isinstance(value, str) else value
    return value or None


# ---------- tokens and mail ----------

def serializer(salt):
    return URLSafeTimedSerializer(current_app.config["JWT_SECRET_KEY"], salt=salt)


def pw_stamp(user):
    """Changes whenever the password changes, so a reset link only works once."""
    return hashlib.sha256(user.password_hash.encode()).hexdigest()[:16]


def mail_allowed(user):
    if user.last_mail_at and utcnow() - user.last_mail_at < MAIL_GAP:
        return False
    user.last_mail_at = utcnow()
    return True


def send_verification(user):
    token = serializer("verify").dumps({"id": user.id, "email": user.email})
    link = f"{current_app.config['APP_URL']}/verify-email?token={token}"
    send_mail(user.email, "Confirm your email",
              f"Hello {user.full_name},\n\nConfirm your email to activate your account:\n{link}\n\n"
              "The link works for 48 hours. If you did not register, ignore this message.", link)


def send_reset(user):
    token = serializer("reset").dumps({"id": user.id, "h": pw_stamp(user)})
    link = f"{current_app.config['APP_URL']}/reset-password?token={token}"
    send_mail(user.email, "Reset your password",
              f"Hello {user.full_name},\n\nChoose a new password here:\n{link}\n\n"
              "The link works once, for 1 hour. If you did not ask for this, ignore this message.", link)


def read_token(salt, token, max_age):
    try:
        data = serializer(salt).loads(token or "", max_age=max_age)
        user = db.session.get(User, int(data["id"]))
        return data, user
    except (BadSignature, SignatureExpired, KeyError, TypeError, ValueError):
        return None, None


# ---------- registration and login ----------

@auth_bp.post("/register")
@limiter.limit("10 per hour")
def register():
    d = request.get_json(silent=True) or {}
    email = (d.get("email") or "").strip().lower()
    full_name = (d.get("full_name") or "").strip()
    password = d.get("password") or ""
    role = d.get("role")

    if not full_name or not EMAIL_RE.match(email) or role not in ("patient", "doctor"):
        return jsonify(error="Full name, a valid email and a role are required"), 400
    problems = check_password(password, email, full_name)
    if problems:
        return jsonify(error="Password: " + "; ".join(problems)), 400
    if User.query.filter_by(email=email).first():
        return jsonify(error="That email is already registered"), 409

    gender = clean(d.get("gender"))
    blood_group = clean(d.get("blood_group"))
    if gender and gender not in GENDERS:
        return jsonify(error="Invalid gender"), 400
    if blood_group and blood_group not in BLOOD_GROUPS:
        return jsonify(error="Invalid blood group"), 400

    hospital = None
    code = normalize_code(d.get("hospital_code"))
    if role == "doctor" and code:
        hospital = Hospital.query.filter_by(code=code).first() if len(code) == 8 else None
        if not hospital:
            return jsonify(error="Hospital code not recognised"), 400

    user = User(email=email, full_name=full_name, role=role, phone=clean(d.get("phone")))
    user.set_password(password)
    db.session.add(user)
    db.session.flush()

    if role == "patient":
        db.session.add(Patient(user_id=user.id, date_of_birth=to_date(d.get("date_of_birth")),
                               gender=gender, blood_group=blood_group))
    else:
        doctor = Doctor(
            user_id=user.id, specialization=clean(d.get("specialization")),
            license_number=clean(d.get("license_number")), location=clean(d.get("location")),
            years_of_experience=to_int(d.get("years_of_experience")),
            qualifications=clean(d.get("qualifications")))
        db.session.add(doctor)
        db.session.flush()
        if hospital:
            db.session.add(HospitalMember(hospital_id=hospital.id, doctor_id=doctor.id))

    user.last_mail_at = utcnow()
    db.session.commit()
    send_verification(user)
    return jsonify(message="Account created. Check your email to confirm it."), 201


@auth_bp.post("/login")
@limiter.limit("10 per hour")
def login():
    d = request.get_json(silent=True) or {}
    user = User.query.filter_by(email=(d.get("email") or "").strip().lower()).first()
    generic = jsonify(error="Incorrect email or password, or the account is temporarily locked. "
                            "If you tried several times, wait 15 minutes."), 401

    if user and user.locked_until and user.locked_until > utcnow():
        user.check_password(d.get("password") or "")      # same work as a normal attempt
        return generic

    if not user:
        check_password_hash(DUMMY_HASH, d.get("password") or "")   # same timing for unknown emails
        return generic
    if not user.check_password(d.get("password") or ""):
        user.failed_logins = (user.failed_logins or 0) + 1
        if user.failed_logins >= MAX_FAILS:
            user.locked_until, user.failed_logins = utcnow() + LOCK_TIME, 0
        db.session.commit()
        return generic

    if not user.email_verified_at:
        return jsonify(error="Please confirm your email first. Check your inbox for the link.",
                       code="unverified"), 403

    cancelled = user.deletion_requested_at is not None      # signing in cancels a pending deletion
    user.failed_logins, user.locked_until, user.deletion_requested_at = 0, None, None
    db.session.commit()
    token = create_access_token(identity=str(user.id), additional_claims={"role": user.role})
    return jsonify(token=token, user=user.to_dict(), deletion_cancelled=cancelled)


@auth_bp.get("/me")
@jwt_required()
def me():
    user = db.session.get(User, int(get_jwt_identity()))
    if not user:
        return jsonify(error="User not found"), 401
    return jsonify(user.to_dict())


# ---------- email verification, reset, change ----------

@auth_bp.post("/verify-email")
def verify_email():
    data, user = read_token("verify", (request.get_json(silent=True) or {}).get("token"), VERIFY_TTL)
    if not user or user.email != data.get("email"):
        return jsonify(error="This link is invalid or has expired. Ask for a new one on the sign-in page."), 400
    if not user.email_verified_at:
        user.email_verified_at = utcnow()
        db.session.commit()
    return jsonify(message="Email confirmed. You can sign in now.")


@auth_bp.post("/resend-verification")
@limiter.limit("5 per hour")
def resend_verification():
    email = ((request.get_json(silent=True) or {}).get("email") or "").strip().lower()
    user = User.query.filter_by(email=email).first()
    if user and not user.email_verified_at and mail_allowed(user):
        db.session.commit()
        send_verification(user)
    return jsonify(message="If that account needs confirming, a new email is on its way.")


@auth_bp.post("/forgot")
@limiter.limit("5 per hour")
def forgot():
    email = ((request.get_json(silent=True) or {}).get("email") or "").strip().lower()
    user = User.query.filter_by(email=email).first()
    if user and mail_allowed(user):
        db.session.commit()
        send_reset(user)
    return jsonify(message="If that email has an account, a reset link is on its way.")


@auth_bp.post("/reset")
def reset():
    d = request.get_json(silent=True) or {}
    data, user = read_token("reset", d.get("token"), RESET_TTL)
    if not user or data.get("h") != pw_stamp(user):
        return jsonify(error="This link is invalid, has expired, or was already used."), 400
    password = d.get("password") or ""
    problems = check_password(password, user.email, user.full_name)
    if problems:
        return jsonify(error="Password: " + "; ".join(problems)), 400
    user.set_password(password)
    user.password_changed_at = utcnow()
    user.failed_logins, user.locked_until = 0, None
    if not user.email_verified_at:        # they proved they own the mailbox
        user.email_verified_at = utcnow()
    db.session.commit()
    return jsonify(message="Password updated. You can sign in now.")


@auth_bp.post("/password")
@jwt_required()
def change_password():
    user = db.session.get(User, int(get_jwt_identity()))
    d = request.get_json(silent=True) or {}
    if not user.check_password(d.get("current_password") or ""):
        return jsonify(error="Your current password is not correct"), 400
    new = d.get("new_password") or ""
    if new == d.get("current_password"):
        return jsonify(error="Choose a password different from the current one"), 400
    problems = check_password(new, user.email, user.full_name)
    if problems:
        return jsonify(error="Password: " + "; ".join(problems)), 400
    user.set_password(new)
    user.password_changed_at = utcnow()      # signs out every other session
    db.session.commit()
    token = create_access_token(identity=str(user.id), additional_claims={"role": user.role})
    return jsonify(message="Password changed. Other devices were signed out.", token=token)