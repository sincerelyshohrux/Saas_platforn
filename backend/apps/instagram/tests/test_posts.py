import io
from datetime import timedelta

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from rest_framework.exceptions import ValidationError

from apps.audit.models import AuditLog
from apps.core.errors import BusinessError
from apps.core.storage import private_storage
from apps.instagram import graph, notify, posts, tasks
from apps.instagram.models import InstagramToken, PostStatus, ScheduledPost
from apps.instagram.serializers import PostSerializer
from apps.shops.models import PlatformPricing

from .conftest import ACCOUNT
from .test_instagram import sent

pytestmark = pytest.mark.django_db

LIST = "/api/v1/admin/instagram/posts/"
MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64


def video(content=MP4, name="reel.mp4"):
    return SimpleUploadedFile(name, content, content_type="video/mp4")


def image(fmt="PNG", name="cover.png"):
    buffer = io.BytesIO()
    Image.new("RGB", (36, 64), "#0f766e").save(buffer, format=fmt)
    return SimpleUploadedFile(name, buffer.getvalue(), content_type=f"image/{fmt.lower()}")


def later(**delta):
    from django.utils import timezone

    return timezone.now() + timedelta(**(delta or {"days": 1}))


def make_post(actor=None, cover=True, **data):
    fields = {"title": "Bot kerakmi?", "caption": "Matn #karvon", "ai_generated": True, "publish_at": later()}
    fields.update(data)
    return posts.create(fields, video(), image() if cover else None, actor)


def at(post, **fields):
    ScheduledPost.objects.filter(pk=post.pk).update(**fields)
    post.refresh_from_db()
    return post


class TestUploads:
    def test_video_checks(self, settings):
        settings.INSTAGRAM_VIDEO_MAX_BYTES = 10
        with pytest.raises(ValidationError) as big:
            posts.store_video("p", video())
        assert "MB" in str(big.value.detail["video"][0])
        settings.INSTAGRAM_VIDEO_MAX_BYTES = 1024
        with pytest.raises(ValidationError) as bad:
            posts.store_video("p", video(b"GIF89a" + b"\x00" * 20))
        assert "MP4" in str(bad.value.detail["video"][0])
        path, size = posts.store_video("p", video())
        assert path.startswith("instagram/p/") and size == len(MP4) and private_storage.exists(path)

    def test_cover_becomes_jpeg(self, monkeypatch):
        path = posts.store_cover("p", image())
        with private_storage.open(path) as handle, Image.open(handle) as saved:
            assert saved.format == "JPEG" and saved.size == (36, 64)
        with pytest.raises(ValidationError):
            posts.store_cover("p", SimpleUploadedFile("x.png", b"not an image"))
        monkeypatch.setattr(posts, "COVER_MAX_BYTES", 10)
        with pytest.raises(ValidationError) as big:
            posts.store_cover("p", image())
        assert "8 MB" in str(big.value.detail["cover"][0])


class TestLifecycle:
    def test_create_and_audit(self, super_admin):
        post = make_post(super_admin)
        assert post.status == PostStatus.DRAFT and post.cover and post.video_size == len(MP4)
        assert post.created_by == super_admin and str(post) == "Bot kerakmi? (draft)"
        assert AuditLog.objects.filter(action="instagram.post_created").exists()
        assert make_post(cover=False).cover == ""

    def test_time_must_be_ahead(self):
        with pytest.raises(ValidationError) as soon:
            make_post(publish_at=later(minutes=2))
        assert "publish_at" in soon.value.detail
        assert not ScheduledPost.objects.exists()

    def test_update_only_draft(self, super_admin):
        post = make_post()
        post = posts.update(post, {"title": "Yangi", "publish_at": later(days=2)}, super_admin)
        assert post.title == "Yangi"
        with pytest.raises(ValidationError):
            posts.update(post, {"publish_at": later(minutes=1)}, super_admin)
        at(post, status=PostStatus.APPROVED)
        with pytest.raises(BusinessError) as locked:
            posts.update(post, {"title": "x"}, super_admin)
        assert locked.value.code == "post_not_draft"

    def test_approve_rules(self, configured, super_admin):
        post = make_post()
        approved = posts.approve(post, super_admin)
        assert approved.status == PostStatus.APPROVED and approved.approved_by == super_admin
        assert approved.approved_at is not None
        with pytest.raises(BusinessError) as again:
            posts.approve(approved, super_admin)
        assert again.value.code == "post_not_draft"

        same_day = make_post(publish_at=approved.publish_at + timedelta(minutes=30))
        with pytest.raises(BusinessError) as day:
            posts.approve(same_day, super_admin)
        assert day.value.code == "one_post_per_day" and day.value.status_code == 409
        # a cancelled post frees the day
        posts.cancel(approved, super_admin)
        assert posts.approve(same_day, super_admin).status == PostStatus.APPROVED

        late = at(make_post(publish_at=later(days=3)), publish_at=later(minutes=1))
        with pytest.raises(ValidationError):
            posts.approve(late, super_admin)

    def test_approve_needs_instagram(self, super_admin):
        with pytest.raises(BusinessError) as off:
            posts.approve(make_post(), super_admin)
        assert off.value.code == "instagram_not_configured"

    def test_approve_needs_public_url(self, configured, super_admin):
        configured.PUBLIC_SITE_URL = ""
        configured.TELEGRAM_MINIAPP_URL = ""
        with pytest.raises(BusinessError) as off:
            posts.approve(make_post(), super_admin)
        assert off.value.code == "public_url_missing"

    def test_cancel_and_delete(self, super_admin):
        post = make_post()
        files = [post.video, post.cover]
        at(post, status=PostStatus.PUBLISHED)
        with pytest.raises(BusinessError):
            posts.cancel(post, super_admin)
        with pytest.raises(BusinessError) as locked:
            posts.delete(post, super_admin)
        assert locked.value.code == "post_locked"
        at(post, status=PostStatus.APPROVED)
        post = posts.cancel(post, super_admin)
        assert post.status == PostStatus.CANCELLED
        posts.delete(post, super_admin)
        assert not ScheduledPost.objects.exists()
        assert not any(private_storage.exists(path) for path in files)
        assert AuditLog.objects.filter(action="instagram.post_deleted").exists()
        bare = make_post(cover=False)
        posts.delete(bare, super_admin)
        assert not ScheduledPost.objects.exists()


class TestSignedMedia:
    def test_origin(self, settings):
        assert posts.site_origin() == "https://karvon.test"
        settings.PUBLIC_SITE_URL = ""
        assert posts.site_origin() == "https://miniapp.test"
        settings.TELEGRAM_MINIAPP_URL = ""
        assert posts.site_origin() == ""

    def test_serves_files_by_token(self, api_client):
        post = make_post()
        url = posts.media_url(post, "video")
        assert url.startswith("https://karvon.test/api/v1/instagram/media/")
        response = api_client.get(url.removeprefix("https://karvon.test"))
        assert response.status_code == 200 and response["Content-Type"] == "video/mp4"
        assert b"".join(response.streaming_content) == MP4
        cover = api_client.get(posts.media_url(post, "cover").removeprefix("https://karvon.test"))
        assert cover.status_code == 200 and cover["Content-Type"] == "image/jpeg"

    def test_refuses_bad_links(self, api_client, monkeypatch):
        post = make_post(cover=False)
        base = "/api/v1/instagram/media/"
        assert api_client.get(base + "forged/").status_code == 404
        assert api_client.get(base + posts.media_token(post, "cover") + "/").status_code == 404
        assert api_client.get(base + posts.media_token(post, "script") + "/").status_code == 404
        token = posts.media_token(post, "video")
        private_storage.delete(post.video)
        assert api_client.get(base + token + "/").status_code == 404
        post.delete()
        assert api_client.get(base + token + "/").status_code == 404
        monkeypatch.setattr(posts, "LINK_MAX_AGE", -1)
        assert posts.read_token(posts.media_token(make_post(), "video")) is None


class TestPublishing:
    def approved(self, **fields):
        post = make_post(**fields)
        return at(post, status=PostStatus.APPROVED, publish_at=later(minutes=-1))

    def test_start_creates_container(self, configured, ig):
        post = self.approved()
        assert posts.start_due() == 1
        post.refresh_from_db()
        assert post.status == PostStatus.PUBLISHING and post.container_id == "ok" and post.started_at
        method, url, headers, body = ig[0]
        assert method == "POST" and url.endswith(f"/{ACCOUNT}/media")
        assert body["media_type"] == "REELS" and body["is_ai_generated"] is True and body["share_to_feed"]
        assert body["video_url"].startswith("https://karvon.test/api/v1/instagram/media/")
        assert body["cover_url"] and body["caption"] == "Matn #karvon"

    def test_start_without_cover_and_not_due(self, configured, ig):
        post = self.approved(cover=False, ai_generated=False)
        future = at(make_post(publish_at=later(days=4)), status=PostStatus.APPROVED)
        assert posts.start_due() == 1
        assert "cover_url" not in ig[0][3] and ig[0][3]["is_ai_generated"] is False
        future.refresh_from_db()
        assert future.status == PostStatus.APPROVED and post.pk != future.pk

    def test_start_skips_a_post_claimed_meanwhile(self, configured, ig, monkeypatch):
        post = self.approved()
        monkeypatch.setattr(posts, "_due_ids", lambda now: [post.pk])
        at(post, status=PostStatus.CANCELLED)
        assert posts.start_due() == 0 and ig == []

    def test_start_failure_alerts(self, configured, ig, owner, tg_outbox, django_capture_on_commit_callbacks):
        post = self.approved()
        ig.fail = {"/media": graph.InstagramError(400, "Invalid video")}
        with django_capture_on_commit_callbacks(execute=True):
            assert posts.start_due() == 0
        post.refresh_from_db()
        assert post.status == PostStatus.FAILED and post.error == "container: Invalid video"
        (alert,) = sent(tg_outbox)
        assert "joylab bo'lmadi" in alert["text"] and "Invalid video" in alert["text"]
        ig.fail = {}
        ig.replies = {"/media": {}}
        post2 = self.approved(publish_at=later(days=5))
        at(post2, publish_at=later(minutes=-1))
        assert posts.start_due() == 0
        post2.refresh_from_db()
        assert post2.status == PostStatus.FAILED and "id" in post2.error

    def publishing(self, **fields):
        post = make_post()
        fields = {
            "status": PostStatus.PUBLISHING,
            "container_id": "c-9",
            "started_at": later(minutes=-5),
            **fields,
        }
        return at(post, **fields)

    def test_finished_container_goes_live(
        self, configured, ig, owner, tg_outbox, django_capture_on_commit_callbacks
    ):
        post = self.publishing()
        ig.replies = {
            "/c-9?": {"status_code": "FINISHED"},
            "media_publish": {"id": "m-1"},
            "/m-1?": {"permalink": "https://www.instagram.com/reel/abc/"},
        }
        with django_capture_on_commit_callbacks(execute=True):
            assert posts.finish_ready() == 1
        post.refresh_from_db()
        assert post.status == PostStatus.PUBLISHED and post.media_id == "m-1" and post.published_at
        assert post.permalink == "https://www.instagram.com/reel/abc/"
        assert ig[1][3] == {"creation_id": "c-9"}
        (alert,) = sent(tg_outbox)
        assert "Instagram'ga joylandi" in alert["text"] and "reel/abc" in alert["text"]

    def test_live_even_without_permalink(self, configured, ig):
        post = self.publishing()
        ig.replies = {"/c-9?": {"status_code": "FINISHED"}, "media_publish": {"id": "m-2"}}
        ig.fail = {"/m-2?": graph.InstagramError(500, "boom")}
        assert posts.finish_ready() == 1
        post.refresh_from_db()
        assert post.status == PostStatus.PUBLISHED and post.permalink == ""

    @pytest.mark.parametrize("state", ["ERROR", "EXPIRED"])
    def test_rejected_container(self, configured, ig, state):
        post = self.publishing()
        ig.replies = {"/c-9?": {"status_code": state}}
        assert posts.finish_ready() == 0
        post.refresh_from_db()
        assert post.status == PostStatus.FAILED and state in post.error

    def test_waiting_then_timeout(self, configured, ig):
        post = self.publishing()
        ig.replies = {"/c-9?": {"status_code": "IN_PROGRESS"}}
        assert posts.finish_ready() == 0
        post.refresh_from_db()
        assert post.status == PostStatus.PUBLISHING
        at(post, started_at=later(hours=-2))
        posts.finish_ready()
        post.refresh_from_db()
        assert post.status == PostStatus.FAILED and "1 soat" in post.error

    def test_api_error_while_publishing(self, configured, ig):
        post = self.publishing()
        ig.fail = {"/c-9?": graph.InstagramError(190, "token expired")}
        posts.finish_ready()
        post.refresh_from_db()
        assert post.status == PostStatus.FAILED and post.error == "publish: token expired"

    def test_task(self, configured, ig):
        self.approved()
        assert tasks.publish_posts() == 1
        cache.add("ig:publish:lock", 1, 60)
        assert tasks.publish_posts() == 0
        cache.delete("ig:publish:lock")
        ig.replies = {"/ok?": {"status_code": "FINISHED"}, "media_publish": {"id": "m-3"}}
        assert tasks.publish_posts() == 1
        assert ScheduledPost.objects.get().status == PostStatus.PUBLISHED

    def test_task_off_without_instagram(self):
        assert tasks.publish_posts() == 0


class TestNotify:
    def test_texts(self):
        post = make_post(title="<Reel>")
        post.status = PostStatus.FAILED
        post.error = "a & b"
        text = notify.post_text(post, "ru")
        assert "Не удалось" in text and "&lt;Reel&gt;" in text and "Причина: a &amp; b" in text
        post.status = PostStatus.PUBLISHED
        assert "Posted to Instagram" in notify.post_text(post, "en")
        assert "Instagram'ga joylandi" in notify.post_text(post, "xx")

    def test_paused_bot_sends_nothing(self, owner):
        PlatformPricing.objects.update_or_create(pk=1, defaults={"telegram_bot_enabled": False})
        cache.clear()
        assert notify.post_result(make_post()) == 0


class TestAdminApi:
    def test_only_owner(self, auth_client, shop_admin, api_client):
        assert auth_client(shop_admin).get(LIST).status_code == 403
        assert api_client.get(LIST).status_code == 401

    def test_full_flow(self, configured, auth_client, super_admin):
        client = auth_client(super_admin)
        payload = {
            "title": "08 Bot kerakmi",
            "caption": "  Bot kerakmi? #karvon  ",
            "ai_generated": "true",
            "publish_at": later().isoformat(),
            "video": video(),
            "cover": image("JPEG", "cover.jpg"),
        }
        created = client.post(LIST, payload, format="multipart")
        assert created.status_code == 201, created.data
        body = created.data
        assert body["status"] == "draft" and body["caption"] == "Bot kerakmi? #karvon"
        assert body["video_url"].startswith("https://karvon.test/") and body["cover_url"]
        detail = f"{LIST}{body['id']}/"

        patched = client.patch(detail, {"caption": "Yangi matn"}, format="json")
        assert patched.status_code == 200 and patched.data["caption"] == "Yangi matn"
        approved = client.post(f"{detail}approve/")
        assert approved.status_code == 200 and approved.data["approved_by_name"]
        assert client.patch(detail, {"title": "x"}, format="json").status_code == 409
        assert client.delete(detail).status_code == 409
        assert client.post(f"{detail}cancel/").data["status"] == "cancelled"
        listed = client.get(LIST)
        assert listed.data["count"] == 1 and listed.data["results"][0]["id"] == body["id"]
        assert client.delete(detail).status_code == 204

    def test_validation(self, auth_client, super_admin):
        client = auth_client(super_admin)
        base = {"title": "t", "publish_at": later().isoformat(), "video": video()}
        blank = client.post(LIST, {**base, "caption": "   "}, format="multipart")
        assert blank.status_code == 400
        tags = " ".join(f"#t{i}" for i in range(31))
        too_many = client.post(LIST, {**base, "video": video(), "caption": tags}, format="multipart")
        assert too_many.status_code == 400 and "caption" in too_many.data["fields"]
        post = make_post()
        bad = client.patch(f"{LIST}{post.pk}/", {"caption": ""}, format="json")
        assert bad.status_code == 400

    def test_status(self, configured, auth_client, super_admin):
        client = auth_client(super_admin)
        data = client.get("/api/v1/admin/instagram/status/").data
        assert data["configured"] is True and data["account_id"] == ACCOUNT
        assert data["token_expires_at"] is None and data["video_max_bytes"] > 0
        InstagramToken.objects.create(pk=1, access_token="db", expires_at=later(days=50))
        assert client.get("/api/v1/admin/instagram/status/").data["token_expires_at"]

    def test_serializer_names(self, super_admin):
        post = make_post(cover=False)
        assert (
            PostSerializer(post).data["cover_url"] == ""
            and PostSerializer(post).data["approved_by_name"] == ""
        )
