import base64

from django.core.cache import caches
from django.test import override_settings
from rest_framework.test import APITestCase

from analyzer.models import AgreementMatrix
from scraper.models import Party
from scraper.tests.utils.testing_utils import generate_parties

URL = "/api/v1/parties/"


class LimitsTestCase(APITestCase):
    def setUp(self) -> None:
        for name in ("default", "api"):
            caches[name].clear()
            self.addCleanup(caches[name].clear)


class LoginTest(LimitsTestCase):
    def test_old_site_password_is_ignored(self) -> None:
        header = "Basic " + base64.b64encode(b"test:old").decode()
        response = self.client.get(URL, headers={"authorization": header})
        self.assertEqual(response.status_code, 200)


class PageSizeTest(LimitsTestCase):
    def test_limit_is_capped_and_links_to_the_rest(self) -> None:
        Party.objects.bulk_create(
            Party(api_id=f"id-{n}", name=f"Party {n}", abbreviation=f"P{n}")
            for n in range(501)
        )
        data = self.client.get(URL, {"limit": 1000000}).json()
        self.assertEqual(data["count"], 501)
        self.assertEqual(len(data["results"]), 500)
        rest = self.client.get(data["next"]).json()
        self.assertEqual(len(rest["results"]), 1)

    def test_matrices_have_a_lower_cap(self) -> None:
        for _ in range(11):
            AgreementMatrix.objects.create()
        data = self.client.get("/api/v1/agreement/", {"limit": 500}).json()
        self.assertEqual(len(data["results"]), 10)


@override_settings(API_CACHE_SECONDS=300)
class CacheTest(LimitsTestCase):
    def test_second_visitor_gets_the_stored_answer(self) -> None:
        generate_parties()
        first = self.client.get(URL, headers={"cookie": "csrftoken=a"})
        with self.assertNumQueries(0):
            second = self.client.get(URL, headers={"cookie": "csrftoken=b"})
        self.assertEqual(first.content, second.content)
        for response in (first, second):
            cache_control = response.headers["Cache-Control"]
            self.assertIn("private", cache_control)
            self.assertIn("max-age=0", cache_control)

    def test_status_is_stored(self) -> None:
        self.client.get("/api/v1/status/")
        with self.assertNumQueries(0):
            self.client.get("/api/v1/status/")

    def test_other_parameters_and_formats_are_stored_apart(self) -> None:
        generate_parties()
        everything = self.client.get(URL).json()
        one = self.client.get(URL, {"limit": 1}).json()
        self.assertGreater(len(everything["results"]), len(one["results"]))
        page = self.client.get(URL, headers={"accept": "text/html"})
        self.assertIn("text/html", page.headers["Content-Type"])

    def test_errors_are_not_stored(self) -> None:
        party = Party.objects.create(name="New", abbreviation="N")
        url = f"{URL}{party.pk}/"
        party.delete()
        self.assertEqual(self.client.get(url).status_code, 404)
        Party.objects.create(
            pk=int(url.split("/")[-2]), name="New", abbreviation="N"
        )
        self.assertEqual(self.client.get(url).status_code, 200)


@override_settings(API_RATE_LIMIT="2/min")
class RateLimitTest(LimitsTestCase):
    def status(self, address: str, **headers: str) -> int:
        return self.client.get(
            URL, headers={"do-connecting-ip": address, **headers}
        ).status_code

    def test_each_visitor_has_its_own_limit(self) -> None:
        codes = [self.status("192.0.2.1") for _ in range(3)]
        self.assertEqual(codes, [200, 200, 429])
        self.assertEqual(self.status("192.0.2.2"), 200)

    def test_message_says_when_to_try_again(self) -> None:
        for language, expected in {
            "nl": r"^Te veel verzoeken\. Probeer het over \d+ seconden opnieuw\.$",
            "en": r"^Too many requests\. Try again in \d+ seconds\.$",
        }.items():
            with self.subTest(language=language):
                for _ in range(3):
                    response = self.client.get(
                        URL, headers={"accept-language": language}
                    )
                self.assertEqual(response.status_code, 429)
                self.assertRegex(response.json()["detail"], expected)

    def test_api_root_has_our_message_too(self) -> None:
        for _ in range(3):
            response = self.client.get("/api/v1/")
        self.assertEqual(response.status_code, 429)
        self.assertIn("Te veel verzoeken.", response.json()["detail"])

    def test_forwarded_for_does_not_reset_the_limit(self) -> None:
        codes = [
            self.status("192.0.2.1", **{"x-forwarded-for": f"198.51.100.{n}"})
            for n in range(3)
        ]
        self.assertEqual(codes[-1], 429)

    def test_one_ipv6_network_is_one_visitor(self) -> None:
        codes = [self.status(f"2001:db8::{n}") for n in range(1, 4)]
        self.assertEqual(codes[-1], 429)
        self.assertEqual(self.status("2001:db8:0:1::1"), 200)

    def test_unusable_header_falls_back_to_the_connection(self) -> None:
        codes = [self.status(f"nonsense-{n}") for n in range(3)]
        self.assertEqual(codes[-1], 429)

    @override_settings(API_CACHE_SECONDS=300)
    def test_stored_answers_do_not_count(self) -> None:
        codes = [self.status("192.0.2.1") for _ in range(5)]
        self.assertEqual(codes, [200] * 5)

    @override_settings(API_RATE_LIMIT="")
    def test_empty_turns_it_off(self) -> None:
        codes = [self.status("192.0.2.1") for _ in range(5)]
        self.assertEqual(codes, [200] * 5)
