import os
import re
import unicodedata
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import NotFoundError, PayloadTooLargeError, UnsupportedMediaError, ValidationFailed
from app.core.utils import new_id, now_iso
from app.models import Asset
from app.repositories import assets as repo
from app.services import audit_service, image_analysis
from app.services.context import Principal, RequestContext


def storage_root() -> Path:
    root = Path(get_settings().storage_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def secure_filename(name: str | None) -> str:
    name = unicodedata.normalize("NFKD", name or "upload").encode("ascii", "ignore").decode()
    name = os.path.basename(name.replace("\\", "/"))
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", name).lstrip(".")
    return name[:120] or "upload"


def _path_for(key: str) -> Path:
    root = storage_root()
    path = (root / key).resolve()
    if root not in path.parents:
        raise ValidationFailed("Invalid storage key")
    return path


def read_bytes(asset: Asset) -> bytes:
    path = _path_for(asset.storage_key)
    if not path.is_file():
        raise NotFoundError("Asset content is unavailable")
    return path.read_bytes()


def _read_limited(upload: UploadFile, limit: int) -> bytes:
    chunks, size = [], 0
    while True:
        chunk = upload.file.read(64 * 1024)
        if not chunk:
            break
        size += len(chunk)
        if size > limit:
            raise PayloadTooLargeError(f"File exceeds the {limit // (1024 * 1024)} MB limit")
        chunks.append(chunk)
    return b"".join(chunks)


def create_asset(db: Session, ctx: RequestContext, principal: Principal, upload: UploadFile) -> Asset:
    data = _read_limited(upload, get_settings().max_upload_bytes)
    if not data:
        raise ValidationFailed("Empty file")
    detected = image_analysis.detect_mime(data)
    if detected is None or detected not in image_analysis.ALLOWED_MIME:
        raise UnsupportedMediaError("Only JPEG, PNG and WebP images are accepted")
    declared = (upload.content_type or "").split(";")[0].strip().lower()
    if declared not in image_analysis.ALLOWED_MIME:
        raise UnsupportedMediaError("Declared content type is not an accepted image type")
    if declared != detected:
        raise UnsupportedMediaError("Declared content type does not match file content")
    img = image_analysis.open_verified(data)
    asset_id = new_id()
    digest = image_analysis.sha256_hex(data)
    key = f"{digest[:2]}/{asset_id}.bin"
    path = _path_for(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(data)
    os.replace(tmp, path)
    asset = Asset(id=asset_id, owner_user_id=principal.id, original_filename=secure_filename(upload.filename),
                  storage_key=key, mime_type=detected, file_size_bytes=len(data), sha256_hash=digest,
                  width=img.width, height=img.height, created_at=now_iso())
    db.add(asset)
    db.flush()
    audit_service.record(db, ctx, principal, "asset", "asset.upload", target_type="asset", target_id=asset.id,
                         detail=f"{detected} {len(data)} bytes sha256={digest[:12]}")
    return asset


def get_asset_or_404(db: Session, asset_id: str) -> Asset:
    asset = repo.get(db, asset_id)
    if not asset:
        raise NotFoundError("Asset not found")
    return asset


def asset_view(asset: Asset, data: bytes | None = None) -> dict:
    try:
        meta = image_analysis.extract_metadata(data if data is not None else read_bytes(asset))
    except Exception:  # noqa: BLE001
        meta = {}
    return {"id": asset.id, "owner_user_id": asset.owner_user_id, "original_filename": asset.original_filename,
            "mime_type": asset.mime_type, "file_size_bytes": asset.file_size_bytes,
            "sha256_hash": asset.sha256_hash, "width": asset.width, "height": asset.height,
            "created_at": asset.created_at, "metadata": meta, "content_url": f"/api/v1/assets/{asset.id}/content"}
