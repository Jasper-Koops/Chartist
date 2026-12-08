from unittest import mock

from django.test import SimpleTestCase

from scraper import tasks


class TestTasks(SimpleTestCase):
    def test_task_runs_the_nightly_update(self) -> None:
        with mock.patch.object(tasks, "run_nightly_update") as update:
            tasks.import_and_analyze()
        update.assert_called_once_with()
