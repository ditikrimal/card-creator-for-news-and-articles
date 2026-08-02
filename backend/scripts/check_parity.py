"""Verify that the browser preview and the Pillow export really do match.

The whole architecture rests on one claim: the preview and the export are two
renderers replaying one server-computed layout, so they cannot drift. This
script tests that claim instead of assuming it.

For each sample design it:

1. screenshots ``parity.html`` in headless Chrome at full canvas resolution
   (that page uses the app's real renderer), and
2. renders the same design through Pillow,

then reports the pixel difference.

Glyph rasterisation differs between FreeType and the browser, so a perfect
match is not the goal and would not be achievable. What matters is that
geometry agrees: text on the same baselines, images cropped identically,
nothing shifted. Large connected differences mean a real layout divergence.

Usage (with both dev servers running):

    python scripts/check_parity.py
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from app.core import nepali_date  # noqa: E402
from app.core.paths import EXPORTS_DIR, ensure_directories  # noqa: E402
from app.models.design import DesignSpec  # noqa: E402
from app.rendering.compose import build_plan  # noqa: E402
from app.rendering.fonts import get_registry  # noqa: E402
from app.rendering.pillow_renderer import render  # noqa: E402
from app.services.ads import get_ad_service  # noqa: E402
from app.services.assets import get_asset_service  # noqa: E402
from app.templates.registry import get_template_registry  # noqa: E402

# Overridable so parity can be run against a throwaway pair of servers
# rather than whatever happens to be on the default ports.
WEB = os.getenv("NTS_WEB", "http://localhost:5173")
API = os.getenv("NTS_API", "http://127.0.0.1:8000")

CHROME_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]

#: A difference below this is glyph anti-aliasing, not a layout problem.
CHANNEL_TOLERANCE = 46
#: Fraction of pixels allowed to exceed the tolerance.
MAX_DIFF_FRACTION = 0.020


def find_chrome() -> str | None:
    for candidate in CHROME_CANDIDATES:
        if Path(candidate).is_file():
            return candidate
    return shutil.which("chrome") or shutil.which("msedge")


def server_up(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=4):
            return True
    except Exception:
        return False


def screenshot(chrome: str, design: dict, width: int, height: int, out: Path) -> bool:
    encoded = base64.b64encode(json.dumps(design).encode("utf-8")).decode("ascii")
    url = f"{WEB}/parity.html?design={urllib.parse.quote(encoded)}"
    with tempfile.TemporaryDirectory() as profile:
        result = subprocess.run(
            [
                chrome,
                "--headless=new",
                "--disable-gpu",
                "--hide-scrollbars",
                "--force-device-scale-factor=1",
                "--default-background-color=00000000",
                f"--user-data-dir={profile}",
                f"--window-size={width},{height}",
                "--virtual-time-budget=12000",
                f"--screenshot={out}",
                url,
            ],
            capture_output=True,
            timeout=90,
        )
    if not out.is_file():
        sys.stderr.write(result.stderr.decode("utf-8", "replace")[-600:] + "\n")
        return False
    return True


def compare(browser: Image.Image, pillow: Image.Image) -> dict:
    if browser.size != pillow.size:
        browser = browser.resize(pillow.size, Image.LANCZOS)
    a = np.asarray(browser.convert("RGB"), dtype=np.int16)
    b = np.asarray(pillow.convert("RGB"), dtype=np.int16)
    delta = np.abs(a - b).max(axis=2)

    over = delta > CHANNEL_TOLERANCE
    return {
        "mean": float(delta.mean()),
        "p99": float(np.percentile(delta, 99)),
        "max": int(delta.max()),
        "fraction_over": float(over.mean()),
        "delta": delta,
    }


def heatmap(delta: np.ndarray, path: Path) -> None:
    normalised = np.clip(delta.astype(np.float32) * 3.2, 0, 255).astype(np.uint8)
    Image.fromarray(normalised, "L").save(path)


def main() -> int:
    ensure_directories()
    chrome = find_chrome()
    if not chrome:
        print("No Chrome/Edge found; skipping parity check.")
        return 0
    if not server_up(f"{API}/api/health"):
        print(f"API not reachable at {API}. Start it first.")
        return 1
    if not server_up(WEB):
        print(f"Vite dev server not reachable at {WEB}. Start it first.")
        return 1

    assets = get_asset_service()
    ads = get_ad_service()
    fonts = get_registry()
    templates = get_template_registry()

    photo = next((a for a in assets.list("upload") if a.width > a.height), None)
    banner = next(iter(ads.list()), None)

    base = {
        "headline": "काठमाडौंमा भारी वर्षाका कारण जनजीवन प्रभावित, उद्धार कार्य जारी",
        "category": "स्वास्थ्य",
        "date_text": nepali_date.format_nepali(),
        "image_asset_id": photo.id if photo else None,
    }

    cases: list[tuple[str, dict]] = []
    for template in templates.list():
        cases.append((template.id, {**base, "template_id": template.id}))
    cases.append(
        (
            "english",
            {
                **base,
                "template_id": templates.list()[0].id,
                "headline": "Heavy rainfall disrupts daily life across Kathmandu valley",
                "date_text": "1 Aug 2026",
            },
        )
    )
    cases.append(("news-vitto", {**base, "template_id": "editorial", "brand_id": "news-vitto"}))
    if banner:
        cases.append(
            (
                "with-ad",
                {
                    **base,
                    "template_id": templates.list()[0].id,
                    "ad": {"enabled": True, "banner_id": banner.id, "position": "bottom_strip"},
                },
            )
        )

    output = EXPORTS_DIR / "parity"
    output.mkdir(parents=True, exist_ok=True)

    print(f"{'case':<22} {'mean':>7} {'p99':>6} {'max':>5} {'over tol':>9}   verdict")
    print("-" * 68)

    failures = 0
    for name, raw in cases:
        design = DesignSpec(**raw)
        plan = build_plan(design, templates.get(design.template_id), assets, ads, fonts)

        shot = output / f"{name}-browser.png"
        payload = json.loads(design.model_dump_json())
        if not screenshot(chrome, payload, plan.width, plan.height, shot):
            print(f"{name:<22} screenshot failed")
            failures += 1
            continue

        reference = render(plan, assets, 1.0).convert("RGB")
        reference.save(output / f"{name}-pillow.png")

        stats = compare(Image.open(shot), reference)
        heatmap(stats["delta"], output / f"{name}-diff.png")

        ok = stats["fraction_over"] <= MAX_DIFF_FRACTION
        failures += 0 if ok else 1
        print(
            f"{name:<22} {stats['mean']:7.2f} {stats['p99']:6.0f} {stats['max']:5} "
            f"{stats['fraction_over'] * 100:8.2f}%   {'ok' if ok else 'DIVERGED'}"
        )

    print(f"\nimages in {output}")
    if failures:
        print(f"{failures} case(s) diverged beyond anti-aliasing tolerance.")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
