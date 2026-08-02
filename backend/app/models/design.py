"""The design specification -- everything the UI sends to render one thumbnail.

Two tiers, deliberately:

* The ordinary fields are **content**. A newsroom fills those in and the result
  is already designed.
* :class:`ThemeOverrides` and the photo controls are **advanced**. They live
  behind a collapsed section in the studio, are all ``None`` by default, and
  every one of them defers to the template until it is touched.

That split is the whole product: the operator makes content decisions, the
application makes design decisions -- unless it gets one wrong, and then there
is a way out.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from .assets import AdPosition
from .common import HexColor, Unit

#: Pre-filled into the footer. Editable, but this is what almost every post says.
DEFAULT_FOOTER_TEXT = "विस्तृत कमेन्टमा"


class FocalPoint(BaseModel):
    """Normalised point the hero crop keeps in frame. ``0.5, 0.5`` is centre."""

    x: Unit = 0.5
    y: Unit = 0.4  # slightly above centre: faces usually sit in the upper half


class ImageOptions(BaseModel):
    """Photo treatment.

    Only ``focal`` is on the main panel -- which part of the picture matters is
    a content decision. The rest are template defaults, exposed under Advanced.
    """

    focal: FocalPoint = Field(default_factory=FocalPoint)
    #: Below 1 darkens the photo so overlaid text stays legible.
    brightness: float = Field(default=1.0, ge=0.4, le=1.4)
    saturation: float = Field(default=1.0, ge=0.0, le=2.0)
    grayscale: bool = False
    radius: float | None = Field(default=None, ge=0, le=96)
    scrim: bool | None = None
    scrim_strength: float = Field(default=1.0, ge=0.0, le=1.6)


class ThemeOverrides(BaseModel):
    """Advanced colour overrides. ``None`` means "use the template and brand"."""

    accent: HexColor | None = None
    surface: HexColor | None = None
    ink: HexColor | None = None
    muted: HexColor | None = None
    #: Hairlines, dividers and badge borders.
    hairline: HexColor | None = None

    def is_empty(self) -> bool:
        return not any(self.model_dump().values())


class AdSettings(BaseModel):
    enabled: bool = False
    banner_id: str | None = None
    position: AdPosition | None = None
    #: Derive the strip height from the banner's aspect ratio so the creative
    #: fills the width and is never cropped.
    auto_height: bool = True
    height: float = Field(default=128, ge=80, le=220)
    sidebar_width: float = Field(default=180, ge=120, le=320)
    show_label: bool = True
    label_text: str = "विज्ञापन"


class DesignSpec(BaseModel):
    template_id: str = "editorial"
    brand_id: str = "kantipur-health"

    headline: str = ""
    category: str = ""
    #: Pre-filled with today's Bikram Sambat date, but editable for back-dated
    #: or scheduled stories.
    date_text: str = ""
    footer_text: str = DEFAULT_FOOTER_TEXT

    #: Scales the headline type the template asked for. 1.0 is the template's
    #: own sizing; lower values are for headlines that need to breathe.
    headline_scale: float = Field(default=1.0, ge=0.55, le=1.0)
    #: Scales the masthead. Multiplies the brand's own logo scale, so the
    #: control means the same thing whichever newsroom is selected.
    logo_scale: float = Field(default=1.0, ge=0.5, le=1.8)

    image_asset_id: str | None = None
    image: ImageOptions = Field(default_factory=ImageOptions)

    ad: AdSettings = Field(default_factory=AdSettings)
    theme: ThemeOverrides = Field(default_factory=ThemeOverrides)

    #: Canvas preset key -- see ``app.rendering.presets``.
    size_preset: str = "fb-portrait"


class RenderRequest(BaseModel):
    design: DesignSpec


class ExportRequest(RenderRequest):
    #: 1 exports at the preset's native size; 2 doubles it.
    scale: float = Field(default=1.0, ge=0.5, le=3.0)
    filename: str | None = None
