import pytest

from apps.delivery.plates import format_plate, normalize_plate
from apps.delivery.routing import Point, distance_km, nearest_neighbour, route_length_km


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("01 A 123 BC", "01A123BC"),
        ("01a123bc", "01A123BC"),
        ("10-123-ABC", "10123ABC"),
        (" 40 Т 777 ОА ", "40T777OA"),  # Cyrillic look-alikes
        ("01A12BC", None),
        ("AB123CD", None),
        ("", None),
        ("01 Ж 123 BC", None),
    ],
)
def test_normalize_plate(raw, expected):
    assert normalize_plate(raw) == expected


def test_format_plate():
    assert format_plate("01A123BC") == "01 A 123 BC"
    assert format_plate("01123ABC") == "01 123 ABC"
    assert format_plate("weird") == "weird"


def test_distance():
    # Chorsu → Amir Temur square, straight line ≈ 4.6 km
    assert 4.5 < distance_km((41.3260, 69.2280), (41.3111, 69.2797)) < 4.7
    assert distance_km((41.3, 69.2), (41.3, 69.2)) == 0


def test_nearest_neighbour_from_start_with_unknown_last():
    points = [
        Point("far", 41.40, 69.40),
        Point("near", 41.31, 69.25),
        Point("nopin", None, None),
        Point("mid", 41.35, 69.30),
    ]
    assert nearest_neighbour((41.30, 69.24), points) == ["near", "mid", "far", "nopin"]
    assert nearest_neighbour(None, points) == ["far", "mid", "near", "nopin"]
    assert nearest_neighbour((41.3, 69.2), []) == []


def test_greedy_route_is_shorter_than_input_order():
    start = (41.30, 69.24)
    points = [Point(i, 41.30 + d, 69.24 + d) for i, d in enumerate([0.09, 0.01, 0.05, 0.03, 0.07])]
    order = nearest_neighbour(start, points)
    by_key = {p.key: (p.latitude, p.longitude) for p in points}
    assert route_length_km(start, [by_key[k] for k in order]) < route_length_km(start, list(by_key.values()))
    assert order == [1, 3, 2, 4, 0]
