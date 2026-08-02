"""Canvas presets, grouped by the platform the post is going to.

Templates are authored against ``fb-portrait``. Because the layout engine is
proportional -- one section absorbs the slack -- the same definitions re-flow
into every other size without per-preset authoring.

``type_scale`` is the one thing that does not follow automatically. A headline
sized for 1350px of height is absurd on a 720px YouTube thumbnail, so each
preset carries a multiplier applied to every type size in the template. It is
not derived from the height ratio, which would over-shrink: a landscape canvas
is wider, so its lines hold more words at a given size.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CanvasPreset:
    key: str
    label: str
    platform: str
    width: int
    height: int
    margin: int
    #: Multiplies every type size. 1.0 is the size templates were drawn at.
    type_scale: float = 1.0
    note: str = ""

    @property
    def aspect_label(self) -> str:
        return f"{self.width} × {self.height}"


PRESETS: dict[str, CanvasPreset] = {
    "fb-portrait": CanvasPreset(
        "fb-portrait", "Feed post", "Facebook", 1080, 1350, 48, 1.0, "Takes the most space"
    ),
    "fb-square": CanvasPreset(
        "fb-square", "Square", "Facebook", 1080, 1080, 48, 0.94, "Safe everywhere"
    ),
    "fb-link": CanvasPreset(
        "fb-link", "Shared link", "Facebook", 1200, 630, 44, 0.66, "Link preview card"
    ),
    "ig-portrait": CanvasPreset(
        "ig-portrait", "Feed post", "Instagram", 1080, 1350, 48, 1.0, "Portrait 4:5"
    ),
    "ig-square": CanvasPreset(
        "ig-square", "Square", "Instagram", 1080, 1080, 48, 0.94, "Classic 1:1"
    ),
    "ig-story": CanvasPreset(
        "ig-story", "Story / Reel", "Instagram", 1080, 1920, 64, 1.12, "Full screen 9:16"
    ),
    "yt-thumbnail": CanvasPreset(
        "yt-thumbnail", "Thumbnail", "YouTube", 1280, 720, 44, 0.70, "Video thumbnail 16:9"
    ),
    "yt-community": CanvasPreset(
        "yt-community", "Community post", "YouTube", 1080, 1080, 48, 0.94, "Square community post"
    ),
    "web-og": CanvasPreset(
        "web-og", "Open Graph", "Website", 1200, 630, 44, 0.66, "Share card for your site"
    ),
    "web-banner": CanvasPreset(
        "web-banner", "Article banner", "Website", 1600, 900, 52, 0.74, "Wide article header"
    ),
}

DEFAULT_PRESET = "fb-portrait"

#: Platform display order for the picker.
PLATFORMS = ["Facebook", "Instagram", "YouTube", "Website"]


def get_preset(key: str | None) -> CanvasPreset:
    return PRESETS.get(key or DEFAULT_PRESET, PRESETS[DEFAULT_PRESET])


def describe() -> list[dict]:
    return [
        {
            "key": preset.key,
            "label": preset.label,
            "platform": preset.platform,
            "width": preset.width,
            "height": preset.height,
            "note": preset.note,
        }
        for preset in sorted(
            PRESETS.values(),
            key=lambda p: PLATFORMS.index(p.platform) if p.platform in PLATFORMS else 99,
        )
    ]
