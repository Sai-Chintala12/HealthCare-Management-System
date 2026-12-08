import os
import re
import smtplib
from datetime import date, datetime, timedelta
from types import SimpleNamespace
from urllib.parse import quote_plus
from zoneinfo import ZoneInfo

import pytest

TEST_DB = "hms_test"
PASSWORD = "Violet-Harbor-Quiet-92"

# Must be set before the app is created. Tests never touch the real database or a real AI service.
os.environ["DATABASE_URL"] = (
    f"postgresql://{quote_plus(os.environ['POSTGRES_USER'])}:{quote_plus(os.environ['POSTGRES_PASSWORD'])}"
    f"@{os.environ.get('TEST_DB_HOST', 'db')}:5432/{TEST_DB}")
os.environ["ANTHROPIC_API_KEY"] = ""
os.environ["UPLOAD_DIR"] = "/tmp/hms-test-uploads"

os.environ["RATELIMIT_ENABLED"] = "0"
@pytest.fixture(scope="session")
def flask_app():
    from app import create_app
    app = create_app()
    assert app.config["SQLALCHEMY_DATABASE_URI"].endswith("/" + TEST_DB), "Refusing to run on a real database"
    app.config.update(TESTING=True, MAIL_LOG_LINKS=False)
    return app


@pytest.fixture(autouse=True)
def clean_db(flask_app):
    from app.extensions import db
    with flask_app.app_context():
        db.session.remove()
        db.drop_all()
        db.create_all()
    yield


@pytest.fixture(autouse=True)
def outbox(monkeypatch):
    """Every email 'sent' during a test lands in this list instead of going out."""
    sent = []

    class FakeSMTP:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def starttls(self): pass
        def login(self, *a): pass
        def send_message(self, msg): sent.append(msg)

    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    return sent


@pytest.fixture
def mail_token(outbox):
    def get():
        assert outbox, "no email was sent"
        found = re.search(r"token=([^\s]+)", outbox[-1].get_content())
        assert found, "the email has no link"
        return found.group(1)
    return get


@pytest.fixture
def client(flask_app):
    return flask_app.test_client()


@pytest.fixture
def login(client):
    def do(email, password=PASSWORD):
        r = client.post("/api/auth/login", json={"email": email, "password": password})
        assert r.status_code == 200, r.get_json()
        return {"Authorization": "Bearer " + r.get_json()["token"]}
    return do


@pytest.fixture
def make_user(flask_app):
    def make(role, email, name, **profile):
        from app.extensions import db
        from app.models import User, Patient, Doctor, utcnow
        with flask_app.app_context():
            u = User(email=email, full_name=name, role=role, phone=profile.pop("phone", None),
                     email_verified_at=utcnow())
            u.set_password(PASSWORD)
            db.session.add(u)
            db.session.flush()
            row = (Patient(user_id=u.id, **profile) if role == "patient"
                   else Doctor(user_id=u.id, **profile) if role == "doctor" else None)
            if row:
                db.session.add(row)
            db.session.commit()
            return SimpleNamespace(user_id=u.id, id=row.id if row else None, email=email, name=name)
    return make


@pytest.fixture
def make_hospital(flask_app):
    def make(name, code="ABCD2345", tz="America/New_York"):
        from app.extensions import db
        from app.models import Hospital
        with flask_app.app_context():
            h = Hospital(name=name, code=code, timezone=tz)
            db.session.add(h)
            db.session.commit()
            return h.id
    return make


@pytest.fixture
def make_staff(flask_app, make_user):
    def make(email, hospital_id, admin=True):
        from app.extensions import db
        from app.models import Staff
        u = make_user("helpdesk", email, "Maria Lopez")
        with flask_app.app_context():
            db.session.add(Staff(user_id=u.user_id, hospital_id=hospital_id, is_admin=admin))
            db.session.commit()
        return u
    return make


@pytest.fixture
def make_member(flask_app):
    def make(hospital_id, doctor_id, status="approved"):
        from app.extensions import db
        from app.models import HospitalMember
        with flask_app.app_context():
            m = HospitalMember(hospital_id=hospital_id, doctor_id=doctor_id, status=status)
            db.session.add(m)
            db.session.commit()
            return m.id
    return make


@pytest.fixture
def connect(flask_app):
    def make(pat, doc, status="accepted"):
        from app.extensions import db
        from app.models import CareRelationship, utcnow
        with flask_app.app_context():
            r = CareRelationship(patient_id=pat.id, doctor_id=doc.id, status=status, responded_at=utcnow())
            db.session.add(r)
            db.session.commit()
            return r.id
    return make


@pytest.fixture
def add_visit(flask_app):
    """A visit by a doctor inside a new health problem. Returns the episode id."""
    def make(patient_id, doctor_id, doctor_user_id, diagnosis, title="Problem"):
        from app.extensions import db
        from app.models import Episode, Visit
        with flask_app.app_context():
            ep = Episode(patient_id=patient_id, title=title, created_by=doctor_user_id)
            db.session.add(ep)
            db.session.flush()
            db.session.add(Visit(patient_id=patient_id, doctor_id=doctor_id, episode_id=ep.id,
                                 visit_date=date.today(), reported_symptoms="symptoms", diagnosis=diagnosis))
            db.session.commit()
            return ep.id
    return make


@pytest.fixture
def add_doc(flask_app):
    def make(patient_id, uploader_user_id, title):
        from app.extensions import db
        from app.models import MedicalDocument
        with flask_app.app_context():
            d = MedicalDocument(patient_id=patient_id, uploaded_by=uploader_user_id, doc_type="lab_report",
                                title=title, original_name="x.pdf", storage_key="x.pdf",
                                mime_type="application/pdf", size_bytes=10)
            db.session.add(d)
            db.session.commit()
            return d.id
    return make


@pytest.fixture
def slot(flask_app):
    """A weekday a few days ahead, in the clinic's time zone."""
    zone = ZoneInfo(flask_app.config["APP_TZ"])

    def pick(days_ahead=3, hour=10, minute=0):
        d = datetime.now(zone).date() + timedelta(days=days_ahead)
        while d.weekday() >= 5:
            d += timedelta(days=1)
        return {"date": d.isoformat(), "time": f"{hour:02d}:{minute:02d}"}
    return pick


@pytest.fixture
def world(make_user, connect, login):
    """One patient connected to two doctors."""
    pat = make_user("patient", "pat@test.com", "Zebulon Quasar", gender="male")
    a = make_user("doctor", "doca@test.com", "Alice Adams", specialization="Cardiology")
    b = make_user("doctor", "docb@test.com", "Bruno Baker", specialization="Dermatology")
    return SimpleNamespace(
        pat=pat, a=a, b=b, rel_a=connect(pat, a), rel_b=connect(pat, b),
        ph=login(pat.email), ah=login(a.email), bh=login(b.email))


@pytest.fixture
def set_switch(client):
    def do(patient_headers, rel_id, **kw):
        r = client.put(f"/api/privacy/doctors/{rel_id}", json=kw, headers=patient_headers)
        assert r.status_code == 200, r.get_json()
    return do