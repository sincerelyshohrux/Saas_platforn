"""Uzbek licence plates (pure).

Accepted shapes after removing spaces/dashes and upper-casing (Latin letters only):
- private:  01 A 123 BC  → "01A123BC"
- company:  01 123 ABC   → "01123ABC"
"""

import re

PRIVATE = re.compile(r"^(\d{2})([A-Z])(\d{3})([A-Z]{2})$")
COMPANY = re.compile(r"^(\d{2})(\d{3})([A-Z]{3})$")
CYRILLIC_LOOKALIKES = str.maketrans("АВЕКМНОРСТУХ", "ABEKMHOPCTYX")


def normalize_plate(raw: str) -> str | None:
    """Return the canonical form or None if it is not a valid plate."""
    text = re.sub(r"[\s\-_.]", "", (raw or "").upper().translate(CYRILLIC_LOOKALIKES))
    if PRIVATE.match(text) or COMPANY.match(text):
        return text
    return None


def format_plate(plate: str) -> str:
    """ "01A123BC" → "01 A 123 BC", "01123ABC" → "01 123 ABC"."""
    if match := PRIVATE.match(plate):
        return " ".join(match.groups())
    if match := COMPANY.match(plate):
        return " ".join(match.groups())
    return plate
