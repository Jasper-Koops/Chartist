from celery import shared_task

from scraper.nightly import run_nightly_update


@shared_task
def import_and_analyze() -> None:
    """
    Import votes, then run the analysis once the import has succeeded.

    If the import fails, the analysis does not run.
    """
    run_nightly_update()
