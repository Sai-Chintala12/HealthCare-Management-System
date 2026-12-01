import os
import uuid
from datetime import date
from flask import Blueprint, request, jsonify, send_file, current_app
from flask_jwt_extended import jwt_required, get_jwt, get_jwt_identity
from ..extensions import db
from ..models import MedicalDocument, DocumentNote, DocumentShare, CareRelationship
from ..security import role_required, current_patient, current_doctor, doctor_can_access
from ..access import log_access
from ..notify import notify, patient_uid, doctor_uid

documents_bp = Blueprint("documents", __name__)

DOC_TYPES = {"xray", "scan", "lab_report", "prescription", "other"}
MAX_BYTES = 15 * 1024 * 1024


def sniff(head):
    """Decide the real file type from its first bytes, never from the file name."""
    if head.startswith(b"%PDF-"):
        return ".pdf", "application/pdf"
    if head.startswith(b"\xff\xd8\xff"):
        return ".jpg", "image/jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png", "image/png"
    return None


def doc_dict(d, viewer_id, with_shares=False):
    out = {
        "id": d.id, "doc_type": d.doc_type, "title": d.title,
        "document_date": d.document_date.isoformat() if d.document_date else None,
        "original_name": d.original_name, "mime_type": d.mime_type, "size_bytes": d.size_bytes,
        "created_at": d.created_at.isoformat(),
        "uploaded_by_role": d.uploader.role, "uploaded_by_name": d.uploader.full_name,
        "can_delete": d.uploaded_by == viewer_id,
        "notes": [{"id": n.id, "doctor_name": n.doctor.user.full_name, "note": n.note,
                   "created_at": n.created_at.isoformat()} for n in d.notes],
    }
    if with_shares:
        out["shared_with"] = [{"doctor_id": s.doctor_id, "name": s.doctor.user.full_name} for s in d.shares]
    return out


def path_of(d):
    return os.path.join(current_app.config["UPLOAD_DIR"], str(d.patient_id), d.storage_key)


def doctor_sees(d, doctor):
    """A doctor sees what they uploaded, plus what the patient shared with them."""
    return d.uploaded_by == doctor.user_id or any(s.doctor_id == doctor.id for s in d.shares)


def list_docs(pid, doctor=None):
    rows = (MedicalDocument.query.filter_by(patient_id=pid)
            .order_by(MedicalDocument.document_date.desc().nullslast(),
                      MedicalDocument.created_at.desc()).all())
    if doctor:
        rows = [d for d in rows if doctor_sees(d, doctor)]
    me = int(get_jwt_identity())
    return jsonify([doc_dict(d, me, with_shares=doctor is None) for d in rows])


def valid_share_ids(pid, raw):
    """Only doctors currently on the patient's care team can be chosen."""
    try:
        ids = {int(x) for x in (raw or [])}
    except (TypeError, ValueError):
        return None
    ok = {r.doctor_id for r in CareRelationship.query.filter_by(patient_id=pid, status="accepted")}
    return ids if ids <= ok else None


def store(pid):
    """Validate and save an upload. Returns (document, None) or (None, error_response)."""
    def fail(msg, code=400):
        return None, (jsonify(error=msg), code)

    f = request.files.get("file")
    if not f or not f.filename:
        return fail("Choose a file to upload")
    doc_type = request.form.get("doc_type")
    if doc_type not in DOC_TYPES:
        return fail("Choose a document type")
    title = (request.form.get("title") or "").strip()[:150]
    if not title:
        return fail("Add a short title")
    raw_date = request.form.get("document_date")
    try:
        when = date.fromisoformat(raw_date) if raw_date else None
    except ValueError:
        return fail("Invalid date")
    if when and when > date.today():
        return fail("The document date can't be in the future")

    data = f.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        return fail("File is larger than 15 MB", 413)
    kind = sniff(data[:16])
    if not kind:
        return fail("Only PDF, JPG and PNG files are allowed")
    ext, mime = kind

    key = uuid.uuid4().hex + ext
    folder = os.path.join(current_app.config["UPLOAD_DIR"], str(pid))
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, key), "wb") as out:
        out.write(data)

    doc = MedicalDocument(
        patient_id=pid, uploaded_by=int(get_jwt_identity()), doc_type=doc_type, title=title,
        document_date=when, original_name=os.path.basename(f.filename)[:255],
        storage_key=key, mime_type=mime, size_bytes=len(data))
    db.session.add(doc)
    db.session.commit()
    return doc, None


def send_doc(d):
    path = path_of(d)
    if not os.path.isfile(path):
        return jsonify(error="The file is missing on the server"), 404
    resp = send_file(path, mimetype=d.mime_type, as_attachment=request.args.get("download") == "1",
                     download_name=d.original_name)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Cache-Control"] = "private, no-store"
    return resp


# ---------- Patient ----------

def my_doc(doc_id):
    d = db.session.get(MedicalDocument, doc_id)
    return d if d and d.patient_id == current_patient().id else None


@documents_bp.get("/documents")
@role_required("patient")
def patient_list():
    return list_docs(current_patient().id)


@documents_bp.post("/documents")
@role_required("patient")
def patient_upload():
    pid = current_patient().id
    raw = [x for x in (request.form.get("share_with") or "").split(",") if x.strip()]
    ids = valid_share_ids(pid, raw)
    if ids is None:
        return jsonify(error="You can only share with doctors on your care team"), 400
    doc, err = store(pid)
    if err:
        return err
    for did in ids:
        db.session.add(DocumentShare(document_id=doc.id, doctor_id=did))
        notify(doctor_uid(did), "share", "A patient shared a document with you", None, f"/doctor/patients/{pid}")
    db.session.commit()
    return jsonify(doc_dict(doc, int(get_jwt_identity()), with_shares=True)), 201


@documents_bp.put("/documents/<int:doc_id>/shares")
@role_required("patient")
def set_shares(doc_id): 
    d = my_doc(doc_id)
    if not d:
        return jsonify(error="Document not found"), 404
    ids = valid_share_ids(d.patient_id, (request.get_json(silent=True) or {}).get("doctor_ids"))
    if ids is None:
        return jsonify(error="You can only share with doctors on your care team"), 400
    DocumentShare.query.filter_by(document_id=d.id).delete()
    before = {s.doctor_id for s in d.shares}
    DocumentShare.query.filter_by(document_id=d.id).delete()
    for did in ids:
        db.session.add(DocumentShare(document_id=d.id, doctor_id=did))
        if did not in before:
            notify(doctor_uid(did), "share", "A patient shared a document with you", None,
                   f"/doctor/patients/{d.patient_id}")
    db.session.commit()
    return jsonify(message="Sharing updated")


@documents_bp.get("/documents/<int:doc_id>/file")
@role_required("patient")
def patient_file(doc_id):
    d = my_doc(doc_id)
    return send_doc(d) if d else (jsonify(error="Document not found"), 404)


# ---------- Doctor (accepted patients; only documents they uploaded or were shared) ----------

def doctor_doc(pid, doc_id):
    doctor = current_doctor()
    if not doctor_can_access(doctor.id, pid):
        return None
    d = db.session.get(MedicalDocument, doc_id)
    return d if d and d.patient_id == pid and doctor_sees(d, doctor) else None


@documents_bp.get("/doctor/patients/<int:pid>/documents")
@role_required("doctor")
def doctor_list(pid):
    doctor = current_doctor()
    if not doctor_can_access(doctor.id, pid):
        return jsonify(error="Patient not found"), 404
    log_access(doctor.id, pid, "documents")
    return list_docs(pid, doctor)


@documents_bp.post("/doctor/patients/<int:pid>/documents")
@role_required("doctor")
def doctor_upload(pid):
    doctor = current_doctor()
    if not doctor_can_access(doctor.id, pid):        
        return jsonify(error="Patient not found"), 404
    doc, err = store(pid)
    if err:
        return err
    notify(patient_uid(pid), "share", "A doctor added a document to your record",
           f"Dr. {doctor.user.full_name} uploaded a document.", "/patient/documents")
    db.session.commit()
    return jsonify(doc_dict(doc, int(get_jwt_identity()))), 201

@documents_bp.get("/doctor/patients/<int:pid>/documents/<int:doc_id>/file")
@role_required("doctor")
def doctor_file(pid, doc_id):
    d = doctor_doc(pid, doc_id)
    return send_doc(d) if d else (jsonify(error="Document not found"), 404)


@documents_bp.post("/doctor/patients/<int:pid>/documents/<int:doc_id>/notes")
@role_required("doctor")
def add_note(pid, doc_id):
    d = doctor_doc(pid, doc_id)
    if not d:
        return jsonify(error="Document not found"), 404
    text = ((request.get_json(silent=True) or {}).get("note") or "").strip()
    if not text or len(text) > 2000:
        return jsonify(error="Write a note of up to 2000 characters"), 400
    db.session.add(DocumentNote(document_id=d.id, doctor_id=current_doctor().id, note=text))
    db.session.commit()
    return jsonify(message="Note added"), 201


# ---------- Delete: only the person who uploaded it ----------

@documents_bp.delete("/documents/<int:doc_id>")
@jwt_required()
def delete_doc(doc_id):
    d = db.session.get(MedicalDocument, doc_id)
    if not d or d.uploaded_by != int(get_jwt_identity()):
        return jsonify(error="Document not found"), 404
    if get_jwt().get("role") == "doctor" and not doctor_can_access(current_doctor().id, d.patient_id):
        return jsonify(error="Document not found"), 404
    path = path_of(d)
    db.session.delete(d)
    db.session.commit()
    try:
        os.remove(path)
    except OSError:
        pass
    return jsonify(message="Deleted")