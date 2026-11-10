"""Allowed characters for product names and codes (shared by the API and the import)."""

import re

# Name: letters of any alphabet (Latin, Cyrillic, Uzbek oʻ/gʻ), digits, spaces, "_" and "-",
# plus the punctuation real price lists use: ' ʻ ʼ ‘ ’ . , / ( ) % + " № # & : × *
NAME_RE = re.compile(r"^[\w\s\-'ʻʼ‘’.,/()%+\"№#&:×*]+$")
# Code (artikul): letters, digits, "_", "-", "." and "/"; no spaces.
CODE_RE = re.compile(r"^[\w\-./]+$")


def name_error(value: str) -> str | None:
    if NAME_RE.fullmatch(value):
        return None
    bad = sorted({ch for ch in value if not NAME_RE.fullmatch(ch)})
    return "Nomida ruxsat etilmagan belgi: " + " ".join(bad[:5])


def code_error(value: str) -> str | None:
    if CODE_RE.fullmatch(value):
        return None
    bad = sorted({("bo'sh joy" if ch.isspace() else ch) for ch in value if not CODE_RE.fullmatch(ch)})
    return "Kodda faqat harf, raqam, _ - . / bo'lishi mumkin. Noto'g'ri: " + " ".join(bad[:5])
