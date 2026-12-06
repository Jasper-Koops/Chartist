from django.apps import apps
from django.contrib import admin
from django.test import SimpleTestCase


class AdminRegistrationTest(SimpleTestCase):
    def test_every_project_model_is_in_the_admin(self) -> None:
        missing = [
            model.__name__
            for app in ("scraper", "analyzer")
            for model in apps.get_app_config(app).get_models()
            if not admin.site.is_registered(model)
        ]
        self.assertEqual(missing, [])
