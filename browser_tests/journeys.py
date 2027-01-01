"""Run separately: python manage.py test browser_tests.journeys."""

import re
from collections.abc import Callable
from datetime import date, datetime, timezone
from pathlib import Path
from threading import Lock

from django.conf import settings
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.http import HttpRequest, HttpResponse
from django.test import override_settings
from playwright.sync_api import (
    Browser,
    BrowserContext,
    Page,
    Playwright,
    Route,
    expect,
    sync_playwright,
)

from analyzer.agreement import run_agreement_analysis
from analyzer.models import (
    PCAAnalysis,
    PCAComponent,
    PCAComponentPartyScore,
    PCAItemLoading,
)
from scraper.models import ParliamentaryItem, Party, PartyVote, VoteType


class OneRequestAtATime:
    """
    The test server's threads share one connection to the in-memory database.
    Used by two at once, it gives errors or wrong rows.
    """

    lock = Lock()

    def __init__(
        self, get_response: Callable[[HttpRequest], HttpResponse]
    ) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        with self.lock:
            return self.get_response(request)


@override_settings(
    DEBUG=True,
    MIDDLEWARE=[f"{__name__}.OneRequestAtATime", *settings.MIDDLEWARE],
    LANGUAGE_CODE="en",
    INTERNAL_IPS=[],
    ALLOWED_HOSTS=["localhost", "127.0.0.1", "testserver"],
)
class BrowserJourneys(StaticLiveServerTestCase):
    playwright: Playwright
    browser: Browser
    context: BrowserContext
    page: Page

    def setUp(self) -> None:
        self.parties = [
            Party.objects.create(
                api_id=f"party-{i}",
                abbreviation=f"P{i}",
                name=f"Party {i}",
                participation_rate=100,
            )
            for i in range(3)
        ]
        self.excluded = Party.objects.create(
            api_id="former", abbreviation="Former", name="Former party"
        )
        analysis = PCAAnalysis.objects.create(total_explained_variance=0.75)
        components = [
            PCAComponent.objects.create(
                analysis=analysis, number=i + 1, explained_variance=value
            )
            for i, value in enumerate([0.5, 0.2, 0.05])
        ]
        PCAComponentPartyScore.objects.bulk_create(
            [
                PCAComponentPartyScore(
                    component=component,
                    party=party,
                    score=(i - 1) * 10 + j * (-1) ** i,
                )
                for i, party in enumerate(self.parties)
                for j, component in enumerate(components)
            ]
        )
        self.items = [
            ParliamentaryItem.objects.create(
                api_id=f"motion-{i}",
                title=f"Motion about housing {i}",
                date=datetime(2026, 1, 1, tzinfo=timezone.utc),
                vote_date=date(2026, 1 + i // 60, 15),
                item_type="Motion",
                status="Accepted",
                text=["De Kamer,", "verzoekt de regering woningen te bouwen"],
                document_id=f"kst-test-{i}",
            )
            for i in range(120)
        ]
        PartyVote.objects.bulk_create(
            [
                PartyVote(
                    party=party,
                    parliamentary_item=item,
                    vote=VoteType.FOR if (i + j) % 3 else VoteType.AGAINST,
                )
                for i, item in enumerate(self.items)
                for j, party in enumerate(self.parties)
            ]
        )
        PCAItemLoading.objects.bulk_create(
            [
                PCAItemLoading(
                    component=component,
                    parliamentary_item=item,
                    loading=0.01 * (-1) ** (i + j),
                )
                for i, item in enumerate(self.items)
                for j, component in enumerate(components)
            ]
        )
        PartyVote.objects.filter(
            party=self.parties[0], parliamentary_item=self.items[0]
        ).update(vote=VoteType.SPLIT)
        PartyVote.objects.filter(
            party=self.parties[1], parliamentary_item=self.items[0]
        ).update(vote=VoteType.ABSTAIN)
        from analyzer.analysis import calculate_party_participation_rate

        calculate_party_participation_rate()
        run_agreement_analysis()
        self.playwright = sync_playwright().start()
        self.addCleanup(self.playwright.stop)
        self.browser = self.playwright.chromium.launch(
            args=["--enable-unsafe-swiftshader"]
        )
        self.addCleanup(self.browser.close)
        self.context = self.browser.new_context(
            viewport={"width": 375, "height": 812}, locale="en-GB"
        )
        self.addCleanup(self.context.close)
        self.page = self.context.new_page()
        self.errors: list[str] = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))

    def tearDown(self) -> None:
        folder = Path(".browser-artifacts")
        folder.mkdir(exist_ok=True)
        self.page.screenshot(path=str(folder / f"{self._testMethodName}.png"))
        self.assertEqual([], self.errors)
        super().tearDown()

    def test_navigation_at_phone_tablet_and_desktop_widths(self) -> None:
        for width in (320, 375, 960, 961, 1200):
            with self.subTest(width=width):
                self.page.set_viewport_size({"width": width, "height": 812})
                self.page.goto(f"{self.live_server_url}/motions/")
                menu = self.page.get_by_role("button", name="Menu", exact=True)
                nav = self.page.get_by_role(
                    "navigation", name="Main", exact=True
                )
                if width <= 960:
                    menu.click()
                    expect(nav).to_be_visible()
                    expect(nav.get_by_role("link")).to_have_count(4)
                    menu.press("Escape")
                    expect(nav).to_be_hidden()
                    expect(menu).to_be_focused()
                    menu.click()
                    self.page.get_by_role(
                        "searchbox", name="Search motions", exact=True
                    ).click()
                    expect(nav).to_be_hidden()
                    menu.click()
                else:
                    expect(menu).to_be_hidden()
                    expect(nav).to_be_visible()
                self.assertLessEqual(
                    self.page.evaluate("document.documentElement.scrollWidth"),
                    width,
                )
                nav.get_by_role(
                    "link", name="How Kamerkaart works", exact=True
                ).click()
                expect(self.page.get_by_role("heading", level=1)).to_have_text(
                    "How Kamerkaart works"
                )
                explain = self.page.get_by_role(
                    "link", name="How it works", exact=True
                )
                if width <= 960:
                    expect(explain).to_be_visible()
                else:
                    expect(explain).to_be_hidden()

    def test_statistics_wrap_and_highlights_have_plotted_scores(self) -> None:
        self.page.goto(
            f"{self.live_server_url}/?view=flat&party={self.excluded.pk}"
        )
        expect(self.page.locator("#map-logos .map-logo")).to_have_count(3)
        options = self.page.locator("#focus option:not([disabled])")
        expect(options).to_have_count(3)
        self.assertNotIn("Former", options.all_text_contents())
        self.assertNotIn("party=", self.page.url)
        expect(self.page.locator("#stat-period")).not_to_have_text("-")
        for width in (320, 375, 640, 1200):
            with self.subTest(width=width):
                self.page.set_viewport_size({"width": width, "height": 812})
                fits = self.page.locator("#stat-period").evaluate("""node => {
                        const range = document.createRange();
                        range.selectNodeContents(node);
                        const text = range.getBoundingClientRect();
                        const cell = node.closest('.stat').getBoundingClientRect();
                        return text.left >= cell.left - 1 && text.right <= cell.right + 1;
                    }""")
                self.assertTrue(fits)

    def test_variance_follows_view_in_caption_statistics_and_exports(
        self,
    ) -> None:
        self.page.emulate_media(reduced_motion="reduce")
        self.page.add_init_script("""(() => {
            window.exportText = [];
            const original = CanvasRenderingContext2D.prototype.fillText;
            CanvasRenderingContext2D.prototype.fillText = function(text, ...args) {
                window.exportText.push(String(text));
                return original.call(this, text, ...args);
            };
        })();""")
        self.page.goto(f"{self.live_server_url}/?view=flat")
        controls = self.page.get_by_role("toolbar", name="Map", exact=True)
        for view, caption, statistic in [
            ("2D", "70.0%", "70%"),
            ("3D", "75.0%", "75%"),
            ("2D", "70.0%", "70%"),
        ]:
            with self.subTest(view=view):
                controls.get_by_role("button", name=view, exact=True).click()
                expect(self.page.locator("#map-total")).to_contain_text(caption)
                expect(self.page.locator("#stat-variance")).to_have_text(
                    statistic
                )
                expect(
                    self.page.locator("#stat-variance + .label abbr")
                ).to_have_attribute(
                    "title",
                    f"Combined, the axes explain {caption} of the differences.",
                )
                self.page.evaluate("window.exportText = []")
                with self.page.expect_download() as pending:
                    self.page.locator("#download").click()
                download = pending.value
                self.assertTrue(
                    download.suggested_filename.startswith(
                        f"kamerkaart-{view.lower()}-"
                    )
                )
                self.assertEqual(
                    b"\x89PNG\r\n\x1a\n", Path(download.path()).read_bytes()[:8]
                )
                text = self.page.evaluate("window.exportText.join(' ')")
                self.assertIn(
                    f"{view} · Combined, the axes explain {caption} of the differences.",
                    text,
                )
                Path(".browser-artifacts").mkdir(exist_ok=True)
                download.save_as(
                    f".browser-artifacts/variance-{view.lower()}.png"
                )

    def test_map_controls_and_party_navigation(self) -> None:
        self.page.goto(f"{self.live_server_url}/")
        expect(self.page.locator("#map-logos .map-logo")).to_have_count(3)
        expect(
            self.page.get_by_role("button", name="Explore the map", exact=True)
        ).to_be_visible()
        self.page.get_by_role(
            "button", name="Explore the map", exact=True
        ).click()
        controls = self.page.get_by_role("toolbar", name="Map", exact=True)
        expect(
            controls.get_by_role("button", name="2D", exact=True)
        ).to_have_attribute("aria-pressed", "true")
        logos = controls.get_by_role("button", name="Logos", exact=True)
        first_logo = self.page.locator("#map-logos .map-logo").first
        expect(logos).to_have_attribute("aria-pressed", "true")
        expect(first_logo).to_be_visible()
        legend = self.page.locator(".map-caption .hero-legend")
        unused = re.compile("is-unused")  # the logos have no such colours
        expect(legend).to_have_class(unused)
        controls.get_by_role("button", name="Dots", exact=True).click()
        expect(first_logo).to_be_hidden()
        expect(legend).not_to_have_class(unused)
        self.page.reload()  # the choice is kept for the visit
        expect(logos).to_have_attribute("aria-pressed", "false")
        expect(first_logo).to_be_hidden()
        logos.click()
        controls.get_by_role(
            "combobox", name="Highlight", exact=True
        ).select_option(str(self.parties[0].pk))
        expect(self.page.locator("#map-logos .is-focus")).to_have_count(1)
        self.page.locator("#fullscreen").click()
        expect(self.page.locator("#plot-frame")).to_have_class(
            "plot-frame is-fullscreen"
        )
        with self.page.expect_download() as pending:
            self.page.locator("#download").click()
        download = pending.value
        self.assertTrue(
            download.suggested_filename.startswith("kamerkaart-2d-logos-")
        )
        self.assertEqual(
            b"\x89PNG\r\n\x1a\n", Path(download.path()).read_bytes()[:8]
        )
        self.page.keyboard.press("Escape")
        expect(self.page.locator("#plot-frame")).to_have_class("plot-frame")
        self.page.locator("#map-logos .is-focus").click()
        expect(self.page.get_by_role("heading", level=1)).to_contain_text(
            "Party 0"
        )

    def test_page_works_without_the_chart_library(self) -> None:
        self.page.route("**/plotly-gl3d-*", lambda route: route.abort())
        self.page.goto(f"{self.live_server_url}/")
        expect(self.page.locator("#plot-3d")).to_contain_text(
            "Could not load the 3D chart library."
        )
        expect(self.page.locator("#party-grid .entry")).to_have_count(4)

    def test_map_does_not_wait_long_for_the_chapters(self) -> None:
        held: list[Route] = []
        self.page.route(
            "**/api/v1/agreement/*", lambda route: held.append(route)
        )
        self.page.goto(f"{self.live_server_url}/")
        expect(self.page.locator("#map-logos .map-logo")).to_have_count(3)
        self.assertEqual(1, len(held))
        # The map takes the place of the message that it is loading.
        expect(self.page.locator("#plot-3d .placeholder")).to_have_count(0)
        held[0].continue_()
        expect(self.page.locator("#party-grid .entry")).to_have_count(4)

    def test_map_catches_up_with_what_happened_while_it_loaded(self) -> None:
        scene = "document.getElementById('plot-3d')._fullLayout?.scene"

        def explore(page: Page) -> None:
            page.locator("#map-start").click()
            # The page does not wait for the map.
            expect(page.locator("#hero")).to_have_class(re.compile("morphed"))

        def scroll(page: Page) -> None:
            page.evaluate("""scrollTo({
                top: document.getElementById("hero").offsetHeight,
                behavior: "instant",
            })""")

        def back_to_3d(page: Page) -> None:
            explore(page)
            page.locator("[data-view=depth]").click()

        def fullscreen(page: Page) -> None:
            explore(page)
            page.locator("#fullscreen").click()

        for act, flat in [
            (explore, True),
            (scroll, True),
            (back_to_3d, False),
            (fullscreen, True),
        ]:
            with self.subTest(act=act.__name__):
                context = self.browser.new_context(
                    viewport={"width": 1200, "height": 800}
                )
                page = context.new_page()
                page.on(
                    "pageerror", lambda error: self.errors.append(str(error))
                )
                held: list[Route] = []
                page.route("**/plotly-gl3d-*", lambda route: held.append(route))
                page.goto(f"{self.live_server_url}/", wait_until="commit")
                expect(page.locator("#party-grid .entry")).to_have_count(4)
                act(page)
                self.assertFalse(page.evaluate("Boolean(window.Plotly)"))
                held[0].continue_()
                page.wait_for_function(
                    f"{scene} && ({scene}.aspectratio.z < 0.01) === {str(flat).lower()}"
                    " && document.getElementById('hero')"
                    ".classList.contains('morphed')"
                )
                expect(
                    page.locator(f"[data-view={'flat' if flat else 'depth'}]")
                ).to_have_attribute("aria-pressed", "true")
                self.assertFalse(
                    page.evaluate(
                        "document.getElementById('map-controls').inert"
                    )
                )
                if act is fullscreen:
                    page.wait_for_function(f"{scene}.domain.y[1] === 0.97")
                context.close()

    def test_mouse_drags_and_zooms_the_map_from_a_logo(self) -> None:
        self.page.emulate_media(reduced_motion="reduce")
        self.page.goto(f"{self.live_server_url}/")
        logo = self.page.locator("#map-logos .map-logo").last
        expect(logo).to_be_visible()
        eye = """() => {
            const { x, y, z } = document.getElementById("plot-3d")
                ._fullLayout.scene._scene.getCamera().eye;
            return { angle: Math.atan2(y, x), distance: Math.hypot(x, y, z) };
        }"""

        def point_at_logo() -> tuple[float, float]:
            self.page.wait_for_timeout(400)
            box = logo.bounding_box()
            assert box is not None
            x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
            self.page.mouse.move(x, y)
            return x, y

        # The first press draws the axes, and Plotly misses the movement
        # meanwhile (also beside the logos); have them drawn already.
        self.page.locator("#plot-3d").dispatch_event("keydown")
        x, y = point_at_logo()
        before = self.page.evaluate(eye)
        self.page.mouse.down()
        self.page.mouse.move(x - 160, y, steps=8)
        self.page.mouse.up()
        self.page.wait_for_timeout(300)
        after = self.page.evaluate(eye)
        self.assertNotAlmostEqual(before["angle"], after["angle"], places=1)
        self.assertEqual("/", self.page.evaluate("location.pathname"))

        self.page.evaluate("document.getElementById('fullscreen').click()")
        point_at_logo()
        before = self.page.evaluate(eye)
        # Plotly zooms by the time since its last frame: one step can be tiny.
        for _ in range(10):
            self.page.mouse.wheel(0, 200)
            self.page.wait_for_timeout(100)
        self.page.wait_for_function(
            f"before => Math.abs(({eye})().distance - before) > 0.05",
            arg=before["distance"],
            timeout=5000,
        )

        # A press the window never sees the end of is dropped.
        point_at_logo()
        self.page.mouse.down()
        expect(self.page.locator("#map-logos")).to_have_class(
            re.compile("is-dragging")
        )
        self.page.evaluate("window.dispatchEvent(new Event('blur'))")
        expect(self.page.locator("#map-logos")).not_to_have_class(
            re.compile("is-dragging")
        )
        self.page.mouse.move(5, 5)
        self.page.mouse.up()
        self.page.wait_for_timeout(300)
        self.assertEqual("/", self.page.evaluate("location.pathname"))

        # A press that stays in place opens the party.
        point_at_logo()
        self.page.mouse.down()
        self.page.mouse.up()
        expect(self.page).to_have_url(re.compile(r"/party/\d+/$"))

    def test_phone_map_turns_by_swiping_and_page_fits(self) -> None:
        context = self.browser.new_context(
            viewport={"width": 375, "height": 740},
            locale="en-GB",
            has_touch=True,
            is_mobile=True,
            reduced_motion="reduce",
        )
        self.addCleanup(context.close)
        page = context.new_page()
        page.on("pageerror", lambda error: self.errors.append(str(error)))
        page.goto(f"{self.live_server_url}/")
        expect(page.locator("#map-logos .map-logo")).to_have_count(3)
        expect(page.locator(".topbar")).to_be_in_viewport(ratio=1)
        self.assertEqual(375, page.evaluate("innerWidth"))

        eye = """() => {
            const { x, y } = document.getElementById("plot-3d")
                .layout.scene.camera.eye;
            return Math.atan2(y, x);
        }"""
        touch = context.new_cdp_session(page)

        def swipe(dx: int, dy: int) -> None:
            for step in range(11):
                touch.send(
                    "Input.dispatchTouchEvent",
                    {
                        "type": "touchMove" if step else "touchStart",
                        "touchPoints": [
                            {
                                "x": 120 + dx * step / 10,
                                "y": 500 + dy * step / 10,
                            }
                        ],
                    },
                )
            touch.send(
                "Input.dispatchTouchEvent",
                {"type": "touchEnd", "touchPoints": []},
            )
            page.wait_for_timeout(300)

        before = page.evaluate(eye)
        swipe(150, 0)
        self.assertNotAlmostEqual(before, page.evaluate(eye), places=1)
        self.assertEqual(0, page.evaluate("scrollY"))
        swipe(0, -200)
        self.assertGreater(page.evaluate("scrollY"), 0)

        cell = page.locator("#matrix td a").first
        cell.scroll_into_view_if_needed()
        cell.click()
        expect(page.locator("#matrix-pick strong")).to_have_text(
            re.compile(r"^P\d and P\d$")
        )
        scroller = page.locator(".matrix-scroll")
        self.assertTrue(
            scroller.evaluate("node => node.scrollWidth <= node.clientWidth")
        )
        page.locator("#matrix-pick a").click()
        expect(page).to_have_url(re.compile(r"/pair/"))

    def test_motion_distinguishes_split_and_non_participation(self) -> None:
        self.page.goto(f"{self.live_server_url}/motion/{self.items[0].pk}/")
        split = self.page.locator(".vote-group").filter(
            has=self.page.get_by_text("Evenly split", exact=True)
        )
        absent = self.page.locator(".vote-group").filter(
            has=self.page.get_by_text("Did not vote", exact=True)
        )
        expect(split.locator(".party-tag")).to_have_text(["P0"])
        expect(absent.locator(".party-tag")).to_have_text(["P1"])
        expect(self.page.locator("#vote-groups .party-tag")).to_have_count(3)

    def test_party_comparison_motion_and_axis_journey(self) -> None:
        self.page.goto(f"{self.live_server_url}/party/{self.parties[0].pk}/")
        self.page.locator("#ranking .compare").first.click()
        expect(self.page.locator("#summary")).to_contain_text("voted the same")
        expect(self.page.locator("#timeline")).to_be_visible()
        self.page.locator("#motions a.title").first.click()
        expect(self.page.locator("#text")).to_contain_text("woningen te bouwen")
        expect(self.page.locator("#documents a")).to_have_count(2)
        self.page.locator("#axes .motion-axis").first.click()
        expect(self.page.get_by_role("heading", level=1)).to_have_text(
            "What drives PC1"
        )
        expect(self.page.locator("#positive .row-link")).to_have_count(25)
        self.page.locator("#positive .row-link").first.click()
        expect(self.page.locator("#vote-groups .party-tag")).to_have_count(3)

    def test_too_many_requests_says_when_to_try_again(self) -> None:
        message = "Too many requests. Try again in 48 seconds."
        self.page.route(
            "**/api/v1/items/?*",
            lambda route: route.fulfill(status=429, json={"detail": message}),
        )
        self.page.goto(f"{self.live_server_url}/motions/")
        expect(self.page.get_by_text(message)).to_be_visible()

    def test_party_search_recovers_after_a_failed_request(self) -> None:
        parties = "**/api/v1/parties/?*"
        self.page.goto(f"{self.live_server_url}/motions/")
        self.page.route(parties, lambda route: route.fulfill(status=429))
        search = self.page.locator("#search")
        found = self.page.locator("#search-results a.party")
        with self.page.expect_response(parties):
            search.fill("Party 1")
        expect(self.page.locator("#search-results .empty")).to_be_visible()
        expect(found).to_have_count(0)
        self.page.unroute(parties)
        search.fill("Party 2")
        expect(found).to_have_count(1)
