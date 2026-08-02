"""Prove the rendering stack works on this machine. Run during the image build.

The failure this guards against is specific and nasty: everything imports, the
server starts, the health check passes -- and then every thumbnail ships with
Devanagari rendered as a row of tofu boxes, or with no masthead. That is a
content failure, not a crash, so nothing else catches it.

Exits non-zero on any problem, which fails the Docker build rather than
deploying a studio that produces broken artwork.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.branding import presets as brands  # noqa: E402
from app.core import nepali_date  # noqa: E402
from app.core.paths import ensure_directories  # noqa: E402
from app.models.design import DesignSpec  # noqa: E402
from app.rendering.compose import build_plan  # noqa: E402
from app.rendering.fonts import get_registry  # noqa: E402
from app.rendering.pillow_renderer import render  # noqa: E402
from app.rendering.text import shape  # noqa: E402
from app.services.ads import get_ad_service  # noqa: E402
from app.services.assets import get_asset_service  # noqa: E402
from app.templates.registry import get_template_registry  # noqa: E402

NEPALI = "काठमाडौंमा भारी वर्षाका कारण उद्धार कार्य जारी"

problems: list[str] = []
notes: list[str] = []


def check(label: str, condition: bool, detail: str = "") -> None:
    if condition:
        notes.append(f"  ok    {label}")
    else:
        problems.append(f"  FAIL  {label}{f' -- {detail}' if detail else ''}")


def main() -> int:
    ensure_directories()

    # 1. Fonts are present and loadable.
    registry = get_registry()
    missing = registry.missing_files()
    check("font files present", not missing, f"missing {missing[:5]}")
    check("font families registered", len(registry.families) >= 3)

    # 2. Devanagari actually shapes. Glyph id 0 is .notdef -- a tofu box.
    shaped = shape(NEPALI, "noto-sans-devanagari", 800)
    check("Devanagari shapes", bool(shaped.glyphs), "no glyphs produced")
    check(
        "no missing glyphs",
        all(glyph.gid != 0 for glyph in shaped.glyphs),
        "shaper returned .notdef",
    )
    # Conjuncts must collapse code points into fewer, combined glyphs.
    conjunct = shape("उद्धार", "noto-sans-devanagari", 700)
    check("conjuncts form", len(conjunct.glyphs) < len("उद्धार"), "no ligature substitution")

    # 3. Brand logos are on disk.
    check("brand logos present", not brands.missing_logos(), str(brands.missing_logos()))

    # 4. Templates parse.
    templates = get_template_registry()
    check("templates load", len(templates.list()) == 5, f"{len(templates.list())} found")
    check("no template parse errors", not getattr(templates, "errors", []))

    # 5. The Bikram Sambat table is self-consistent.
    check("BS calendar anchors", not nepali_date.verify_anchors())
    check("today's Nepali date", bool(nepali_date.format_nepali()))

    # 6. End to end: lay out and rasterise a real design for every template.
    assets, ads = get_asset_service(), get_ad_service()
    for template in templates.list():
        try:
            design = DesignSpec(
                template_id=template.id,
                headline=NEPALI,
                category="स्वास्थ्य",
                date_text=nepali_date.format_nepali(),
            )
            plan = build_plan(design, template, assets, ads, registry)
            image = render(plan, assets, 1.0)
            ok = image.size == (1080, 1350) and bool(plan.ops)
            check(f"render {template.id}", ok, f"size={image.size} ops={len(plan.ops)}")
        except Exception as error:  # noqa: BLE001 - report, do not crash the report
            check(f"render {template.id}", False, repr(error))

    print("Runtime verification")
    for line in notes:
        print(line)
    for line in problems:
        print(line)

    if problems:
        print(f"\n{len(problems)} problem(s). This build would produce broken thumbnails.")
        return 1
    print(f"\nall {len(notes)} checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
