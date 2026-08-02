"""Generate placeholder media so the studio has something to show on first run.

These are synthetic stand-ins for a real newsroom's photo, logo and banner --
enough to exercise cover-fit, focal points and the advertisement system.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.paths import ensure_directories  # noqa: E402
from app.models.assets import AdBannerCreate  # noqa: E402
from app.services.ads import get_ad_service  # noqa: E402
from app.services.assets import get_asset_service  # noqa: E402


def _vertical_gradient(size, top, bottom) -> Image.Image:
    width, height = size
    image = Image.new("RGB", size)
    draw = ImageDraw.Draw(image)
    for y in range(height):
        t = y / max(height - 1, 1)
        draw.line(
            [(0, y), (width, y)],
            fill=tuple(round(top[i] + (bottom[i] - top[i]) * t) for i in range(3)),
        )
    return image


def make_landscape_photo() -> Image.Image:
    """A hazy valley skyline -- lots of horizon, good for focal-point testing."""
    width, height = 1600, 1067
    image = _vertical_gradient((width, height), (86, 128, 176), (206, 220, 232))
    draw = ImageDraw.Draw(image, "RGBA")

    draw.ellipse((1180, 96, 1352, 268), fill=(255, 243, 214, 235))

    ridges = [
        (0.62, (74, 96, 118, 255), 190),
        (0.70, (94, 116, 136, 255), 150),
        (0.79, (120, 138, 152, 255), 110),
    ]
    for base, colour, amplitude in ridges:
        points = [(0, height)]
        for x in range(0, width + 20, 20):
            y = height * base - amplitude * abs(math.sin(x / 420 + base * 6))
            points.append((x, y))
        points.append((width, height))
        draw.polygon(points, fill=colour)

    draw.rectangle((0, height * 0.86, width, height), fill=(58, 72, 86, 255))
    for index in range(14):
        x = 40 + index * 116
        building_h = 90 + (index * 53) % 190
        top = height * 0.86 - building_h
        draw.rectangle((x, top, x + 78, height * 0.88), fill=(44, 56, 70, 255))
        for row in range(int(building_h // 34)):
            for column in range(3):
                if (index + row + column) % 3:
                    wx = x + 10 + column * 22
                    wy = top + 12 + row * 34
                    draw.rectangle((wx, wy, wx + 12, wy + 18), fill=(226, 198, 128, 220))
    return image


def make_portrait_photo() -> Image.Image:
    """A portrait-orientation subject, to prove cover-fit handles both."""
    width, height = 900, 1350
    image = _vertical_gradient((width, height), (44, 62, 92), (128, 96, 108))
    draw = ImageDraw.Draw(image, "RGBA")
    draw.ellipse((250, 210, 650, 610), fill=(232, 200, 172, 255))
    draw.polygon([(190, 1350), (280, 760), (620, 760), (710, 1350)], fill=(38, 74, 122, 255))
    draw.ellipse((300, 300, 360, 350), fill=(40, 44, 52, 255))
    draw.ellipse((540, 300, 600, 350), fill=(40, 44, 52, 255))
    return image


def make_logo() -> Image.Image:
    size = 512
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((0, 0, size - 1, size - 1), radius=96, fill=(217, 45, 32, 255))
    draw.polygon(
        [(150, 356), (150, 156), (256, 156), (362, 300), (362, 156), (400, 156), (400, 356)],
        fill=(255, 255, 255, 255),
    )
    draw.rectangle((150, 386, 400, 410), fill=(255, 255, 255, 190))
    return image


def make_ad_banner() -> Image.Image:
    width, height = 1400, 240
    image = _vertical_gradient((width, height), (17, 94, 89), (13, 60, 58))
    draw = ImageDraw.Draw(image, "RGBA")
    draw.ellipse((-60, -120, 260, 200), fill=(255, 255, 255, 22))
    draw.ellipse((width - 220, 90, width + 120, 430), fill=(255, 255, 255, 18))
    draw.rounded_rectangle((60, 74, 214, 166), radius=18, fill=(245, 197, 66, 255))
    draw.rectangle((262, 92, 700, 116), fill=(255, 255, 255, 235))
    draw.rectangle((262, 132, 560, 150), fill=(255, 255, 255, 150))
    draw.rounded_rectangle((width - 360, 88, width - 80, 152), radius=32, fill=(245, 197, 66, 255))
    return image


def main() -> int:
    ensure_directories()
    assets = get_asset_service()
    ads = get_ad_service()

    from io import BytesIO

    def store(image: Image.Image, kind: str, name: str):
        buffer = BytesIO()
        image.save(buffer, format="PNG")
        return assets.save(buffer.getvalue(), kind, name)

    landscape = store(make_landscape_photo(), "upload", "demo-valley-landscape.png")
    portrait = store(make_portrait_photo(), "upload", "demo-portrait.png")
    logo = store(make_logo(), "logo", "demo-logo.png")
    banner = store(make_ad_banner(), "ad", "demo-banner.png")

    ads.create(
        AdBannerCreate(
            name="Demo sponsor strip",
            asset_id=banner.id,
            advertiser="Demo Advertiser",
            default_position="bottom_strip",
            notes="Generated by scripts/seed_demo.py",
        )
    )

    print("seeded demo assets:")
    for label, record in (
        ("landscape photo", landscape),
        ("portrait photo", portrait),
        ("logo", logo),
        ("ad banner", banner),
    ):
        print(f"  {label:16} {record.id}  {record.width}x{record.height}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
