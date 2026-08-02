"""Uploaded media and the advertisement library."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

AssetKind = Literal["upload", "logo", "ad", "brand"]
AdPosition = Literal["bottom_strip", "top_strip", "right_sidebar"]


class AssetRecord(BaseModel):
    """Metadata for one uploaded file.

    ``width``/``height`` are recorded at upload time because the layout engine
    needs the intrinsic size to compute crop rectangles without re-opening the
    image on every keystroke.
    """

    id: str
    kind: AssetKind
    filename: str
    original_name: str = ""
    content_type: str = "image/png"
    width: int
    height: int
    bytes: int = 0
    created_at: str

    @property
    def url(self) -> str:
        return f"/api/assets/{self.id}/file"


class AdBanner(BaseModel):
    """A saved advertisement the newsroom can reuse across designs."""

    id: str
    name: str
    asset_id: str
    advertiser: str = ""
    #: Where this banner is designed to sit.  The design can override it.
    default_position: AdPosition = "bottom_strip"
    enabled: bool = True
    #: Pinned banners sort to the front and survive "clear history".
    pinned: bool = False
    notes: str = ""
    created_at: str
    #: Bumped by the render endpoints so the UI can show usage.
    use_count: int = 0


class AdBannerCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    asset_id: str
    advertiser: str = ""
    default_position: AdPosition = "bottom_strip"
    notes: str = ""


class AdBannerUpdate(BaseModel):
    name: str | None = None
    advertiser: str | None = None
    default_position: AdPosition | None = None
    enabled: bool | None = None
    pinned: bool | None = None
    notes: str | None = None
