from datetime import timedelta
from types import SimpleNamespace

import pytest

PASSWORD = "Violet-Harbor-Quiet-92"


@pytest.fixture
def desk(make_user, make_hospital, make_staff, make_member, login):
    hosp = make_hospital("City Hospital", "CITY2345")
    doc = make_user("doctor", "hdoc@test.com", "Hana Healer", specialization="Cardiology")
    pat = make_user("patient", "hpat@test.com", "Pete Patient", phone="555-0101")
    staff = make_staff("desk@test.com", hosp, True)
    return SimpleNamespace(hosp=hosp, doc=doc, pat=pat, mid=make_member(hosp, doc.id),
                           sh=login(staff.email), dh=login(doc.email), ph=login(pat.email))


def lookup(client, desk, email="hpat@test.com", hdr=None):
    return client.post("/api/helpdesk/patients/lookup", json={"email": email}, headers=hdr or desk.sh)


def phone_book(client, desk, slot, hdr=None):
    return client.post("/api/helpdesk/appointments", headers=hdr or desk.sh, json={
        "patient_id": desk.pat.id, "member_id": desk.mid, "reason": "Checkup", **slot()})


def test_lookup_shows_contact_details_only_and_is_visible_to_the_patient(client, desk):
    assert lookup(client, desk, "nobody@test.com").status_code == 404
    r = lookup(client, desk)
    assert r.status_code == 200
    assert set(r.get_json()) == {"patient_id", "name", "phone", "email"}      # never any medical data
    log = client.get("/api/privacy/log", headers=desk.ph).get_json()
    assert any("Help desk" in item["actor"] for item in log)


def test_booking_needs_a_lookup_first(client, desk, slot):
    r = phone_book(client, desk, slot)
    assert r.status_code == 403 and "Look the patient up" in r.get_json()["error"]


def test_phone_booking_invites_an_unconnected_patient(client, desk, slot):
    lookup(client, desk)
    r = phone_book(client, desk, slot)
    assert r.status_code == 201 and r.get_json()["invited"] is True

    appt = client.get("/api/appointments", headers=desk.ph).get_json()[0]
    assert appt["booked_by_role"] == "helpdesk" and appt["acknowledged"] is True
    assert client.get(f"/api/doctor/patients/{desk.pat.id}", headers=desk.dh).status_code == 404   # no access yet

    invite = client.get("/api/care/invitations", headers=desk.ph).get_json()[0]
    assert client.post(f"/api/care/invitations/{invite['id']}/respond", json={"action": "accept"},
                       headers=desk.ph).status_code == 200
    req = client.get("/api/doctor/requests", headers=desk.dh).get_json()[0]
    client.patch(f"/api/doctor/requests/{req['id']}", json={"action": "accept"}, headers=desk.dh)
    assert client.get(f"/api/doctor/patients/{desk.pat.id}", headers=desk.dh).status_code == 200


def test_another_hospitals_staff_cannot_book_this_hospitals_doctor(client, desk, make_hospital, make_staff, login, slot):
    other = make_hospital("Other Hospital", "OTHR2345")
    hdr = login(make_staff("desk2@test.com", other, True).email)
    lookup(client, desk, hdr=hdr)
    assert phone_book(client, desk, slot, hdr=hdr).status_code == 404


def test_only_the_admin_can_approve_doctors(client, desk, make_user, make_member, make_staff, login):
    new = make_user("doctor", "newdoc@test.com", "Nadia Newdoc")
    mid = make_member(desk.hosp, new.id, status="pending")
    plain = login(make_staff("front@test.com", desk.hosp, False).email)
    url = f"/api/helpdesk/doctors/{mid}/respond"
    assert client.post(url, json={"action": "approve"}, headers=plain).status_code == 403
    assert client.post(url, json={"action": "approve"}, headers=desk.sh).status_code == 200


# ---------- account deletion ----------

def test_deleting_a_patient_erases_data_but_keeps_the_doctors_notes(client, flask_app, world, add_visit):
    import time
    from app.extensions import db
    from app.models import HealthMeasurement, PatientEntry, Visit, User, utcnow
    from app.deletion import purge_user
    pid = world.pat.id
    add_visit(pid, world.a.id, world.a.user_id, "KEEP-THIS-NOTE")
    with flask_app.app_context():
        db.session.add(HealthMeasurement(patient_id=pid, metric_type="heartbeat", value=70, unit="bpm",
                                         recorded_at=utcnow(), source="simulator"))
        db.session.add(PatientEntry(patient_id=pid, entry_type="symptom", title="Cough"))
        db.session.commit()

    time.sleep(1.2)
    url = "/api/profile/delete-request"
    assert client.post(url, json={"password": "wrong", "confirm": "DELETE"}, headers=world.ph).status_code == 400
    assert client.post(url, json={"password": PASSWORD, "confirm": "no"}, headers=world.ph).status_code == 400
    assert client.post(url, json={"password": PASSWORD, "confirm": "DELETE"}, headers=world.ph).status_code == 200
    assert client.get("/api/auth/me", headers=world.ph).status_code == 401          # signed out everywhere

    back = client.post("/api/auth/login", json={"email": world.pat.email, "password": PASSWORD})
    assert back.status_code == 200 and back.get_json()["deletion_cancelled"] is True

    with flask_app.app_context():
        user = db.session.get(User, world.pat.user_id)
        purge_user(user)
        assert HealthMeasurement.query.filter_by(patient_id=pid).count() == 0
        assert PatientEntry.query.filter_by(patient_id=pid).count() == 0
        assert Visit.query.filter_by(patient_id=pid).count() == 1
        assert db.session.get(User, world.pat.user_id).email.endswith("@deleted.invalid")

    assert client.post("/api/auth/login", json={"email": world.pat.email, "password": PASSWORD}).status_code == 401
    rec = client.get(f"/api/doctor/patients/{pid}/record", headers=world.ah)       # the author can still read it
    assert rec.status_code == 200 and "KEEP-THIS-NOTE" in rec.get_data(as_text=True)
    assert rec.get_json()["patient_name"] == "Deleted patient"


def test_a_pending_deletion_hides_the_patient_from_doctors_until_cancelled(client, world, add_visit):
    pid = world.pat.id
    add_visit(pid, world.a.id, world.a.user_id, "x")
    record = f"/api/doctor/patients/{pid}/record"
    assert client.get(record, headers=world.ah).status_code == 200

    url = "/api/profile/delete-request"
    assert client.post(url, json={"password": PASSWORD, "confirm": "DELETE"}, headers=world.ph).status_code == 200
    assert client.get(record, headers=world.ah).status_code == 404               # hidden during the wait

    back = client.post("/api/auth/login", json={"email": world.pat.email, "password": PASSWORD})
    assert back.status_code == 200 and back.get_json()["deletion_cancelled"] is True
    assert client.get(record, headers=world.ah).status_code == 200               # signing in restores it


def test_deleting_a_doctor_keeps_their_visits_marked_as_former(client, flask_app, world, add_visit):
    from app.extensions import db
    from app.models import User
    from app.deletion import purge_user
    add_visit(world.pat.id, world.a.id, world.a.user_id, "x")
    with flask_app.app_context():
        purge_user(db.session.get(User, world.a.user_id))
    visit = client.get("/api/record", headers=world.ph).get_json()["episodes"][0]["visits"][0]
    assert visit["doctor_name"].endswith("(former doctor)")
    assert client.post("/api/auth/login", json={"email": world.a.email, "password": PASSWORD}).status_code == 401


def test_deletion_only_happens_after_the_14_day_wait(flask_app, world):
    from app.extensions import db
    from app.models import User, utcnow
    from app.deletion import purge_due
    with flask_app.app_context():
        u = db.session.get(User, world.pat.user_id)
        u.deletion_requested_at = utcnow()
        db.session.commit()
        assert purge_due() == 0
        u.deletion_requested_at = utcnow() - timedelta(days=15)
        db.session.commit()
        assert purge_due() == 1
