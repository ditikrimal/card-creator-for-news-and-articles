"""Rasterises a :class:`RenderPlan` to a PNG with Pillow.

This renderer makes no layout decisions.  It walks the plan's draw operations
in order and puts pixels down, which is the same contract the browser preview
renderer follows.

Text is the one place it does real work: because Pillow ships without libraqm
on Windows, ``ImageDraw.text`` cannot shape Devanagari.  Glyphs are shaped with
HarfBuzz in :mod:`app.rendering.text` and rasterised here one at a time with
FreeType.
"""

from __future__ import annotations

import io
import math
from pathlib import Path

import freetype
import numpy as np
from PIL import Image, ImageDraw

from ..models.plan import (
    GradientOp,
    ImageOp,
    LineOp,
    RectOp,
    RenderPlan,
    TextOp,
)
from ..services.assets import AssetService
from . import colors, images
from .fonts import FT_LOCK, get_registry
from .text import shape

#: (family, weight, quantised size, glyph id) -> (coverage bitmap, left, top)
_GLYPH_CACHE: dict[tuple, tuple[np.ndarray, int, int]] = {}
_GLYPH_CACHE_LIMIT = 20000


def render(plan: RenderPlan, assets: AssetService, scale: float = 1.0) -> Image.Image:
    width = max(1, round(plan.width * scale))
    height = max(1, round(plan.height * scale))

    background = colors.parse(plan.background)
    canvas = Image.new("RGBA", (width, height), (background[0], background[1], background[2], 255))

    for op in plan.ops:
        if isinstance(op, RectOp):
            _draw_rect(canvas, op, scale)
        elif isinstance(op, GradientOp):
            _draw_gradient(canvas, op, scale)
        elif isinstance(op, ImageOp):
            _draw_image(canvas, op, assets, scale)
        elif isinstance(op, TextOp):
            draw_text_run(canvas, op, scale)
        elif isinstance(op, LineOp):
            _draw_line(canvas, op, scale)

    return canvas


def render_png(plan: RenderPlan, assets: AssetService, scale: float = 1.0) -> bytes:
    image = render(plan, assets, scale).convert("RGB")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True, compress_level=6)
    return buffer.getvalue()


# --------------------------------------------------------------------- helpers


def _rgba(color: str) -> tuple[int, int, int, int]:
    red, green, blue, alpha = colors.parse(color)
    return red, green, blue, round(max(0.0, min(1.0, alpha)) * 255)


def _corner_flags(op) -> tuple[float, tuple[bool, bool, bool, bool]]:
    """Pillow takes one radius plus per-corner on/off, so fold ours into that.

    The layout engine only ever emits a uniform radius applied to a subset of
    corners, so nothing is lost.
    """
    corners = getattr(op, "corners", None)
    if corners and len(corners) == 4:
        radius = max(corners)
        return radius, tuple(value > 0 for value in corners)  # type: ignore[return-value]
    return float(getattr(op, "radius", 0) or 0), (True, True, True, True)


def _rounded_mask(size: tuple[int, int], radius: float, flags) -> Image.Image:
    mask = Image.new("L", size, 0)
    draw = ImageDraw.Draw(mask)
    radius = min(radius, min(size) / 2)
    if radius <= 0.5:
        draw.rectangle((0, 0, size[0] - 1, size[1] - 1), fill=255)
    else:
        draw.rounded_rectangle(
            (0, 0, size[0] - 1, size[1] - 1), radius=radius, fill=255, corners=flags
        )
    return mask


def _composite(canvas: Image.Image, layer: Image.Image, x: int, y: int) -> None:
    """Alpha-composite ``layer`` onto ``canvas``, clipped to the canvas."""
    if layer.width <= 0 or layer.height <= 0:
        return
    left, top = x, y
    right, bottom = x + layer.width, y + layer.height
    if right <= 0 or bottom <= 0 or left >= canvas.width or top >= canvas.height:
        return

    crop_left = max(-left, 0)
    crop_top = max(-top, 0)
    crop_right = layer.width - max(right - canvas.width, 0)
    crop_bottom = layer.height - max(bottom - canvas.height, 0)
    if crop_right <= crop_left or crop_bottom <= crop_top:
        return

    if (crop_left, crop_top, crop_right, crop_bottom) != (0, 0, layer.width, layer.height):
        layer = layer.crop((crop_left, crop_top, crop_right, crop_bottom))
        left += crop_left
        top += crop_top

    box = (left, top, left + layer.width, top + layer.height)
    canvas.paste(Image.alpha_composite(canvas.crop(box), layer), box)


# ----------------------------------------------------------------- draw: rects


def _draw_rect(canvas: Image.Image, op: RectOp, scale: float) -> None:
    x, y = op.x * scale, op.y * scale
    width, height = op.w * scale, op.h * scale
    if width < 0.5 or height < 0.5:
        return

    left, top = math.floor(x), math.floor(y)
    pixel_w = max(1, round(x + width) - left)
    pixel_h = max(1, round(y + height) - top)

    red, green, blue, alpha = _rgba(op.fill)
    alpha = round(alpha * op.opacity)
    if alpha <= 0:
        return

    radius, flags = _corner_flags(op)
    layer = Image.new("RGBA", (pixel_w, pixel_h), (red, green, blue, alpha))
    if radius > 0.5:
        mask = _rounded_mask((pixel_w, pixel_h), radius * scale, flags)
        layer.putalpha(mask.point(lambda value: value * alpha // 255))
    _composite(canvas, layer, left, top)


def _draw_line(canvas: Image.Image, op: LineOp, scale: float) -> None:
    red, green, blue, alpha = _rgba(op.stroke)
    alpha = round(alpha * op.opacity)
    if alpha <= 0:
        return
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    draw.line(
        (op.x1 * scale, op.y1 * scale, op.x2 * scale, op.y2 * scale),
        fill=(red, green, blue, alpha),
        width=max(1, round(op.width * scale)),
    )
    canvas.alpha_composite(layer)


# ------------------------------------------------------------- draw: gradients


def _draw_gradient(canvas: Image.Image, op: GradientOp, scale: float) -> None:
    x, y = op.x * scale, op.y * scale
    width = max(1, round(op.w * scale))
    height = max(1, round(op.h * scale))
    left, top = math.floor(x), math.floor(y)

    stops = sorted(op.stops, key=lambda stop: stop.offset)
    if not stops:
        return

    axis = height if op.direction == "vertical" else width
    positions = np.linspace(0.0, 1.0, axis, dtype=np.float32)

    offsets = np.array([stop.offset for stop in stops], dtype=np.float32)
    channels = np.array([colors.parse(stop.color) for stop in stops], dtype=np.float32)
    channels[:, 3] *= 255.0

    # Interpolate premultiplied so a fade to fully transparent does not drift
    # toward black through the mid-tones.
    premultiplied = channels.copy()
    premultiplied[:, :3] *= channels[:, 3:4] / 255.0

    ramp = np.stack(
        [np.interp(positions, offsets, premultiplied[:, index]) for index in range(4)],
        axis=-1,
    ).astype(np.float32)

    alpha = np.clip(ramp[:, 3:4], 0, 255)
    with np.errstate(divide="ignore", invalid="ignore"):
        rgb = np.where(alpha > 0, ramp[:, :3] * 255.0 / np.maximum(alpha, 1e-6), 0.0)
    ramp = np.concatenate([np.clip(rgb, 0, 255), alpha], axis=-1).astype(np.uint8)

    if op.direction == "vertical":
        pixels = np.repeat(ramp[:, None, :], width, axis=1)
    else:
        pixels = np.repeat(ramp[None, :, :], height, axis=0)

    layer = Image.fromarray(pixels, "RGBA")
    if op.opacity < 1.0:
        layer.putalpha(layer.getchannel("A").point(lambda v: round(v * op.opacity)))

    radius, flags = _corner_flags(op)
    if radius > 0.5:
        mask = _rounded_mask((width, height), radius * scale, flags)
        existing = layer.getchannel("A")
        layer.putalpha(
            Image.fromarray(
                (
                    np.asarray(existing, dtype=np.uint16) * np.asarray(mask, dtype=np.uint16) // 255
                ).astype(np.uint8),
                "L",
            )
        )

    _composite(canvas, layer, left, top)


# ---------------------------------------------------------------- draw: images


def _draw_image(canvas: Image.Image, op: ImageOp, assets: AssetService, scale: float) -> None:
    path = assets.resolve_path(op.asset_id)
    if path is None:
        return

    width = max(1, round(op.w * scale))
    height = max(1, round(op.h * scale))
    left, top = math.floor(op.x * scale), math.floor(op.y * scale)

    source = images.load_image(Path(path))
    box = (
        max(op.sx, 0.0),
        max(op.sy, 0.0),
        min(op.sx + op.sw, source.width),
        min(op.sy + op.sh, source.height),
    )
    if box[2] - box[0] < 1 or box[3] - box[1] < 1:
        return

    layer = source.resize((width, height), Image.LANCZOS, box=box)
    layer = images.apply_adjustments(layer, op.brightness, op.saturation, op.grayscale)

    radius, flags = _corner_flags(op)
    alpha = layer.getchannel("A")
    if radius > 0.5:
        mask = _rounded_mask((width, height), radius * scale, flags)
        alpha = Image.fromarray(
            (np.asarray(alpha, dtype=np.uint16) * np.asarray(mask, dtype=np.uint16) // 255).astype(
                np.uint8
            ),
            "L",
        )
    if op.opacity < 1.0:
        alpha = alpha.point(lambda value: round(value * op.opacity))
    layer.putalpha(alpha)

    _composite(canvas, layer, left, top)


# ------------------------------------------------------------------ draw: text


def _glyph_bitmap(font, size_px: float, gid: int) -> tuple[np.ndarray, int, int] | None:
    key = (font.family, font.weight, round(size_px * 4), gid)
    cached = _GLYPH_CACHE.get(key)
    if cached is not None:
        return cached

    with FT_LOCK:
        font.set_pixel_size(size_px)
        try:
            font.face.load_glyph(gid, freetype.FT_LOAD_RENDER | freetype.FT_LOAD_TARGET_NORMAL)
        except freetype.FT_Exception:
            return None
        slot = font.face.glyph
        bitmap = slot.bitmap
        rows, cols, pitch = bitmap.rows, bitmap.width, bitmap.pitch
        if rows == 0 or cols == 0:
            coverage = np.zeros((0, 0), dtype=np.uint8)
        else:
            buffer = np.array(bitmap.buffer, dtype=np.uint8).reshape(rows, pitch)
            coverage = buffer[:, :cols].copy()
        entry = (coverage, slot.bitmap_left, slot.bitmap_top)

    if len(_GLYPH_CACHE) > _GLYPH_CACHE_LIMIT:
        _GLYPH_CACHE.clear()
    _GLYPH_CACHE[key] = entry
    return entry


def draw_text_run(canvas: Image.Image, op: TextOp, scale: float = 1.0) -> None:
    """Rasterise one shaped line onto ``canvas``.  Public: scripts reuse it."""
    if not op.text.strip():
        return

    red, green, blue, alpha = _rgba(op.fill)
    alpha = alpha * op.opacity
    if alpha <= 0:
        return

    size = op.size * scale
    tracking = op.tracking * scale
    origin_x = op.x * scale
    baseline_y = op.y * scale

    shaped = shape(op.text, op.family, op.weight)
    if not shaped.glyphs:
        return

    registry = get_registry()
    chain = [registry.load(font.family, op.weight) for font in shaped.fonts]

    # Collect rasterised glyphs first so the coverage mask can be sized exactly.
    placed: list[tuple[np.ndarray, int, int]] = []
    for glyph in shaped.glyphs:
        font = chain[glyph.font_index]
        entry = _glyph_bitmap(font, size, glyph.gid)
        if entry is None or entry[0].size == 0:
            continue
        coverage, bitmap_left, bitmap_top = entry
        pen_x = origin_x + glyph.x * size + tracking * glyph.cluster_order
        pen_y = baseline_y - glyph.y * size
        placed.append((coverage, round(pen_x) + bitmap_left, round(pen_y) - bitmap_top))

    if not placed:
        return

    min_x = min(x for _, x, _ in placed)
    min_y = min(y for _, _, y in placed)
    max_x = max(x + coverage.shape[1] for coverage, x, _ in placed)
    max_y = max(y + coverage.shape[0] for coverage, _, y in placed)

    mask = np.zeros((max_y - min_y, max_x - min_x), dtype=np.uint8)
    for coverage, x, y in placed:
        top, left = y - min_y, x - min_x
        region = mask[top : top + coverage.shape[0], left : left + coverage.shape[1]]
        # Devanagari matras can overlap their base glyph; max keeps the darker
        # coverage instead of double-darkening the intersection.
        np.maximum(region, coverage, out=region)

    if alpha < 255:
        mask = (mask.astype(np.uint16) * round(alpha) // 255).astype(np.uint8)

    layer = Image.new("RGBA", (mask.shape[1], mask.shape[0]), (red, green, blue, 0))
    layer.putalpha(Image.fromarray(mask, "L"))
    _composite(canvas, layer, min_x, min_y)
