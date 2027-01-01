from django.contrib.staticfiles import finders
from django.test import TestCase

from scraper.models import Party


class LinkPreviewTest(TestCase):
    def test_page_describes_itself_with_absolute_urls(self) -> None:
        response = self.client.get("/", headers={"accept-language": "nl"})
        self.assertContains(
            response,
            '<meta property="og:description" content="Stemgedrag in de '
            "Tweede Kamer. Hoe dichter bij elkaar, hoe vaker ze hetzelfde "
            'stemmen.">',
        )
        self.assertContains(
            response, 'content="http://testserver/static/chartist/preview.png"'
        )
        self.assertIsNotNone(finders.find("chartist/preview.png"))

    def test_title_is_the_pages_own_and_escaped_once(self) -> None:
        party = Party.objects.create(
            api_id="a", abbreviation="A&B", name='Partij "A" & B'
        )
        response = self.client.get(f"/party/{party.pk}/")
        title = "Partij &quot;A&quot; &amp; B · Kamerkaart"
        self.assertContains(response, f"<title>{title}</title>")
        self.assertContains(
            response, f'<meta property="og:title" content="{title}">'
        )
