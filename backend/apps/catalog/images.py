"""Product images: validated with Pillow, re-encoded to WebP (EXIF/metadata dropped), two sizes."""

import io
import uuid

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from PIL import Image, ImageOps, UnidentifiedImageError
from rest_framework.exceptions import ValidationError

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
SIZES = {"image": 768, "thumbnail": 256}

# Refuse decompression bombs early (a 6000×6000 image is the documented maximum).
Image.MAX_IMAGE_PIXELS = 6000 * 6000 + 1


def _fail(message: str):
    raise ValidationError({"image": [message]})


def process_image(upload) -> dict[str, bytes]:
    if upload.size > settings.IMAGE_MAX_BYTES:
        _fail("Rasm hajmi 5 MB dan oshmasligi kerak.")
    data = upload.read()
    try:
        with Image.open(io.BytesIO(data)) as probe:
            probe.verify()
        image = Image.open(io.BytesIO(data))
        if image.format not in ALLOWED_FORMATS:
            _fail("Faqat JPEG, PNG yoki WebP rasm yuklang.")
        if max(image.size) > settings.IMAGE_MAX_SIDE:
            _fail(f"Rasm o'lchami {settings.IMAGE_MAX_SIDE}px dan oshmasligi kerak.")
        image = ImageOps.exif_transpose(image)
        image = image.convert("RGBA" if image.mode in ("RGBA", "LA", "P") else "RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, SyntaxError):
        _fail("Rasm faylini o'qib bo'lmadi.")

    outputs: dict[str, bytes] = {}
    for key, side in SIZES.items():
        copy = image.copy()
        copy.thumbnail((side, side), Image.Resampling.LANCZOS)
        buffer = io.BytesIO()
        copy.save(buffer, format="WEBP", quality=82, method=4)  # no exif= → metadata is not written
        outputs[key] = buffer.getvalue()
    return outputs


def save_product_images(product, upload) -> None:
    outputs = process_image(upload)
    token = uuid.uuid4().hex[:12]
    old = [product.image, product.thumbnail]
    for key, content in outputs.items():
        path = default_storage.save(
            f"products/{product.shop_id}/{product.id}/{token}-{SIZES[key]}.webp", ContentFile(content)
        )
        setattr(product, key, path)
    product.save(update_fields=["image", "thumbnail", "updated_at"])
    delete_files(old)


def delete_files(paths) -> None:
    for path in paths:
        if path:
            default_storage.delete(path)


def image_url(path: str, request=None) -> str | None:
    if not path:
        return None
    url = default_storage.url(path)
    return request.build_absolute_uri(url) if request is not None and url.startswith("/") else url
