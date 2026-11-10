import secrets

# No 0/O, 1/l/I: temp passwords are read aloud and typed by hand.
UPPER = "ABCDEFGHJKLMNPQRSTUVWXYZ"
LOWER = "abcdefghijkmnopqrstuvwxyz"
DIGITS = "23456789"
ALPHABET = UPPER + LOWER + DIGITS


def generate_temp_password(length: int = 12) -> str:
    """Random one-time password with at least one upper, lower and digit."""
    while True:
        password = "".join(secrets.choice(ALPHABET) for _ in range(length))
        if (
            any(c in UPPER for c in password)
            and any(c in LOWER for c in password)
            and any(c in DIGITS for c in password)
        ):
            return password
