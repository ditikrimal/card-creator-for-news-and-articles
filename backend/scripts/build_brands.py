"""Prepare the committed brand logo assets.

Brand identity is hardcoded, so the logos have to live in the repository rather
than in the upload folder -- Render's free tier has an ephemeral filesystem and
anything uploaded at runtime disappears on the next restart.

Two jobs:

* **Kantipur Health** -- the supplied artwork is a wordmark painted on an opaque
  white rectangle. Composited onto a dark template that shows up as a white box,
  so the white is converted back into alpha and the result trimmed.
* **News Vitto** -- the supplied lockup is a JPEG on a white page, but its mark
  sits on a cream disc, so the background is removed by flood-filling inward
  from the corners rather than by unmultiplying white.

Run:  python scripts/build_brands.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.paths import BRANDS_DIR, ensure_directories  # noqa: E402
from app.models.plan import TextOp  # noqa: E402
from app.rendering.pillow_renderer import draw_text_run  # noqa: E402


def unmultiply_white(image: Image.Image, threshold: int = 246) -> Image.Image:
    """Recover alpha from artwork that was flattened onto white.

    A pixel on white is ``observed = colour*a + 255*(1-a)``. Taking the darkest
    channel as the strongest evidence of coverage gives ``a`` directly, and the
    original colour follows. Anti-aliased edges and drop shadows come back as
    partially transparent rather than as grey fringing.
    """
    rgba = np.asarray(image.convert("RGBA"), dtype=np.float32)
    rgb = rgba[..., :3]

    alpha = 1.0 - rgb.min(axis=2) / 255.0
    alpha[alpha < (1.0 - threshold / 255.0)] = 0.0

    safe = np.maximum(alpha, 1e-4)[..., None]
    colour = (rgb - 255.0 * (1.0 - safe)) / safe
    colour = np.clip(colour, 0, 255)
    colour[alpha <= 0] = 255

    out = np.concatenate([colour, (alpha * 255)[..., None]], axis=2)
    return Image.fromarray(out.astype(np.uint8), "RGBA")


def remove_outer_background(image: Image.Image, tolerance: int = 20) -> Image.Image:
    """Knock out the page the logo was scanned on, keeping enclosed colour.

    ``unmultiply_white`` is wrong for artwork with light areas *inside* it --
    News Vitto's mark sits on a cream disc, which that approach would dissolve.
    Flood-filling inward from the corners only removes background that is
    actually connected to the edge, so interior light colour survives.
    """
    rgb = image.convert("RGB")
    width, height = rgb.size
    sentinel = (255, 0, 255)  # magenta: not present in any newsroom mark

    work = rgb.copy()
    for corner in ((0, 0), (width - 1, 0), (0, height - 1), (width - 1, height - 1)):
        ImageDraw.floodfill(work, corner, sentinel, thresh=tolerance)

    background = np.all(np.asarray(work) == sentinel, axis=-1)
    alpha = np.where(background, 0, 255).astype(np.uint8)

    result = rgb.convert("RGBA")
    # A slight blur re-creates the anti-aliased edge the hard mask destroyed.
    result.putalpha(Image.fromarray(alpha, "L").filter(ImageFilter.GaussianBlur(0.7)))
    return result


def trim(image: Image.Image, padding: int = 6) -> Image.Image:
    """Crop to the visible artwork, keeping a little breathing room."""
    bbox = image.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
    if not bbox:
        return image
    left, top, right, bottom = bbox
    left = max(left - padding, 0)
    top = max(top - padding, 0)
    right = min(right + padding, image.width)
    bottom = min(bottom + padding, image.height)
    return image.crop((left, top, right, bottom))


#: Logos are drawn at roughly 320px wide in a header and 2x on export, so
#: anything beyond this is bytes in the image for no visible gain.
MAX_LOGO_WIDTH = 1100


def downscale(image: Image.Image) -> Image.Image:
    if image.width <= MAX_LOGO_WIDTH:
        return image
    height = round(image.height * MAX_LOGO_WIDTH / image.width)
    return image.resize((MAX_LOGO_WIDTH, height), Image.LANCZOS)


def build_kantipur(source: Path, target: Path) -> bool:
    if not source.is_file():
        # The generated logo is committed, so a clone without the original
        # artwork is normal and not an error.
        if target.is_file():
            print(f"  -> {target.name} already present, leaving it alone")
            return True
        print(f"  ! source logo missing: {source}")
        return False
    logo = downscale(trim(unmultiply_white(Image.open(source))))
    logo.save(target, optimize=True)
    print(f"  -> {target.name}  {logo.width}x{logo.height}")
    return True


def build_news_vitto(source: Path, target: Path) -> bool:
    """Prepare the supplied lockup: knock out the page, trim, downscale."""
    if source.is_file():
        logo = downscale(trim(remove_outer_background(Image.open(source)), padding=8))
        logo.save(target, optimize=True)
        print(f"  -> {target.name}  {logo.width}x{logo.height}")
        return True

    if target.is_file():
        print(f"  -> {target.name} already present, leaving it alone")
        return True

    width, height = 1500, 420
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))

    navy, orange = "#10243E", "#F26522"

    # An orange keyline anchors the lockup and echoes the accent colour.
    bar = Image.new("RGBA", (16, 232), (242, 101, 34, 255))
    canvas.alpha_composite(bar, (48, 84))

    draw_text_run(
        canvas,
        TextOp(
            text="न्यूज भिट्टो",
            x=100,
            y=232,
            family="noto-sans-devanagari",
            weight=800,
            size=132,
            fill=navy,
        ),
        scale=1.0,
    )
    draw_text_run(
        canvas,
        TextOp(
            text="NEWS VITTO",
            x=104,
            y=310,
            family="inter",
            weight=700,
            size=52,
            fill=orange,
            tracking=9.0,
        ),
        scale=1.0,
    )

    canvas = downscale(trim(canvas, padding=10))
    canvas.save(target, optimize=True)
    print(f"  -> {target.name}  {canvas.width}x{canvas.height}  (generated placeholder)")
    return True


def main() -> int:
    ensure_directories()
    BRANDS_DIR.mkdir(parents=True, exist_ok=True)
    sources = Path(__file__).resolve().parents[1] / "assets" / "logos"

    print("Kantipur Health:")
    kantipur_source = next(
        (p for p in sources.glob("*.png") if "kanti" in p.name.lower()),
        sources / "uNf6tQHF47Jw.png",
    )
    build_kantipur(kantipur_source, BRANDS_DIR / "kantipur-health.png")

    print("News Vitto:")
    vitto_source = next(
        (p for p in sources.glob("news-vitto-source.*")), sources / "news-vitto-source.jpg"
    )
    build_news_vitto(vitto_source, BRANDS_DIR / "news-vitto.png")

    print(f"\nbrand logos in {BRANDS_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
