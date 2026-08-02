"""Colour parsing and the small token language used by template definitions.

Template JSON never hardcodes a hex value for anything brandable.  It writes
tokens instead::

    "@accent"        -> the resolved accent colour
    "@ink/40"        -> the ink colour at 40% alpha
    "@brand.primary" -> straight from the saved brand profile
    "#0B1220"        -> a literal, for genuinely template-specific colours

Resolution order is design override -> brand profile -> template token ->
literal, which is what lets one template serve many newsrooms.
"""

from __future__ import annotations

import re

RGBA = tuple[int, int, int, float]

_TOKEN = re.compile(r"^@([a-zA-Z0-9_.\-]+)(?:/(\d{1,3}(?:\.\d+)?))?$")

TRANSPARENT: RGBA = (0, 0, 0, 0.0)


def parse(color: str | RGBA | None) -> RGBA:
    """Parse ``#RGB`` / ``#RRGGBB`` / ``#RRGGBBAA`` into an RGBA tuple."""
    if color is None:
        return TRANSPARENT
    if isinstance(color, tuple):
        return color
    value = color.strip()
    if not value or value.lower() in {"none", "transparent"}:
        return TRANSPARENT
    if not value.startswith("#"):
        return TRANSPARENT
    digits = value[1:]
    if len(digits) == 3:
        digits = "".join(char * 2 for char in digits)
    if len(digits) == 6:
        digits += "ff"
    if len(digits) != 8:
        return TRANSPARENT
    try:
        red, green, blue, alpha = (int(digits[i : i + 2], 16) for i in (0, 2, 4, 6))
    except ValueError:
        return TRANSPARENT
    return (red, green, blue, alpha / 255)


def to_hex(rgba: RGBA) -> str:
    red, green, blue, alpha = rgba
    if alpha >= 0.999:
        return f"#{red:02X}{green:02X}{blue:02X}"
    return f"#{red:02X}{green:02X}{blue:02X}{round(max(0.0, min(1.0, alpha)) * 255):02X}"


def with_alpha(color: str | RGBA, alpha: float) -> str:
    red, green, blue, existing = parse(color)
    return to_hex((red, green, blue, max(0.0, min(1.0, existing * alpha))))


def mix(first: str | RGBA, second: str | RGBA, amount: float) -> str:
    """Blend ``first`` toward ``second`` by ``amount`` (0..1)."""
    r1, g1, b1, a1 = parse(first)
    r2, g2, b2, a2 = parse(second)
    amount = max(0.0, min(1.0, amount))
    lerp = lambda x, y: round(x + (y - x) * amount)  # noqa: E731
    return to_hex((lerp(r1, r2), lerp(g1, g2), lerp(b1, b2), a1 + (a2 - a1) * amount))


def _channel_luminance(value: int) -> float:
    normalized = value / 255
    return normalized / 12.92 if normalized <= 0.04045 else ((normalized + 0.055) / 1.055) ** 2.4


def luminance(color: str | RGBA) -> float:
    red, green, blue, _ = parse(color)
    return (
        0.2126 * _channel_luminance(red)
        + 0.7152 * _channel_luminance(green)
        + 0.0722 * _channel_luminance(blue)
    )


def contrast_ratio(first: str | RGBA, second: str | RGBA) -> float:
    a, b = luminance(first), luminance(second)
    lighter, darker = max(a, b), min(a, b)
    return (lighter + 0.05) / (darker + 0.05)


def readable_ink(background: str | RGBA, light: str = "#FFFFFF", dark: str = "#0B1220") -> str:
    """Pick whichever of ``light``/``dark`` reads better on ``background``."""
    return light if contrast_ratio(background, light) >= contrast_ratio(background, dark) else dark


class ColorResolver:
    """Resolves ``@token`` references against a merged token table."""

    def __init__(self, tokens: dict[str, str]) -> None:
        self.tokens = tokens

    def resolve(self, value: str | None, depth: int = 0) -> str:
        if not value:
            return "#00000000"
        value = value.strip()
        if not value.startswith("@"):
            return value if value.startswith("#") else "#00000000"
        if depth > 6:
            return "#00000000"

        match = _TOKEN.match(value)
        if not match:
            return "#00000000"
        name, alpha_percent = match.group(1), match.group(2)

        raw = self.tokens.get(name)
        if raw is None and "." in name:
            # ``@brand.primary`` also matches a flattened ``brand.primary`` key.
            raw = self.tokens.get(name.split(".", 1)[1])
        if raw is None:
            return "#00000000"

        resolved = self.resolve(raw, depth + 1) if raw.startswith("@") else raw
        if alpha_percent is not None:
            return with_alpha(resolved, float(alpha_percent) / 100)
        return resolved
