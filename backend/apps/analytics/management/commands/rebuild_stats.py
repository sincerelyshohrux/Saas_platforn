from datetime import date

from django.core.management.base import BaseCommand

from apps.analytics.pipeline import rebuild


class Command(BaseCommand):
    help = "Recompute daily statistics from orders and returns (backfill). Idempotent."

    def add_arguments(self, parser):
        parser.add_argument("--shop", action="append", help="Shop id (repeatable). Default: all shops.")
        parser.add_argument("--from", dest="date_from", type=date.fromisoformat)
        parser.add_argument("--to", dest="date_to", type=date.fromisoformat)

    def handle(self, *args, **options):
        count = rebuild(options["shop"], options["date_from"], options["date_to"])
        self.stdout.write(self.style.SUCCESS(f"Recomputed {count} shop-days."))
