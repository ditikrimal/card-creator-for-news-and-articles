"""The layout engine.

Turns a template definition plus a :class:`DesignSpec` into a
:class:`RenderPlan`.  This is the only place in the codebase that decides where
anything goes; both renderers are dumb replayers of what comes out of here.

The engine is a small vertical/horizontal flow solver:

* a node is ``auto`` (sized by its content), a fixed number, or ``flex``
* exactly one node per template is normally ``flex`` -- the hero image -- so it
  absorbs whatever space the headline and the advertisement leave behind
* if the fixed content still cannot fit, ``build_plan`` retries at successively
  tighter densities, trimming whitespace before it trims type

That last loop is what the brief calls "dynamic spacing adjustment": a
three-line headline with an advertisement enabled compresses gracefully instead
of overflowing the canvas.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..models.brand import BrandProfile
from ..models.design import DesignSpec
from ..models.plan import (
    AnyOp,
    GradientOp,
    GradientStop,
    HeadlineFit,
    ImageOp,
    LineOp,
    PlanFont,
    PlanWarning,
    RectOp,
    TextOp,
)
from ..services.assets import AssetService
from ..templates.registry import TemplateDefinition
from . import colors, images
from .fonts import FontRegistry
from .text import TextStyle, fit_text, has_complex_script
from .text import measure as measure_text

#: Densities tried in order when the fixed content overflows the canvas.
DENSITY_STEPS = (1.0, 0.94, 0.88, 0.82, 0.76, 0.70)


@dataclass(frozen=True)
class Box:
    x: float
    y: float
    w: float
    h: float

    def inset(self, top: float, right: float, bottom: float, left: float) -> Box:
        return Box(
            x=self.x + left,
            y=self.y + top,
            w=max(self.w - left - right, 0.0),
            h=max(self.h - top - bottom, 0.0),
        )

    @property
    def bottom(self) -> float:
        return self.y + self.h

    @property
    def right(self) -> float:
        return self.x + self.w


@dataclass
class Measured:
    node: dict
    kind: str
    width: float = 0.0
    height: float = 0.0
    flex: float = 0.0
    min_height: float = 0.0
    visible: bool = True
    children: list[Measured] = field(default_factory=list)
    data: dict = field(default_factory=dict)


def _edges(value: Any, default: float = 0.0) -> tuple[float, float, float, float]:
    """Normalise a CSS-ish padding value into (top, right, bottom, left)."""
    if value is None:
        return (default,) * 4
    if isinstance(value, (int, float)):
        return (float(value),) * 4
    if isinstance(value, (list, tuple)):
        parts = [float(part) for part in value]
        if len(parts) == 1:
            return (parts[0],) * 4
        if len(parts) == 2:
            return (parts[0], parts[1], parts[0], parts[1])
        if len(parts) == 3:
            return (parts[0], parts[1], parts[2], parts[1])
        if len(parts) >= 4:
            return (parts[0], parts[1], parts[2], parts[3])
    return (default,) * 4


class LayoutContext:
    def __init__(
        self,
        design: DesignSpec,
        brand: BrandProfile,
        template: TemplateDefinition,
        assets: AssetService,
        fonts: FontRegistry,
        density: float = 1.0,
        type_scale: float = 1.0,
        canvas_scale: float = 1.0,
    ) -> None:
        self.design = design
        self.brand = brand
        self.template = template
        self.assets = assets
        self.fonts = fonts
        self.density = density
        # Canvas presets shrink type for landscape formats.
        self.canvas_type_scale = type_scale
        # Vertical dimensions are authored against a 1350px canvas. On a
        # 720px YouTube thumbnail a literal 740px hero minimum is taller than
        # the whole canvas, so fixed heights are read as proportions of the
        # height they were drawn for.
        self.canvas_scale = canvas_scale
        self.ops: list[AnyOp] = []
        self.warnings: list[PlanWarning] = []
        self.used_fonts: dict[tuple[str, int], PlanFont] = {}
        self.headline_fit = HeadlineFit()
        self.resolver = colors.ColorResolver(self._token_table())

    # ------------------------------------------------------------------ tokens

    def _token_table(self) -> dict[str, str]:
        """The brand preset supplies colour; the template names and shapes it.

        A template writes ``@accent`` and gets whichever brand is selected. It
        may also pin a literal where the colour carries meaning rather than
        identity -- an alert red, a memorial grey.
        """
        palette = self.brand.palette
        table: dict[str, str] = {
            "brand.primary": palette.primary,
            "brand.accent": palette.accent,
            "brand.ink": palette.ink,
            "brand.surface": palette.surface,
            "brand.muted": palette.muted,
        }
        table.update({key: str(value) for key, value in self.template.tokens.items()})

        # Advanced overrides win over both. Each is None until touched.
        overrides = getattr(self.design, "theme", None)
        if overrides is not None:
            for name in ("accent", "surface", "ink", "muted", "hairline"):
                value = getattr(overrides, name, None)
                if value:
                    table[name] = value

        table.setdefault("accent", palette.accent)
        table.setdefault("surface", "#FFFFFF")
        table.setdefault("ink", "#0B1220")
        table.setdefault("muted", palette.muted)
        table.setdefault("white", "#FFFFFF")
        table.setdefault("black", "#000000")
        return table

    def color(self, value: str | None, fallback: str = "#00000000") -> str:
        if value is None:
            return fallback
        resolved = self.resolver.resolve(value)
        return resolved if resolved != "#00000000" or value in {"none", None} else fallback

    # ------------------------------------------------------------------ values

    def field_value(self, name: str | None, literal: str | None = None) -> str:
        if literal is not None:
            return str(literal)
        if not name:
            return ""
        if name.startswith("brand."):
            return str(getattr(self.brand, name.split(".", 1)[1], "") or "")
        return str(getattr(self.design, name, "") or "")

    def flag(self, expression: str | None) -> bool:
        if not expression:
            return True
        negate = expression.startswith("!")
        path = expression.lstrip("!")
        root: Any = self.design
        if path.startswith("brand."):
            root, path = self.brand, path.split(".", 1)[1]
        elif path.startswith("design."):
            path = path.split(".", 1)[1]
        value: Any = root
        for part in path.split("."):
            value = getattr(value, part, None)
            if value is None:
                break
        result = bool(value)
        return not result if negate else result

    # ------------------------------------------------------------------- fonts

    def family_for(self, role: str | None) -> str:
        role = role or "body"
        if role in self.template.font_roles:
            return self.fonts.resolve_family(self.template.font_roles[role])
        typography = self.brand.typography
        if role == "display":
            return self.fonts.resolve_family(typography.display_family)
        if role in {"body", "meta", "ui"}:
            return self.fonts.resolve_family(typography.body_family)
        return self.fonts.resolve_family(role)

    def note_font(self, family: str, weight: int) -> tuple[str, int]:
        font = self.fonts.load(family, weight)
        key = (font.family, font.weight)
        if key not in self.used_fonts:
            self.used_fonts[key] = PlanFont(
                family=font.family,
                weight=font.weight,
                css_name=self.fonts.families[font.family].css_name,
                file=font.filename,
                ascent=font.ascent,
                descent=font.descent,
                units_per_em=font.units_per_em,
            )
        return key

    def record_headline_fit(self, text: str, fitted, max_size: float) -> None:
        """Capture how much the headline had to shrink to fit its box."""
        fill = (fitted.size / max_size) if max_size > 0 else 1.0
        if fitted.truncated:
            status = "over"
        elif fill >= 0.72 and fitted.lines and len(fitted.lines) <= 2 or fill >= 0.6:
            status = "good"
        elif fill >= 0.42:
            status = "tight"
        else:
            status = "over"
        self.headline_fit = HeadlineFit(
            characters=len(text),
            lines=len(fitted.lines),
            size=round(fitted.size, 1),
            max_size=round(max_size, 1),
            fill=round(fill, 3),
            truncated=fitted.truncated,
            status=status,
        )

    def warn(self, code: str, message: str, severity: str = "warning") -> None:
        if not any(existing.code == code for existing in self.warnings):
            self.warnings.append(PlanWarning(code=code, message=message, severity=severity))

    # ------------------------------------------------------------------ scales

    def gap(self, value: float) -> float:
        """Whitespace shrinks faster than type when the canvas gets tight."""
        return float(value) * (self.density**1.7)

    def type_scale(self, value: float) -> float:
        return float(value) * self.density * self.canvas_type_scale

    def px(self, value: float) -> float:
        """A vertical dimension authored at the reference canvas height."""
        return float(value) * self.canvas_scale


# ============================================================== text utilities


def _transform(text: str, mode: str | None) -> str:
    if mode == "upper":
        return text.upper()
    if mode == "lower":
        return text.lower()
    return text


def _style_for(node: dict, ctx: LayoutContext, text: str = "") -> TextStyle:
    tracking = float(node.get("tracking", 0.0))
    # Letter-spacing a Devanagari label would pull its conjuncts apart, so the
    # template's tracking only applies to scripts that can take it.
    if tracking and has_complex_script(text):
        tracking = 0.0
    return TextStyle(
        family=ctx.family_for(node.get("family")),
        weight=int(node.get("weight", 400)),
        tracking=tracking,
        line_height=float(node.get("lineHeight", node.get("line_height", 1.25))),
    )


def _size_range(node: dict, ctx: LayoutContext) -> tuple[float, float]:
    raw = node.get("size", 24)
    if isinstance(raw, (list, tuple)) and len(raw) >= 2:
        low, high = float(raw[0]), float(raw[1])
    else:
        low = high = float(raw)
    return ctx.type_scale(low), ctx.type_scale(high)


# ================================================================== measurement


def measure(node: dict, avail_w: float, ctx: LayoutContext) -> Measured:
    kind = node.get("type", "spacer")
    if not ctx.flag(node.get("visibleIf", node.get("visible_if"))):
        return Measured(node=node, kind=kind, visible=False)

    handler = _MEASURERS.get(kind)
    if handler is None:
        return Measured(node=node, kind=kind, visible=False)
    measured = handler(node, avail_w, ctx)

    declared = node.get("height")
    if isinstance(declared, (int, float)):
        # An image resolves its own box in _measure_image -- brand scale, the
        # operator's logo size, then contain-fit. Stamping the declared height
        # back over that would undo all three.
        if measured.kind != "image":
            measured.height = ctx.px(declared)
    elif declared == "flex":
        measured.flex = float(node.get("flex", 1))
        measured.min_height = ctx.px(node.get("minHeight", node.get("min_height", 0)))
        measured.height = measured.min_height
    return measured


def _measure_spacer(node: dict, avail_w: float, ctx: LayoutContext) -> Measured:
    return Measured(
        node=node,
        kind="spacer",
        width=avail_w,
        height=ctx.gap(node.get("size", node.get("height", 16))),
    )


def _measure_rule(node: dict, avail_w: float, ctx: LayoutContext) -> Measured:
    thickness = float(node.get("thickness", 1))
    declared = node.get("width", "fill")
    width = avail_w if declared in (None, "fill", "flex") else float(declared)
    return Measured(node=node, kind="rule", width=min(width, avail_w), height=thickness)


def _measure_text(node: dict, avail_w: float, ctx: LayoutContext) -> Measured:
    raw = ctx.field_value(node.get("field"), node.get("text"))
    raw = _transform(raw.strip(), node.get("transform"))
    has_content = bool(raw)
    hide_if_empty = node.get("hideIfEmpty", node.get("hide_if_empty", True))
    if not raw:
        placeholder = node.get("placeholder")
        if placeholder and not hide_if_empty:
            raw = str(placeholder)
        else:
            return Measured(node=node, kind="text", visible=False)

    style = _style_for(node, ctx, raw)
    min_size, max_size = _size_range(node, ctx)
    max_lines = int(node.get("maxLines", node.get("max_lines", 3)))
    fitted = fit_text(
        raw,
        style,
        avail_w,
        max_lines=max_lines,
        min_size=min_size,
        max_size=max_size,
        balance=bool(node.get("balance", True)),
    )
    if node.get("field") == "headline":
        if has_content:
            # Guide text is not a headline; measuring it would show a false
            # reading. The metric is taken *before* the size control is applied,
            # because the meter reports whether the headline is a good length --
            # not whether the operator chose to set it smaller.
            ctx.record_headline_fit(raw, fitted, max_size)

        # The size control scales the size the fitter actually landed on, not
        # the ceiling it was allowed. A headline is usually already limited by
        # width rather than by the ceiling, so lowering the ceiling would often
        # do nothing at all -- and a control that does nothing is worse than no
        # control.
        factor = max(0.4, min(float(getattr(ctx.design, "headline_scale", 1.0) or 1.0), 1.0))
        if factor < 0.999 and fitted.lines:
            target = fitted.size * factor
            fitted = fit_text(
                raw,
                style,
                avail_w,
                max_lines=max_lines,
                min_size=min(min_size, target),
                max_size=target,
                balance=bool(node.get("balance", True)),
            )

    if fitted.truncated:
        ctx.warn(
            "text-truncated",
            "The headline was too long and had to be shortened. Try fewer words.",
        )

    natural = max((line.width for line in fitted.lines), default=0.0)
    return Measured(
        node=node,
        kind="text",
        width=min(natural, avail_w) if node.get("width") == "auto" else avail_w,
        height=fitted.height,
        data={"fitted": fitted, "style": style},
    )


def _measure_badge(node: dict, avail_w: float, ctx: LayoutContext) -> Measured:
    raw = ctx.field_value(node.get("field"), node.get("text")).strip()
    raw = _transform(raw, node.get("transform"))
    if not raw:
        return Measured(node=node, kind="badge", visible=False)

    style = _style_for(node, ctx, raw)
    _, size = _size_range(node, ctx)
    top, right, bottom, left = _edges(node.get("padding", [10, 18]))

    # Shrink the label rather than let a long category blow out the row.
    text_width = measure_text(raw, style, size)
    max_text = max(avail_w - left - right, 24.0)
    if text_width > max_text and text_width > 0:
        size = max(size * (max_text / text_width), 10.0)
        text_width = measure_text(raw, style, size)

    font = ctx.fonts.load(style.family, style.weight)
    cap_height = (font.ascent + font.descent) * size
    height = cap_height + top + bottom

    return Measured(
        node=node,
        kind="badge",
        width=min(text_width + left + right, avail_w),
        height=height,
        data={"text": raw, "style": style, "size": size, "padding": (top, right, bottom, left)},
    )


def _measure_image(node: dict, avail_w: float, ctx: LayoutContext) -> Measured:
    source = node.get("source", "hero")
    asset_id = node.get("assetId") or node.get("asset_id")
    if asset_id is None:
        if source == "hero":
            asset_id = ctx.design.image_asset_id
        elif source == "logo":
            # The masthead is part of the hardcoded brand identity, so there is
            # no per-design switch for it.
            asset_id = ctx.brand.logo_asset_id

    record = ctx.assets.get(asset_id) if asset_id else None
    path = ctx.assets.resolve_path(asset_id) if record else None
    if record is not None and path is None:
        record = None

    optional = node.get("optional", source == "logo")
    if record is None and optional:
        return Measured(node=node, kind="image", visible=False)

    declared_w = node.get("width")
    width = avail_w
    if isinstance(declared_w, (int, float)):
        width = float(declared_w)

    height = ctx.px(node.get("height")) if isinstance(node.get("height"), (int, float)) else 0.0
    fit = node.get("fit", "cover")

    # A brand may need more or less room than the template's nominal box: a
    # stacked, nearly square lockup reads heavier than a wide wordmark at the
    # same height.
    if source == "logo":
        brand_scale = float(getattr(ctx.brand, "logo_scale", 1.0) or 1.0)
        design_scale = float(getattr(ctx.design, "logo_scale", 1.0) or 1.0)
        scale = max(0.2, min(brand_scale * design_scale, 3.0))
        width *= scale
        height *= scale

    if record is not None and fit == "contain" and height:
        # The declared box is a *maximum*. A square lockup offered a wide slot
        # needs only a fraction of it, and keeping the full slot would leave the
        # logo centred in a gap rather than flush with the margin.
        fitted_width, fitted_height = images.contain_size(
            record.width, record.height, width, height
        )
        width = min(fitted_width, avail_w)
        height = fitted_height

    measured = Measured(
        node=node,
        kind="image",
        width=width,
        height=height,
        data={"record": record, "fit": fit, "source": source},
    )

    measured.data["overlays"] = []
    for spec in _overlay_specs(node):
        top, right, bottom, left = _edges(spec.get("padding", 24))
        children = [
            measure(child, max(width - left - right, 1.0), ctx)
            for child in spec.get("children", [])
        ]
        measured.data["overlays"].append((spec, children))
        measured.children.extend(children)
    return measured


def _overlay_specs(node: dict) -> list[dict]:
    """Overlay groups on an image, each with its own anchor.

    A photo often needs content at both ends -- masthead and date at the top,
    headline at the bottom -- so an image accepts a list. ``overlay`` remains
    valid shorthand for a single group.
    """
    specs = node.get("overlays")
    if isinstance(specs, list):
        return [spec for spec in specs if isinstance(spec, dict)]
    single = node.get("overlay")
    return [single] if isinstance(single, dict) else []


def _measure_stack(node: dict, avail_w: float, ctx: LayoutContext) -> Measured:
    top, right, bottom, left = _edges(node.get("padding"))
    top, right = ctx.gap(top), ctx.gap(right)
    bottom, left = ctx.gap(bottom), ctx.gap(left)
    content_w = max(avail_w - left - right, 1.0)
    gap = ctx.gap(node.get("gap", 0))

    children = [measure(child, content_w, ctx) for child in node.get("children", [])]
    visible = [child for child in children if child.visible]

    intrinsic = sum(child.height for child in visible)
    intrinsic += gap * max(len(visible) - 1, 0)
    intrinsic += top + bottom

    return Measured(
        node=node,
        kind="stack",
        width=avail_w,
        height=intrinsic,
        children=children,
        data={"padding": (top, right, bottom, left), "gap": gap, "content_w": content_w},
    )


def _measure_row(node: dict, avail_w: float, ctx: LayoutContext) -> Measured:
    top, right, bottom, left = _edges(node.get("padding"))
    top, right = ctx.gap(top), ctx.gap(right)
    bottom, left = ctx.gap(bottom), ctx.gap(left)
    content_w = max(avail_w - left - right, 1.0)
    gap = ctx.gap(node.get("gap", 16))

    raw_children = node.get("children", [])
    # Pass 1: intrinsic widths, with flex children deferred.
    provisional = [measure(child, content_w, ctx) for child in raw_children]
    visible_indexes = [i for i, child in enumerate(provisional) if child.visible]

    flex_indexes: list[int] = []
    widths: dict[int, float] = {}
    for index in visible_indexes:
        child_node = raw_children[index]
        declared = child_node.get("width")
        if declared == "flex":
            flex_indexes.append(index)
        elif isinstance(declared, (int, float)):
            # An image has already resolved its own width from the declared box,
            # the brand scale and the contain fit, so its measurement is the
            # authority -- narrower for a square lockup, wider when the operator
            # scales the masthead up.
            widths[index] = (
                provisional[index].width
                if provisional[index].kind == "image"
                else float(declared)
            )
        else:
            widths[index] = provisional[index].width

    total_gap = gap * max(len(visible_indexes) - 1, 0)
    leftover = content_w - total_gap - sum(widths.values())

    if flex_indexes:
        weights = [float(raw_children[i].get("flex", 1)) for i in flex_indexes]
        total_weight = sum(weights) or 1.0
        share = max(leftover, 0.0)
        for index, weight in zip(flex_indexes, weights, strict=True):
            widths[index] = share * weight / total_weight
    elif leftover < 0:
        # Over-committed: scale the auto-sized children down proportionally.
        scale = max(content_w - total_gap, 1.0) / max(sum(widths.values()), 1.0)
        widths = {index: value * scale for index, value in widths.items()}

    # Pass 2: re-measure at final widths so text wraps into the real column.
    children: list[Measured] = []
    for index, child_node in enumerate(raw_children):
        if index not in widths:
            children.append(provisional[index])
            continue
        remeasured = measure(child_node, max(widths[index], 1.0), ctx)
        remeasured.width = widths[index]
        children.append(remeasured)

    visible = [child for child in children if child.visible]
    declared_height = node.get("height")
    height = (
        ctx.px(declared_height)
        if isinstance(declared_height, (int, float))
        else max((child.height for child in visible), default=0.0) + top + bottom
    )

    return Measured(
        node=node,
        kind="row",
        width=avail_w,
        height=height,
        children=children,
        data={"padding": (top, right, bottom, left), "gap": gap, "content_w": content_w},
    )


_MEASURERS = {
    "stack": _measure_stack,
    "row": _measure_row,
    "text": _measure_text,
    "badge": _measure_badge,
    "image": _measure_image,
    "rule": _measure_rule,
    "spacer": _measure_spacer,
}


# =================================================================== placement


def place(measured: Measured, box: Box, ctx: LayoutContext) -> None:
    if not measured.visible or box.w <= 0:
        return
    handler = _PLACERS.get(measured.kind)
    if handler is not None:
        handler(measured, box, ctx)


def _paint_background(node: dict, box: Box, ctx: LayoutContext) -> None:
    fill = node.get("background") or node.get("fill")
    if not fill:
        return
    color = ctx.color(fill)
    if colors.parse(color)[3] <= 0:
        return
    ctx.ops.append(
        RectOp(
            x=box.x,
            y=box.y,
            w=box.w,
            h=box.h,
            fill=color,
            radius=float(node.get("radius", 0)),
            corners=node.get("corners"),
        )
    )


def _distribute(
    children: list[Measured], available: float, gap: float
) -> tuple[list[float], float]:
    """Resolve flex heights.  Returns (heights, gap actually used)."""
    visible = [child for child in children if child.visible]
    if not visible:
        return [], gap

    total_gap = gap * (len(visible) - 1)
    fixed = sum(child.height for child in visible if child.flex <= 0)
    flex_min = sum(child.min_height for child in visible if child.flex > 0)
    leftover = available - total_gap - fixed - flex_min

    if leftover < 0 and len(visible) > 1:
        # Reclaim from the gaps before letting anything overflow.
        reclaim = min(-leftover, total_gap)
        gap = max((total_gap - reclaim) / (len(visible) - 1), 0.0)
        leftover += reclaim

    weights = [child.flex for child in visible if child.flex > 0]
    total_weight = sum(weights) or 1.0

    heights: list[float] = []
    for child in visible:
        if child.flex > 0:
            heights.append(child.min_height + max(leftover, 0.0) * child.flex / total_weight)
        else:
            heights.append(child.height)
    return heights, gap


def _place_stack(measured: Measured, box: Box, ctx: LayoutContext) -> None:
    node = measured.node
    _paint_background(node, box, ctx)
    top, right, bottom, left = measured.data["padding"]
    content = box.inset(top, right, bottom, left)
    gap = measured.data["gap"]

    visible = [child for child in measured.children if child.visible]
    heights, gap = _distribute(visible, content.h, gap)

    cursor = content.y
    for child, height in zip(visible, heights, strict=True):
        # A child that declared a width keeps it (clamped); everything else
        # stretches to the column.
        child_width = min(child.width, content.w) if child.node.get("width") else content.w
        offset = _cross_offset(
            child.node.get("selfAlign", node.get("alignItems", "stretch")),
            content.w,
            child_width,
        )
        place(child, Box(content.x + offset, cursor, child_width, height), ctx)
        cursor += height + gap


def _cross_offset(align: str, container: float, item: float) -> float:
    if align in ("center", "middle"):
        return (container - item) / 2
    if align == "end":
        return container - item
    return 0.0


def _place_row(measured: Measured, box: Box, ctx: LayoutContext) -> None:
    node = measured.node
    _paint_background(node, box, ctx)
    top, right, bottom, left = measured.data["padding"]
    content = box.inset(top, right, bottom, left)
    gap = measured.data["gap"]
    align = node.get("alignItems", node.get("align", "center"))

    visible = [child for child in measured.children if child.visible]
    if not visible:
        return

    used = sum(child.width for child in visible) + gap * (len(visible) - 1)
    justify = node.get("justify", "start")
    cursor = content.x
    spacing = gap
    if justify == "center":
        cursor += (content.w - used) / 2
    elif justify == "end":
        cursor += content.w - used
    elif justify == "between" and len(visible) > 1:
        spacing = gap + max(content.w - used, 0.0) / (len(visible) - 1)

    for child in visible:
        height = content.h if child.node.get("height") == "fill" else child.height
        offset = _cross_offset(child.node.get("selfAlign", align), content.h, height)
        place(child, Box(cursor, content.y + offset, child.width, height), ctx)
        cursor += child.width + spacing


def _place_rule(measured: Measured, box: Box, ctx: LayoutContext) -> None:
    node = measured.node
    color = ctx.color(node.get("color", "@ink/12"))
    radius = float(node.get("radius", 0))
    if radius > 0:
        ctx.ops.append(RectOp(x=box.x, y=box.y, w=box.w, h=box.h, fill=color, radius=radius))
    else:
        ctx.ops.append(
            LineOp(
                x1=box.x,
                y1=box.y + box.h / 2,
                x2=box.x + box.w,
                y2=box.y + box.h / 2,
                stroke=color,
                width=box.h,
            )
        )


def _place_text(measured: Measured, box: Box, ctx: LayoutContext) -> None:
    node = measured.node
    fitted = measured.data["fitted"]
    style = measured.data["style"]
    if fitted.is_empty:
        return

    color = ctx.color(node.get("color", "@ink"), "#000000")
    ctx.note_font(style.family, style.weight)
    align = node.get("align", "left")
    baseline = box.y + fitted.first_baseline_offset()

    for line in fitted.lines:
        if align == "center":
            x = box.x + (box.w - line.width) / 2
        elif align == "right":
            x = box.x + box.w - line.width
        else:
            x = box.x
        ctx.ops.append(
            TextOp(
                text=line.text,
                x=x,
                y=baseline,
                family=style.family,
                weight=style.weight,
                size=fitted.size,
                fill=color,
                align="left",
                tracking=style.tracking * fitted.size,
                width=line.width,
            )
        )
        baseline += fitted.line_height_px


def _place_badge(measured: Measured, box: Box, ctx: LayoutContext) -> None:
    node = measured.node
    data = measured.data
    style: TextStyle = data["style"]
    size: float = data["size"]
    top, right, bottom, left = data["padding"]

    fill = ctx.color(node.get("fill", "@accent"))
    if colors.parse(fill)[3] > 0:
        ctx.ops.append(
            RectOp(
                x=box.x,
                y=box.y,
                w=measured.width,
                h=measured.height,
                fill=fill,
                radius=float(node.get("radius", 8)),
            )
        )

    border = node.get("border")
    if border:
        stroke = ctx.color(border.get("color", "@ink/20"))
        thickness = float(border.get("width", 1))
        _stroke_rect(ctx, box.x, box.y, measured.width, measured.height, stroke, thickness)

    font = ctx.fonts.load(style.family, style.weight)
    ctx.note_font(style.family, style.weight)
    color = node.get("color")
    if not color:
        color = colors.readable_ink(fill) if colors.parse(fill)[3] > 0.4 else "@ink"
    ctx.ops.append(
        TextOp(
            text=data["text"],
            x=box.x + left,
            y=box.y + top + font.ascent * size,
            family=style.family,
            weight=style.weight,
            size=size,
            fill=ctx.color(color, color),
            tracking=style.tracking * size,
            width=measured.width - left - right,
        )
    )


def _stroke_rect(ctx, x, y, w, h, color, thickness) -> None:
    half = thickness / 2
    for coordinates in (
        (x, y + half, x + w, y + half),
        (x, y + h - half, x + w, y + h - half),
        (x + half, y, x + half, y + h),
        (x + w - half, y, x + w - half, y + h),
    ):
        ctx.ops.append(
            LineOp(
                x1=coordinates[0],
                y1=coordinates[1],
                x2=coordinates[2],
                y2=coordinates[3],
                stroke=color,
                width=thickness,
            )
        )


def _place_image(measured: Measured, box: Box, ctx: LayoutContext) -> None:
    node = measured.node
    record = measured.data["record"]
    fit = measured.data["fit"]
    source = measured.data["source"]

    options = ctx.design.image
    radius = float(node.get("radius", 0))
    if source == "hero" and options.radius is not None:
        radius = options.radius

    if record is None:
        _place_image_placeholder(node, box, ctx, radius)
        # The overlay still belongs on an empty hero -- the category badge is
        # part of the composition, not part of the photo.
        _place_overlay(measured, box, ctx)
        return

    if fit == "contain":
        width, height = images.contain_size(record.width, record.height, box.w, box.h)
        offset_x = box.x + (box.w - width) / 2
        offset_y = box.y + (box.h - height) / 2
        crop = images.CropRect(0, 0, record.width, record.height)
        target = Box(offset_x, offset_y, width, height)
        _place_plate(node, target, ctx)
    else:
        focal = options.focal if source == "hero" else None
        crop = images.cover_crop(
            record.width,
            record.height,
            box.w,
            box.h,
            focal.x if focal else 0.5,
            focal.y if focal else 0.5,
        )
        target = box

    apply_adjustments = source == "hero"
    ctx.ops.append(
        ImageOp(
            asset_id=record.id,
            src=record.url,
            x=target.x,
            y=target.y,
            w=target.w,
            h=target.h,
            sx=crop.sx,
            sy=crop.sy,
            sw=crop.sw,
            sh=crop.sh,
            radius=radius,
            corners=node.get("corners"),
            brightness=options.brightness if apply_adjustments else 1.0,
            saturation=options.saturation if apply_adjustments else 1.0,
            grayscale=options.grayscale if apply_adjustments else False,
        )
    )

    _place_scrim(node, box, ctx, radius)
    _place_overlay(measured, box, ctx)


def _place_plate(node: dict, target: Box, ctx: LayoutContext) -> None:
    """Draw a solid chip behind a contained image.

    Newsroom wordmarks are drawn for white paper, so their darker elements lose
    contrast on a dark template. Setting the logo on a light plate reproduces
    the brand colours exactly as their owner intended, which is what print and
    broadcast do with the same problem.
    """
    plate = node.get("plate")
    if not plate:
        return
    padding = _edges(plate.get("padding", 10))
    ctx.ops.append(
        RectOp(
            x=target.x - padding[3],
            y=target.y - padding[0],
            w=target.w + padding[1] + padding[3],
            h=target.h + padding[0] + padding[2],
            fill=ctx.color(plate.get("fill", "#FFFFFF"), "#FFFFFF"),
            radius=float(plate.get("radius", 10)),
        )
    )


def _place_image_placeholder(node: dict, box: Box, ctx: LayoutContext, radius: float) -> None:
    """A calm, on-brand empty state instead of a hole in the design."""
    ctx.ops.append(
        RectOp(x=box.x, y=box.y, w=box.w, h=box.h, fill=ctx.color("@ink/8"), radius=radius)
    )
    _stroke_rect(ctx, box.x, box.y, box.w, box.h, ctx.color("@ink/14"), 2)

    label = node.get("placeholderText", "तस्बिर थप्नुहोस्  ·  Add a photo")
    style = TextStyle(family=ctx.family_for("body"), weight=500, line_height=1.3)
    size = max(min(box.w * 0.035, 30.0), 14.0)
    width = measure_text(label, style, size)
    font = ctx.fonts.load(style.family, style.weight)
    ctx.note_font(style.family, style.weight)
    ctx.ops.append(
        TextOp(
            text=label,
            x=box.x + (box.w - width) / 2,
            y=box.y + box.h / 2 + font.ascent * size / 2 - size * 0.15,
            family=style.family,
            weight=style.weight,
            size=size,
            fill=ctx.color("@ink/45"),
            width=width,
        )
    )


def _place_scrim(node: dict, box: Box, ctx: LayoutContext, radius: float) -> None:
    scrim = node.get("scrim")
    options = ctx.design.image
    if options.scrim is False or not scrim:
        return
    strength = float(scrim.get("strength", 0.85)) * options.scrim_strength
    strength = max(0.0, min(strength, 1.0))
    if strength <= 0.01:
        return

    fraction = float(scrim.get("height", 0.5))
    direction = scrim.get("from", "bottom")
    color = ctx.color(scrim.get("color", "#000000"), "#000000")
    height = box.h * max(0.05, min(fraction, 1.0))

    if direction == "top":
        area = Box(box.x, box.y, box.w, height)
        corners = [radius, radius, 0.0, 0.0]
        stops = [
            GradientStop(offset=0.0, color=colors.with_alpha(color, strength)),
            GradientStop(offset=1.0, color=colors.with_alpha(color, 0.0)),
        ]
    else:
        area = Box(box.x, box.bottom - height, box.w, height)
        corners = [0.0, 0.0, radius, radius]
        stops = [
            GradientStop(offset=0.0, color=colors.with_alpha(color, 0.0)),
            GradientStop(offset=0.55, color=colors.with_alpha(color, strength * 0.55)),
            GradientStop(offset=1.0, color=colors.with_alpha(color, strength)),
        ]

    ctx.ops.append(
        GradientOp(
            x=area.x,
            y=area.y,
            w=area.w,
            h=area.h,
            direction="vertical",
            stops=stops,
            # Only the corners the scrim actually touches get rounded.
            corners=corners if radius > 0 else None,
        )
    )


def _place_overlay(measured: Measured, box: Box, ctx: LayoutContext) -> None:
    for spec, children in measured.data.get("overlays", []):
        _place_overlay_group(spec, children, box, ctx)


def _place_overlay_group(
    spec: dict, children: list[Measured], box: Box, ctx: LayoutContext
) -> None:
    visible = [child for child in children if child.visible]
    if not visible:
        return

    top, right, bottom, left = (ctx.gap(value) for value in _edges(spec.get("padding", 24)))
    content = box.inset(top, right, bottom, left)
    gap = ctx.gap(spec.get("gap", 12))
    total = sum(child.height for child in visible) + gap * (len(visible) - 1)

    align = spec.get("align", "end")
    if align == "end":
        cursor = content.bottom - total
    elif align in ("center", "middle"):
        cursor = content.y + (content.h - total) / 2
    else:
        cursor = content.y

    for child in visible:
        child_width = min(child.width, content.w)
        if child.node.get("width") in (None, "fill"):
            child_width = content.w
        offset = _cross_offset(
            child.node.get("selfAlign", spec.get("alignItems", "start")),
            content.w,
            child_width,
        )
        place(child, Box(content.x + offset, cursor, child_width, child.height), ctx)
        cursor += child.height + gap


_PLACERS = {
    "stack": _place_stack,
    "row": _place_row,
    "text": _place_text,
    "badge": _place_badge,
    "image": _place_image,
    "rule": _place_rule,
    "spacer": lambda *_: None,
}
