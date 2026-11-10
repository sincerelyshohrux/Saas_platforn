"""Time-ordered UUIDv7 primary keys (index friendly)."""

import uuid

from uuid_utils import compat


def uuid7() -> uuid.UUID:
    return compat.uuid7()
