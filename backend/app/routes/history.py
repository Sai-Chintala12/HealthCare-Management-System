import os
from datetime import timedelta
from flask import Blueprint, request, jsonify, send_file, current_app
from ..extensions import db
from ..models import HistoryRequest, HistoryGrant, Episode, MedicalDocument, utcnow
from ..security import role_required, current_patient, current_doctor, doctor_can_access
from ..access import active_grants, log_access, allowed
from ..watermark import stamp
from .record import episode_dict, hidden_from_doctor, SAFETY
from .documents import path_of
from ..notify import notify, patient_uid, doctor_uid


history_bp = Blueprint("history", __name__)

REQUEST_TTL = timedelta(days=7)
COOLDOWN = timedelta(days=30)


def iso(d):
    return d.isoformat() if d else None


def req_status(r):
    if r.status == "pending" and r.created_at + REQUEST_TTL < utcnow():
        return "expired"
    return r.status


def cooldown_until(did, pid):
    """After a decline the doctor must wait 30 days."""
    r = (HistoryRequest.query
         .filter(HistoryRequest.doctor_id == did, HistoryRequest.patient_id == pid,
                 HistoryRequest.status == "declined", HistoryRequest.responded_at > utcnow() - COOLDOWN)
         .order_by(HistoryRequest.responded_at.desc()).first())
    return r.responded_at + COOLDOWN if r else None


def clean_ids(raw, model, pid):
    """The ids if every one belongs to this patient, otherwise None."""
    try:
        ids = {int(x) for x in (raw or [])}
    except (TypeError, ValueError):
        return None
    if not ids:
        return set()
    found = {r.id for r in model.query.filter(model.id.in_(ids), model.patient_id == pid)}
    return ids if found == ids else None


def make_grant(pid, did, data, request_id=None):
    eps = clean_ids(data.get("episode_ids"), Episode, pid)
    docs = clean_ids(data.get("document_ids"), MedicalDocument, pid)
    if eps is None or docs is None:
        return None, (jsonify(error="Some of the chosen items were not found"), 400)
    if not eps and not docs:
        return None, (jsonify(error="Tick at least one episode or document to share"), 400)
    days = data.get("days")
    if isinstance(days, bool) or days not in (30, 90, 0):
        return None, (jsonify(error="Choose how long to share"), 400)
    g = HistoryGrant(patient_id=pid, doctor_id=did, request_id=request_id,
                     episode_ids=sorted(eps), document_ids=sorted(docs),
                     expires_at=utcnow() + timedelta(days=days) if days else None)
    db.session.add(g)
    return g, None


# ---------- Patient ----------

@history_bp.get("/history/requests")
@role_required("patient")
def my_requests():
    rows = (HistoryRequest.query.filter_by(patient_id=current_patient().id)
            .order_by(HistoryRequest.created_at.desc()).limit(20).all())
    return jsonify([{
        "id": r.id, "doctor_name": r.doctor.user.full_name, "specialization": r.doctor.specialization,
        "message": r.message, "status": req_status(r), "created_at": iso(r.created_at),
        "expires_at": iso(r.created_at + REQUEST_TTL),
    } for r in rows])


@history_bp.get("/history/shareable")
@role_required("patient")
def shareable():
    pid = current_patient().id
    eps = Episode.query.filter_by(patient_id=pid).order_by(Episode.created_at.desc()).all()
    docs = MedicalDocument.query.filter_by(patient_id=pid).order_by(MedicalDocument.created_at.desc()).all()
    return jsonify(
        episodes=[{"id": e.id, "title": e.title, "status": e.status, "visits": len(e.visits)} for e in eps],
        documents=[{"id": d.id, "title": d.title, "doc_type": d.doc_type,
                    "document_date": iso(d.document_date)} for d in docs])


@history_bp.post("/history/requests/<int:req_id>/approve")
@role_required("patient")
def approve(req_id):
    p = current_patient()
    r = db.session.get(HistoryRequest, req_id)
    if not r or r.patient_id != p.id:
        return jsonify(error="Request not found"), 404
    if req_status(r) != "pending":
        return jsonify(error="This request is no longer open"), 409
    if not doctor_can_access(r.doctor_id, p.id):
        return jsonify(error="This doctor is no longer on your care team"), 400
    g, err = make_grant(p.id, r.doctor_id, request.get_json(silent=True) or {}, r.id)
    if err:
        return err
    notify(doctor_uid(r.doctor_id), "share", "Older history was shared with you",
           "The patient approved your request.", f"/doctor/patients/{p.id}")
    
    r.status, r.responded_at = "approved", utcnow()
    db.session.commit()
    return jsonify(message="Shared")


@history_bp.post("/history/requests/<int:req_id>/decline")
@role_required("patient")
def decline(req_id):
    r = db.session.get(HistoryRequest, req_id)
    if not r or r.patient_id != current_patient().id:
        return jsonify(error="Request not found"), 404
    if req_status(r) != "pending":
        return jsonify(error="This request is no longer open"), 409
    notify(doctor_uid(r.doctor_id), "share", "Your request was declined",
           f"Dr. {r.doctor.user.full_name} declined your request.", f"/doctor/patients/{r.patient_id}")
    r.status, r.responded_at = "declined", utcnow()
    db.session.commit()
    return jsonify(message="Declined")


@history_bp.get("/history/grants")
@role_required("patient")
def my_grants():
    pid = current_patient().id
    rows = (HistoryGrant.query
            .filter(HistoryGrant.patient_id == pid, HistoryGrant.revoked_at.is_(None))
            .order_by(HistoryGrant.created_at.desc()).all())
    out = []
    for g in rows:
        if g.expires_at and g.expires_at <= utcnow():
            continue
        eps = Episode.query.filter(Episode.id.in_(g.episode_ids)).all() if g.episode_ids else []
        docs = MedicalDocument.query.filter(MedicalDocument.id.in_(g.document_ids)).all() if g.document_ids else []
        out.append({"id": g.id, "doctor_name": g.doctor.user.full_name, "expires_at": iso(g.expires_at),
                    "episodes": [e.title for e in eps], "documents": [d.title for d in docs]})
    return jsonify(out)


@history_bp.post("/history/grants")
@role_required("patient")
def share_now():
    """The patient shares without waiting for a request."""
    p = current_patient()
    data = request.get_json(silent=True) or {}
    try:
        did = int(data.get("doctor_id"))
    except (TypeError, ValueError):
        return jsonify(error="Choose a doctor"), 400
    if not doctor_can_access(did, p.id):
        return jsonify(error="You can only share with doctors on your care team"), 400
    g, err = make_grant(p.id, did, data)
    if err:
        return err

    notify(doctor_uid(did), "share", "A patient shared older history with you", None, f"/doctor/patients/{p.id}")
    
    db.session.commit()
    return jsonify(message="Shared"), 201


@history_bp.delete("/history/grants/<int:grant_id>")
@role_required("patient")
def revoke(grant_id):
    g = db.session.get(HistoryGrant, grant_id)
    if not g or g.patient_id != current_patient().id or g.revoked_at:
        return jsonify(error="Not found"), 404
    g.revoked_at = utcnow()
    db.session.commit()
    return jsonify(message="Access revoked")


# ---------- Doctor ----------

def doc_guard(pid):
    doctor = current_doctor()
    if not doctor_can_access(doctor.id, pid):
        return None, (jsonify(error="Patient not found"), 404)
    return doctor, None


@history_bp.get("/doctor/patients/<int:pid>/history")
@role_required("doctor")
def doctor_view(pid):
    doctor, err = doc_guard(pid)
    if err:
        return err

    last = (HistoryRequest.query.filter_by(patient_id=pid, doctor_id=doctor.id)
            .order_by(HistoryRequest.created_at.desc()).first())
    status = req_status(last) if last else None
    grants = active_grants(doctor.id, pid)
    if status == "approved" and not grants:
        status = "ended"
    retry = cooldown_until(doctor.id, pid)

    ep_ids = {i for g in grants for i in g.episode_ids}
    doc_ids = {i for g in grants for i in g.document_ids}
    eps = (Episode.query.filter(Episode.id.in_(ep_ids), Episode.patient_id == pid)
           .order_by(Episode.created_at.desc()).all()) if ep_ids else []
    docs = (MedicalDocument.query.filter(MedicalDocument.id.in_(doc_ids), MedicalDocument.patient_id == pid)
            .order_by(MedicalDocument.created_at.desc()).all()) if doc_ids else []
    if eps or docs:
        log_access(doctor.id, pid, "history")
        show_safety = allowed(doctor.id, pid, "safety")

    return jsonify(
        request={"status": status, "message": last.message, "created_at": iso(last.created_at),
                 "expires_at": iso(last.created_at + REQUEST_TTL)} if last else None,
        can_request=status != "pending" and retry is None,
        retry_after=iso(retry),
        grants=[{"expires_at": iso(g.expires_at)} for g in grants],
        episodes=[episode_dict(e, e.visits, [x for x in e.entries
                                             if not hidden_from_doctor(x) and (show_safety or x.entry_type not in SAFETY)])
                  for e in eps],       
        documents=[{"id": d.id, "title": d.title, "doc_type": d.doc_type,
                    "document_date": iso(d.document_date), "mime_type": d.mime_type} for d in docs])


@history_bp.post("/doctor/patients/<int:pid>/history-requests")
@role_required("doctor")
def doctor_request(pid):
    doctor, err = doc_guard(pid)
    if err:
        return err
    message = ((request.get_json(silent=True) or {}).get("message") or "").strip()
    if not 10 <= len(message) <= 300:
        return jsonify(error="Describe what you need in 10 to 300 characters"), 400

    open_one = (HistoryRequest.query
                .filter(HistoryRequest.patient_id == pid, HistoryRequest.doctor_id == doctor.id,
                        HistoryRequest.status == "pending",
                        HistoryRequest.created_at > utcnow() - REQUEST_TTL).first())
    if open_one:
        return jsonify(error="You already have a pending request for this patient"), 409
    retry = cooldown_until(doctor.id, pid)
    if retry:
        return jsonify(error=f"The patient declined your last request. You can ask again after {retry:%b %d}."), 403

    notify(patient_uid(pid), "share", "A doctor asked for older history",
           f"Dr. {doctor.user.full_name} sent a request. You choose what to share.", "/patient/privacy")

    db.session.add(HistoryRequest(patient_id=pid, doctor_id=doctor.id, message=message))
    db.session.commit()
    return jsonify(message="Request sent"), 201


@history_bp.get("/doctor/patients/<int:pid>/shared/documents/<int:doc_id>/file")
@role_required("doctor")
def shared_file(pid, doc_id):
    doctor, err = doc_guard(pid)
    if err:
        return err
    if request.args.get("download"):
        return jsonify(error="Shared documents are view-only"), 403
    if not any(doc_id in g.document_ids for g in active_grants(doctor.id, pid)):
        return jsonify(error="Document not found"), 404
    d = db.session.get(MedicalDocument, doc_id)
    if not d or d.patient_id != pid:
        return jsonify(error="Document not found"), 404
    path = path_of(d)
    if not os.path.isfile(path):
        return jsonify(error="The file is missing on the server"), 404

    label = f"Viewed by Dr. {doctor.user.full_name} - {utcnow():%Y-%m-%d %H:%M} UTC - view only"
    try:
        data = stamp(path, d.mime_type, label)
    except Exception:
        current_app.logger.exception("Could not watermark document %s", d.id)
        return jsonify(error="This file could not be prepared for viewing"), 500

    log_access(doctor.id, pid, "history")
    resp = send_file(data, mimetype=d.mime_type, as_attachment=False)
    resp.headers["Content-Disposition"] = "inline"
    resp.headers["Cache-Control"] = "private, no-store"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp