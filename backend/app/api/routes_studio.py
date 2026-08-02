"""Templates, brands, fonts, the Nepali date, and the advertisement library."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import FileResponse

from ..branding import presets as brands
from ..core import nepali_date
from ..core.paths import FONTS_DIR
from ..models.assets import AdBanner, AdBannerCreate, AdBannerUpdate
from ..models.design import DEFAULT_FOOTER_TEXT
from ..rendering import presets as canvas_presets
from .deps import Ads, Assets, Fonts, Templates

router = APIRouter(prefix="/api", tags=["studio"])


def _preset_list() -> list[dict]:
    return canvas_presets.describe()


# ------------------------------------------------------------------- templates


@router.get("/templates")
def list_templates(templates: Templates) -> list[dict]:
    return [template.summary for template in templates.list()]


@router.get("/presets")
def list_presets() -> list[dict]:
    return _preset_list()


# ---------------------------------------------------------------------- brands


@router.get("/brands")
def list_brands() -> list[dict]:
    return brands.list_summaries()


# ------------------------------------------------------------------------ date


@router.get("/nepali-date")
def todays_nepali_date(on: str | None = None) -> dict:
    """Today's Bikram Sambat date, used to pre-fill the (editable) date field."""
    value = None
    if on:
        try:
            value = date.fromisoformat(on)
        except ValueError as error:
            raise HTTPException(status_code=400, detail="on must be YYYY-MM-DD") from error
    try:
        return nepali_date.describe(value)
    except nepali_date.DateOutOfRange as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


# ----------------------------------------------------------------------- fonts


@router.get("/fonts")
def list_fonts(fonts: Fonts) -> list[dict]:
    return fonts.describe()


@router.get("/fonts/fonts.css")
def fonts_css(fonts: Fonts) -> Response:
    return Response(
        content=fonts.css_face_rules(),
        media_type="text/css",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@router.get("/fonts/file/{filename}")
def font_file(filename: str) -> FileResponse:
    # Only files sitting directly in the fonts directory are servable, so a
    # crafted name can reach neither a parent directory nor the _src/ originals.
    path = (FONTS_DIR / filename).resolve()
    if not path.is_file() or path.parent != FONTS_DIR.resolve():
        raise HTTPException(status_code=404, detail="font not found")
    if path.suffix.lower() not in {".ttf", ".otf", ".woff2"}:
        raise HTTPException(status_code=404, detail="font not found")
    return FileResponse(
        path,
        media_type="font/ttf",
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )


# ------------------------------------------------------------------------- ads


@router.get("/ads", response_model=list[AdBanner])
def list_ads(ads: Ads) -> list[AdBanner]:
    return ads.list()


@router.post("/ads", response_model=AdBanner, status_code=201)
def create_ad(payload: AdBannerCreate, ads: Ads, assets: Assets) -> AdBanner:
    if assets.get(payload.asset_id) is None:
        raise HTTPException(status_code=400, detail="unknown asset for banner")
    return ads.create(payload)


@router.patch("/ads/{banner_id}", response_model=AdBanner)
def update_ad(banner_id: str, payload: AdBannerUpdate, ads: Ads) -> AdBanner:
    banner = ads.update(banner_id, payload)
    if banner is None:
        raise HTTPException(status_code=404, detail="banner not found")
    return banner


@router.delete("/ads/{banner_id}", status_code=204)
def delete_ad(banner_id: str, ads: Ads, assets: Assets) -> None:
    asset_id = ads.delete(banner_id)
    if asset_id is None:
        raise HTTPException(status_code=404, detail="banner not found")
    # The image file goes with the library entry; nothing else references it.
    assets.delete(asset_id)


@router.post("/ads/clear-history")
def clear_ad_history(ads: Ads, assets: Assets) -> dict:
    """Remove every unpinned banner. Pinned ones are kept."""
    removed = ads.clear_history()
    for asset_id in removed:
        assets.delete(asset_id)
    return {"removed": len(removed), "remaining": len(ads.list())}


# ------------------------------------------------------------------- bootstrap


@router.get("/bootstrap")
def bootstrap(templates: Templates, fonts: Fonts, ads: Ads, assets: Assets) -> dict:
    """Everything the studio needs on load, in one round trip."""
    return {
        "templates": [template.summary for template in templates.list()],
        "brands": brands.list_summaries(),
        "presets": _preset_list(),
        "platforms": canvas_presets.PLATFORMS,
        "fonts": fonts.describe(),
        "ads": [banner.model_dump() for banner in ads.list()],
        "photos": [{**record.model_dump(), "url": record.url} for record in assets.list("upload")],
        "adAssets": [{**record.model_dump(), "url": record.url} for record in assets.list("ad")],
        "defaults": {
            "brandId": brands.DEFAULT_BRAND_ID,
            "footerText": DEFAULT_FOOTER_TEXT,
            "nepaliDate": nepali_date.describe(),
        },
    }
