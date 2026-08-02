"""Render endpoints.

``/plan`` and ``/export`` run the *same* layout code. The browser draws the
plan for the live preview; Pillow rasterises it for the download. There is no
second layout implementation anywhere, which is what keeps them identical.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from ..models.design import ExportRequest, RenderRequest
from ..models.plan import RenderPlan
from ..rendering.compose import build_plan
from ..rendering.pillow_renderer import render_png
from .deps import Ads, Assets, Fonts, Templates

router = APIRouter(prefix="/api/render", tags=["render"])

_UNSAFE = re.compile(r"[^A-Za-z0-9._-]+")
_DOT_RUN = re.compile(r"\.{2,}")


def _plan(request: RenderRequest, templates, assets, ads, fonts) -> RenderPlan:
    if request.design.template_id and not templates.exists(request.design.template_id):
        raise HTTPException(
            status_code=404, detail=f"unknown template: {request.design.template_id}"
        )
    template = templates.get(request.design.template_id)
    return build_plan(request.design, template, assets, ads, fonts)


@router.post("/plan", response_model=RenderPlan)
def create_plan(
    request: RenderRequest,
    templates: Templates,
    assets: Assets,
    ads: Ads,
    fonts: Fonts,
) -> RenderPlan:
    return _plan(request, templates, assets, ads, fonts)


@router.post("/export")
def export_png(
    request: ExportRequest,
    templates: Templates,
    assets: Assets,
    ads: Ads,
    fonts: Fonts,
) -> Response:
    plan = _plan(request, templates, assets, ads, fonts)
    png = render_png(plan, assets, request.scale)

    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    base = request.filename or f"{plan.brand_id or plan.template_id}-{stamp}"
    # Collapse anything that is not a plain filename character, then drop
    # leading dots so the result can never read as a path or a dotfile.
    safe = _UNSAFE.sub("-", base).strip("-. ") or "thumbnail"
    safe = _DOT_RUN.sub(".", safe)
    if not safe.lower().endswith(".png"):
        safe += ".png"

    return Response(
        content=png,
        media_type="image/png",
        headers={
            "Content-Disposition": f'attachment; filename="{safe}"',
            "Cache-Control": "no-store",
            "X-Render-Width": str(round(plan.width * request.scale)),
            "X-Render-Height": str(round(plan.height * request.scale)),
        },
    )
