"""The cache of the public API's answers."""

from typing import Any, NoReturn

from django.conf import settings
from django.http import HttpRequest, HttpResponseBase
from django.template.response import SimpleTemplateResponse
from django.utils.cache import patch_cache_control
from django.views.decorators.cache import cache_page
from rest_framework.request import Request
from rest_framework.views import APIView

from api.errors import TooManyRequestsException


def _keep_out_of_other_caches(response: HttpResponseBase) -> None:
    # Only the server itself keeps answers. A shared cache could mix up the
    # JSON and the web page that the same URL gives, and a browser would add
    # its own delay to ours.
    patch_cache_control(response, private=True, max_age=0)


class CachedAPIView(APIView):
    """
    Keeps successful answers for settings.API_CACHE_SECONDS, so new data
    shows up at most that much later. Put it first in the base classes.
    """

    def dispatch(
        self, request: HttpRequest, *args: Any, **kwargs: Any
    ) -> HttpResponseBase:
        cached = cache_page(settings.API_CACHE_SECONDS, cache="api")
        response: HttpResponseBase = cached(super().dispatch)(
            request, *args, **kwargs
        )
        # After rendering, because that is when the answer is stored: an
        # answer already marked private would not be.
        if isinstance(response, SimpleTemplateResponse):
            response.add_post_render_callback(_keep_out_of_other_caches)
        else:
            _keep_out_of_other_caches(response)
        return response

    def throttled(self, request: Request, wait: float | None) -> NoReturn:
        raise TooManyRequestsException(wait)
