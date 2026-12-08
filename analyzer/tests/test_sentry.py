import json
from collections.abc import Callable
from typing import Any
from unittest import mock
from wsgiref.util import setup_testing_defaults

import sentry_sdk
from django.conf import settings
from django.test import TestCase, override_settings
from sentry_sdk.envelope import Envelope
from sentry_sdk.transport import Transport

from analyzer import views
from Chartist.wsgi import application

VISITOR_IP = "198.51.100.9"


def ignore_response(
    status: str, headers: list[tuple[str, str]], exc_info: Any = None
) -> Callable[[bytes], object]:
    """WSGI start_response that discards the response."""
    return lambda data: None


class CapturingTransport(Transport):
    """Keeps events in memory instead of sending them to Sentry."""

    events: list[dict[str, Any]] = []

    def capture_envelope(self, envelope: Envelope) -> None:
        for item in envelope.items:
            if item.type == "event" and item.payload.json:
                self.events.append(item.payload.json)


@override_settings(ALLOWED_HOSTS=["localhost"])
class SentryPrivacyTest(TestCase):
    """
    An error on a page reaches Sentry without the visitor's IP address or
    cookies, also behind a proxy that forwards the IP in a header.
    """

    def setUp(self) -> None:
        CapturingTransport.events = []
        sentry_sdk.init(
            dsn="https://key@example.ingest.sentry.io/1",
            transport=CapturingTransport,
            data_collection=settings.SENTRY_DATA_COLLECTION,
        )
        # Back to a client without a DSN, which sends nothing.
        self.addCleanup(sentry_sdk.init)

    def request_failing_page(self) -> dict[str, Any]:
        environ: dict[str, Any] = {}
        setup_testing_defaults(environ)
        environ.update(
            PATH_INFO="/methodology/",
            HTTP_HOST="localhost",
            SERVER_NAME="localhost",
            REMOTE_ADDR=VISITOR_IP,
            HTTP_X_FORWARDED_FOR=VISITOR_IP,
            HTTP_X_REAL_IP=VISITOR_IP,
            HTTP_DO_CONNECTING_IP=VISITOR_IP,
            HTTP_FORWARDED=f"for={VISITOR_IP}",
            HTTP_COOKIE="sessionid=secret; django_language=nl",
        )
        with (
            mock.patch.object(
                views.MethodologyView,
                "get_context_data",
                side_effect=RuntimeError("boom"),
            ),
            self.assertLogs("django.request", "ERROR"),
        ):
            b"".join(application(environ, ignore_response))
        sentry_sdk.flush()
        self.assertEqual(1, len(CapturingTransport.events))
        return CapturingTransport.events[0]

    def test_error_is_reported_with_its_page(self) -> None:
        event = self.request_failing_page()
        self.assertEqual("boom", event["exception"]["values"][-1]["value"])
        self.assertEqual(
            "http://localhost/methodology/", event["request"]["url"]
        )

    def test_error_report_has_no_visitor_details(self) -> None:
        event = self.request_failing_page()
        serialized = json.dumps(event)
        self.assertNotIn(VISITOR_IP, serialized)
        self.assertNotIn("secret", serialized)
        self.assertNotIn("django_language", serialized)
        self.assertIsNone(event.get("user"))
