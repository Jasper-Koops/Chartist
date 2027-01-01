"""Party logos are shown small, but published at up to 1851 pixels wide."""

import io
import logging

from PIL import Image, ImageOps

logger = logging.getLogger(__name__)

# Twice the largest frame on the site (96x60, on a party's page) and more, so
# logos stay sharp on high-density screens.
MAX_LOGO_SIZE: tuple[int, int] = (320, 200)

# Decoding an image takes memory by its pixels, however small the file.
MAX_PIXELS: int = 20_000_000


def shrink_logo(image: bytes, content_type: str) -> tuple[bytes, str]:
    """
    A logo scaled down to fit `MAX_LOGO_SIZE`, as WebP, and its type.

    Never enlarged. The image is returned as it came when that is smaller, or
    when it cannot be converted: a browser may still be able to show it.

    Args:
        image (bytes): The image file.
        content_type (str): Its type, such as "image/png".
    """
    try:
        with Image.open(
            io.BytesIO(image), formats=("PNG", "JPEG", "GIF", "WEBP")
        ) as original:
            if original.width * original.height > MAX_PIXELS:
                raise ValueError(f"too large: {original.size}")
            # Converting 16-bit or floating-point greyscale clips it to white.
            if original.mode.startswith(("I", "F")):
                raise ValueError(f"unsupported mode: {original.mode}")
            # A CMYK profile does not describe the converted colours.
            profile = (
                None
                if original.mode == "CMYK"
                else original.info.get("icc_profile")
            )
            logo = ImageOps.exif_transpose(original)
            logo = logo.convert("RGBA" if logo.has_transparency_data else "RGB")
            logo.thumbnail(MAX_LOGO_SIZE, Image.Resampling.LANCZOS)
            output = io.BytesIO()
            logo.save(output, "WEBP", quality=90, method=6, icc_profile=profile)
    except Exception as e:
        logger.warning(f"Failed to shrink a logo: {e}", extra={"error": str(e)})
        return image, content_type
    if output.tell() >= len(image):
        return image, content_type
    return output.getvalue(), "image/webp"
