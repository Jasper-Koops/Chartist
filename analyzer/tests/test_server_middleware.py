import base64
import tempfile
from pathlib import Path

from django.conf import settings
from django.test import TestCase, override_settings


def basic_auth(password: str) -> str:
    return "Basic " + base64.b64encode(f"test:{password}".encode()).decode()


@override_settings(
    MIDDLEWARE=settings.SERVER_MIDDLEWARE,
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

    def test_password_covers_static_files(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            Path(root, "page.js").write_text("text")
            with override_settings(STATIC_ROOT=root):
                url = "/static/page.js"
                self.assertEqual(self.client.get(url).status_code, 401)
                response = self.client.get(
                    url, headers={"authorization": basic_auth("geheim")}
                )
                self.assertEqual(response.status_code, 200)
                response.close()
