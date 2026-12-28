import os
import signal
from io import StringIO
from unittest import mock

from celery.schedules import crontab
from django.conf import settings
from django.core.management import call_command
from django.test import TestCase

from scraper import nightly
from scraper.models import ImportRun, ImportRunStatus
from scraper.utils import VoteImportResult


class TestNightlyUpdate(TestCase):
    def setUp(self) -> None:
        api_patcher = mock.patch.object(nightly, "ParliamentApi")
        self.api = api_patcher.start().return_value
        self.addCleanup(api_patcher.stop)
        self.api.import_votes.return_value = VoteImportResult()

        analysis_patcher = mock.patch.object(nightly, "run_full_analysis")
        self.analysis = analysis_patcher.start()
        self.addCleanup(analysis_patcher.stop)

        monitor_patcher = mock.patch("sentry_sdk.monitor")
        self.monitor = monitor_patcher.start()
        self.addCleanup(monitor_patcher.stop)

    def test_imports_then_analyses(self) -> None:
        order = mock.Mock()

        def import_votes(**_: object) -> VoteImportResult:
            order.imported()
            return VoteImportResult()

        self.api.import_votes.side_effect = import_votes
        self.analysis.side_effect = lambda **_: order.analysed()
        nightly.run_nightly_update()
        self.assertEqual(
            [mock.call.imported(), mock.call.analysed()], order.mock_calls
        )
        self.analysis.assert_called_once_with(n_components=3, stdout=None)

    def test_does_not_analyse_when_import_fails(self) -> None:
        self.api.import_votes.side_effect = RuntimeError("boom")
        with self.assertRaises(RuntimeError):
            nightly.run_nightly_update()
        self.analysis.assert_not_called()

    def test_analysis_failure_is_passed_on(self) -> None:
        self.analysis.side_effect = RuntimeError("analysis failed")
        with self.assertRaises(RuntimeError):
            nightly.run_nightly_update()

    def test_runs_inside_the_sentry_monitor(self) -> None:
        nightly.run_nightly_update()
        self.monitor.assert_called_once_with(
            monitor_slug=nightly.MONITOR_SLUG,
            monitor_config=nightly.monitor_config(),
        )
        self.monitor.return_value.__enter__.assert_called_once()

    def test_command_runs_the_update(self) -> None:
        out = StringIO()
        call_command("nightly_update", stdout=out)
        self.api.import_votes.assert_called_once()
        self.analysis.assert_called_once()
        self.assertIn("Nightly update completed", out.getvalue())

    def test_stopped_command_is_recorded_as_failed(self) -> None:
        def time_limit(**_: object) -> None:
            os.kill(os.getpid(), signal.SIGTERM)

        self.api.import_votes.side_effect = time_limit
        before = signal.getsignal(signal.SIGTERM)
        with self.assertRaises(SystemExit):
            call_command("nightly_update", stdout=StringIO())
        run = ImportRun.objects.get()
        self.assertEqual(ImportRunStatus.FAILED, run.status)
        self.assertIn("stopped", run.error)
        self.assertIsNotNone(run.finished_at)
        self.analysis.assert_not_called()
        self.assertEqual(before, signal.getsignal(signal.SIGTERM))


class TestSchedule(TestCase):
    def test_monitor_and_celery_share_the_schedule(self) -> None:
        config = nightly.monitor_config()
        self.assertEqual(
            settings.NIGHTLY_UPDATE_CRON, config["schedule"]["value"]
        )
        self.assertEqual(settings.TIME_ZONE, config["timezone"])
        beat = settings.CELERY_BEAT_SCHEDULE["import_and_analyze"]["schedule"]
        self.assertEqual(
            crontab.from_string(settings.NIGHTLY_UPDATE_CRON), beat
        )
