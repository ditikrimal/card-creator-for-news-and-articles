"""Instance the downloaded variable fonts into static weights.

Both the Pillow renderer and the browser preview load the *same* static TTF
files, which is what keeps server-rendered exports and the live preview in
agreement.  Run this once after cloning:

    python scripts/build_fonts.py
"""

from __future__ import annotations

import sys
from pathlib import Path

from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

FONTS_DIR = Path(__file__).resolve().parents[1] / "assets" / "fonts"
SRC_DIR = FONTS_DIR / "_src"

WEIGHTS = {
    400: "Regular",
    500: "Medium",
    600: "SemiBold",
    700: "Bold",
    800: "ExtraBold",
    900: "Black",
}

# (source file, output family name, axis pins applied to every instance, weights)
JOBS = [
    ("NotoSansDevanagari-VF.ttf", "NotoSansDevanagari", {"wdth": 100}, WEIGHTS),
    (
        "NotoSerifDevanagari-VF.ttf",
        "NotoSerifDevanagari",
        {"wdth": 100},
        {400: "Regular", 600: "SemiBold", 700: "Bold"},
    ),
    ("Inter-VF.ttf", "Inter", {"opsz": 28}, WEIGHTS),
]


def build() -> int:
    if not SRC_DIR.is_dir():
        print(f"missing source dir {SRC_DIR}", file=sys.stderr)
        return 1

    built = 0
    for filename, family, pins, weights in JOBS:
        src = SRC_DIR / filename
        if not src.is_file():
            print(f"  ! skipping {filename} (not downloaded)", file=sys.stderr)
            continue
        print(f"{family}: {src.name}")
        for wght, label in weights.items():
            out = FONTS_DIR / f"{family}-{label}.ttf"
            font = TTFont(src)
            instancer.instantiateVariableFont(
                font, {**pins, "wght": wght}, inplace=True, updateFontNames=True
            )
            # Drop the now-useless variation tables and hinting bulk.
            for tag in ("STAT", "fvar", "gvar", "avar", "HVAR", "VVAR", "MVAR", "cvar"):
                if tag in font:
                    del font[tag]
            font.save(out)
            font.close()
            print(f"  -> {out.name}  ({out.stat().st_size // 1024} KB)")
            built += 1

    print(f"\nbuilt {built} static fonts in {FONTS_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(build())
