import signal
from types import FrameType
from typing import Any

import sentry_sdk
from django.core.management.base import BaseCommand

from scraper.nightly import run_nightly_update


def stop(signum: int, frame: FrameType | None) -> None:
    """
    Turn a request to stop into an exception, so the run is recorded as
    failed. SystemExit, because the import continues after most exceptions.
    """
    raise SystemExit("The nightly update was stopped (time limit or shutdown)")


class Command(BaseCommand):
    help = (
        "Import the data, then run the analysis. Meant for the nightly "
        "schedule (cron or a scheduled job); reported to Sentry as a cron "
        "monitor."
    )

    def handle(self, *args: Any, **options: Any) -> None:
        previous = signal.signal(signal.SIGTERM, stop)
        try:
            run_nightly_update(stdout=self.stdout)
        finally:
            signal.signal(signal.SIGTERM, previous)
            # The process ends right after this; by default Sentry gets only
            # 2 seconds to send what is queued (the import's logs and the
            # final check-in, which reports a failure too).
            sentry_sdk.flush(timeout=30)
        self.stdout.write(self.style.SUCCESS("Nightly update completed"))
