from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest


def book(client, hdr, doctor_id, when, reason="Checkup"):
    return client.post("/api/appointments", json={"doctor_id": doctor_id, "reason": reason, **when}, headers=hdr)


def make_appt(flask_app, world, minutes, status="approved", acknowledged=False):
    from app.extensions import db
    from app.models import Appointment, utcnow
    start = (utcnow() + timedelta(minutes=minutes)).replace(second=0, microsecond=0)
    with flask_app.app_context():
        a = Appointment(patient_id=world.pat.id, doctor_id=world.a.id, start_at=start, status=status,
                        acknowledged_at=utcnow() if acknowledged else None)
        db.session.add(a)
        db.session.commit()
        return a.id


def test_request_then_doctor_approval(client, world, slot):
    assert book(client, world.ph, world.a.id, slot()).status_code == 201
    items = client.get("/api/doctor/appointments", headers=world.ah).get_json()
    assert len(items) == 1 and items[0]["status"] == "pending"
    aid = items[0]["id"]
    assert client.post(f"/api/doctor/appointments/{aid}/approve", headers=world.bh).status_code == 404
    assert client.post(f"/api/doctor/appointments/{aid}/approve", headers=world.ah).status_code == 200
    assert client.get("/api/appointments", headers=world.ph).get_json()[0]["status"] == "approved"


def test_the_same_time_cannot_be_booked_twice(client, world, make_user, connect, login, slot):
    other = make_user("patient", "pat2@test.com", "Pia Painter")
    connect(other, world.a)
    when = slot()
    assert book(client, world.ph, world.a.id, when).status_code == 201
    r = book(client, login(other.email), world.a.id, when)
    assert r.status_code == 400 and "already taken" in r.get_json()["error"]


def test_database_refuses_two_active_appointments_in_one_slot(flask_app, world):
    from sqlalchemy.exc import IntegrityError
    from app.extensions import db
    from app.models import Appointment, utcnow
    start = (utcnow() + timedelta(days=5)).replace(minute=0, second=0, microsecond=0)
    with flask_app.app_context():
        def add(status):
            db.session.add(Appointment(patient_id=world.pat.id, doctor_id=world.a.id, start_at=start, status=status))
        add("approved")
        db.session.commit()
        add("pending")
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()
        add("cancelled")                  # a cancelled time no longer blocks the slot
        db.session.commit()


def test_booking_rules(client, world, slot, make_user, login):
    ph, did = world.ph, world.a.id
    yesterday = {"date": (date.today() - timedelta(days=1)).isoformat(), "time": "10:00"}
    assert book(client, ph, did, yesterday).status_code == 400
    assert "outside" in book(client, ph, did, slot(hour=20)).get_json()["error"]
    assert book(client, ph, did, slot(), reason="x").status_code == 400

    weekend = date.today() + timedelta(days=3)
    while weekend.weekday() < 5:
        weekend += timedelta(days=1)
    r = book(client, ph, did, {"date": weekend.isoformat(), "time": "10:00"})
    assert "does not work" in r.get_json()["error"]

    when = slot(days_ahead=4)
    assert client.post("/api/doctor/time-off", json={"day": when["date"]}, headers=world.ah).status_code == 201
    assert "off" in book(client, ph, did, when).get_json()["error"]

    stranger = make_user("patient", "pat3@test.com", "Sam Stranger")
    assert book(client, login(stranger.email), did, slot(days_ahead=6)).status_code == 400


def test_doctor_booking_needs_24_hours_and_the_patient_acknowledges(client, flask_app, world, slot):
    tz = ZoneInfo(flask_app.config["APP_TZ"])
    soon = datetime.now(tz).replace(minute=0, second=0, microsecond=0) + timedelta(hours=3)
    r = client.post("/api/doctor/appointments", headers=world.ah,
                    json={"patient_id": world.pat.id, "date": soon.date().isoformat(), "time": soon.strftime("%H:%M")})
    assert r.status_code == 400 and "24 hours" in r.get_json()["error"]

    ok = client.post("/api/doctor/appointments", headers=world.ah, json={"patient_id": world.pat.id, **slot(4)})
    assert ok.status_code == 201
    item = client.get("/api/appointments", headers=world.ph).get_json()[0]
    assert item["status"] == "approved" and item["acknowledged"] is False
    assert client.post(f"/api/appointments/{item['id']}/acknowledge", headers=world.ph).status_code == 200
    assert client.get("/api/appointments", headers=world.ph).get_json()[0]["acknowledged"] is True


def test_unconfirmed_times_are_released_two_hours_before(client, flask_app, world):
    ids = {
        "unacknowledged": make_appt(flask_app, world, 90),
        "acknowledged": make_appt(flask_app, world, 100, acknowledged=True),
        "pending": make_appt(flask_app, world, 110, status="pending"),
        "later": make_appt(flask_app, world, 300),
    }
    got = {a["id"]: a for a in client.get("/api/appointments", headers=world.ph).get_json()}
    assert got[ids["unacknowledged"]]["status"] == "cancelled"
    assert got[ids["unacknowledged"]]["cancelled_by"] == "system"
    assert got[ids["pending"]]["status"] == "cancelled"
    assert got[ids["acknowledged"]]["status"] == "approved"
    assert got[ids["later"]]["status"] == "approved"


def test_patient_can_ask_to_reschedule_and_accept_a_new_time(client, world, slot):
    assert book(client, world.ph, world.a.id, slot()).status_code == 201
    aid = client.get("/api/appointments", headers=world.ph).get_json()[0]["id"]
    client.post(f"/api/doctor/appointments/{aid}/approve", headers=world.ah)

    assert client.post(f"/api/appointments/{aid}/reschedule", json={"note": "later"}, headers=world.ph).status_code == 200
    assert client.get("/api/doctor/appointments", headers=world.ah).get_json()[0]["reschedule_requested"] is True
    r = client.post(f"/api/doctor/appointments/{aid}/propose", json=slot(5), headers=world.ah)
    assert r.status_code == 200
    assert client.get("/api/appointments", headers=world.ph).get_json()[0]["status"] == "proposed"
    assert client.post(f"/api/appointments/{aid}/respond", json={"action": "accept"}, headers=world.ph).status_code == 200
    assert client.get("/api/appointments", headers=world.ph).get_json()[0]["status"] == "approved"