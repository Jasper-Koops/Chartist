from typing import Any

import sentry_sdk
from django.core.management.base import BaseCommand

from scraper.nightly import run_nightly_update


class Command(BaseCommand):
    help = (
        "Import the data, then run the analysis. Meant for the nightly "
        "schedule (cron or a scheduled job); reported to Sentry as a cron "
        "monitor."
    )

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            run_nightly_update(stdout=self.stdout)
        finally:
            # The process ends right after this; by default Sentry gets only
            # 2 seconds to send what is queued (the import's logs and the
            # final check-in, which reports a failure too).
            sentry_sdk.flush(timeout=30)
        self.stdout.write(self.style.SUCCESS("Nightly update completed"))
