"""Render a grid of sample designs to assets/exports/samples for eyeballing.

Checks that every template survives the awkward cases: a one-word headline, a
very long Nepali headline, no photo, both brands, and an advertisement enabled.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.branding import presets as brands  # noqa: E402
from app.core import nepali_date  # noqa: E402
from app.core.paths import EXPORTS_DIR, ensure_directories  # noqa: E402
from app.models.design import AdSettings, DesignSpec  # noqa: E402
from app.rendering.compose import build_plan  # noqa: E402
from app.rendering.fonts import get_registry  # noqa: E402
from app.rendering.pillow_renderer import render_png  # noqa: E402
from app.services.ads import get_ad_service  # noqa: E402
from app.services.assets import get_asset_service  # noqa: E402
from app.templates.registry import get_template_registry  # noqa: E402

LONG_NE = "काठमाडौंमा भारी वर्षाका कारण जनजीवन प्रभावित, उद्धार कार्य जारी"
SHORT_NE = "बाढी अपडेट"
HUGE_NE = (
    "प्रधानमन्त्रीले स्वास्थ्य मन्त्रालयलाई निर्देशन दिँदै भने कि सबै अस्पतालहरूमा "
    "आवश्यक औषधि तथा उपकरणको व्यवस्था तुरुन्त गरिनुपर्छ र सेवा निरन्तर चल्नुपर्छ"
)
ENGLISH = "Heavy rainfall disrupts daily life across Kathmandu valley"


def main() -> int:
    ensure_directories()
    assets = get_asset_service()
    ads = get_ad_service()
    fonts = get_registry()
    templates = get_template_registry()

    photos = assets.list("upload")
    landscape = next((p for p in photos if p.width > p.height), None)
    banner = next(iter(ads.list()), None)
    today = nepali_date.format_nepali()

    base = {
        "headline": LONG_NE,
        "category": "स्वास्थ्य",
        "date_text": today,
        "image_asset_id": landscape.id if landscape else None,
    }

    cases: list[tuple[str, dict]] = []
    for template in templates.list():
        cases.append((f"{template.id}", {**base, "template_id": template.id}))

    first = templates.list()[0].id
    cases += [
        (f"{first}-short", {**base, "template_id": first, "headline": SHORT_NE}),
        (f"{first}-huge", {**base, "template_id": first, "headline": HUGE_NE}),
        (f"{first}-english", {**base, "template_id": first, "headline": ENGLISH}),
        (f"{first}-small-headline", {**base, "template_id": first, "headline_scale": 0.72}),
        (f"{first}-no-photo", {**base, "template_id": first, "image_asset_id": None}),
        (
            f"{first}-vitto",
            {**base, "template_id": first, "brand_id": "news-vitto"},
        ),
    ]
    if banner:
        for template_id in ("editorial", "sponsored"):
            cases.append(
                (
                    f"{template_id}-ad",
                    {
                        **base,
                        "template_id": template_id,
                        "ad": AdSettings(
                            enabled=True, banner_id=banner.id, position="bottom_strip"
                        ).model_dump(),
                    },
                )
            )

    for preset_key in ("fb-square", "ig-story", "yt-thumbnail", "web-og"):
        cases.append((f"size-{preset_key}", {**base, "size_preset": preset_key}))

    output = EXPORTS_DIR / "samples"
    output.mkdir(parents=True, exist_ok=True)
    for stale in output.glob("*.png"):
        stale.unlink()

    print(f"brands: {', '.join(brands.PRESETS)}   date: {today}\n")
    for name, raw in cases:
        design = DesignSpec(**raw)
        template = templates.get(design.template_id)
        start = time.perf_counter()
        plan = build_plan(design, template, assets, ads, fonts)
        mid = time.perf_counter()
        png = render_png(plan, assets, 1.0)
        end = time.perf_counter()
        (output / f"{name}.png").write_bytes(png)
        flags = ",".join(w.code for w in plan.warnings) or "-"
        print(
            f"{name:24} ops={len(plan.ops):3}  layout={1000 * (mid - start):5.0f}ms  "
            f"render={1000 * (end - mid):5.0f}ms  {len(png) // 1024:4}KB  {flags}"
        )

    print(f"\nwrote {len(cases)} samples to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
