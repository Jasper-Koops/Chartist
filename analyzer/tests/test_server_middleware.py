import base64

from django.conf import settings
from django.test import TestCase, override_settings

SERVER_MIDDLEWARE = [
    "Chartist.middleware.HealthCheckMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "Chartist.middleware.SitePasswordMiddleware",
    *[
        name
        for name in settings.MIDDLEWARE
        if name.startswith("django.")
        and name != "django.middleware.security.SecurityMiddleware"
    ],
]


def basic_auth(password: str) -> str:
    return "Basic " + base64.b64encode(f"test:{password}".encode()).decode()


@override_settings(
    MIDDLEWARE=SERVER_MIDDLEWARE,
    SITE_PASSWORD="geheim",
    ALLOWED_HOSTS=["testserver"],
)
class ServerMiddlewareTest(TestCase):
    URL = "/api/v1/status/"

    def test_password_required(self) -> None:
        for header in ["", "Basic", "Basic !", "Bearer x", basic_auth("fout")]:
            with self.subTest(header=header):
                response = self.client.get(
                    self.URL, headers={"authorization": header}
                )
                self.assertEqual(response.status_code, 401)
                self.assertIn("WWW-Authenticate", response.headers)

    def test_correct_password_opens_site_and_api(self) -> None:
        response = self.client.get(
            self.URL, headers={"authorization": basic_auth("geheim")}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "private, no-store")

    @override_settings(SITE_PASSWORD="")
    def test_open_without_password(self) -> None:
        self.assertEqual(self.client.get(self.URL).status_code, 200)

    @override_settings(SECURE_SSL_REDIRECT=True)
    def test_health_check_skips_host_https_and_password(self) -> None:
        response = self.client.get("/healthz", headers={"host": "10.0.0.1"})
        self.assertEqual(response.status_code, 200)
