from datetime import timedelta

BLOCKED_FOR_HELPDESK = ["/api/record", "/api/doctor/patients", "/api/health/latest", "/api/documents",
                        "/api/appointments", "/api/dashboard", "/api/doctor/dashboard",
                        "/api/ai/history", "/api/privacy/log"]


def test_helpdesk_is_refused_by_every_medical_endpoint(client, make_hospital, make_staff, login):
    staff = make_staff("desk@test.com", make_hospital("City"))
    hdr = login(staff.email)
    for url in BLOCKED_FOR_HELPDESK:
        assert client.get(url, headers=hdr).status_code == 403, url


def test_requests_without_login_are_refused(client):
    for url in BLOCKED_FOR_HELPDESK:
        assert client.get(url).status_code == 401, url


def test_roles_cannot_use_each_others_endpoints(client, world):
    assert client.get("/api/doctor/patients", headers=world.ph).status_code == 403
    assert client.get("/api/record", headers=world.ah).status_code == 403
    assert client.get("/api/dashboard", headers=world.ah).status_code == 403


def test_doctor_without_a_connection_sees_nothing(client, world, make_user, login):
    hdr = login(make_user("doctor", "docc@test.com", "Carl Cooper").email)
    pid = world.pat.id
    for path in ("", "/health/latest", "/health/series?metric=heartbeat&days=0", "/documents", "/record",
                 "/health/sugar?days=7", "/history", "/access"):
        assert client.get(f"/api/doctor/patients/{pid}{path}", headers=hdr).status_code == 404, path


def test_invited_patient_is_not_visible_until_connected(client, make_user, connect, login):
    pat = make_user("patient", "inv@test.com", "Ivy Invited")
    doc = make_user("doctor", "docd@test.com", "Dina Dawson")
    connect(pat, doc, status="invited")
    assert client.get(f"/api/doctor/patients/{pat.id}", headers=login(doc.email)).status_code == 404


def test_removing_the_doctor_ends_access(client, world):
    url = f"/api/doctor/patients/{world.pat.id}"
    assert client.get(url, headers=world.ah).status_code == 200
    assert client.delete(f"/api/care-relationships/{world.rel_a}", headers=world.ph).status_code == 200
    assert client.get(url, headers=world.ah).status_code == 404
    assert client.get(url, headers=world.bh).status_code == 200      # the other doctor is unaffected


def test_live_data_follows_the_patient_switch(client, world, set_switch):
    url = f"/api/doctor/patients/{world.pat.id}/health/latest"
    assert client.get(url, headers=world.ah).status_code == 200
    set_switch(world.ph, world.rel_a, live=False)
    assert client.get(url, headers=world.ah).status_code == 403
    assert client.get(url, headers=world.bh).status_code == 200


def test_sugar_history_is_off_until_the_patient_allows_it(client, world, set_switch):
    url = f"/api/doctor/patients/{world.pat.id}/health/sugar?days=7"
    assert client.get(url, headers=world.ah).status_code == 403
    set_switch(world.ph, world.rel_a, sugar=True)
    assert client.get(url, headers=world.ah).status_code == 200


def test_emergency_access_is_logged_alerts_the_patient_and_expires(client, flask_app, world, set_switch):
    pid = world.pat.id
    live = f"/api/doctor/patients/{pid}/health/latest"
    emergency = f"/api/doctor/patients/{pid}/emergency"
    set_switch(world.ph, world.rel_a, live=False)
    assert client.get(live, headers=world.ah).status_code == 403

    assert client.post(emergency, json={"reason": "help"}, headers=world.ah).status_code == 400
    ok = client.post(emergency, json={"reason": "Patient called from an ambulance"}, headers=world.ah)
    assert ok.status_code == 201
    assert client.get(live, headers=world.ah).status_code == 200
    assert client.post(emergency, json={"reason": "Patient called from an ambulance"},
                       headers=world.ah).status_code == 409
    assert len(client.get("/api/privacy/alerts", headers=world.ph).get_json()) == 1

    from app.extensions import db
    from app.models import EmergencyAccess, utcnow
    with flask_app.app_context():
        EmergencyAccess.query.update({"expires_at": utcnow() - timedelta(minutes=1)})
        db.session.commit()
    assert client.get(live, headers=world.ah).status_code == 403


def test_doctors_only_see_their_own_or_shared_documents(client, world, add_doc):
    pid = world.pat.id
    doc = add_doc(pid, world.pat.user_id, "Chest scan")

    def titles(hdr):
        return [d["title"] for d in client.get(f"/api/doctor/patients/{pid}/documents", headers=hdr).get_json()]

    assert titles(world.ah) == [] and titles(world.bh) == []
    r = client.put(f"/api/documents/{doc}/shares", json={"doctor_ids": [world.a.id]}, headers=world.ph)
    assert r.status_code == 200
    assert titles(world.ah) == ["Chest scan"] and titles(world.bh) == []
    assert client.get(f"/api/doctor/patients/{pid}/documents/{doc}/file", headers=world.bh).status_code == 404

    add_doc(pid, world.b.user_id, "Skin photo")                 # uploaded by doctor B
    assert titles(world.bh) == ["Skin photo"]
    assert titles(world.ah) == ["Chest scan"]


def test_doctor_never_sees_another_doctors_visits(client, world, add_visit):
    pid = world.pat.id
    add_visit(pid, world.a.id, world.a.user_id, "DIAG-FROM-A")
    a = client.get(f"/api/doctor/patients/{pid}/record", headers=world.ah)
    b = client.get(f"/api/doctor/patients/{pid}/record", headers=world.bh)
    assert len(a.get_json()["episodes"]) == 1
    assert b.get_json()["episodes"] == []
    assert "DIAG-FROM-A" not in b.get_data(as_text=True)
    assert len(client.get("/api/record", headers=world.ph).get_json()["episodes"]) == 1


def test_visits_can_be_edited_only_by_their_author_and_only_for_24_hours(client, flask_app, world, add_visit):
    pid = world.pat.id
    add_visit(pid, world.a.id, world.a.user_id, "FIRST-DIAGNOSIS")
    visit = client.get(f"/api/doctor/patients/{pid}/record", headers=world.ah).get_json()["episodes"][0]["visits"][0]
    url = f"/api/doctor/visits/{visit['id']}"
    body = {"reported_symptoms": "symptoms", "diagnosis": "SECOND-DIAGNOSIS"}

    assert client.put(url, json=body, headers=world.bh).status_code == 404       # not the author
    assert client.put(url, json=body, headers=world.ah).status_code == 200
    seen = client.get(f"/api/doctor/patients/{pid}/record", headers=world.ah).get_json()["episodes"][0]["visits"][0]
    assert seen["diagnosis"] == "SECOND-DIAGNOSIS" and seen["edited_at"]
    assert seen["revisions"][0]["snapshot"]["diagnosis"] == "FIRST-DIAGNOSIS"    # the original is kept

    from app.extensions import db
    from app.models import Visit, utcnow
    with flask_app.app_context():
        Visit.query.update({"created_at": utcnow() - timedelta(hours=25)})
        db.session.commit()
    assert client.put(url, json=body, headers=world.ah).status_code == 403




def test_live_data_hides_sugar_until_the_patient_allows_it(client, flask_app, world, set_switch):
    from app.extensions import db
    from app.models import HealthMeasurement, utcnow
    pid = world.pat.id
    with flask_app.app_context():
        db.session.add(HealthMeasurement(patient_id=pid, metric_type="heartbeat", value=70, unit="bpm",
                                         recorded_at=utcnow(), source="simulator"))
        db.session.add(HealthMeasurement(patient_id=pid, metric_type="sugar_level", value=111, unit="mg/dL",
                                         recorded_at=utcnow(), source="manual", context="fasting"))
        db.session.commit()

    latest = f"/api/doctor/patients/{pid}/health/latest"
    series = f"/api/doctor/patients/{pid}/health/series?metric=sugar_level&days=0"

    metrics = client.get(latest, headers=world.ah).get_json()["metrics"]
    assert "heartbeat" in metrics and "sugar_level" not in metrics      # live is on, sugar is off
    assert client.get(series, headers=world.ah).status_code == 403

    set_switch(world.ph, world.rel_a, sugar=True)
    assert "sugar_level" in client.get(latest, headers=world.ah).get_json()["metrics"]
    assert client.get(series, headers=world.ah).status_code == 200

def test_a_patient_with_a_pending_deletion_is_not_counted_on_the_doctor_dashboard(client, flask_app, world):
    from app.extensions import db
    from app.models import Patient, utcnow

    before = client.get("/api/doctor/dashboard", headers=world.ah).get_json()["patients"]
    assert before >= 1

    with flask_app.app_context():
        patient = db.session.get(Patient, world.pat.id)
        patient.user.deletion_requested_at = utcnow()
        db.session.commit()

    after = client.get("/api/doctor/dashboard", headers=world.ah).get_json()["patients"]
    assert after == before - 1