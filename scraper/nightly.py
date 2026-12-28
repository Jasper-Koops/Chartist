"""
The nightly update: import the data, then run the analysis.

Reported to Sentry as a cron monitor, so a failed or missed run raises an
alert. Without a Sentry DSN (e.g. locally) the monitor does nothing.
"""

from typing import TYPE_CHECKING, TextIO

import sentry_sdk
from django.conf import settings
from django.core.management.base import OutputWrapper

from analyzer.analysis import run_full_analysis
from scraper.utils import ParliamentApi, run_import

if TYPE_CHECKING:
    from sentry_sdk._types import MonitorConfig

MONITOR_SLUG = "chartist-nightly-update"


def monitor_config() -> "MonitorConfig":
    """
    The monitor as Sentry should know it. Sent with every check-in, so Sentry
    creates the monitor on the first run and follows schedule changes.
    """
    return {
        "schedule": {"type": "crontab", "value": settings.NIGHTLY_UPDATE_CRON},
        "timezone": settings.TIME_ZONE,
        # Minutes the run may start late before Sentry reports it as missed.
        "checkin_margin": 30,
        # Minutes the run may take; a full sync takes about 3. Just over the
        # 30 minutes after which the job is stopped (.do/nightly-job.yaml),
        # because a stopped run cannot report its own failure.
        "max_runtime": 35,
        # Alert on the first failure, and resolve after one good run.
        "failure_issue_threshold": 1,
        "recovery_threshold": 1,
    }


def run_nightly_update(stdout: TextIO | OutputWrapper | None = None) -> None:
    """
    Import, then analyse. The analysis is skipped when the import fails, and
    the exception is passed on so the caller (and Sentry) sees the failure.
    """
    with sentry_sdk.monitor(
        monitor_slug=MONITOR_SLUG, monitor_config=monitor_config()
    ):
        run_import(ParliamentApi())
        run_full_analysis(n_components=3, stdout=stdout)
