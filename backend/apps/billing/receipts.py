"""Payment receipts: a photo (re-encoded to WebP, metadata dropped) or a PDF, max 5 MB.

Stored under an unguessable path and served only through the API (never a public media URL),
because receipts contain card numbers and names.
"""

import io
import uuid

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from PIL import Image, ImageOps, UnidentifiedImageError
from rest_framework.exceptions import ValidationError

MAX_SIDE = 2000
IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}


def _fail(message: str):
    raise ValidationError({"file": [message]})


def store_receipt(shop_id, upload) -> tuple[str, str]:
    """Validate and save; returns (storage path, content type)."""
    if upload.size > settings.IMAGE_MAX_BYTES:
        _fail("Fayl hajmi 5 MB dan oshmasligi kerak.")
    data = upload.read()
    folder = f"receipts/{shop_id}/{uuid.uuid4().hex}"
    if data[:5] == b"%PDF-":
        return default_storage.save(f"{folder}.pdf", ContentFile(data)), "application/pdf"
    try:
        with Image.open(io.BytesIO(data)) as probe:
            probe.verify()
        image = Image.open(io.BytesIO(data))
        if image.format not in IMAGE_FORMATS:
            _fail("Chek rasmi (JPEG, PNG, WebP) yoki PDF yuklang.")
        if max(image.size) > settings.IMAGE_MAX_SIDE:
            _fail(f"Rasm o'lchami {settings.IMAGE_MAX_SIDE}px dan oshmasligi kerak.")
        image = ImageOps.exif_transpose(image).convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, SyntaxError):
        _fail("Chek rasmi (JPEG, PNG, WebP) yoki PDF yuklang.")
    image.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, format="WEBP", quality=85)
    return default_storage.save(f"{folder}.webp", ContentFile(buffer.getvalue())), "image/webp"


def delete_receipt(path: str) -> None:
    if path:
        default_storage.delete(path)
