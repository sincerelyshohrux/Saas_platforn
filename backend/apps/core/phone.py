import re

_NON_DIGITS = re.compile(r"\D")


def normalize_phone(raw: str) -> str | None:
    """Uzbek phone → E.164 "+998XXXXXXXXX", or None if it is not a valid Uzbek number."""
    digits = _NON_DIGITS.sub("", raw or "")
    if len(digits) == 9:
        digits = f"998{digits}"
    if len(digits) == 12 and digits.startswith("998"):
        return f"+{digits}"
    return None
