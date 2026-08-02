"""Image geometry and pixel adjustments.

The crop rectangle is computed here, once, and travels in the render plan as
plain numbers.  Both renderers then perform the identical source-rect to
dest-rect blit, so the preview and the export frame the photo the same way.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageEnhance

Image.MAX_IMAGE_PIXELS = 120_000_000


@dataclass(frozen=True)
class CropRect:
    sx: float
    sy: float
    sw: float
    sh: float


def cover_crop(
    src_w: float,
    src_h: float,
    dst_w: float,
    dst_h: float,
    focal_x: float = 0.5,
    focal_y: float = 0.4,
) -> CropRect:
    """Largest source rectangle with the destination's aspect ratio.

    The window is centred on the focal point and then pushed back inside the
    image bounds, so a focal point near an edge still yields a full crop rather
    than letterboxing.
    """
    if src_w <= 0 or src_h <= 0 or dst_w <= 0 or dst_h <= 0:
        return CropRect(0, 0, max(src_w, 1), max(src_h, 1))

    target = dst_w / dst_h
    source = src_w / src_h

    if source > target:
        # Source is wider: full height, crop the sides.
        window_h = src_h
        window_w = src_h * target
    else:
        window_w = src_w
        window_h = src_w / target

    sx = focal_x * src_w - window_w / 2
    sy = focal_y * src_h - window_h / 2
    sx = min(max(sx, 0.0), max(src_w - window_w, 0.0))
    sy = min(max(sy, 0.0), max(src_h - window_h, 0.0))

    return CropRect(sx=sx, sy=sy, sw=window_w, sh=window_h)


def contain_size(src_w: float, src_h: float, box_w: float, box_h: float) -> tuple[float, float]:
    """Scale to fit inside a box without cropping (used for logos and ads)."""
    if src_w <= 0 or src_h <= 0:
        return 0.0, 0.0
    scale = min(box_w / src_w, box_h / src_h)
    return src_w * scale, src_h * scale


@lru_cache(maxsize=48)
def _load_cached(path: str, mtime: float, size: int) -> Image.Image:
    with Image.open(path) as handle:
        handle.load()
        image = handle.convert("RGBA")
    return image


def load_image(path: Path) -> Image.Image:
    """Open an image as RGBA, cached on (path, mtime, size)."""
    stat = path.stat()
    return _load_cached(str(path), stat.st_mtime, stat.st_size)


def probe_size(path: Path) -> tuple[int, int]:
    with Image.open(path) as handle:
        return handle.size


def apply_adjustments(
    image: Image.Image,
    brightness: float = 1.0,
    saturation: float = 1.0,
    grayscale: bool = False,
) -> Image.Image:
    """Apply the same adjustments the browser preview applies via CSS filters."""
    result = image
    if grayscale:
        alpha = result.getchannel("A")
        result = result.convert("L").convert("RGBA")
        result.putalpha(alpha)
    elif abs(saturation - 1.0) > 1e-3:
        result = ImageEnhance.Color(result).enhance(saturation)
    if abs(brightness - 1.0) > 1e-3:
        result = ImageEnhance.Brightness(result).enhance(brightness)
    return result
