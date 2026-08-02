"""The advertisement library.

File-based on purpose: banners live in ``assets/ads/`` and their metadata in a
single JSON document. No database, nothing to administer.

Pinned banners are the ones a newsroom runs every week. They sort to the front
and are protected from "clear history", which only sweeps up the one-off
creatives that accumulate behind them.
"""

from __future__ import annotations

import contextlib
import secrets
from datetime import UTC, datetime

from ..core.storage import JsonStore
from ..models.assets import AdBanner, AdBannerCreate, AdBannerUpdate


class AdService:
    def __init__(self) -> None:
        self._store = JsonStore("ads", {"banners": []})

    def list(self) -> list[AdBanner]:
        banners = [AdBanner(**row) for row in self._store.read()["banners"]]
        # Pinned first, then most recently added.
        banners.sort(key=lambda banner: (not banner.pinned, banner.created_at), reverse=False)
        banners.sort(key=lambda banner: banner.pinned, reverse=True)
        return banners

    def get(self, banner_id: str) -> AdBanner | None:
        for row in self._store.read()["banners"]:
            if row["id"] == banner_id:
                return AdBanner(**row)
        return None

    def create(self, payload: AdBannerCreate) -> AdBanner:
        banner = AdBanner(
            id=secrets.token_urlsafe(8),
            created_at=datetime.now(UTC).isoformat(timespec="seconds"),
            **payload.model_dump(),
        )
        self._store.update(
            lambda document: {
                **document,
                "banners": [*document["banners"], banner.model_dump()],
            }
        )
        return banner

    def update(self, banner_id: str, payload: AdBannerUpdate) -> AdBanner | None:
        changes = {k: v for k, v in payload.model_dump(exclude_unset=True).items() if v is not None}
        if not changes:
            return self.get(banner_id)

        updated: AdBanner | None = None

        def mutate(document):
            nonlocal updated
            rows = []
            for row in document["banners"]:
                if row["id"] == banner_id:
                    row = {**row, **changes}
                    updated = AdBanner(**row)
                rows.append(row)
            return {**document, "banners": rows}

        self._store.update(mutate)
        return updated

    def delete(self, banner_id: str) -> str | None:
        """Remove a banner. Returns the asset id so the caller can bin the file."""
        banner = self.get(banner_id)
        if banner is None:
            return None
        self._store.update(
            lambda document: {
                **document,
                "banners": [r for r in document["banners"] if r["id"] != banner_id],
            }
        )
        return banner.asset_id

    def clear_history(self) -> list[str]:
        """Drop every unpinned banner. Returns the asset ids that were freed."""
        removed = [banner.asset_id for banner in self.list() if not banner.pinned]
        self._store.update(
            lambda document: {
                **document,
                "banners": [r for r in document["banners"] if r.get("pinned")],
            }
        )
        return removed

    def note_use(self, banner_id: str) -> None:
        """Best-effort usage counter; never blocks a render."""
        with contextlib.suppress(OSError):
            self._store.update(
                lambda document: {
                    **document,
                    "banners": [
                        {**r, "use_count": r.get("use_count", 0) + 1} if r["id"] == banner_id else r
                        for r in document["banners"]
                    ],
                }
            )


_service: AdService | None = None


def get_ad_service() -> AdService:
    global _service
    if _service is None:
        _service = AdService()
    return _service
