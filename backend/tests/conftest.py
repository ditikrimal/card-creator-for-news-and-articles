from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.paths import ensure_directories  # noqa: E402
from app.rendering.fonts import get_registry  # noqa: E402
from app.services.ads import get_ad_service  # noqa: E402
from app.services.assets import get_asset_service  # noqa: E402
from app.templates.registry import get_template_registry  # noqa: E402

#: A Nepali headline with conjuncts (द्ध, र्ष), matras above and below, and a
#: comma -- the shapes that break naive text rendering.
NEPALI_HEADLINE = "काठमाडौंमा भारी वर्षाका कारण जनजीवन प्रभावित, उद्धार कार्य जारी"
ENGLISH_HEADLINE = "Heavy rainfall disrupts daily life across Kathmandu valley"
HUGE_HEADLINE = (
    "प्रधानमन्त्रीले स्वास्थ्य मन्त्रालयलाई निर्देशन दिँदै भने कि सबै अस्पतालहरूमा "
    "आवश्यक औषधि तथा उपकरणको व्यवस्था तुरुन्त गरिनुपर्छ र सेवा निरन्तर चल्नुपर्छ"
)


@pytest.fixture(scope="session", autouse=True)
def _directories() -> None:
    ensure_directories()


@pytest.fixture(scope="session")
def fonts():
    return get_registry()


@pytest.fixture(scope="session")
def templates():
    return get_template_registry()


@pytest.fixture(scope="session")
def assets():
    return get_asset_service()


@pytest.fixture(scope="session")
def ads():
    return get_ad_service()


@pytest.fixture(scope="session")
def photo(assets):
    """A landscape photo to lay out, generated if none has been uploaded."""
    existing = [record for record in assets.list("upload") if record.width > record.height]
    if existing:
        return existing[0]

    from io import BytesIO

    from PIL import Image

    buffer = BytesIO()
    Image.new("RGB", (1600, 1000), (90, 120, 160)).save(buffer, format="PNG")
    return assets.save(buffer.getvalue(), "upload", "test-fixture.png")


@pytest.fixture(scope="session")
def banner(ads, assets):
    """A saved advertisement banner, created if the library is empty."""
    existing = next((b for b in ads.list() if assets.resolve_path(b.asset_id)), None)
    if existing:
        return existing

    from io import BytesIO

    from PIL import Image

    from app.models.assets import AdBannerCreate

    buffer = BytesIO()
    Image.new("RGB", (1400, 240), (20, 90, 85)).save(buffer, format="PNG")
    record = assets.save(buffer.getvalue(), "ad", "test-banner.png")
    return ads.create(AdBannerCreate(name="Test banner", asset_id=record.id))
