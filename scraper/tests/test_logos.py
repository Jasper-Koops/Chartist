import io
from importlib import import_module
from unittest import mock

from django.apps import apps
from django.test import SimpleTestCase, TestCase
from PIL import Image, ImageCms

from scraper.logos import shrink_logo
from scraper.models import Party, PartyLogo


def image_file(kind: str, size: tuple[int, int], mode: str = "RGB") -> bytes:
    """An image with enough detail that scaling it down saves space."""
    image = Image.effect_noise(size, 80).convert(mode)
    if mode == "RGBA":
        image.putpixel((0, 0), (0, 0, 0, 0))
        image.paste((0, 0, 0, 0), (0, 0, size[0] // 2, size[1]))
    output = io.BytesIO()
    image.save(output, kind)
    return output.getvalue()


class TestShrinkLogo(SimpleTestCase):
    def test_large_logo_is_scaled_down_in_proportion(self) -> None:
        for kind, mode in [("PNG", "RGB"), ("JPEG", "CMYK"), ("GIF", "P")]:
            with self.subTest(kind=kind, mode=mode):
                image, content_type = shrink_logo(
                    image_file(kind, (1600, 800), mode), "image/x"
                )
                self.assertEqual("image/webp", content_type)
                with Image.open(io.BytesIO(image)) as logo:
                    self.assertEqual("WEBP", logo.format)
                    self.assertEqual((320, 160), logo.size)

    def test_transparency_is_kept(self) -> None:
        image, _ = shrink_logo(
            image_file("PNG", (800, 400), "RGBA"), "image/png"
        )
        with Image.open(io.BytesIO(image)) as logo:
            alpha = logo.convert("RGBA").getchannel("A")
        self.assertEqual(0, alpha.getpixel((10, 100)))
        self.assertEqual(255, alpha.getpixel((310, 100)))

    def test_small_logo_is_not_enlarged(self) -> None:
        image, _ = shrink_logo(image_file("PNG", (74, 60)), "image/png")
        with Image.open(io.BytesIO(image)) as logo:
            self.assertEqual((74, 60), logo.size)

    def test_logo_that_would_grow_is_kept(self) -> None:
        output = io.BytesIO()
        Image.effect_noise((100, 100), 80).save(output, "JPEG", quality=5)
        logo = (output.getvalue(), "image/jpeg")
        self.assertEqual(logo, shrink_logo(*logo))

    def test_unreadable_logo_is_kept(self) -> None:
        logo = (image_file("PNG", (800, 400))[:200], "image/png")
        with self.assertLogs("scraper.logos", "WARNING"):
            self.assertEqual(logo, shrink_logo(*logo))

    def test_16_bit_greyscale_is_kept(self) -> None:
        output = io.BytesIO()
        Image.new("I;16", (400, 400), 30000).save(output, "PNG")
        logo = (output.getvalue(), "image/png")
        with self.assertLogs("scraper.logos", "WARNING"):
            self.assertEqual(logo, shrink_logo(*logo))

    def test_image_with_too_many_pixels_is_not_decoded(self) -> None:
        output = io.BytesIO()
        Image.new("1", (5000, 4001)).save(output, "PNG")
        logo = (output.getvalue(), "image/png")
        with (
            self.assertLogs("scraper.logos", "WARNING"),
            mock.patch("PIL.ImageFile.ImageFile.load") as load,
        ):
            self.assertEqual(logo, shrink_logo(*logo))
        load.assert_not_called()

    def test_colour_profile_is_kept(self) -> None:
        profile = ImageCms.ImageCmsProfile(
            ImageCms.createProfile("sRGB")
        ).tobytes()
        output = io.BytesIO()
        Image.effect_noise((800, 400), 80).convert("RGB").save(
            output, "PNG", icc_profile=profile
        )
        image, _ = shrink_logo(output.getvalue(), "image/png")
        with Image.open(io.BytesIO(image)) as logo:
            self.assertEqual(profile, logo.info["icc_profile"])


class TestShrinkLogosMigration(TestCase):
    def test_stored_logos_are_shrunk(self) -> None:
        for name, image in [
            ("Large", image_file("PNG", (800, 400))),
            ("Broken", b"img"),
        ]:
            party = Party.objects.create(
                api_id=name, abbreviation=name, name=name, logo_length=5
            )
            PartyLogo.objects.create(
                party=party, image=image, content_type="image/png"
            )
        migration = import_module("scraper.migrations.0002_shrink_logos")
        migration.shrink_logos(apps, None)
        large = PartyLogo.objects.get(party__name="Large")
        self.assertEqual("image/webp", large.content_type)
        self.assertEqual(5, large.party.logo_length)
        broken = PartyLogo.objects.get(party__name="Broken")
        self.assertEqual(b"img", bytes(broken.image))
        self.assertEqual("image/png", broken.content_type)
