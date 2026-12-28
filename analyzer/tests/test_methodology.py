from django.test import TestCase


class MethodologyPageTest(TestCase):
    def test_page_follows_the_chosen_language(self) -> None:
        for language, heading, text in (
            ("nl", "Hoe werkt Kamerkaart?", "Welke stemmen tellen mee?"),
            ("en", "How Kamerkaart works", "Which votes are included?"),
        ):
            with self.subTest(language=language):
                self.client.cookies["django_language"] = language
                response = self.client.get("/methodology/")
                self.assertContains(response, f"<h1>{heading}</h1>")
                self.assertContains(response, text)
                self.assertContains(response, "methodology.js")
