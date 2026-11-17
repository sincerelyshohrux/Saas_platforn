"""One-off: move receipts and import files out of the public MEDIA_ROOT into PRIVATE_MEDIA_ROOT.

Stored names (e.g. "receipts/<shop>/<uuid>.webp") stay the same, so database rows need no change.
Safe to run twice: files already moved are skipped.
"""

import shutil
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

PRIVATE_FOLDERS = ("receipts", "imports")


class Command(BaseCommand):
    help = "Move receipts/ and imports/ from MEDIA_ROOT to PRIVATE_MEDIA_ROOT."

    def handle(self, *args, **options):
        public, private = Path(settings.MEDIA_ROOT), Path(settings.PRIVATE_MEDIA_ROOT)
        moved = skipped = 0
        for folder in PRIVATE_FOLDERS:
            source = public / folder
            if not source.is_dir():
                continue
            for path in sorted(p for p in source.rglob("*") if p.is_file()):
                target = private / path.relative_to(public)
                if target.exists():
                    skipped += 1
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(path), str(target))
                moved += 1
            shutil.rmtree(source, ignore_errors=True)
        self.stdout.write(self.style.SUCCESS(f"moved {moved}, already there {skipped}"))
