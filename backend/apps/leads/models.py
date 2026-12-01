"""Trial requests ("leads") from the public landing page.

Anyone can leave a name, phone and business type; the platform owner gets a Telegram alert and works
the lead in the owner panel: new → contacted → won (became a shop) or lost.
"""

from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


class LeadStatus(models.TextChoices):
    NEW = "new", "Yangi"
    CONTACTED = "contacted", "Gaplashildi"
    WON = "won", "Mijoz bo'ldi"
    LOST = "lost", "Rad etildi"


OPEN_STATUSES = (LeadStatus.NEW, LeadStatus.CONTACTED)


class LeadSource(models.TextChoices):
    SITE = "site", "Sayt"
    INSTAGRAM = "instagram", "Instagram"
    TELEGRAM = "telegram", "Telegram"
    OTHER = "other", "Boshqa"


class BusinessType(models.TextChoices):
    TRADE = "trade", "Savdo, ulgurji"
    CAFE = "cafe", "Kafe, restoran"
    SALON = "salon", "Salon"
    CLINIC = "clinic", "Klinika"
    OTHER = "other", "Boshqa"


class Lead(TimeStampedModel):
    name = models.CharField(max_length=120)
    # E.164 +998XXXXXXXXX. Empty only for Instagram leads: a keyword comment gives a username, not a phone.
    phone = models.CharField(max_length=16, blank=True, db_index=True)
    instagram_username = models.CharField(max_length=64, blank=True)
    business_type = models.CharField(max_length=16, choices=BusinessType.choices)
    business_name = models.CharField(max_length=120, blank=True)
    message = models.CharField(max_length=500, blank=True)
    source = models.CharField(max_length=16, choices=LeadSource.choices, default=LeadSource.SITE)
    language = models.CharField(max_length=2, default="uz")
    status = models.CharField(max_length=16, choices=LeadStatus.choices, default=LeadStatus.NEW)
    note = models.CharField(max_length=500, blank=True)  # owner's own note, never shown publicly
    contacted_at = models.DateTimeField(null=True, blank=True)
    handled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        indexes = [models.Index(fields=["status", "-created_at"], name="lead_status_created")]

    def __str__(self) -> str:
        return f"{self.name} {self.phone or '@' + self.instagram_username}"
