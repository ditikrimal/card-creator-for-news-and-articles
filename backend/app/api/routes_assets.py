"""Upload and serve user media."""

from __future__ import annotations

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from ..config import settings
from ..models.assets import AssetRecord
from .deps import Assets

router = APIRouter(prefix="/api/assets", tags=["assets"])

VALID_KINDS = {"upload", "logo", "ad"}
#: ``brand`` is intentionally absent: brand logos are committed files, not uploads.


def _public(record: AssetRecord) -> dict:
    return {**record.model_dump(), "url": record.url}


@router.get("")
def list_assets(assets: Assets, kind: str | None = None) -> list[dict]:
    if kind is not None and kind not in VALID_KINDS:
        raise HTTPException(status_code=400, detail=f"unknown asset kind: {kind}")
    return [_public(record) for record in assets.list(kind)]  # type: ignore[arg-type]


@router.post("", status_code=201)
async def upload_asset(
    assets: Assets,
    file: UploadFile = File(...),
    kind: str = Form("upload"),
) -> dict:
    if kind not in VALID_KINDS:
        raise HTTPException(status_code=400, detail=f"unknown asset kind: {kind}")

    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="The uploaded file was empty.")
    if len(data) > settings.max_upload_bytes:
        limit = settings.max_upload_bytes // (1024 * 1024)
        raise HTTPException(status_code=413, detail=f"Images must be under {limit} MB.")

    try:
        record = assets.save(data, kind, file.filename or "")  # type: ignore[arg-type]
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return _public(record)


@router.get("/{asset_id}/file")
def get_asset_file(asset_id: str, assets: Assets) -> FileResponse:
    record = assets.get(asset_id)
    path = assets.resolve_path(asset_id)
    if record is None or path is None:
        raise HTTPException(status_code=404, detail="asset not found")
    return FileResponse(
        path,
        media_type=record.content_type,
        # Content is immutable: the id changes whenever the bytes do.
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )


@router.delete("/{asset_id}", status_code=204)
def delete_asset(asset_id: str, assets: Assets) -> None:
    try:
        deleted = assets.delete(asset_id)
    except PermissionError as error:
        raise HTTPException(status_code=403, detail=str(error)) from error
    if not deleted:
        raise HTTPException(status_code=404, detail="asset not found")
