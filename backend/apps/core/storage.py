"""Private file storage: payment receipts and import files.

`default_storage` (MEDIA_ROOT) holds only public files (product images) and is served by nginx under
/media/. Private files live in PRIVATE_MEDIA_ROOT, which is NEVER served by the web server: they are
streamed only through API views that check permissions first. The storage has no base URL, so calling
`.url()` on a private file fails loudly instead of leaking a link.
"""

import os

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.utils.deconstruct import deconstructible


@deconstructible(path="apps.core.storage.PrivateStorage")
class PrivateStorage(FileSystemStorage):
    def __init__(self, **kwargs):
        kwargs.pop("base_url", None)
        super().__init__(base_url=None, **kwargs)

    # Read the setting on every access (not cached) so tests and settings overrides take effect.
    @property
    def base_location(self):
        return self._value_or_setting(self._location, settings.PRIVATE_MEDIA_ROOT)

    @property
    def location(self):
        return os.path.abspath(self.base_location)

    def url(self, name):
        raise NotImplementedError("Private files have no public URL; stream them through an API view.")


private_storage = PrivateStorage()


def get_private_storage() -> PrivateStorage:
    """Callable for FileField(storage=...) so migrations stay stable."""
    return private_storage
