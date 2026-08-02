"""Asset service: uploads, on-disk storage and the metadata registry."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from ..core.paths import ASSET_DIRS
from ..core.storage import JsonStore
from ..models.assets import AssetKind, AssetRecord

#: Formats we accept.  Everything is normalised to PNG/JPEG/WEBP on disk.
ALLOWED_FORMATS = {"PNG", "JPEG", "WEBP", "GIF", "BMP", "TIFF", "AVIF"}
EXTENSION_FOR = {"PNG": ".png", "JPEG": ".jpg", "WEBP": ".webp"}
MAX_DIMENSION = 4096


class AssetService:
    def __init__(self) -> None:
        self._store = JsonStore("assets", {"assets": []})

    # ------------------------------------------------------------------ reads

    def list(self, kind: AssetKind | None = None) -> list[AssetRecord]:
        records = [AssetRecord(**row) for row in self._store.read()["assets"]]
        if kind is not None:
            records = [record for record in records if record.kind == kind]
        records.sort(key=lambda record: record.created_at, reverse=True)
        return records

    def get(self, asset_id: str) -> AssetRecord | None:
        brand = self._brand_record(asset_id)
        if brand is not None:
            return brand
        for row in self._store.read()["assets"]:
            if row["id"] == asset_id:
                return AssetRecord(**row)
        return None

    def _brand_record(self, asset_id: str) -> AssetRecord | None:
        """Brand logos are committed files, not uploads.

        They are resolved on the fly instead of being written into the asset
        registry, so a wiped ``data/`` directory -- which is what a restart on
        ephemeral hosting looks like -- can never cost a newsroom its masthead.
        """
        if not asset_id or not asset_id.startswith("brand-"):
            return None
        from ..branding.presets import get_preset

        brand_id = asset_id.removeprefix("brand-")
        preset = get_preset(brand_id)
        if preset.id != brand_id or not preset.logo_path.is_file():
            return None

        stat = preset.logo_path.stat()
        width, height = self._probe(preset.logo_path, stat.st_mtime_ns)
        return AssetRecord(
            id=asset_id,
            kind="brand",
            filename=preset.logo_file,
            original_name=preset.logo_file,
            content_type="image/png",
            width=width,
            height=height,
            bytes=stat.st_size,
            created_at=datetime.fromtimestamp(stat.st_mtime, UTC).isoformat(timespec="seconds"),
        )

    @staticmethod
    @lru_cache(maxsize=32)
    def _probe(path: Path, mtime_ns: int) -> tuple[int, int]:
        with Image.open(path) as handle:
            return handle.size

    def path_for(self, record: AssetRecord) -> Path:
        return ASSET_DIRS[record.kind] / record.filename

    def resolve_path(self, asset_id: str | None) -> Path | None:
        if not asset_id:
            return None
        record = self.get(asset_id)
        if record is None:
            return None
        path = self.path_for(record)
        return path if path.is_file() else None

    # ----------------------------------------------------------------- writes

    def save(
        self,
        data: bytes,
        kind: AssetKind,
        original_name: str = "",
    ) -> AssetRecord:
        """Validate, normalise and store an uploaded image."""
        from io import BytesIO

        try:
            with Image.open(BytesIO(data)) as probe:
                image_format = (probe.format or "").upper()
                probe.load()
                image = probe.convert("RGBA")
        except (UnidentifiedImageError, OSError) as error:
            raise ValueError("That file is not a readable image.") from error

        if image_format not in ALLOWED_FORMATS:
            raise ValueError(f"Unsupported image format: {image_format or 'unknown'}")

        # Downscale absurdly large uploads: 4096px is far beyond what a
        # 1080px canvas can show, and it keeps re-render latency predictable.
        if max(image.size) > MAX_DIMENSION:
            scale = MAX_DIMENSION / max(image.size)
            image = image.resize(
                (max(1, round(image.width * scale)), max(1, round(image.height * scale))),
                Image.LANCZOS,
            )

        asset_id = secrets.token_urlsafe(9)
        filename = f"{asset_id}.png"
        directory = ASSET_DIRS[kind]
        directory.mkdir(parents=True, exist_ok=True)
        target = directory / filename
        image.save(target, format="PNG", optimize=True)

        record = AssetRecord(
            id=asset_id,
            kind=kind,
            filename=filename,
            original_name=original_name[:180],
            content_type="image/png",
            width=image.width,
            height=image.height,
            bytes=target.stat().st_size,
            created_at=datetime.now(UTC).isoformat(timespec="seconds"),
        )
        self._store.update(
            lambda document: {**document, "assets": [*document["assets"], record.model_dump()]}
        )
        return record

    def delete(self, asset_id: str) -> bool:
        record = self.get(asset_id)
        if record is None:
            return False
        if record.kind == "brand":
            # Brand logos are committed repository files, not user media.
            raise PermissionError("Brand logos cannot be deleted.")
        self.path_for(record).unlink(missing_ok=True)
        self._store.update(
            lambda document: {
                **document,
                "assets": [row for row in document["assets"] if row["id"] != asset_id],
            }
        )
        return True

    def register_existing(self, path: Path, kind: AssetKind, name: str = "") -> AssetRecord:
        """Adopt a file already on disk (used to seed demo content)."""
        return self.save(path.read_bytes(), kind, name or path.name)


_service: AssetService | None = None


def get_asset_service() -> AssetService:
    global _service
    if _service is None:
        _service = AssetService()
    return _service
