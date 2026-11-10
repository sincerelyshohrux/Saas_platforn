from decimal import Decimal

import pytest

from apps.catalog.importers.parsing import map_headers, missing_required, normalize_code, parse_rows
from apps.catalog.importers.report import build_error_csv, neutralize


class TestHeaders:
    @pytest.mark.parametrize(
        "headers",
        [
            ("Kod", "Nomi", "Narx"),
            ("CODE", "Name", "Price"),
            ("Артикул", "Наименование", "Цена"),
            ("  raqam ", "mahsulot nomi", "sotuv narxi"),
            ("artikul", "nom", "narx"),
        ],
    )
    def test_aliases(self, headers):
        mapping = map_headers(headers)
        assert mapping == {"code": 0, "name": 1, "price": 2}

    def test_apostrophe_variants(self):
        mapping = map_headers(("kod", "nom", "narx", "O‘lchov birligi", "tannarx"))
        assert mapping["unit"] == 3
        assert mapping["cost_price"] == 4

    def test_missing_required(self):
        assert missing_required(map_headers(("kod", "nom"))) == ["price"]


class TestNormalizeCode:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            (123, "123"),
            (123.0, "123"),
            ("123.0", "123"),
            (" A-12 ", "A-12"),
            (Decimal("77"), "77"),
            (None, ""),
            (12.5, "12.5"),
        ],
    )
    def test_values(self, raw, expected):
        assert normalize_code(raw) == expected


MAPPING = {"code": 0, "name": 1, "price": 2, "cost_price": 3, "unit": 4}


def parse(*rows):
    return parse_rows(rows, MAPPING)


class TestParseRows:
    def test_complete_rows_only(self):
        result = parse(
            ("A1", "Daftar", "12 500", None, None),
            ("A2", "", "1000", None, None),
            (None, "Ruchka", "1000", None, None),
            ("A3", "Qalam", None, None, None),
            ("A4", "Silgich", "0", None, None),
            ("A5", "Chizg'ich", "abc", None, None),
            (None, None, None, None, None),  # empty row: ignored, not counted
        )
        assert [r.code for r in result.rows] == ["A1"]
        assert result.rows[0].price == Decimal("12500.00")
        assert result.total == 6
        reasons = {e.line: e.reason for e in result.errors}
        assert reasons[3] == "Nomi kiritilmagan"
        assert reasons[4] == "Kod kiritilmagan"
        assert reasons[5] == "Narx kiritilmagan"
        assert reasons[6] == "Narx 0 dan katta bo'lishi kerak"
        assert reasons[7].startswith("Narx noto'g'ri")

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("3000,50", "3000.50"),
            ("12 500", "12500.00"),
            (12500, "12500.00"),
            (12500.5, "12500.50"),
            ("1,234,567", "1234567.00"),
        ],
    )
    def test_money_formats(self, raw, expected):
        assert parse(("A1", "X", raw, None, None)).rows[0].price == Decimal(expected)

    def test_float_artifacts_are_rounded(self):
        assert parse(("A1", "X", 0.1 + 0.2, None, None)).rows[0].price == Decimal("0.30")

    def test_optional_cost_and_unit(self):
        row = parse(("A1", "Shakar", "15000", "12000", "кг")).rows[0]
        assert row.cost_price == Decimal("12000.00")
        assert row.unit == "kg"
        assert parse(("A2", "Tuz", "3000", None, None)).rows[0].unit is None

    def test_unknown_unit_rejected(self):
        result = parse(("A1", "X", "1000", None, "bochka"))
        assert not result.rows
        assert "birlik" in result.errors[0].reason

    def test_duplicate_codes_last_wins(self):
        result = parse(
            ("A1", "Eski nom", "1000", None, None),
            ("A2", "Boshqa", "2000", None, None),
            ("A1", "Yangi nom", "1500", None, None),
        )
        assert [(r.code, r.name) for r in result.rows] == [("A2", "Boshqa"), ("A1", "Yangi nom")]
        assert result.errors[0].line == 2
        assert "4-qator" in result.errors[0].reason

    def test_excel_numeric_code(self):
        assert parse((101.0, "X", 5, None, None)).rows[0].code == "101"

    def test_long_values(self):
        result = parse(("C" * 65, "X", "1", None, None), ("B", "N" * 256, "1", None, None))
        assert len(result.errors) == 2


class TestErrorReport:
    @pytest.mark.parametrize("value", ["=SUM(A1)", "+1", "-1", "@cmd", "\tx", "\rx"])
    def test_neutralize(self, value):
        assert neutralize(value).startswith("'")

    def test_plain_values_untouched(self):
        assert neutralize("Daftar") == "Daftar"
        assert neutralize(None) == ""

    def test_csv_has_bom_header_and_is_safe(self):
        data = build_error_csv(
            [{"line": 5, "reason": "Narx kiritilmagan", "code": "=HYPERLINK(1)", "name": "Х", "price": ""}]
        )
        assert data.startswith(b"\xef\xbb\xbf")
        text = data.decode("utf-8-sig")
        lines = text.strip().splitlines()
        assert lines[0] == "Qator;Sabab;Kod;Nom;Narx"
        assert lines[1] == "5;Narx kiritilmagan;'=HYPERLINK(1);Х;"
