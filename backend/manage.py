"""Setup commands. Run inside the backend container, for example:
    docker compose exec backend python manage.py create-hospital "City Hospital"
"""
import argparse
import getpass
import sys
from app import create_app
from app.extensions import db
from app.models import User, Hospital, HospitalMember, Staff, utcnow
from app.codes import new_code, normalize_code, pretty
from zoneinfo import ZoneInfo
from app.passwords import check_password

def ask_password(email="", name=""):
    pw = getpass.getpass("Password (10+ characters, mixed): ")
    problems = check_password(pw, email, name)
    if problems:
        sys.exit("Password too weak: " + "; ".join(problems))
    if pw != getpass.getpass("Repeat the password: "):
        sys.exit("The passwords do not match.")
    return pw


def make_user(email, name, role):
    email = email.strip().lower()
    if User.query.filter_by(email=email).first():
        sys.exit(f"{email} is already registered.")
    u = User(email=email, full_name=name.strip(), role=role, email_verified_at=utcnow())
    u.set_password(ask_password(email, name))
    db.session.add(u)
    db.session.flush()
    return u


def find_hospital(code):
    h = Hospital.query.filter_by(code=normalize_code(code)).first()
    if not h:
        sys.exit("No hospital has that code.")
    return h


def cmd_create_hospital(a):
    try:
        ZoneInfo(a.timezone)
    except Exception:
        sys.exit("Unknown time zone. Use a name like America/Chicago.")
    code = new_code()
    while Hospital.query.filter_by(code=code).first():
        code = new_code()
    db.session.add(Hospital(name=a.name, code=code, address=a.address, city=a.city, state=a.state,
                            phone=a.phone, timezone=a.timezone))    
    db.session.commit()
    print(f"Created '{a.name}' ({a.timezone}). Hospital code: {pretty(code)}")


def cmd_create_staff(a):
    h = find_hospital(a.hospital)
    u = make_user(a.email, a.name, "helpdesk")
    db.session.add(Staff(user_id=u.id, hospital_id=h.id, is_admin=a.admin))
    db.session.commit()
    print(f"Created {'admin ' if a.admin else ''}help desk account {u.email} for {h.name}.")


def cmd_create_platform_admin(a):
    u = make_user(a.email, a.name, "admin")
    db.session.commit()
    print(f"Created platform admin {u.email}.")


def cmd_approve_doctor(a):
    h = find_hospital(a.hospital)
    u = User.query.filter_by(email=a.email.strip().lower(), role="doctor").first()
    m = u and HospitalMember.query.filter_by(hospital_id=h.id, doctor_id=u.doctor.id).first()
    if not m:
        sys.exit("That doctor has not asked to join this hospital.")
    m.status, m.responded_at = "approved", utcnow()
    db.session.commit()
    print(f"Approved Dr. {u.full_name} at {h.name}.")


def cmd_list(_):
    for h in Hospital.query.order_by(Hospital.id):
        print(f"{h.name}  [{pretty(h.code)}]  {h.timezone}{'  (clinic)' if h.is_clinic else ''}  patients can see: {'yes' if h.patient_visible else 'no'}")        
        for m in HospitalMember.query.filter_by(hospital_id=h.id):
            print(f"   Dr. {m.doctor.user.full_name} <{m.doctor.user.email}>  {m.status}")


def cmd_set_patient_visible(a):
    h = find_hospital(a.hospital)
    h.patient_visible = a.value == "yes"
    db.session.commit()
    print(f"{h.name}: patients {'can' if h.patient_visible else 'cannot'} see this hospital.")


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("create-hospital")
    s.add_argument("name")
    s.add_argument("--address")
    s.add_argument("--phone")
    s.set_defaults(fn=cmd_create_hospital)
    s.add_argument("--timezone", default="America/New_York")
    s.add_argument("--city")
    s.add_argument("--state")

    s = sub.add_parser("create-staff")
    s.add_argument("--hospital", required=True, help="hospital code")
    s.add_argument("--email", required=True)
    s.add_argument("--name", required=True)
    s.add_argument("--admin", action="store_true", help="help desk admin of that hospital")
    s.set_defaults(fn=cmd_create_staff)

    s = sub.add_parser("create-platform-admin")
    s.add_argument("--email", required=True)
    s.add_argument("--name", required=True)
    s.set_defaults(fn=cmd_create_platform_admin)

    s = sub.add_parser("approve-doctor")
    s.add_argument("--hospital", required=True, help="hospital code")
    s.add_argument("--email", required=True)
    s.set_defaults(fn=cmd_approve_doctor)

    s = sub.add_parser("set-patient-visible")
    s.add_argument("--hospital", required=True, help="hospital code")
    s.add_argument("--value", required=True, choices=["yes", "no"])
    s.set_defaults(fn=cmd_set_patient_visible)

    s = sub.add_parser("purge-deleted")
    s.add_argument("--email", help="delete this one now, for testing")
    s.set_defaults(fn=cmd_purge)

    sub.add_parser("send-reminders").set_defaults(fn=cmd_reminders)
    sub.add_parser("list").set_defaults(fn=cmd_list)

    args = p.parse_args()
    with create_app().app_context():
        args.fn(args)


def cmd_purge(a):
    from app.deletion import purge_due, purge_user
    if a.email:
        u = User.query.filter_by(email=a.email.strip().lower()).first()
        if not u or not u.deletion_requested_at:
            sys.exit("That account has no pending deletion request.")
        purge_user(u)
        print("Deleted now (skipping the 14-day wait).")
    else:
        print(f"Deleted {purge_due()} account(s) whose 14 days are over.")

def cmd_reminders(_):
    from app.routes.appointments import create_reminders
    from app.notify import deliver_pending
    n = create_reminders()
    db.session.commit()
    deliver_pending()
    print(f"Created {n} reminder(s).")

if __name__ == "__main__":
    main()