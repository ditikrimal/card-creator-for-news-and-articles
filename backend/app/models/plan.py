"""The render plan: a flat, resolution-independent display list.

This is the single most important type in the project.  The layout engine turns
a :class:`~app.models.design.DesignSpec` into a ``RenderPlan``, and *both*
renderers consume it:

* ``app.rendering.pillow_renderer`` -> the exported PNG
* the browser's canvas renderer      -> the live preview

Because every layout decision (line breaking, font size, crop rectangles,
positions) is already resolved here, the preview and the export cannot drift
apart.  Neither renderer is allowed to make layout decisions of its own.

All coordinates are in canvas pixels with the origin at the top-left.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field


class Op(BaseModel):
    """Base class for draw operations."""

    model_config = {"populate_by_name": True}


class RectOp(Op):
    op: Literal["rect"] = "rect"
    x: float
    y: float
    w: float
    h: float
    fill: str
    radius: float = 0
    #: Optional per-corner radii, clockwise from top-left.  Overrides ``radius``.
    corners: list[float] | None = None
    opacity: float = 1.0


class GradientStop(BaseModel):
    offset: float
    color: str


class GradientOp(Op):
    """Axis-aligned linear gradient.  Used for image scrims."""

    op: Literal["gradient"] = "gradient"
    x: float
    y: float
    w: float
    h: float
    direction: Literal["vertical", "horizontal"] = "vertical"
    stops: list[GradientStop]
    radius: float = 0
    #: Per-corner radii, clockwise from top-left.  A scrim covering only the
    #: bottom of a rounded photo must round its bottom corners and nothing else.
    corners: list[float] | None = None
    opacity: float = 1.0


class ImageOp(Op):
    """Draw a rectangle of a source image into a rectangle of the canvas.

    The source rectangle (``sx``/``sy``/``sw``/``sh``) is computed server-side
    from the cover-fit and focal-point rules, so both renderers perform the
    identical crop.
    """

    op: Literal["image"] = "image"
    asset_id: str
    src: str
    x: float
    y: float
    w: float
    h: float
    sx: float
    sy: float
    sw: float
    sh: float
    radius: float = 0
    corners: list[float] | None = None
    opacity: float = 1.0
    #: 1.0 is untouched; <1 darkens for text legibility, >1 brightens.
    brightness: float = 1.0
    saturation: float = 1.0
    grayscale: bool = False


class TextOp(Op):
    """A single, already-wrapped line of text positioned on its baseline.

    The layout engine has resolved the font, the size and the exact line
    contents.  ``width`` is the width the server measured with HarfBuzz; the
    browser renderer compares it against its own measurement and corrects any
    residual difference so the two rasterisations stay aligned.
    """

    op: Literal["text"] = "text"
    text: str
    x: float
    #: Baseline y.  Both renderers draw with an alphabetic baseline.
    y: float
    family: str
    weight: int
    size: float
    fill: str
    align: Literal["left", "center", "right"] = "left"
    #: Extra tracking in pixels applied between clusters.
    tracking: float = 0.0
    width: float = 0.0
    opacity: float = 1.0


class LineOp(Op):
    op: Literal["line"] = "line"
    x1: float
    y1: float
    x2: float
    y2: float
    stroke: str
    width: float = 1.0
    opacity: float = 1.0


AnyOp = Annotated[
    RectOp | GradientOp | ImageOp | TextOp | LineOp,
    Field(discriminator="op"),
]


class PlanFont(BaseModel):
    """Font metrics the browser needs to mirror the server's text placement."""

    family: str
    weight: int
    #: The CSS ``font-family`` name the browser must use to match the server's
    #: rasterisation.  Comes from the font registry, not from guesswork.
    css_name: str = ""
    #: Path fragment served by ``/api/fonts/file/{filename}``.
    file: str
    ascent: float
    descent: float
    units_per_em: float


class PlanWarning(BaseModel):
    code: str
    message: str
    severity: Literal["info", "warning"] = "warning"


class HeadlineFit(BaseModel):
    """How comfortably the headline landed, for the studio's length indicator.

    Computed here rather than guessed from a character count in the browser:
    the layout engine already knows the size it settled on, how many lines it
    took and whether anything had to be cut.
    """

    characters: int = 0
    lines: int = 0
    size: float = 0
    max_size: float = 0
    #: Fitted size as a fraction of the template's maximum. 1.0 is the biggest
    #: the headline can ever be drawn.
    fill: float = 1.0
    truncated: bool = False
    #: ``good`` -- comfortable. ``tight`` -- fits, but the type has shrunk.
    #: ``over`` -- had to be cut; the operator must shorten it.
    status: Literal["empty", "good", "tight", "over"] = "empty"


class RenderPlan(BaseModel):
    width: int
    height: int
    background: str
    ops: list[AnyOp]
    fonts: list[PlanFont] = Field(default_factory=list)
    warnings: list[PlanWarning] = Field(default_factory=list)
    #: Echoed back for the UI (which template/theme actually produced this).
    headline: HeadlineFit = Field(default_factory=HeadlineFit)
    template_id: str = ""
    brand_id: str = ""
    safe_margin: float = 0
