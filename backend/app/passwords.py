import re

COMMON = {
    "password", "passw0rd", "p@ssw0rd", "qwerty", "qwertyuiop", "asdfghjkl", "zxcvbnm", "letmein",
    "welcome", "welcome1", "admin", "admin123", "iloveyou", "monkey", "dragon", "football", "baseball",
    "abc123", "123456", "12345678", "123456789", "1234567890", "111111", "000000", "changeme",
    "healthcare", "careconnect", "doctor", "patient", "hospital", "test", "secret", "login", "master",
    "sunshine", "princess", "trustno1", "hello", "user", "helpdesk",
}


def check_password(pw, email="", name=""):
    """A list of problems. An empty list means the password is acceptable."""
    problems = []
    if len(pw) < 10:
        problems.append("Use at least 10 characters")
    if len(pw) > 128:
        problems.append("Use at most 128 characters")
    classes = sum(bool(re.search(p, pw)) for p in (r"[a-z]", r"[A-Z]", r"\d", r"[^A-Za-z0-9]"))
    if len(pw) < 16 and classes < 3:
        problems.append("Mix 3 of: lowercase, uppercase, numbers, symbols (or use 16+ characters)")
    low = pw.lower()
    if low in COMMON or low.rstrip("0123456789!@#$%^&*._-") in COMMON:
        problems.append("That password is too common")
    if len(set(pw)) < 5:
        problems.append("That password is too repetitive")
    local = (email or "").split("@")[0].lower()
    parts = [p for p in re.split(r"\W+", (name or "").lower()) if len(p) >= 4]
    if (len(local) >= 4 and local in low) or any(p in low for p in parts):
        problems.append("Do not include your name or email in the password")
    return problems