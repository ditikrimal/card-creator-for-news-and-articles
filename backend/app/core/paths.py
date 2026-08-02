"""Filesystem layout for the application.

Three classes of file, and the distinction matters on ephemeral hosting:

* **Build artefacts** -- fonts and brand logos. Baked into the image, never
  written at runtime, so they always survive a restart.
* **User media** -- uploaded photos and advertisement banners. Written at
  runtime, and therefore lost on a platform with an ephemeral disk unless
  ``NTS_MEDIA_DIR`` points at a mounted volume.
* **Documents** -- the small JSON store. Same story; ``NTS_DATA_DIR`` moves it.
"""

from __future__ import annotations

import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_DIR = BACKEND_DIR.parent

APP_DIR = BACKEND_DIR / "app"
TEMPLATE_DEFS_DIR = APP_DIR / "templates" / "definitions"

ASSETS_DIR = BACKEND_DIR / "assets"

# --- build artefacts: always in the image -------------------------------------
FONTS_DIR = ASSETS_DIR / "fonts"
#: Committed brand logos. Brand identity is code, not user data.
BRANDS_DIR = ASSETS_DIR / "brands"

# --- runtime media: relocatable onto a persistent volume ----------------------
MEDIA_DIR = Path(os.getenv("NTS_MEDIA_DIR") or ASSETS_DIR)
UPLOADS_DIR = MEDIA_DIR / "uploads"
LOGOS_DIR = MEDIA_DIR / "logos"
ADS_DIR = MEDIA_DIR / "ads"
EXPORTS_DIR = MEDIA_DIR / "exports"

DATA_DIR = Path(os.getenv("NTS_DATA_DIR") or (BACKEND_DIR / "data"))

#: Upload kind -> directory. Keeps the classes of media apart on disk.
ASSET_DIRS = {
    "upload": UPLOADS_DIR,
    "logo": LOGOS_DIR,
    "ad": ADS_DIR,
    "brand": BRANDS_DIR,
}


def ensure_directories() -> None:
    """Create every runtime directory. Safe to call repeatedly."""
    for directory in (
        ASSETS_DIR,
        FONTS_DIR,
        BRANDS_DIR,
        MEDIA_DIR,
        UPLOADS_DIR,
        LOGOS_DIR,
        ADS_DIR,
        EXPORTS_DIR,
        DATA_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)
