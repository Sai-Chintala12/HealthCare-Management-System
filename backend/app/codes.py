import secrets

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def new_code():
    return "".join(secrets.choice(ALPHABET) for _ in range(8))


def normalize_code(raw):
    return "".join(c for c in (raw or "").upper() if c.isalnum())


def pretty(code):
    return f"{code[:4]}-{code[4:]}"