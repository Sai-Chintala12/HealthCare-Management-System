from datetime import timedelta


def ask(client, world, msg="Need the earlier heart history please"):
    return client.post(f"/api/doctor/patients/{world.pat.id}/history-requests",
                       json={"message": msg}, headers=world.bh)


def shared_titles(client, world):
    data = client.get(f"/api/doctor/patients/{world.pat.id}/history", headers=world.bh).get_json()
    return [e["title"] for e in data["episodes"]]


def share(client, world, ep, days=30):
    return client.post("/api/history/grants", headers=world.ph,
                       json={"doctor_id": world.b.id, "episode_ids": [ep], "document_ids": [], "days": days})


def test_history_is_shared_only_after_the_patient_approves(client, world, add_visit):
    ep = add_visit(world.pat.id, world.a.id, world.a.user_id, "OLD-HEART-DIAG", "Heart")
    assert shared_titles(client, world) == []
    assert ask(client, world, "short").status_code == 400
    assert ask(client, world).status_code == 201
    assert ask(client, world).status_code == 409                       # only one open request

    req = client.get("/api/history/requests", headers=world.ph).get_json()[0]
    r = client.post(f"/api/history/requests/{req['id']}/approve", headers=world.ph,
                    json={"episode_ids": [ep], "document_ids": [], "days": 30})
    assert r.status_code == 200
    data = client.get(f"/api/doctor/patients/{world.pat.id}/history", headers=world.bh).get_json()
    assert [e["title"] for e in data["episodes"]] == ["Heart"]
    visit = data["episodes"][0]["visits"][0]
    assert visit["diagnosis"] == "OLD-HEART-DIAG"
    # read-only: the other doctor cannot add to the first doctor's visit
    assert client.post(f"/api/doctor/visits/{visit['id']}/addenda", json={"text": "x"}, headers=world.bh).status_code == 404


def test_declining_starts_a_30_day_cooldown_but_the_patient_can_still_share(client, world, add_visit):
    ep = add_visit(world.pat.id, world.a.id, world.a.user_id, "x", "Heart")
    ask(client, world)
    req = client.get("/api/history/requests", headers=world.ph).get_json()[0]
    assert client.post(f"/api/history/requests/{req['id']}/decline", headers=world.ph).status_code == 200
    assert ask(client, world).status_code == 403
    assert share(client, world, ep).status_code == 201


def test_a_grant_can_be_revoked(client, world, add_visit):
    ep = add_visit(world.pat.id, world.a.id, world.a.user_id, "x", "Heart")
    assert share(client, world, ep).status_code == 201
    assert shared_titles(client, world) == ["Heart"]
    gid = client.get("/api/history/grants", headers=world.ph).get_json()[0]["id"]
    assert client.delete(f"/api/history/grants/{gid}", headers=world.ph).status_code == 200
    assert shared_titles(client, world) == []
    assert client.delete(f"/api/history/grants/{gid}", headers=world.ph).status_code == 404


def test_a_grant_expires(client, flask_app, world, add_visit):
    ep = add_visit(world.pat.id, world.a.id, world.a.user_id, "x", "Heart")
    share(client, world, ep)
    assert shared_titles(client, world) == ["Heart"]
    from app.extensions import db
    from app.models import HistoryGrant, utcnow
    with flask_app.app_context():
        HistoryGrant.query.update({"expires_at": utcnow() - timedelta(minutes=1)})
        db.session.commit()
    assert shared_titles(client, world) == []


def test_a_grant_stops_working_if_the_doctor_is_removed(client, world, add_visit):
    ep = add_visit(world.pat.id, world.a.id, world.a.user_id, "x", "Heart")
    share(client, world, ep)
    client.delete(f"/api/care-relationships/{world.rel_b}", headers=world.ph)
    r = client.get(f"/api/doctor/patients/{world.pat.id}/history", headers=world.bh)
    assert r.status_code == 404


def test_patient_cannot_share_someone_elses_records_or_odd_durations(client, world, make_user, connect, add_visit):
    other = make_user("patient", "other@test.com", "Olga Other")
    connect(other, world.a)
    foreign = add_visit(other.id, world.a.id, world.a.user_id, "x")
    assert share(client, world, foreign).status_code == 400
    mine = add_visit(world.pat.id, world.a.id, world.a.user_id, "x")
    assert share(client, world, mine, days=7).status_code == 400


def test_shared_documents_are_view_only(client, world, add_doc):
    pid = world.pat.id
    doc = add_doc(pid, world.pat.user_id, "Private scan")
    url = f"/api/doctor/patients/{pid}/shared/documents/{doc}/file"
    assert client.get(url + "?download=1", headers=world.bh).status_code == 403
    assert client.get(url, headers=world.bh).status_code == 404         # not shared with this doctor




def test_shared_history_respects_the_safety_switch(client, flask_app, world, set_switch, add_visit):
    from app.extensions import db
    from app.models import PatientEntry
    ep = add_visit(world.pat.id, world.a.id, world.a.user_id, "x", "Heart")
    with flask_app.app_context():
        db.session.add(PatientEntry(patient_id=world.pat.id, episode_id=ep, entry_type="allergy",
                                    title="PENICILLIN-ALLERGY", safety_visible=True))
        db.session.commit()
    assert share(client, world, ep).status_code == 201

    def history_text():
        r = client.get(f"/api/doctor/patients/{world.pat.id}/history", headers=world.bh)
        assert r.status_code == 200
        return r.get_data(as_text=True)

    set_switch(world.ph, world.rel_b, safety=True)
    assert "PENICILLIN-ALLERGY" in history_text()
    set_switch(world.ph, world.rel_b, safety=False)
    assert "PENICILLIN-ALLERGY" not in history_text()