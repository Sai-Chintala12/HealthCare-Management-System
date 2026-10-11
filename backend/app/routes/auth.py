import re
from datetime import date
from flask import Blueprint, request, jsonify
from flask_jwt_extended import create_access_token, jwt_required, get_jwt_identity
from ..extensions import db
from ..models import User, Patient, Doctor

auth_bp = Blueprint("auth", __name__)

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
GENDERS = {"male", "female", "other"}
BLOOD_GROUPS = {"A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"}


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


@auth_bp.post("/register")
def register():
    d = request.get_json(silent=True) or {}
    email = (d.get("email") or "").strip().lower()
    full_name = (d.get("full_name") or "").strip()
    password = d.get("password") or ""
    role = d.get("role")

    if not full_name or not EMAIL_RE.match(email) or role not in ("patient", "doctor"):
        return jsonify(error="Full name, a valid email and a role are required"), 400
    if len(password) < 8:
        return jsonify(error="Password must be at least 8 characters"), 400
    if User.query.filter_by(email=email).first():
        return jsonify(error="That email is already registered"), 409

    gender = clean(d.get("gender"))
    blood_group = clean(d.get("blood_group"))
    if gender and gender not in GENDERS:
        return jsonify(error="Invalid gender"), 400
    if blood_group and blood_group not in BLOOD_GROUPS:
        return jsonify(error="Invalid blood group"), 400

    user = User(email=email, full_name=full_name, role=role, phone=clean(d.get("phone")))
    user.set_password(password)
    db.session.add(user)
    db.session.flush()  # gives us user.id

    if role == "patient":
        db.session.add(Patient(
            user_id=user.id,
            date_of_birth=to_date(d.get("date_of_birth")),
            gender=gender,
            blood_group=blood_group,
        ))
    else:
        db.session.add(Doctor(
            user_id=user.id,
            specialization=clean(d.get("specialization")),
            license_number=clean(d.get("license_number")),
            location=clean(d.get("location")),
            years_of_experience=to_int(d.get("years_of_experience")),
            qualifications=clean(d.get("qualifications")),
        ))

    db.session.commit()
    return jsonify(message="Account created"), 201


@auth_bp.post("/login")
def login():
    d = request.get_json(silent=True) or {}
    user = User.query.filter_by(email=(d.get("email") or "").strip().lower()).first()

    if not user or not user.check_password(d.get("password") or ""):
        return jsonify(error="Incorrect email or password"), 401

    token = create_access_token(identity=str(user.id), additional_claims={"role": user.role})
    return jsonify(token=token, user=user.to_dict())


@auth_bp.get("/me")
@jwt_required()
def me():
    user = db.session.get(User, int(get_jwt_identity()))
    if not user:
        return jsonify(error="User not found"), 401
    return jsonify(user.to_dict())