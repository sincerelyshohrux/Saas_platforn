from django.contrib.postgres.operations import TrigramExtension
from django.db import migrations


class Migration(migrations.Migration):
    """pg_trgm powers fast ILIKE '%term%' search on product/customer names and codes."""

    dependencies: list = []

    operations = [TrigramExtension()]
