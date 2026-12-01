from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.audit.services import record

from .models import OPEN_STATUSES, Lead, LeadStatus
from .notify import notify_owners

# A second request from the same phone within this window is the same person (double click, a retry
# after a slow network): it refreshes the open lead instead of creating a duplicate and a second alert.
DUPLICATE_WINDOW = timedelta(days=7)


@transaction.atomic
def submit(data: dict) -> tuple[Lead, bool]:
    """Public form → (lead, created)."""
    since = timezone.now() - DUPLICATE_WINDOW
    existing = (
        Lead.objects.select_for_update()
        .filter(phone=data["phone"], status__in=OPEN_STATUSES, created_at__gte=since)
        .order_by("-created_at")
        .first()
    )
    if existing is not None:
        changed = [
            field
            for field in ("name", "business_type", "business_name", "message")
            if data.get(field) and data[field] != getattr(existing, field)
        ]
        for field in changed:
            setattr(existing, field, data[field])
        existing.save(update_fields=[*changed, "updated_at"])
        return existing, False
    lead = Lead.objects.create(**data)
    notify_owners(lead)
    return lead, True


@transaction.atomic
def update(lead: Lead, data: dict, actor, request=None) -> Lead:
    """Owner moves the lead along (status) and keeps a private note."""
    lead = Lead.objects.select_for_update().get(pk=lead.pk)
    old = {"status": lead.status, "note": lead.note}
    for field in ("status", "note"):
        if field in data:
            setattr(lead, field, data[field])
    new = {"status": lead.status, "note": lead.note}
    if new == old:
        return lead
    if lead.status != LeadStatus.NEW and lead.contacted_at is None:
        lead.contacted_at = timezone.now()
    lead.handled_by = actor
    lead.save(update_fields=["status", "note", "contacted_at", "handled_by", "updated_at"])
    record("lead.updated", user=actor, obj=lead, old=old, new=new, request=request)
    return lead
