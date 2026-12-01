TITLE = "A patient shared a document with you"


def notes_for(client, headers):
    r = client.get("/api/notifications", headers=headers)
    assert r.status_code == 200, r.get_json()
    return str(r.get_json()).count(TITLE)


def put_shares(client, world, doc, doctor_ids):
    return client.put(f"/api/documents/{doc}/shares", headers=world.ph,
                      json={"doctor_ids": doctor_ids})


def test_new_share_notifies_the_doctor_once(client, world, add_doc):
    doc = add_doc(world.pat.id, world.pat.user_id, "Lab result")
    assert put_shares(client, world, doc, [world.b.id]).status_code == 200
    assert notes_for(client, world.bh) == 1
    assert notes_for(client, world.ah) == 0


def test_resaving_the_same_list_sends_no_duplicate(client, world, add_doc):
    doc = add_doc(world.pat.id, world.pat.user_id, "Lab result")
    put_shares(client, world, doc, [world.b.id])
    put_shares(client, world, doc, [world.b.id])
    assert notes_for(client, world.bh) == 1


def test_adding_a_second_doctor_notifies_only_the_new_one(client, world, add_doc):
    doc = add_doc(world.pat.id, world.pat.user_id, "Lab result")
    put_shares(client, world, doc, [world.b.id])
    put_shares(client, world, doc, [world.b.id, world.a.id])
    assert notes_for(client, world.bh) == 1
    assert notes_for(client, world.ah) == 1


def test_duplicate_ids_do_not_double_notify(client, world, add_doc):
    doc = add_doc(world.pat.id, world.pat.user_id, "Lab result")
    assert put_shares(client, world, doc, [world.b.id, world.b.id]).status_code == 200
    assert notes_for(client, world.bh) == 1


def test_doctor_outside_the_care_team_is_refused(client, world, add_doc, make_user, login):
    outsider = make_user("doctor", "docc@test.com", "Carl Cole", specialization="Neurology")
    doc = add_doc(world.pat.id, world.pat.user_id, "Lab result")
    assert put_shares(client, world, doc, [outsider.id]).status_code == 400
    assert notes_for(client, login(outsider.email)) == 0