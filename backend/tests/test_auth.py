import time

from app.passwords import check_password

PASSWORD = "Violet-Harbor-Quiet-92"
NEW = "Mango-River-Stone-58"


def test_password_policy():
    assert check_password(PASSWORD) == []
    assert check_password("correct horse battery staple") == []        # a long passphrase is fine
    assert check_password("Short1!")
    assert check_password("password123")
    assert check_password("aaaaaaaaaaaa")
    assert check_password("Maria-Garden-Blue-77", name="Maria Lopez")            # contains the name
    assert check_password("Johnsmith-Blue-Sky-42", email="johnsmith@x.com")      # contains the email


def test_register_verify_then_login(client, mail_token):
    payload = {"full_name": "Nora Newcomer", "email": "nora@test.com", "password": PASSWORD, "role": "patient"}
    assert client.post("/api/auth/register", json={**payload, "password": "password123"}).status_code == 400
    assert client.post("/api/auth/register", json=payload).status_code == 201
    assert client.post("/api/auth/register", json=payload).status_code == 409

    login = {"email": "nora@test.com", "password": PASSWORD}
    r = client.post("/api/auth/login", json=login)
    assert r.status_code == 403 and r.get_json()["code"] == "unverified"

    token = mail_token()
    assert client.post("/api/auth/verify-email", json={"token": token + "x"}).status_code == 400
    assert client.post("/api/auth/verify-email", json={"token": token}).status_code == 200
    assert client.post("/api/auth/login", json=login).status_code == 200


def test_account_locks_after_five_failures(client, make_user):
    u = make_user("patient", "lock@test.com", "Lock Tester")
    bad = {"email": u.email, "password": "wrong-password-1"}
    assert [client.post("/api/auth/login", json=bad).status_code for _ in range(5)] == [401] * 5
    r = client.post("/api/auth/login", json={"email": u.email, "password": PASSWORD})
    assert r.status_code == 423 and r.get_json()["code"] == "locked"


def test_a_successful_login_resets_the_failure_count(client, make_user):
    u = make_user("patient", "reset-count@test.com", "Count Tester")
    bad = {"email": u.email, "password": "wrong-password-1"}
    good = {"email": u.email, "password": PASSWORD}
    for _ in range(2):
        for _ in range(4):
            assert client.post("/api/auth/login", json=bad).status_code == 401
        assert client.post("/api/auth/login", json=good).status_code == 200


def test_reset_link_works_once(client, make_user, outbox, mail_token):
    u = make_user("patient", "reset@test.com", "Rita Tester")
    unknown = client.post("/api/auth/forgot", json={"email": "nobody@test.com"})
    known = client.post("/api/auth/forgot", json={"email": u.email})
    assert unknown.status_code == known.status_code == 200
    assert unknown.get_json() == known.get_json()              # the page never reveals whether the email exists
    assert len(outbox) == 1

    token = mail_token()
    assert client.post("/api/auth/reset", json={"token": token, "password": "password123"}).status_code == 400
    assert client.post("/api/auth/reset", json={"token": token, "password": NEW}).status_code == 200
    assert client.post("/api/auth/reset", json={"token": token, "password": "Cobalt-Meadow-Quartz-31"}).status_code == 400
    assert client.post("/api/auth/login", json={"email": u.email, "password": NEW}).status_code == 200
    assert client.post("/api/auth/login", json={"email": u.email, "password": PASSWORD}).status_code == 401


def test_changing_the_password_signs_out_other_sessions(client, make_user, login):
    u = make_user("patient", "change@test.com", "Chris Changer")
    old = login(u.email)
    assert client.get("/api/auth/me", headers=old).status_code == 200
    time.sleep(1.2)                                            # tokens are dated to the second
    assert client.post("/api/auth/password", headers=old,
                       json={"current_password": "wrong", "new_password": NEW}).status_code == 400
    assert client.post("/api/auth/password", headers=old,
                       json={"current_password": PASSWORD, "new_password": "password123"}).status_code == 400
    r = client.post("/api/auth/password", headers=old, json={"current_password": PASSWORD, "new_password": NEW})
    assert r.status_code == 200
    assert client.get("/api/auth/me", headers=old).status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer " + r.get_json()["token"]}).status_code == 200