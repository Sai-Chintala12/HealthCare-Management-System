from datetime import datetime, timezone
from werkzeug.security import generate_password_hash, check_password_hash
from .extensions import db


def utcnow():
    return datetime.now(timezone.utc)


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False)          # 'patient' | 'doctor'
    full_name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(30))
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow)
    email_verified_at = db.Column(db.DateTime(timezone=True))
    failed_logins = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    locked_until = db.Column(db.DateTime(timezone=True))
    password_changed_at = db.Column(db.DateTime(timezone=True))
    last_mail_at = db.Column(db.DateTime(timezone=True))
    deleted_at = db.Column(db.DateTime(timezone=True))
    deletion_requested_at = db.Column(db.DateTime(timezone=True))    
    patient = db.relationship("Patient", backref="user", uselist=False, cascade="all, delete-orphan")
    doctor = db.relationship("Doctor", backref="user", uselist=False, cascade="all, delete-orphan")

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def to_dict(self):
        """User + role-specific profile in one object (never includes the password)."""
        data = {
            "id": self.id,
            "email": self.email,
            "role": self.role,
            "full_name": self.full_name,
            "phone": self.phone,
        }
        profile = self.patient if self.role == "patient" else self.doctor
        if profile:
            data.update(profile.to_dict())
        return data


class Patient(db.Model):
    __tablename__ = "patients"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), unique=True, nullable=False)
    date_of_birth = db.Column(db.Date)
    gender = db.Column(db.String(20))
    blood_group = db.Column(db.String(5))
    height_cm = db.Column(db.Float)
    weight_kg = db.Column(db.Float)
    allow_ai = db.Column(db.Boolean, nullable=False, default=False, server_default="false")

    def to_dict(self):
        return {
            "patient_id": self.id,
            "date_of_birth": self.date_of_birth.isoformat() if self.date_of_birth else None,
            "gender": self.gender,
            "blood_group": self.blood_group,
            "height_cm": self.height_cm,
            "weight_kg": self.weight_kg,
        }


class Doctor(db.Model):
    __tablename__ = "doctors"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), unique=True, nullable=False)
    specialization = db.Column(db.String(120))
    license_number = db.Column(db.String(60))
    location = db.Column(db.String(255))
    years_of_experience = db.Column(db.Integer)
    qualifications = db.Column(db.String(255))
    bio = db.Column(db.Text)
    availability = db.Column(db.String(255))
    multi_location = db.Column(db.Boolean, nullable=False, default=False, server_default="false")
    share_location = db.Column(db.Boolean, nullable=False, default=True, server_default="true")
    
    def to_dict(self):
        return {
            "doctor_id": self.id,
            "specialization": self.specialization,
            "license_number": self.license_number,
            "location": self.location,
            "years_of_experience": self.years_of_experience,
            "qualifications": self.qualifications,
            "bio": self.bio,
            "availability": self.availability,
        }


class CareRelationship(db.Model):
    __tablename__ = "care_relationships"

    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey("patients.id"), nullable=False, index=True)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctors.id"), nullable=False, index=True)
    status = db.Column(db.String(20), nullable=False, default="pending")  # pending|accepted|rejected|removed
    message = db.Column(db.String(500))
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow)
    responded_at = db.Column(db.DateTime(timezone=True))
    perm_live = db.Column(db.Boolean, nullable=False, default=True, server_default="true")
    perm_sugar = db.Column(db.Boolean, nullable=False, default=False, server_default="false")
    perm_safety = db.Column(db.Boolean, nullable=False, default=True, server_default="true")

    patient = db.relationship("Patient", backref="relationships")
    doctor = db.relationship("Doctor", backref="relationships")

    def to_dict(self):
        return {
            "id": self.id,
            "patient_id": self.patient_id,
            "doctor_id": self.doctor_id,
            "status": self.status,
            "message": self.message,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "responded_at": self.responded_at.isoformat() if self.responded_at else None,
        }

class WearableDevice(db.Model):
    __tablename__ = "wearable_devices"

    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey("patients.id"), nullable=False, index=True)
    provider = db.Column(db.String(30), nullable=False, default="simulator")  # simulator | apple_health | fitbit ...
    device_name = db.Column(db.String(80))
    device_key = db.Column(db.String(80), unique=True, nullable=False, index=True)
    last_sync = db.Column(db.DateTime(timezone=True))
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow)


class HealthMeasurement(db.Model):
    __tablename__ = "health_measurements"

    id = db.Column(db.BigInteger, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey("patients.id"), nullable=False)
    metric_type = db.Column(db.String(40), nullable=False)
    value = db.Column(db.Float, nullable=False)
    unit = db.Column(db.String(20), nullable=False)
    recorded_at = db.Column(db.DateTime(timezone=True), nullable=False)
    source = db.Column(db.String(30))
    context = db.Column(db.String(20))   # fasting | before_meal | after_meal | bedtime (sugar only)
    visit_id = db.Column(db.Integer)   # set when the reading came from a visit

    __table_args__ = (
        db.Index("ix_hm_patient_metric_time", "patient_id", "metric_type", "recorded_at"),
    )

class MedicalDocument(db.Model):
    __tablename__ = "medical_documents"

    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey("patients.id"), nullable=False, index=True)
    uploaded_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    doc_type = db.Column(db.String(20), nullable=False)   # xray | scan | lab_report | prescription | other
    title = db.Column(db.String(150), nullable=False)
    document_date = db.Column(db.Date)                    # when the test/report was done
    original_name = db.Column(db.String(255), nullable=False)
    storage_key = db.Column(db.String(100), nullable=False)
    mime_type = db.Column(db.String(50), nullable=False)
    size_bytes = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow)

    uploader = db.relationship("User")
    notes = db.relationship("DocumentNote", backref="document", cascade="all, delete-orphan",
                            order_by="DocumentNote.created_at")


class DocumentNote(db.Model):
    __tablename__ = "document_notes"

    id = db.Column(db.Integer, primary_key=True)
    document_id = db.Column(db.Integer, db.ForeignKey("medical_documents.id"), nullable=False, index=True)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctors.id"), nullable=False)
    note = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow)

    doctor = db.relationship("Doctor")

class Episode(db.Model):
    __tablename__ = "episodes"

    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey("patients.id"), nullable=False, index=True)
    title = db.Column(db.String(150), nullable=False)
    status = db.Column(db.String(10), nullable=False, default="active")   # active | resolved
    started_on = db.Column(db.Date, default=lambda: utcnow().date())
    resolved_at = db.Column(db.DateTime(timezone=True))
    resolved_by = db.Column(db.Integer, db.ForeignKey("doctors.id"))
    created_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow)

    visits = db.relationship("Visit", backref="episode")
    entries = db.relationship("PatientEntry", backref="episode")


class Visit(db.Model):
    """Never edited or deleted. Corrections are added as addenda."""
    __tablename__ = "visits"

    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey("patients.id"), nullable=False, index=True)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctors.id"), nullable=False, index=True)
    episode_id = db.Column(db.Integer, db.ForeignKey("episodes.id"), nullable=False, index=True)
    visit_date = db.Column(db.Date, nullable=False)
    reported_symptoms = db.Column(db.Text, nullable=False)
    diagnosis = db.Column(db.Text, nullable=False)
    advice = db.Column(db.Text)
    follow_up_date = db.Column(db.Date)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow)

    weight_kg = db.Column(db.Float)
    sugar_value = db.Column(db.Float)
    sugar_context = db.Column(db.String(20))
    edited_at = db.Column(db.DateTime(timezone=True))

    doctor = db.relationship("Doctor")
    medications = db.relationship("VisitMedication", backref="visit", cascade="all, delete-orphan")
    addenda = db.relationship("VisitAddendum", backref="visit", cascade="all, delete-orphan",
                              order_by="VisitAddendum.created_at")

    revisions = db.relationship("VisitRevision", backref="visit", cascade="all, delete-orphan",
                                order_by="VisitRevision.edited_at")

class VisitMedication(db.Model):
    __tablename__ = "visit_medications"

    id = db.Column(db.Integer, primary_key=True)
    visit_id = db.Column(db.Integer, db.ForeignKey("visits.id"), nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    dose = db.Column(db.String(60))
    frequency = db.Column(db.String(80))
    duration = db.Column(db.String(60))


class VisitAddendum(db.Model):
    __tablename__ = "visit_addenda"

    id = db.Column(db.Integer, primary_key=True)
    visit_id = db.Column(db.Integer, db.ForeignKey("visits.id"), nullable=False, index=True)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctors.id"), nullable=False)
    text = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow)

    doctor = db.relationship("Doctor")


class PatientEntry(db.Model):
    """Written by the patient. Always labeled 'patient-reported'."""
    __tablename__ = "patient_entries"

    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey("patients.id"), nullable=False, index=True)
    episode_id = db.Column(db.Integer, db.ForeignKey("episodes.id"), index=True)
    entry_type = db.Column(db.String(15), nullable=False)   # symptom | medication | allergy | condition
    title = db.Column(db.String(150), nullable=False)
    details = db.Column(db.Text)
    start_date = db.Column(db.Date)
    safety_visible = db.Column(db.Boolean, nullable=False, default=True)  # allergies/meds shown to doctors
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow)


class VisitRevision(db.Model):
    """The values a visit had BEFORE an edit."""
    __tablename__ = "visit_revisions"

    id = db.Column(db.Integer, primary_key=True)
    visit_id = db.Column(db.Integer, db.ForeignKey("visits.id"), nullable=False, index=True)
    edited_by = db.Column(db.Integer, db.ForeignKey("doctors.id"), nullable=False)
    edited_at = db.Column(db.DateTime(timezone=True), default=utcnow)
    snapshot = db.Column(db.JSON, nullable=False)


class DocumentShare(db.Model):
    __tablename__ = "document_shares"

    id = db.Column(db.Integer, primary_key=True)
    document_id = db.Column(db.Integer, db.ForeignKey("medical_documents.id"), nullable=False, index=True)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctors.id"), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow)

    document = db.relationship("MedicalDocument",
                               backref=db.backref("shares", cascade="all, delete-orphan"))
    doctor = db.relationship("Doctor")
    __table_args__ = (db.UniqueConstraint("document_id", "doctor_id"),)


class EmergencyAccess(db.Model):
    __tablename__ = "emergency_access"

    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey("patients.id"), nullable=False, index=True)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctors.id"), nullable=False, index=True)
    reason = db.Column(db.String(300), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=False)


class AccessLog(db.Model):
    __tablename__ = "access_log"

    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey("patients.id"), nullable=False, index=True)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctors.id"), nullable=False)
    area = db.Column(db.String(15), nullable=False)   # live | sugar | record | documents | emergency
    emergency = db.Column(db.Boolean, nullable=False, default=False)
    reason = db.Column(db.String(300))
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, index=True)

    doctor = db.relationship("Doctor")


class HistoryRequest(db.Model):
    __tablename__ = "history_requests"

    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey("patients.id"), nullable=False, index=True)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctors.id"), nullable=False, index=True)
    message = db.Column(db.String(300), nullable=False)
    status = db.Column(db.String(10), nullable=False, default="pending")   # pending | approved | declined
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow)
    responded_at = db.Column(db.DateTime(timezone=True))

    doctor = db.relationship("Doctor")


class HistoryGrant(db.Model):
    __tablename__ = "history_grants"

    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey("patients.id"), nullable=False, index=True)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctors.id"), nullable=False, index=True)
    request_id = db.Column(db.Integer)                       # empty when the patient shared on their own
    episode_ids = db.Column(db.JSON, nullable=False, default=list)
    document_ids = db.Column(db.JSON, nullable=False, default=list)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow)
    expires_at = db.Column(db.DateTime(timezone=True))       # empty = until revoked
    revoked_at = db.Column(db.DateTime(timezone=True))

    doctor = db.relationship("Doctor")


class DoctorSchedule(db.Model):
    __tablename__ = "doctor_schedules"

    id = db.Column(db.Integer, primary_key=True)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctors.id"), nullable=False, index=True)
    weekday = db.Column(db.Integer, nullable=False)          # 0 = Monday ... 6 = Sunday
    enabled = db.Column(db.Boolean, nullable=False, default=True)
    start_time = db.Column(db.Time, nullable=False)
    end_time = db.Column(db.Time, nullable=False)
    __table_args__ = (db.UniqueConstraint("doctor_id", "weekday"),)


class TimeOff(db.Model):
    __tablename__ = "doctor_time_off"

    id = db.Column(db.Integer, primary_key=True)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctors.id"), nullable=False, index=True)
    day = db.Column(db.Date, nullable=False)
    note = db.Column(db.String(150))
    __table_args__ = (db.UniqueConstraint("doctor_id", "day"),)


class Appointment(db.Model):
    __tablename__ = "appointments"

    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey("patients.id"), nullable=False, index=True)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctors.id"), nullable=False, index=True)
    start_at = db.Column(db.DateTime(timezone=True), nullable=False)
    status = db.Column(db.String(12), nullable=False, default="pending")
    # pending | proposed | approved | declined | cancelled | completed
    reason = db.Column(db.String(300))
    doctor_note = db.Column(db.String(300))
    cancel_reason = db.Column(db.String(300))
    cancelled_by = db.Column(db.String(10))                  # patient | doctor
    original_start_at = db.Column(db.DateTime(timezone=True))  # set when the doctor proposes another time
    episode_id = db.Column(db.Integer, db.ForeignKey("episodes.id"))
    booked_by_role = db.Column(db.String(10), nullable=False, default="patient")
    late_cancel = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow)
    hospital_id = db.Column(db.Integer, db.ForeignKey("hospitals.id"))
    emergency_cancel = db.Column(db.Boolean, nullable=False, default=False, server_default="false")
    booked_by_name = db.Column(db.String(120))
    hospital = db.relationship("Hospital")
    acknowledged_at = db.Column(db.DateTime(timezone=True))
    urgent = db.Column(db.Boolean, nullable=False, default=False, server_default="false")
    reschedule_requested_at = db.Column(db.DateTime(timezone=True))
    reschedule_note = db.Column(db.String(300))

    patient = db.relationship("Patient")
    doctor = db.relationship("Doctor")
    episode = db.relationship("Episode")

    __table_args__ = (
        db.Index("uq_active_slot", "doctor_id", "start_at", unique=True,
                 postgresql_where=db.text("status IN ('pending','proposed','approved')")),
    )


class Hospital(db.Model):
    __tablename__ = "hospitals"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    code = db.Column(db.String(12), unique=True, nullable=False, index=True)
    address = db.Column(db.String(255))
    city = db.Column(db.String(80))
    state = db.Column(db.String(40))
    phone = db.Column(db.String(30))
    is_clinic = db.Column(db.Boolean, nullable=False, default=False)      # a doctor's own clinic
    timezone = db.Column(db.String(40), nullable=False, default="America/New_York", server_default="America/New_York")
    patient_visible = db.Column(db.Boolean, nullable=False, default=True, server_default="true")
    owner_doctor_id = db.Column(db.Integer, db.ForeignKey("doctors.id"))
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow)


class HospitalMember(db.Model):
    """A doctor's membership. Staff of that hospital can see the doctor's work details."""
    __tablename__ = "hospital_members"

    id = db.Column(db.Integer, primary_key=True)
    hospital_id = db.Column(db.Integer, db.ForeignKey("hospitals.id"), nullable=False, index=True)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctors.id"), nullable=False, index=True)
    status = db.Column(db.String(10), nullable=False, default="pending")   # pending | approved | removed
    requested_at = db.Column(db.DateTime(timezone=True), default=utcnow)
    responded_at = db.Column(db.DateTime(timezone=True))
    listed = db.Column(db.Boolean, nullable=False, default=True, server_default="true")
    hospital = db.relationship("Hospital")
    doctor = db.relationship("Doctor")
    __table_args__ = (db.UniqueConstraint("hospital_id", "doctor_id"),)


class Staff(db.Model):
    """Help desk staff. Their user role is 'helpdesk'."""
    __tablename__ = "staff"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), unique=True, nullable=False)
    hospital_id = db.Column(db.Integer, db.ForeignKey("hospitals.id"), nullable=False, index=True)
    is_admin = db.Column(db.Boolean, nullable=False, default=False)

    user = db.relationship("User")
    hospital = db.relationship("Hospital")


class DoctorBlock(db.Model):
    """A working block for doctors who use several locations. Times are local to the hospital."""
    __tablename__ = "doctor_blocks"

    id = db.Column(db.Integer, primary_key=True)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctors.id"), nullable=False, index=True)
    hospital_id = db.Column(db.Integer, db.ForeignKey("hospitals.id"))
    weekday = db.Column(db.Integer, nullable=False)          # 0 = Monday ... 6 = Sunday
    start_time = db.Column(db.Time, nullable=False)
    end_time = db.Column(db.Time, nullable=False)


class BlockOverride(db.Model):
    """One working block cancelled on one date."""
    __tablename__ = "block_overrides"

    id = db.Column(db.Integer, primary_key=True)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctors.id"), nullable=False, index=True)
    day = db.Column(db.Date, nullable=False)
    hospital_id = db.Column(db.Integer, db.ForeignKey("hospitals.id"))
    emergency = db.Column(db.Boolean, nullable=False, default=False)
    note = db.Column(db.String(300))
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow)


class StaffLog(db.Model):
    """Everything help desk staff look up, so it can be audited."""
    __tablename__ = "staff_log"

    id = db.Column(db.Integer, primary_key=True)
    staff_id = db.Column(db.Integer, db.ForeignKey("staff.id"), nullable=False, index=True)
    hospital_id = db.Column(db.Integer, db.ForeignKey("hospitals.id"), nullable=False, index=True)
    action = db.Column(db.String(30), nullable=False)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctors.id"))
    patient_id = db.Column(db.Integer, db.ForeignKey("patients.id"))
    detail = db.Column(db.String(200))
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, index=True)


class WaitingEntry(db.Model):
    __tablename__ = "waiting_list"

    id = db.Column(db.Integer, primary_key=True)
    hospital_id = db.Column(db.Integer, db.ForeignKey("hospitals.id"), nullable=False, index=True)
    patient_id = db.Column(db.Integer, db.ForeignKey("patients.id"), nullable=False, index=True)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctors.id"))      # empty = any doctor
    note = db.Column(db.String(200))
    status = db.Column(db.String(10), nullable=False, default="waiting")   # waiting | booked | left | removed
    created_by = db.Column(db.Integer, db.ForeignKey("staff.id"))
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, index=True)
    closed_at = db.Column(db.DateTime(timezone=True))

    patient = db.relationship("Patient")
    doctor = db.relationship("Doctor")


class Referral(db.Model):
    __tablename__ = "referrals"

    id = db.Column(db.Integer, primary_key=True)
    hospital_id = db.Column(db.Integer, db.ForeignKey("hospitals.id"), nullable=False)
    patient_id = db.Column(db.Integer, db.ForeignKey("patients.id"), nullable=False, index=True)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctors.id"), nullable=False)
    staff_id = db.Column(db.Integer, db.ForeignKey("staff.id"))
    status = db.Column(db.String(10), nullable=False, default="open")      # open | done
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow)

    doctor = db.relationship("Doctor")
    hospital = db.relationship("Hospital")


class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    kind = db.Column(db.String(15), nullable=False)       # appointment | reminder | request | access | share
    title = db.Column(db.String(150), nullable=False)
    body = db.Column(db.String(400))
    link = db.Column(db.String(200))
    ref = db.Column(db.String(80))                        # stops the same reminder being created twice
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, index=True)
    read_at = db.Column(db.DateTime(timezone=True))
    __table_args__ = (db.UniqueConstraint("user_id", "ref"),)


class NotificationPref(db.Model):
    __tablename__ = "notification_prefs"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    kind = db.Column(db.String(15), nullable=False)
    email = db.Column(db.Boolean, nullable=False)
    __table_args__ = (db.UniqueConstraint("user_id", "kind"),)

class AiMessage(db.Model):
    __tablename__ = "ai_messages"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    patient_id = db.Column(db.Integer, db.ForeignKey("patients.id"), nullable=False, index=True)
    role = db.Column(db.String(10), nullable=False)        # user | assistant
    content = db.Column(db.Text, nullable=False)
    mode = db.Column(db.String(8))                         # live | demo | safety
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow)