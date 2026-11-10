"""Downloadable CSV error report (UTF-8 BOM so Excel opens it correctly; formula-injection safe)."""

import csv
import io

DANGEROUS_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def neutralize(value) -> str:
    """Prevent spreadsheet formula injection: prefix dangerous leading characters with an apostrophe."""
    text = "" if value is None else str(value)
    return f"'{text}" if text.startswith(DANGEROUS_PREFIXES) else text


def build_error_csv(errors: list[dict]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow(["Qator", "Sabab", "Kod", "Nom", "Narx"])
    for error in errors:
        writer.writerow(
            [
                error.get("line", ""),
                neutralize(error.get("reason", "")),
                neutralize(error.get("code", "")),
                neutralize(error.get("name", "")),
                neutralize(error.get("price", "")),
            ]
        )
    return ("﻿" + buffer.getvalue()).encode("utf-8")
