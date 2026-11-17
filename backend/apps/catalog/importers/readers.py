"""File readers for product import: .xlsx (openpyxl, read-only streaming) and .csv (UTF-8/Windows-1251)."""

import csv
import io
import zipfile
from collections.abc import Iterator

from openpyxl import load_workbook


class ImportFileError(Exception):
    """A problem with the whole file (not a single row). The message is shown to the user."""


XLSX_MAGIC = b"PK\x03\x04"
HEADER_SCAN_ROWS = 20


def detect_kind(filename: str, head: bytes) -> str:
    name = filename.lower()
    if name.endswith(".xls"):
        raise ImportFileError(
            "Eski .xls formati qo'llab-quvvatlanmaydi. Faylni Excel'da .xlsx sifatida saqlang."
        )
    if name.endswith(".pdf") or head.startswith(b"%PDF"):
        raise ImportFileError("PDF import hozircha mavjud emas. Excel (.xlsx) yoki CSV fayl yuklang.")
    if name.endswith(".xlsx"):
        if not head.startswith(XLSX_MAGIC):
            raise ImportFileError("Fayl .xlsx formatida emas yoki buzilgan.")
        return "xlsx"
    if name.endswith(".csv"):
        if head.startswith(XLSX_MAGIC) or b"\x00" in head[:4096]:
            raise ImportFileError("Fayl CSV formatida emas.")
        return "csv"
    raise ImportFileError("Faqat .xlsx yoki .csv fayllar qabul qilinadi.")


def _find_header(
    rows: Iterator[tuple], mapper, missing_required=None, hint: str = "kod, nom, narx"
) -> tuple[tuple, dict[str, int], int]:
    """Skip title rows: the header is the first of the first 20 rows that maps all required columns."""
    if missing_required is None:
        from .parsing import missing_required

    best: tuple[tuple, dict[str, int], int] | None = None
    for index, row in enumerate(rows, start=1):
        mapping = mapper(row)
        if not missing_required(mapping):
            return row, mapping, index
        if best is None and any(cell not in (None, "") for cell in row):
            best = (row, mapping, index)
        if index >= HEADER_SCAN_ROWS:
            break
    if best is None:
        raise ImportFileError("Fayl bo'sh.")
    missing = ", ".join(missing_required(best[1]))
    raise ImportFileError(f"Majburiy ustunlar topilmadi: {missing}. Kerakli ustunlar: {hint}.")


XLSX_MAX_UNCOMPRESSED = 100 * 1024 * 1024
XLSX_MAX_RATIO = 100


def check_xlsx_archive(fileobj) -> None:
    """Refuse zip bombs before openpyxl inflates them (sharedStrings is loaded fully into memory)."""
    try:
        with zipfile.ZipFile(fileobj) as archive:
            entries = archive.infolist()
    except (zipfile.BadZipFile, OSError, ValueError) as exc:
        raise ImportFileError("Excel faylni o'qib bo'lmadi (buzilgan yoki noto'g'ri format).") from exc
    finally:
        fileobj.seek(0)
    total = sum(entry.file_size for entry in entries)
    packed = sum(entry.compress_size for entry in entries) or 1
    if total > XLSX_MAX_UNCOMPRESSED or total / packed > XLSX_MAX_RATIO:
        raise ImportFileError("Excel fayl juda katta. Uni bir nechta kichik faylga bo'lib yuklang.")


def read_xlsx(
    fileobj, mapper=None, missing=None, hint="kod, nom, narx"
) -> tuple[dict[str, int], Iterator[tuple], int]:
    """Return (mapping, data_rows_iterator, header_line). Defaults: the product import columns."""
    from .parsing import map_headers

    check_xlsx_archive(fileobj)
    try:
        workbook = load_workbook(fileobj, read_only=True, data_only=True)
    except (zipfile.BadZipFile, KeyError, OSError, ValueError) as exc:
        raise ImportFileError("Excel faylni o'qib bo'lmadi (buzilgan yoki noto'g'ri format).") from exc
    sheet = workbook.worksheets[0] if workbook.worksheets else None
    if sheet is None:
        raise ImportFileError("Excel faylda varaq yo'q.")
    rows = sheet.iter_rows(values_only=True)
    _, mapping, header_line = _find_header(rows, mapper or map_headers, missing, hint)
    return mapping, rows, header_line


def _decode(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1251"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ImportFileError("CSV kodirovkasi aniqlanmadi (UTF-8 yoki Windows-1251 bo'lishi kerak).")


def read_csv(
    fileobj, mapper=None, missing=None, hint="kod, nom, narx"
) -> tuple[dict[str, int], Iterator[tuple], int]:
    from .parsing import map_headers

    text = _decode(fileobj.read())
    if not text.strip():
        raise ImportFileError("Fayl bo'sh.")
    sample = text[:4096]
    delimiter = ";" if sample.count(";") > sample.count(",") else ","
    if "\t" in sample and sample.count("\t") > max(sample.count(";"), sample.count(",")):
        delimiter = "\t"
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    rows = (tuple(row) for row in reader)
    _, mapping, header_line = _find_header(rows, mapper or map_headers, missing, hint)
    return mapping, rows, header_line
