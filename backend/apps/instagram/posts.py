"""Scheduled Reels: upload → owner approves → published at its time by a Celery task.

Rules: 1 post per Tashkent day, explicit approval for every post, an AI-voiced post carries the AI label.
Meta fetches the video from a signed, time-limited link (the files stay in private storage).
"""

import io
import uuid
from datetime import timedelta
from urllib.parse import urlsplit

from django.conf import settings
from django.core import signing
from django.core.files.base import ContentFile
from django.db import transaction
from django.urls import reverse
from django.utils import timezone
from PIL import Image, ImageOps, UnidentifiedImageError
from rest_framework.exceptions import ValidationError

from apps.analytics.pipeline import tashkent_date
from apps.audit.services import record
from apps.core.errors import BusinessError
from apps.core.storage import private_storage

from . import graph
from .models import SLOT_STATUSES, PostStatus, ScheduledPost

SIGN_SALT = "instagram-media"
LINK_MAX_AGE = 6 * 3600
CONTAINER_TIMEOUT = timedelta(hours=1)
COVER_MAX_BYTES = 8 * 1024 * 1024


def _fail(field: str, message: str):
    raise ValidationError({field: [message]})


def store_video(post_id, upload) -> tuple[str, int]:
    if upload.size > settings.INSTAGRAM_VIDEO_MAX_BYTES:
        _fail("video", f"Video {settings.INSTAGRAM_VIDEO_MAX_BYTES // (1024 * 1024)} MB dan oshmasin.")
    head = upload.read(12)
    upload.seek(0)
    if head[4:8] != b"ftyp":  # MP4 / MOV container
        _fail("video", "MP4 yoki MOV video yuklang.")
    path = private_storage.save(f"instagram/{post_id}/{uuid.uuid4().hex}.mp4", upload)
    return path, upload.size


def store_cover(post_id, upload) -> str:
    """Any common image → JPEG (what Instagram expects for a cover), metadata dropped."""
    if upload.size > COVER_MAX_BYTES:
        _fail("cover", "Muqova 8 MB dan oshmasin.")
    data = upload.read()
    try:
        with Image.open(io.BytesIO(data)) as probe:
            probe.verify()
        image = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, SyntaxError):
        _fail("cover", "Muqova uchun JPEG yoki PNG rasm yuklang.")
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=90)
    return private_storage.save(f"instagram/{post_id}/{uuid.uuid4().hex}.jpg", ContentFile(buffer.getvalue()))


def _delete_files(post: ScheduledPost) -> None:
    for path in (post.video, post.cover):
        if path:
            private_storage.delete(path)


def _check_time(publish_at) -> None:
    if publish_at <= timezone.now() + timedelta(minutes=5):
        _fail("publish_at", "Joylash vaqti kamida 5 daqiqa keyin bo'lsin.")


def create(data: dict, video, cover, actor, request=None) -> ScheduledPost:
    _check_time(data["publish_at"])
    post_id = uuid.uuid4()
    video_path, size = store_video(post_id, video)
    cover_path = store_cover(post_id, cover) if cover else ""
    post = ScheduledPost.objects.create(
        **data, video=video_path, video_size=size, cover=cover_path, created_by=actor
    )
    record("instagram.post_created", user=actor, obj=post, new={"title": post.title}, request=request)
    return post


def _locked(post: ScheduledPost) -> ScheduledPost:
    return ScheduledPost.objects.select_for_update().get(pk=post.pk)


@transaction.atomic
def update(post: ScheduledPost, data: dict, actor, request=None) -> ScheduledPost:
    post = _locked(post)
    if post.status != PostStatus.DRAFT:
        raise BusinessError("post_not_draft", "Faqat qoralamani o'zgartirish mumkin.", status_code=409)
    if "publish_at" in data:
        _check_time(data["publish_at"])
    for field, value in data.items():
        setattr(post, field, value)
    post.save()
    record("instagram.post_updated", user=actor, obj=post, new=data, request=request)
    return post


@transaction.atomic
def approve(post: ScheduledPost, actor, request=None) -> ScheduledPost:
    post = _locked(post)
    if post.status != PostStatus.DRAFT:
        raise BusinessError("post_not_draft", "Faqat qoralamani tasdiqlash mumkin.", status_code=409)
    if not graph.is_configured():
        raise BusinessError(
            "instagram_not_configured", "Instagram hali ulanmagan (docs/INSTAGRAM.md).", status_code=409
        )
    if not site_origin():
        raise BusinessError(
            "public_url_missing",
            "PUBLIC_SITE_URL sozlanmagan: Instagram videoni yuklab ololmaydi.",
            status_code=409,
        )
    _check_time(post.publish_at)
    day = tashkent_date(post.publish_at)
    taken = [
        other
        for other in ScheduledPost.objects.filter(status__in=SLOT_STATUSES).exclude(pk=post.pk)
        if tashkent_date(other.publish_at) == day
    ]
    if taken:
        raise BusinessError(
            "one_post_per_day", f"{day:%d.%m} kuni allaqachon post bor: kuniga 1 ta post.", status_code=409
        )
    post.status = PostStatus.APPROVED
    post.approved_by = actor
    post.approved_at = timezone.now()
    post.save(update_fields=["status", "approved_by", "approved_at", "updated_at"])
    record(
        "instagram.post_approved",
        user=actor,
        obj=post,
        new={"publish_at": post.publish_at, "ai_generated": post.ai_generated},
        request=request,
    )
    return post


@transaction.atomic
def cancel(post: ScheduledPost, actor, request=None) -> ScheduledPost:
    post = _locked(post)
    if post.status not in (PostStatus.DRAFT, PostStatus.APPROVED):
        raise BusinessError(
            "post_locked", "Joylanayotgan yoki joylangan postni bekor qilib bo'lmaydi.", status_code=409
        )
    post.status = PostStatus.CANCELLED
    post.save(update_fields=["status", "updated_at"])
    record("instagram.post_cancelled", user=actor, obj=post, request=request)
    return post


def delete(post: ScheduledPost, actor, request=None) -> None:
    if post.status not in (PostStatus.DRAFT, PostStatus.CANCELLED, PostStatus.FAILED):
        raise BusinessError("post_locked", "Avval postni bekor qiling.", status_code=409)
    record("instagram.post_deleted", user=actor, obj=post, old={"title": post.title}, request=request)
    _delete_files(post)
    post.delete()


# ---------------------------------------------------------------- signed links for Meta's fetcher


def media_token(post: ScheduledPost, kind: str) -> str:
    return signing.dumps({"p": str(post.pk), "k": kind}, salt=SIGN_SALT)


def read_token(token: str) -> tuple[str, str] | None:
    try:
        data = signing.loads(token, salt=SIGN_SALT, max_age=LINK_MAX_AGE)
    except signing.BadSignature:
        return None
    return data.get("p"), data.get("k")


def site_origin() -> str:
    """Public origin of this deployment: PUBLIC_SITE_URL, else the Mini App URL's origin."""
    site = settings.PUBLIC_SITE_URL
    if not site:
        parts = urlsplit(settings.TELEGRAM_MINIAPP_URL)
        site = f"{parts.scheme}://{parts.netloc}" if parts.netloc else ""
    return site.rstrip("/")


def media_url(post: ScheduledPost, kind: str) -> str:
    return site_origin() + reverse("instagram-media", args=[media_token(post, kind)])


# ---------------------------------------------------------------- publishing (Celery)


def _finish(post: ScheduledPost, status: str, error: str = "") -> None:
    from .notify import post_result

    post.status = status
    post.error = error[:300]
    if status == PostStatus.PUBLISHED:
        post.published_at = timezone.now()
    post.save(update_fields=["status", "error", "published_at", "media_id", "permalink", "updated_at"])
    post_result(post)


def _due_ids(now) -> list:
    return list(
        ScheduledPost.objects.filter(status=PostStatus.APPROVED, publish_at__lte=now).values_list(
            "pk", flat=True
        )
    )


def start_due(now=None) -> int:
    """Approved posts whose time has come: create the Reels container (Meta downloads the video)."""
    now = now or timezone.now()
    started = 0
    for pk in _due_ids(now):
        with transaction.atomic():
            # Claim it: a parallel run (or a cancel in between) leaves nothing to pick up here.
            post = (
                ScheduledPost.objects.select_for_update(skip_locked=True)
                .filter(pk=pk, status=PostStatus.APPROVED)
                .first()
            )
            if post is None:
                continue
            post.status = PostStatus.PUBLISHING
            post.started_at = now
            post.save(update_fields=["status", "started_at", "updated_at"])
        payload = {
            "media_type": "REELS",
            "video_url": media_url(post, "video"),
            "caption": post.caption,
            "share_to_feed": True,
            "is_ai_generated": post.ai_generated,
        }
        if post.cover:
            payload["cover_url"] = media_url(post, "cover")
        try:
            post.container_id = str(graph.create_container(payload)["id"])
        except (graph.InstagramError, KeyError) as exc:
            _finish(post, PostStatus.FAILED, f"container: {getattr(exc, 'message', exc)}")
            continue
        post.save(update_fields=["container_id", "updated_at"])
        started += 1
    return started


def finish_ready(now=None) -> int:
    """Containers Meta has processed → publish; failed or stuck ones → failed."""
    now = now or timezone.now()
    done = 0
    for post in ScheduledPost.objects.filter(status=PostStatus.PUBLISHING).exclude(container_id=""):
        try:
            state = graph.container_status(post.container_id).get("status_code", "")
            if state == "FINISHED":
                post.media_id = str(graph.publish_container(post.container_id)["id"])
                try:  # already live: a missing link must not turn it into "failed"
                    post.permalink = str(graph.media_permalink(post.media_id).get("permalink", ""))[:200]
                except graph.InstagramError:
                    post.permalink = ""
                _finish(post, PostStatus.PUBLISHED)
                done += 1
            elif state in ("ERROR", "EXPIRED"):
                _finish(post, PostStatus.FAILED, f"Instagram videoni qabul qilmadi ({state}).")
            elif post.started_at and now - post.started_at > CONTAINER_TIMEOUT:
                _finish(post, PostStatus.FAILED, "Instagram 1 soatda videoni tayyorlamadi.")
        except (graph.InstagramError, KeyError) as exc:
            _finish(post, PostStatus.FAILED, f"publish: {getattr(exc, 'message', exc)}")
    return done
