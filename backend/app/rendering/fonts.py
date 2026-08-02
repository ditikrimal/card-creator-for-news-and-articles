"""Font registry: FreeType faces for rasterising, HarfBuzz fonts for shaping.

Pillow's Windows wheels ship without libraqm, so ``ImageDraw.text`` cannot
shape complex scripts -- Devanagari conjuncts, matras and reph would come out
as a broken left-to-right run of glyphs.  Since Nepali headlines are the whole
point of this tool, text goes through HarfBuzz here instead and is rasterised
glyph-by-glyph with FreeType.  That is also what the browser does internally,
so the preview and the export agree on glyph positions.

Faces are cached per (family, weight) and guarded by a lock: FreeType faces
carry mutable state (the active char size), and FastAPI serves requests from a
thread pool.
"""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import freetype
import uharfbuzz as hb

from ..core.paths import FONTS_DIR

#: FreeType and HarfBuzz face objects are not thread-safe.  Rendering a 1080px
#: canvas takes a few tens of milliseconds, so one global lock is plenty.
FT_LOCK = threading.RLock()

WEIGHT_LABELS = {
    400: "Regular",
    500: "Medium",
    600: "SemiBold",
    700: "Bold",
    800: "ExtraBold",
    900: "Black",
}


@dataclass
class FamilyConfig:
    key: str
    label: str
    css_name: str
    kind: str
    scripts: list[str]
    fallbacks: list[str]
    weights: dict[int, str]


@dataclass
class LoadedFont:
    """One concrete font file, ready to shape and rasterise with."""

    family: str
    weight: int
    filename: str
    path: Path
    face: freetype.Face
    hb_font: hb.Font
    units_per_em: int
    #: Normalised (divide-by-upem) vertical metrics.
    ascent: float
    descent: float
    _size_cache: dict = field(default_factory=dict, repr=False)

    def has_char(self, char: str) -> bool:
        with FT_LOCK:
            return self.face.get_char_index(char) != 0

    def set_pixel_size(self, size_px: float) -> None:
        """Set the active char size, skipping the call when already correct."""
        key = round(size_px * 64)
        if self._size_cache.get("size") != key:
            self.face.set_char_size(max(key, 64))
            self._size_cache["size"] = key


class FontRegistry:
    def __init__(self, fonts_dir: Path = FONTS_DIR) -> None:
        self.dir = fonts_dir
        self.families: dict[str, FamilyConfig] = {}
        self._loaded: dict[tuple[str, int], LoadedFont] = {}
        self._load_config()

    # ------------------------------------------------------------------ config

    def _load_config(self) -> None:
        config_path = self.dir / "fonts.json"
        if not config_path.is_file():
            raise RuntimeError(
                f"font registry missing at {config_path}; run scripts/build_fonts.py"
            )
        raw = json.loads(config_path.read_text(encoding="utf-8"))
        for entry in raw.get("families", []):
            self.families[entry["key"]] = FamilyConfig(
                key=entry["key"],
                label=entry["label"],
                css_name=entry["css_name"],
                kind=entry.get("kind", "sans"),
                scripts=entry.get("scripts", []),
                fallbacks=entry.get("fallbacks", []),
                weights={int(w): f for w, f in entry["weights"].items()},
            )
        if not self.families:
            raise RuntimeError("font registry contains no families")

    @property
    def default_family(self) -> str:
        return next(iter(self.families))

    def resolve_family(self, family: str | None) -> str:
        if family and family in self.families:
            return family
        return self.default_family

    def resolve_weight(self, family: str, weight: int) -> int:
        """Snap a requested weight onto the nearest weight the family ships."""
        available = self.families[family].weights
        if weight in available:
            return weight
        return min(available, key=lambda w: (abs(w - weight), -w))

    # ------------------------------------------------------------------ loading

    def load(self, family: str, weight: int = 400) -> LoadedFont:
        family = self.resolve_family(family)
        weight = self.resolve_weight(family, weight)
        key = (family, weight)
        cached = self._loaded.get(key)
        if cached is not None:
            return cached

        with FT_LOCK:
            cached = self._loaded.get(key)
            if cached is not None:
                return cached

            filename = self.families[family].weights[weight]
            path = self.dir / filename
            if not path.is_file():
                raise RuntimeError(f"font file {filename} is missing; run scripts/build_fonts.py")

            face = freetype.Face(str(path))
            blob = hb.Blob.from_file_path(str(path))
            hb_face = hb.Face(blob)
            hb_font = hb.Font(hb_face)
            upem = face.units_per_EM or 1000
            # Shape in font units; positions are scaled to pixels at draw time.
            # Because HarfBuzz is unhinted this scaling is exactly linear, which
            # is what lets the auto-fit search measure once and reuse the result
            # at every candidate font size.
            hb_font.scale = (upem, upem)

            font = LoadedFont(
                family=family,
                weight=weight,
                filename=filename,
                path=path,
                face=face,
                hb_font=hb_font,
                units_per_em=upem,
                ascent=face.ascender / upem,
                descent=abs(face.descender) / upem,
            )
            self._loaded[key] = font
            return font

    def fallback_chain(self, family: str, weight: int) -> list[LoadedFont]:
        """Primary font followed by its declared fallbacks, de-duplicated."""
        family = self.resolve_family(family)
        chain: list[LoadedFont] = [self.load(family, weight)]
        seen = {family}
        for name in self.families[family].fallbacks:
            if name in self.families and name not in seen:
                seen.add(name)
                chain.append(self.load(name, weight))
        return chain

    # ------------------------------------------------------------------ web

    def css_face_rules(self, base_url: str = "/api/fonts/file") -> str:
        """@font-face block so the browser preview uses the identical files."""
        rules: list[str] = []
        for fam in self.families.values():
            for weight, filename in sorted(fam.weights.items()):
                rules.append(
                    "@font-face{"
                    f"font-family:'{fam.css_name}';"
                    f"font-style:normal;font-weight:{weight};font-display:block;"
                    f"src:url('{base_url}/{filename}') format('truetype');"
                    "}"
                )
        return "\n".join(rules)

    def missing_files(self) -> list[str]:
        """Declared faces whose .ttf is not on disk.

        These are produced by scripts/build_fonts.py, which is easy to forget
        in a fresh deployment, so the health endpoint reports them.
        """
        missing = []
        for family in self.families.values():
            for filename in family.weights.values():
                if not (self.dir / filename).is_file() and filename not in missing:
                    missing.append(filename)
        return missing

    def describe(self) -> list[dict]:
        return [
            {
                "key": fam.key,
                "label": fam.label,
                "cssName": fam.css_name,
                "kind": fam.kind,
                "scripts": fam.scripts,
                "weights": sorted(fam.weights),
            }
            for fam in self.families.values()
        ]


@lru_cache(maxsize=1)
def get_registry() -> FontRegistry:
    return FontRegistry()
