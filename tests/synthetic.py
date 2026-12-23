"""Made-up cards for tests."""

import io

from PIL import Image, ImageDraw


def synthetic_card(side: str) -> bytes:
    """A photo of a made-up card on a dark table."""
    photo = Image.new("RGB", (1920, 1080), "#333")
    draw = ImageDraw.Draw(photo)
    draw.rounded_rectangle((320, 137, 1600, 943), 48, fill="#dfe8d8")
    draw.text((400, 220), f"SPECIMEN {side.upper()}", fill="black", font_size=72)
    output = io.BytesIO()
    photo.save(output, "JPEG")
    return output.getvalue()


def photos() -> dict[str, tuple[str, bytes, str]]:
    """The files of a verification request."""
    return {side: (f"{side}.jpg", synthetic_card(side), "image/jpeg") for side in ("front", "back")}
