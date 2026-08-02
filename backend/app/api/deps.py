"""Shared FastAPI dependencies."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends

from ..rendering.fonts import FontRegistry, get_registry
from ..services.ads import AdService, get_ad_service
from ..services.assets import AssetService, get_asset_service
from ..templates.registry import TemplateRegistry, get_template_registry

Assets = Annotated[AssetService, Depends(get_asset_service)]
Ads = Annotated[AdService, Depends(get_ad_service)]
Templates = Annotated[TemplateRegistry, Depends(get_template_registry)]
Fonts = Annotated[FontRegistry, Depends(get_registry)]
