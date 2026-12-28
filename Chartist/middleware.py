"""Middleware that is only used on the server (see settings.MIDDLEWARE)."""

import base64
import binascii
from collections.abc import Callable

from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.utils.crypto import constant_time_compare

GetResponse = Callable[[HttpRequest], HttpResponse]


class HealthCheckMiddleware:
    """
    Answer the host's health check before anything else. It calls the
    container directly over HTTP, so the host name check and the redirect to
    HTTPS would fail it.
    """

    def __init__(self, get_response: GetResponse) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        if request.path == "/healthz":
            return HttpResponse("ok", content_type="text/plain")
        return self.get_response(request)


class SitePasswordMiddleware:
    """Ask every visitor for SITE_PASSWORD, when it is set (before launch)."""

    def __init__(self, get_response: GetResponse) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        if not settings.SITE_PASSWORD:
            return self.get_response(request)
        # Taken out of the request: the API would read it as the login of a
        # Django user and refuse it.
        header = request.META.pop("HTTP_AUTHORIZATION", "")
        if not self.is_valid(header):
            return HttpResponse(
                "Password required",
                status=401,
                content_type="text/plain",
                headers={"WWW-Authenticate": 'Basic realm="Kamerkaart"'},
            )
        response = self.get_response(request)
        # No shared cache may hand a page to someone without the password.
        response.headers["Cache-Control"] = "private, no-store"
        return response

    @staticmethod
    def is_valid(header: str) -> bool:
        scheme, _, encoded = header.partition(" ")
        if scheme.lower() != "basic":
            return False
        try:
            credentials = base64.b64decode(encoded).decode()
        except (binascii.Error, UnicodeDecodeError):
            return False
        password = credentials.partition(":")[2]
        return constant_time_compare(password, settings.SITE_PASSWORD)
