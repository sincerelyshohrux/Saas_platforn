import uuid

from apps.core.ids import uuid7


def test_uuid7_is_stdlib_uuid_version_7():
    value = uuid7()
    assert isinstance(value, uuid.UUID)
    assert value.version == 7


def test_uuid7_is_time_ordered():
    values = [uuid7() for _ in range(1000)]
    assert values == sorted(values)
    assert len(set(values)) == 1000
