from typing import Any

from app.schemas.common import ORMModel


class AssetOut(ORMModel):
    id: str
    owner_user_id: str
    original_filename: str
    mime_type: str
    file_size_bytes: int
    sha256_hash: str
    width: int
    height: int
    created_at: str
    metadata: dict[str, Any] = {}
    content_url: str
