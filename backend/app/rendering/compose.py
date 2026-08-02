"""Composes a template, a design and the advertisement system into a plan.

The advertisement is deliberately *not* part of any template definition.  It is
grafted onto the template's root here, so every template -- including ones
added later -- supports every banner position without being edited.  Because
the banner consumes real layout space, the flex section (usually the hero
photo) shrinks to accommodate it, which is what stops the banner from looking
pasted on top of a finished design.
"""

from __future__ import annotations

import copy

from ..branding.presets import get_profile
from ..models.design import DesignSpec, ImageOptions
from ..models.plan import RenderPlan
from ..services.ads import AdService
from ..services.assets import AssetService
from ..templates.registry import TemplateDefinition
from . import colors
from .fonts import FontRegistry
from .layout import DENSITY_STEPS, Box, LayoutContext, measure, place
from .presets import get_preset

#: The editorial safe area, as an inset from the canvas edge.
#:
#: This is not the template's own margin -- several templates are deliberately
#: full-bleed and have a margin of zero. It is the region inside which anything
#: that must not be clipped should sit, and it is what the studio's "Safe area"
#: guide draws. Every template's internal padding is at least this much.
SAFE_AREA_INSET = 40.0

#: Canvas height every template was drawn against.
REFERENCE_HEIGHT = 1350.0

#: Bounds for the auto-derived strip height.  The brief asks for roughly
#: 120-140px; auto-sizing may go outside that when a banner's aspect ratio
#: demands it, but never far enough to unbalance the page.
AD_STRIP_MIN = 84.0
AD_STRIP_MAX = 210.0

#: Frame chrome: padding plus, when shown, the label row and its spacer.
_AD_PADDING_Y = 14 + 16
_AD_PADDING_X = 18 * 2
_AD_LABEL_BLOCK = 15 * 1.25 + 8


def _strip_height(
    design: DesignSpec, aspect: float, content_width: float, max_scale: float = 1.0
) -> float:
    """Height at which the banner spans the full content width uncropped.

    ``max_scale`` raises the ceiling for templates that give advertising more
    room -- the sponsored layout, chiefly. It only lifts the clamp; a short,
    wide banner still gets exactly the height its aspect ratio asks for, since
    stretching a paid creative is never the right answer.
    """
    if not design.ad.auto_height or aspect <= 0:
        return design.ad.height
    inner_width = max(content_width - _AD_PADDING_X, 1.0)
    chrome = _AD_PADDING_Y + (_AD_LABEL_BLOCK if design.ad.show_label else 0.0)
    ceiling = AD_STRIP_MAX * max(max_scale, 1.0)
    return round(min(max(inner_width / aspect + chrome, AD_STRIP_MIN), ceiling))


def _ad_node(design: DesignSpec, asset_id: str, radius: float) -> dict:
    """Build the advertisement frame as a normal layout node."""
    ad = design.ad
    label_row = {
        "type": "row",
        "gap": 10,
        "children": [
            {
                "type": "text",
                "text": ad.label_text or "विज्ञापन",
                "family": "meta",
                "weight": 700,
                "size": 15,
                "tracking": 0.14,
                "transform": "upper",
                "color": "@ink/45",
                "max_lines": 1,
                "width": "auto",
            }
        ],
    }

    children: list[dict] = []
    if ad.show_label:
        children.append(label_row)
        children.append({"type": "spacer", "size": 8})
    children.append(
        {
            "type": "image",
            "source": "ad",
            "asset_id": asset_id,
            "fit": "contain",
            "height": "flex",
            "flex": 1,
            "radius": max(radius - 8, 0),
        }
    )

    return {
        "type": "stack",
        "height": ad.height,  # replaced by the caller for strip positions
        "background": "@ad_surface",
        "radius": radius,
        "padding": [14, 18, 16, 18],
        "gap": 0,
        "alignItems": "center",
        "children": children,
    }


def _sidebar_node(design: DesignSpec, asset_id: str, radius: float) -> dict:
    node = _ad_node(design, asset_id, radius)
    node["height"] = "fill"
    node["padding"] = [18, 14, 18, 14]
    return node


def compose_root(
    template: TemplateDefinition,
    design: DesignSpec,
    assets: AssetService,
    ads: AdService,
    content_width: float,
) -> tuple[dict, str | None]:
    """Return the root node with any advertisement grafted in."""
    root = copy.deepcopy(template.root)
    ad = design.ad
    if not ad.enabled or not ad.banner_id:
        return root, None

    banner = ads.get(ad.banner_id)
    if banner is None or not banner.enabled:
        return root, None
    record = assets.get(banner.asset_id)
    if record is None or assets.resolve_path(banner.asset_id) is None:
        return root, None

    position = ad.position or banner.default_position
    radius = float(template.canvas.get("adRadius", template.canvas.get("radius", 16)))
    gap = float(template.canvas.get("adGap", 28))

    if position == "right_sidebar":
        return (
            {
                "type": "row",
                "gap": gap,
                "alignItems": "stretch",
                "children": [
                    {**root, "width": "flex", "flex": 1, "height": "fill"},
                    {
                        **_sidebar_node(design, banner.asset_id, radius),
                        "width": ad.sidebar_width,
                    },
                ],
            },
            banner.asset_id,
        )

    strip = _ad_node(design, banner.asset_id, radius)
    aspect = record.width / record.height if record.height else 0.0
    strip["height"] = _strip_height(
        design, aspect, content_width, float(template.canvas.get("adScale", 1.0))
    )
    order = (
        [strip, {"type": "spacer", "size": gap}, {**root, "height": "flex", "flex": 1}]
        if position == "top_strip"
        else [{**root, "height": "flex", "flex": 1}, {"type": "spacer", "size": gap}, strip]
    )
    return ({"type": "stack", "gap": 0, "children": order}, banner.asset_id)


def _apply_template_defaults(design: DesignSpec, template: TemplateDefinition) -> DesignSpec:
    """Fill blank fields from the template's defaults without overwriting input.

    A template default applies only while the user has left that control at its
    neutral value -- obituaries desaturate the portrait, event photos darken for
    the overlaid headline -- and steps aside the moment the control is touched.
    Comparing against the model default rather than ``model_fields_set`` matters
    because the studio always sends a complete design object.
    """
    defaults = template.defaults or {}
    if not defaults:
        return design

    patch: dict = {}
    for key in ("category", "kicker", "date_text", "subheadline"):
        if key in defaults and not getattr(design, key, ""):
            patch[key] = defaults[key]

    image_defaults = defaults.get("image") or {}
    if image_defaults:
        neutral = ImageOptions()
        current = design.image.model_dump()
        merged = dict(current)
        for key, value in image_defaults.items():
            if key in current and current[key] == getattr(neutral, key, object()):
                merged[key] = value
        if merged != current:
            patch["image"] = ImageOptions(**merged)

    return design.model_copy(update=patch) if patch else design


def build_plan(
    design: DesignSpec,
    template: TemplateDefinition,
    assets: AssetService,
    ads: AdService,
    fonts: FontRegistry,
) -> RenderPlan:
    """Lay the design out, retrying at tighter densities if it overflows."""
    brand = get_profile(design.brand_id)
    design = _apply_template_defaults(design, template)
    preset = get_preset(design.size_preset)
    margin = float(template.canvas.get("margin", preset.margin))
    canvas = Box(0, 0, preset.width, preset.height)
    content = canvas.inset(margin, margin, margin, margin)
    root_node, banner_asset_id = compose_root(template, design, assets, ads, content.w)

    context: LayoutContext | None = None
    measured = None
    for density in DENSITY_STEPS:
        context = LayoutContext(
            design,
            brand,
            template,
            assets,
            fonts,
            density=density,
            type_scale=preset.type_scale,
            canvas_scale=preset.height / REFERENCE_HEIGHT,
        )
        # The ad frame needs a surface token; derive one if the template has none.
        context.resolver.tokens.setdefault(
            "ad_surface", colors.mix(context.color("@surface"), context.color("@ink"), 0.07)
        )
        measured = measure(root_node, content.w, context)
        if measured.height <= content.h + 0.5:
            break

    assert context is not None and measured is not None
    if measured.height > content.h + 1.5:
        context.warn(
            "content-overflow",
            "There is more content than the canvas can hold. Shorten the "
            "subheadline or turn off the advertisement.",
        )

    place(measured, content, context)

    if banner_asset_id:
        ads.note_use(design.ad.banner_id or "")

    background = context.color(template.canvas.get("background", "@surface"), "#FFFFFF")
    return RenderPlan(
        width=preset.width,
        height=preset.height,
        background=background,
        ops=context.ops,
        fonts=list(context.used_fonts.values()),
        warnings=context.warnings,
        headline=context.headline_fit,
        template_id=template.id,
        brand_id=brand.organization_id,
        safe_margin=float(template.canvas.get("safeArea", SAFE_AREA_INSET)),
    )
