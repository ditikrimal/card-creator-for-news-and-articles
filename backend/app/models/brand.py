"""Brand identity as the layout engine sees it.

Built from a hardcoded preset in :mod:`app.branding.presets`, never from user
input -- there is no brand editor and no update model, because a newsroom's
masthead and colours are not something to get wrong at 6am.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from .common import HexColor


class BrandPalette(BaseModel):
    primary: HexColor = "#0F172A"
    accent: HexColor = "#D92D20"
    ink: HexColor = "#0B1220"
    surface: HexColor = "#FFFFFF"
    muted: HexColor = "#64748B"


class BrandTypography(BaseModel):
    #: Family key from the font registry, used for headlines.
    display_family: str = "noto-sans-devanagari"
    #: Family key used for supporting copy.
    body_family: str = "noto-sans-devanagari"


class BrandProfile(BaseModel):
    #: Present from day one so multi-tenant support is a storage change, not a
    #: schema change.
    organization_id: str = "default"
    organization_name: str = "तपाईंको समाचार"
    tagline: str = ""
    website: str = ""
    phone: str = ""
    address: str = ""
    logo_asset_id: str | None = None
    #: Multiplies the logo box a template asks for, so a stacked lockup and a
    #: wide wordmark can carry the same visual weight.
    logo_scale: float = 1.0
    palette: BrandPalette = Field(default_factory=BrandPalette)
    typography: BrandTypography = Field(default_factory=BrandTypography)
