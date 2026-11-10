from decimal import Decimal

import pytest

from apps.core.money import MoneyParseError, line_total, m2, parse_money, q2, q3, qty_str
from apps.core.units import Unit, is_fractional, validate_quantity


class TestQuantize:
    def test_q2_rounds_half_up(self):
        assert q2("1.005") == Decimal("1.01")
        assert q2("1.004") == Decimal("1.00")
        assert q2("2.5") == Decimal("2.50")

    def test_q3(self):
        assert q3("2.0005") == Decimal("2.001")

    def test_float_rejected(self):
        with pytest.raises(TypeError):
            q2(0.1)  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            m2(12.5)  # type: ignore[arg-type]

    def test_bool_rejected(self):
        with pytest.raises(TypeError):
            q2(True)

    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            (Decimal("12500"), "12500.00"),
            (12500, "12500.00"),
            ("0", "0.00"),
            (Decimal("1E+3"), "1000.00"),
            (Decimal("0.1") + Decimal("0.2"), "0.30"),
            (Decimal("-5.5"), "-5.50"),
        ],
    )
    def test_m2_always_two_decimals_string(self, value, expected):
        assert m2(value) == expected

    def test_m2_none(self):
        assert m2(None) is None

    def test_qty_str(self):
        assert qty_str(Decimal("2.5")) == "2.500"
        assert qty_str(None) is None

    def test_line_total(self):
        assert line_total("12500.00", "3") == Decimal("37500.00")
        assert line_total("999.99", "2.335") == Decimal("2334.98")  # 2334.97665 → .98


class TestParseMoney:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("12500", "12500.00"),
            ("12 500", "12500.00"),
            ("12 500", "12500.00"),
            ("1 234 567,89", "1234567.89"),
            ("3000,50", "3000.50"),
            ("3000.5", "3000.50"),
            ("3,000.50", "3000.50"),
            ("3.000,50", "3000.50"),
            ("1,234,567", "1234567.00"),
            ("1.234.567", "1234567.00"),
            ("1,234", "1234.00"),
            ("1.234", "1234.00"),
            ("12.345", "12345.00"),
            ("12.500", "12500.00"),
            ("1.001", "1001.00"),
            ("1 250.000", "1250000.00"),
            (",5", "0.50"),
            ("0", "0.00"),
            (Decimal("10.5"), "10.50"),
            (7, "7.00"),
        ],
    )
    def test_valid(self, raw, expected):
        assert m2(parse_money(raw)) == expected

    @pytest.mark.parametrize(
        "raw",
        [
            "",
            "   ",
            "abc",
            "12a",
            "-5",
            ",123",
            "1.2.3",
            "1,23,456",
            "1.234,5,6",
            "1.2345",
            "1e5",
            "9999999999999",
            ",",
        ],
    )
    def test_invalid(self, raw):
        with pytest.raises(MoneyParseError):
            parse_money(raw)


class TestQuantity:
    def test_fractional_units(self):
        assert is_fractional(Unit.KG)
        assert not is_fractional(Unit.PIECE)

    def test_piece_requires_whole_number(self):
        assert validate_quantity("3", Unit.PIECE) == Decimal("3.000")
        with pytest.raises(MoneyParseError):
            validate_quantity("2.5", Unit.PIECE)

    def test_kg_allows_three_decimals(self):
        assert validate_quantity("2.505", Unit.KG) == Decimal("2.505")
        with pytest.raises(MoneyParseError):
            validate_quantity("2.5055", Unit.KG)

    @pytest.mark.parametrize("raw", ["0", "-1", "100001", "NaN", "Infinity"])
    def test_out_of_range(self, raw):
        with pytest.raises(MoneyParseError):
            validate_quantity(raw, Unit.KG)
