"""Instagram automation for the platform's own account (@karvon_tech), through Meta's official API.

A comment with a keyword ("BOT", "CRM"...) under a post becomes a lead, the commenter gets one private
reply (Direct) with the trial form link, and the comment gets a short public answer.
"""

from django.db import models

from apps.core.models import TimeStampedModel


class InstagramToken(models.Model):
    """Singleton (pk=1): the long-lived access token, refreshed by a weekly task (it lives 60 days).
    Empty → the INSTAGRAM_ACCESS_TOKEN setting is used."""

    access_token = models.TextField(blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    refreshed_at = models.DateTimeField(null=True, blank=True)

    def __str__(self) -> str:
        return f"instagram token (expires {self.expires_at})"


class InstagramComment(TimeStampedModel):
    """One keyword comment, stored once: Meta retries webhooks, the unique id makes handling idempotent."""

    comment_id = models.CharField(max_length=64, unique=True)
    media_id = models.CharField(max_length=64, blank=True)
    from_id = models.CharField(max_length=64)
    username = models.CharField(max_length=64)
    text = models.CharField(max_length=500)
    keyword = models.CharField(max_length=32)
    lead = models.ForeignKey("leads.Lead", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    dm_sent = models.BooleanField(default=False)
    replied = models.BooleanField(default=False)
    error = models.CharField(max_length=300, blank=True)

    class Meta:
        indexes = [models.Index(fields=["username", "-created_at"], name="igc_username_created")]

    def __str__(self) -> str:
        return f"@{self.username}: {self.text[:40]}"


class InstagramSnapshot(models.Model):
    """Account numbers once a week, so the weekly report can show the change."""

    date = models.DateField(unique=True)
    followers = models.PositiveIntegerField()
    media_count = models.PositiveIntegerField()

    def __str__(self) -> str:
        return f"{self.date}: {self.followers} followers"


class PostStatus(models.TextChoices):
    DRAFT = "draft", "Qoralama"
    APPROVED = "approved", "Tasdiqlangan"
    PUBLISHING = "publishing", "Joylanmoqda"
    PUBLISHED = "published", "Joylandi"
    FAILED = "failed", "Xato"
    CANCELLED = "cancelled", "Bekor qilindi"


# Posts that take the day's one slot (1 post per day on @karvon_tech).
SLOT_STATUSES = (PostStatus.APPROVED, PostStatus.PUBLISHING, PostStatus.PUBLISHED)


class ScheduledPost(TimeStampedModel):
    """A Reel waiting for its time. Nothing is published without the owner's explicit approval."""

    title = models.CharField(max_length=120)
    caption = models.TextField(max_length=2200)
    ai_generated = models.BooleanField(default=True)  # → Instagram's "AI info" label
    publish_at = models.DateTimeField()
    video = models.CharField(max_length=255)  # private storage path, reachable only by a signed link
    video_size = models.PositiveBigIntegerField(default=0)
    cover = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=16, choices=PostStatus.choices, default=PostStatus.DRAFT)
    container_id = models.CharField(max_length=64, blank=True)
    media_id = models.CharField(max_length=64, blank=True)
    permalink = models.URLField(blank=True)
    error = models.CharField(max_length=300, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(
        "accounts.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    created_by = models.ForeignKey(
        "accounts.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        indexes = [models.Index(fields=["status", "publish_at"], name="igpost_status_publish")]

    def __str__(self) -> str:
        return f"{self.title} ({self.status})"
