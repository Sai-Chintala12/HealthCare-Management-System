import os
import secrets
import shutil
from datetime import timedelta
from flask import current_app
from werkzeug.security import generate_password_hash
from .extensions import db
from .models import (AiMessage, Notification, Appointment, HealthMeasurement, NotificationPref,
                     WearableDevice, MedicalDocument, PatientEntry, HistoryRequest, HistoryGrant,
                     Referral, WaitingEntry, CareRelationship, HospitalMember, Hospital,
                     DoctorSchedule, DoctorBlock, TimeOff, BlockOverride, DocumentShare, User, utcnow)
from .notify import notify, deliver_pending, discard_pending


GRACE = timedelta(days=14)
ACTIVE = ("pending", "proposed", "approved")


def blocker(user):
    """A reason this account can't be deleted yet, or None."""
    if user.role not in ("patient", "doctor"):
        return "Ask your administrator to close this account."
    if user.role == "doctor" and user.doctor:
        for h in Hospital.query.filter_by(owner_doctor_id=user.doctor.id):
            others = HospitalMember.query.filter(
                HospitalMember.hospital_id == h.id, HospitalMember.status == "approved",
                HospitalMember.doctor_id != user.doctor.id).count()
            if others:
                return f"You own {h.name}, which still has other doctors. Ask them to leave first."
    return None


def cancel_future(column, ident, reason):
    Appointment.query.filter(column == ident, Appointment.status.in_(ACTIVE),
                             Appointment.start_at > utcnow()).update(
        {"status": "cancelled", "cancelled_by": "system", "cancel_reason": reason,
         "reschedule_requested_at": None}, synchronize_session=False)


def scrub_user(user, name=None):
    AiMessage.query.filter_by(user_id=user.id).delete()
    Notification.query.filter_by(user_id=user.id).delete()
    NotificationPref.query.filter_by(user_id=user.id).delete()
    user.email = f"deleted-{user.id}@deleted.invalid"
    user.phone = None
    user.password_hash = generate_password_hash(secrets.token_hex(32))   # nobody can sign in
    user.email_verified_at = None
    user.deleted_at = user.password_changed_at = utcnow()
    user.deletion_requested_at = None
    if name:
        user.full_name = name


def purge_patient(user):
    p = user.patient
    pid = p.id
    real_name = (user.full_name or "").strip()

    cancel_future(Appointment.patient_id, pid, "The patient closed their account")
    AiMessage.query.filter_by(patient_id=pid).delete()
    Appointment.query.filter_by(patient_id=pid).update(
        {"reason": None, "reschedule_note": None, "doctor_note": None})
    HealthMeasurement.query.filter_by(patient_id=pid).delete()
    WearableDevice.query.filter_by(patient_id=pid).delete()
    for d in MedicalDocument.query.filter_by(patient_id=pid).all():
        db.session.delete(d)                      # its notes and shares go with it
    PatientEntry.query.filter_by(patient_id=pid).delete()
    HistoryRequest.query.filter_by(patient_id=pid).delete()
    HistoryGrant.query.filter_by(patient_id=pid).delete()
    Referral.query.filter_by(patient_id=pid).delete()
    WaitingEntry.query.filter_by(patient_id=pid).delete()
    CareRelationship.query.filter_by(patient_id=pid).update({"status": "removed", "message": None})
    p.date_of_birth = p.gender = p.blood_group = p.height_cm = p.weight_kg = None

    # Other people's notifications may quote the patient's name (for example a doctor's
    # "New appointment request"). Blank those texts. A very short name would match too much.
    if len(real_name) >= 4:
        Notification.query.filter(Notification.body.contains(real_name, autoescape=True)).update(
            {"body": None}, synchronize_session=False)

    # Visits, episodes and addenda are kept on purpose: the doctors who wrote them keep
    # read-only access to their own notes, and the record now says "Deleted patient".
    scrub_user(user, "Deleted patient")
    db.session.commit()
    # Files are removed only after the database change succeeded.
    shutil.rmtree(os.path.join(current_app.config["UPLOAD_DIR"], str(pid)), ignore_errors=True)


def purge_doctor(user):
    d = user.doctor

    # Tell patients before their appointments are cancelled.
    upcoming = (Appointment.query
                .filter(Appointment.doctor_id == d.id, Appointment.status.in_(ACTIVE),
                        Appointment.start_at > utcnow()).all())
    for a in upcoming:
        notify(a.patient.user_id, "appointment", "Your appointment was cancelled",
               "The doctor closed their account.", "/patient/appointments")

    cancel_future(Appointment.doctor_id, d.id, "The doctor closed their account")
    for h in Hospital.query.filter_by(owner_doctor_id=d.id):
        h.patient_visible = False
    HospitalMember.query.filter_by(doctor_id=d.id).update({"status": "removed"})
    CareRelationship.query.filter_by(doctor_id=d.id).update({"status": "removed"})
    for model in (DoctorSchedule, DoctorBlock, TimeOff, BlockOverride, DocumentShare, HistoryGrant, HistoryRequest):
        model.query.filter_by(doctor_id=d.id).delete()
    Referral.query.filter_by(doctor_id=d.id).delete()
    WaitingEntry.query.filter_by(doctor_id=d.id).update({"doctor_id": None})
    d.license_number = d.location = d.bio = d.availability = None
    scrub_user(user)                              # the name stays, so patients' records still say who wrote them
    db.session.commit()


def purge_user(user):
    if user.role == "patient":
        purge_patient(user)
    elif user.role == "doctor":
        purge_doctor(user)
    # any other role is never purged here


def purge_due():
    """Delete every account whose 14-day grace period is over. One failure never stops the rest."""
    cutoff = utcnow() - GRACE
    ids = [u.id for u in User.query.filter(
        User.deletion_requested_at.isnot(None), User.deleted_at.is_(None),
        User.deletion_requested_at <= cutoff)]
    done = 0
    for uid in ids:
        try:
            purge_user(db.session.get(User, uid))
            done += 1
        except Exception:
            db.session.rollback()
            discard_pending()
            current_app.logger.exception("Could not purge user %s", uid)
    deliver_pending()
    return done