from django.template import Context, Template
from django.test import TestCase
from django.utils import translation


class JavaScriptCatalogTest(TestCase):
    def test_catalog_has_the_dutch_texts(self) -> None:
        response = self.client.get("/jsi18n/?lang=nl")
        self.assertEqual(200, response.status_code)
        self.assertIn("Partijpagina openen", response.content.decode())
        self.assertIn("max-age=31536000", response["Cache-Control"])

    def test_the_url_decides_the_language_not_the_visitor(self) -> None:
        # Cached for a year, also by a CDN: a Dutch visitor fetching the
        # English URL must not store Dutch texts under it.
        self.client.cookies["django_language"] = "nl"
        response = self.client.get(
            "/jsi18n/?lang=en", HTTP_ACCEPT_LANGUAGE="nl"
        )
        self.assertNotIn("Partijpagina openen", response.content.decode())

    def test_unknown_language_falls_back_to_dutch(self) -> None:
        response = self.client.get("/jsi18n/?lang=xx")
        self.assertIn("Partijpagina openen", response.content.decode())

    def test_catalog_url_changes_with_the_language(self) -> None:
        template = Template("{% load assets %}{% javascript_catalog %}")
        with translation.override("nl"):
            dutch = template.render(Context())
        with translation.override("en"):
            english = template.render(Context())
        self.assertIn("lang=nl", dutch)
        self.assertIn("lang=en", english)
