from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class SyncOperation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    idempotency_key: str = Field(min_length=8, max_length=128)
    entity_type: str
    entity_id: str
    action: str
    base_version: int | None = Field(default=None, ge=1)
    payload: dict[str, Any] = Field(default_factory=dict)


class SyncBatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    client_id: str = Field(min_length=3, max_length=128)
    device_label: str | None = Field(default=None, max_length=120)
    operations: list[SyncOperation] = Field(min_length=1, max_length=100)


class SyncOperationResult(BaseModel):
    idempotency_key: str
    entity_type: str
    entity_id: str
    action: str
    status: str
    replayed: bool = False
    new_version: int | None = None
    error: dict[str, Any] | None = None
    server_state: dict[str, Any] | None = None


class SyncBatchResponse(BaseModel):
    client_id: str
    results: list[SyncOperationResult]
    server_time: str


class SyncResolveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    client_id: str = Field(min_length=3, max_length=128)
    idempotency_key: str
    resolution: str = Field(pattern=r"^(keep_server|apply_client)$")


class SyncChange(BaseModel):
    entity_type: str
    entity_id: str
    version: int
    updated_at: str
    deleted: bool = False
    data: dict[str, Any]


class SyncChangesResponse(BaseModel):
    changes: list[SyncChange]
    next_cursor: str | None
    has_more: bool
    server_time: str


class SyncStatus(BaseModel):
    client_id: str | None
    registered: bool
    revoked: bool
    last_seen_at: str | None
    last_pulled_cursor: str | None
    pending_conflicts: int
    server_time: str
