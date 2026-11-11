from django.conf import settings
from django.db import models

from apps.core.ids import uuid7


class AgentLocation(models.Model):
    """GPS point of a field user. High volume: PostgreSQL RANGE-partitioned by month on `recorded_at`.

    The partitioned table is created by raw SQL in the migration (state and database are separated, so
    Django still treats the model as managed — test flushes truncate it). Partitions are maintained by
    apps.agents.partitions (2 months ahead, 90-day retention).
    """

    pk = models.CompositePrimaryKey("id", "recorded_at")
    id = models.UUIDField(default=uuid7, editable=False)
    recorded_at = models.DateTimeField()
    shop = models.ForeignKey("shops.Shop", on_delete=models.DO_NOTHING, related_name="+")
    agent = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.DO_NOTHING, related_name="+")
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    accuracy = models.PositiveIntegerField()  # metres

    class Meta:
        db_table = "agents_agentlocation"

    def __str__(self) -> str:
        return f"{self.agent_id} {self.recorded_at:%Y-%m-%d %H:%M}"


class AgentLastLocation(models.Model):
    """Latest point per agent (one row each) so the live map never scans the big table."""

    agent = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, primary_key=True, related_name="last_location"
    )
    shop = models.ForeignKey("shops.Shop", on_delete=models.CASCADE, related_name="+")
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    accuracy = models.PositiveIntegerField()
    recorded_at = models.DateTimeField()

    class Meta:
        indexes = [models.Index(fields=["shop", "recorded_at"], name="agentlast_shop_time_idx")]

    def __str__(self) -> str:
        return f"{self.agent_id} @ {self.recorded_at:%H:%M}"
