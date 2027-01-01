from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import APIException, Throttled


class NoAnalysisFoundException(APIException):
    status_code = 404
    default_detail = "No PCA analysis has been run yet."
    default_code = "no_analysis_found"


class TooManyRequestsException(Throttled):
    """With our own texts: REST framework's Dutch ones are poor."""

    default_detail = _("Too many requests.")
    # The type stubs say str, but REST framework uses lazy texts here too.
    extra_detail_singular = _("Try again in {wait} second.")  # type: ignore[assignment]
    extra_detail_plural = _("Try again in {wait} seconds.")  # type: ignore[assignment]
