"""Hardcoded brand presets.

Brand identity is not user-editable. A newsroom picks their masthead from a
short list and everything else -- logo, colours, website, footer styling --
follows automatically. That is the whole point: the operator makes content
decisions, the application makes design decisions.

Adding a newsroom means adding an entry here plus a logo in ``assets/brands/``.
Logos are committed to the repository rather than uploaded, because the hosting
filesystem is ephemeral and a missing masthead is not a recoverable error.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..core.paths import BRANDS_DIR
from ..models.brand import BrandPalette, BrandProfile, BrandTypography


#: Deterministic asset id for a brand logo, so the render plan can reference it
#: through the normal asset pipeline without the logo ever being "uploaded".
def logo_asset_id(brand_id: str) -> str:
    return f"brand-{brand_id}"


@dataclass(frozen=True)
class BrandPreset:
    id: str
    #: Shown in the brand picker.
    label: str
    #: Appears on the canvas when the template prints the name as text.
    organization_name: str
    website: str
    logo_file: str
    palette: BrandPalette
    #: ``wordmark`` logos already contain the organisation name, so templates
    #: show the logo alone instead of repeating it as text.
    logo_kind: str = "wordmark"
    #: Multiplies the logo box a template asks for. A tall, stacked lockup
    #: needs less room than a wide one to read as the same visual weight.
    logo_scale: float = 1.0
    tagline: str = ""
    phone: str = ""
    typography: BrandTypography = field(default_factory=BrandTypography)

    @property
    def logo_path(self):
        return BRANDS_DIR / self.logo_file

    def to_profile(self) -> BrandProfile:
        return BrandProfile(
            organization_id=self.id,
            organization_name=self.organization_name,
            tagline=self.tagline,
            website=self.website,
            phone=self.phone,
            logo_asset_id=logo_asset_id(self.id),
            logo_scale=self.logo_scale,
            palette=self.palette,
            typography=self.typography,
        )

    def summary(self) -> dict:
        return {
            "id": self.id,
            "label": self.label,
            "organizationName": self.organization_name,
            "website": self.website,
            "logoUrl": f"/api/assets/{logo_asset_id(self.id)}/file",
            "palette": self.palette.model_dump(),
            "logoKind": self.logo_kind,
            "logoScale": self.logo_scale,
        }


PRESETS: dict[str, BrandPreset] = {
    "kantipur-health": BrandPreset(
        id="kantipur-health",
        label="Kantipur Health",
        organization_name="कान्तिपुर हेल्थ",
        website="kantipurhealth.com",
        logo_file="kantipur-health.png",
        # Sampled from the supplied wordmark.
        palette=BrandPalette(
            primary="#023FB2",
            accent="#D1010D",
            ink="#0B1220",
            surface="#FFFFFF",
            muted="#64748B",
        ),
    ),
    "news-vitto": BrandPreset(
        id="news-vitto",
        label="News Vitto",
        organization_name="न्यूज भिट्टो",
        website="newsvitto.com",
        logo_file="news-vitto.png",
        # Sampled from the supplied lockup: the red and blue of the N mark,
        # and the grey of the ".com".
        palette=BrandPalette(
            primary="#1E66B2",
            accent="#EE1C25",
            ink="#101418",
            surface="#FFFFFF",
            muted="#4C4C4C",
        ),
        # The lockup is stacked and nearly square, so it needs less width than
        # a horizontal wordmark to carry the same weight.
        logo_scale=0.86,
    ),
}

DEFAULT_BRAND_ID = "kantipur-health"


def get_preset(brand_id: str | None) -> BrandPreset:
    return PRESETS.get(brand_id or DEFAULT_BRAND_ID, PRESETS[DEFAULT_BRAND_ID])


def get_profile(brand_id: str | None) -> BrandProfile:
    return get_preset(brand_id).to_profile()


def list_summaries() -> list[dict]:
    return [preset.summary() for preset in PRESETS.values()]


def missing_logos() -> list[str]:
    """Brands whose logo file is absent. Surfaced by the health endpoint."""
    return [preset.id for preset in PRESETS.values() if not preset.logo_path.is_file()]
