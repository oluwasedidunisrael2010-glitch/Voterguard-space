import json
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError, ValidationFailed
from app.core.utils import now_iso
from app.models import SystemSetting
from app.repositories import settings as repo
from app.services import audit_service
from app.services.context import Principal, RequestContext

DEFAULTS: dict[str, Any] = {
    "screening.max_hamming_distance": 10,
    "screening.max_candidates": 25,
    "ai.enabled": True,
    "review.require_notes": True,
}


def _validate(key: str, value: Any) -> Any:
    if key not in DEFAULTS:
        raise NotFoundError(f"Unknown setting '{key}'")
    if key == "screening.max_hamming_distance":
        if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 64:
            raise ValidationFailed("screening.max_hamming_distance must be an integer between 0 and 64")
    elif key == "screening.max_candidates":
        if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= 200:
            raise ValidationFailed("screening.max_candidates must be an integer between 1 and 200")
    elif key == "ai.enabled":
        if not isinstance(value, bool):
            raise ValidationFailed("ai.enabled must be a boolean")
    elif key == "review.require_notes":
        if value is not True:
            raise ValidationFailed("review.require_notes cannot be disabled: all decisions require notes")
    return value


def get_value(db: Session, key: str) -> Any:
    row = repo.get(db, key)
    return json.loads(row.value_json) if row else DEFAULTS[key]


def get_one(db: Session, key: str) -> dict:
    if key not in DEFAULTS:
        raise NotFoundError(f"Unknown setting '{key}'")
    row = repo.get(db, key)
    if row:
        return {"key": key, "value": json.loads(row.value_json), "version": row.version,
                "updated_at": row.updated_at, "updated_by": row.updated_by, "is_default": False}
    return {"key": key, "value": DEFAULTS[key], "version": 0, "updated_at": None, "updated_by": None,
            "is_default": True}


def get_all(db: Session) -> list[dict]:
    return [get_one(db, k) for k in sorted(DEFAULTS)]


def update(db: Session, ctx: RequestContext, principal: Principal, key: str, value: Any,
           version: int | None) -> dict:
    value = _validate(key, value)
    row = repo.get(db, key)
    now = now_iso()
    if row:
        if version is not None and version != row.version:
            raise ConflictError("Setting was modified by someone else", code="version_conflict",
                                details={"current_version": row.version})
        row.value_json = json.dumps(value)
        row.updated_by = principal.id
        row.updated_at = now
        row.version += 1
    else:
        if version not in (None, 0):
            raise ConflictError("Setting has no stored version", code="version_conflict",
                                details={"current_version": 0})
        db.add(SystemSetting(key=key, value_json=json.dumps(value), scope_type="system", updated_by=principal.id,
                             updated_at=now, version=1))
    audit_service.record(db, ctx, principal, "settings", "setting.update", target_type="setting", target_id=key,
                         detail=f"value={json.dumps(value)}")
    db.flush()
    return get_one(db, key)
