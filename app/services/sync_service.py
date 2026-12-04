"""Offline-first sync: idempotent batches, optimistic-version conflicts, receipts and cursor-based pulls.

Server-generated artefacts (analyses, hashes, matches) are never created through sync; clients may only push
notes, review decisions and case/analysis edits, each re-validated with the same services and permissions as REST.
"""
import base64
import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError, ConflictError, ForbiddenError, NotFoundError, ValidationFailed
from app.core.utils import new_id, now_iso
from app.models import Analysis, Case, Match, ReferenceImage, SyncDevice, SyncOperationReceipt
from app.repositories import sync as repo
from app.services import analysis_service, audit_service, case_service, review_service
from app.services.context import Principal, RequestContext

SUPPORTED = {("analysis", "update"): "analysis:update", ("case", "update"): "case:update",
             ("case_note", "create"): "case:note", ("review", "create"): "review:create"}


def register_device(db: Session, principal: Principal, client_id: str, label: str | None) -> SyncDevice:
    dev = repo.get_device(db, client_id)
    now = now_iso()
    if dev is None:
        dev = SyncDevice(client_id=client_id, user_id=principal.id, device_label=label, last_seen_at=now,
                         is_revoked=0)
        db.add(dev)
    else:
        if dev.user_id != principal.id:
            raise ForbiddenError("Device is registered to another user", code="device_owner_mismatch")
        if dev.is_revoked:
            raise ForbiddenError("Device has been revoked", code="device_revoked")
        dev.last_seen_at = now
        if label:
            dev.device_label = label
    db.flush()
    return dev


def _server_state(db: Session, entity_type: str, entity_id: str) -> dict | None:
    if entity_type == "analysis" and (a := db.get(Analysis, entity_id)):
        return {"version": a.version, "reference_notes": a.reference_notes, "reviewer_notes": a.reviewer_notes}
    if entity_type == "case" and (c := db.get(Case, entity_id)):
        return {"version": c.version, "title": c.title, "summary": c.summary, "status": c.status,
                "priority": c.priority}
    if entity_type == "review" and (m := db.get(Match, entity_id)):
        return {"version": m.version, "review_status": m.review_status}
    return None


def _dispatch(db: Session, ctx: RequestContext, principal: Principal, op: dict, base_version: int | None) -> tuple[int | None, str]:
    et, action, eid, p = op["entity_type"], op["action"], op["entity_id"], op.get("payload") or {}
    if (et, action) == ("analysis", "update"):
        allowed = {"reference_notes", "reviewer_notes"}
        if not set(p) <= allowed or not p:
            raise ValidationFailed(f"analysis.update payload must use only {sorted(allowed)}")
        a = analysis_service.update(db, ctx, principal, eid, version=base_version, **p)
        return a.version, eid
    if (et, action) == ("case", "update"):
        allowed = {"title", "summary", "status", "priority"}
        if not set(p) <= allowed or not p:
            raise ValidationFailed(f"case.update payload must use only {sorted(allowed)}")
        c = case_service.update(db, ctx, principal, eid, version=base_version, **p)
        return c.version, eid
    if (et, action) == ("case_note", "create"):
        body = p.get("body")
        if not isinstance(body, str) or not body.strip():
            raise ValidationFailed("case_note.create requires a non-empty 'body'")
        note = case_service.add_note(db, ctx, principal, eid, body)
        return None, note.id
    if (et, action) == ("review", "create"):
        decision, notes = p.get("decision"), p.get("notes")
        from app.core.constants import REVIEW_DECISIONS
        if decision not in REVIEW_DECISIONS or not isinstance(notes, str) or not notes.strip():
            raise ValidationFailed("review.create requires a valid 'decision' and non-empty 'notes'")
        res = review_service.create_review(db, ctx, principal, eid, decision, notes, base_version)
        return res["match_version"], res["review"].id
    raise ValidationFailed(f"Unsupported operation {et}.{action}")


def _result(op: dict, status: str, *, new_version=None, error=None, server_state=None, replayed=False) -> dict:
    return {"idempotency_key": op["idempotency_key"], "entity_type": op["entity_type"],
            "entity_id": op["entity_id"], "action": op["action"], "status": status, "replayed": replayed,
            "new_version": new_version, "error": error, "server_state": server_state}


def _run_one(db: Session, ctx: RequestContext, principal: Principal, op: dict, base_version: int | None) -> dict:
    perm = SUPPORTED.get((op["entity_type"], op["action"]))
    if perm is None:
        return _result(op, "rejected", error={"code": "unsupported_operation",
                                              "message": f"{op['entity_type']}.{op['action']} cannot be synced"})
    if not principal.has(perm):
        return _result(op, "rejected", error={"code": "permission_denied", "message": f"Missing {perm}"})
    try:
        with db.begin_nested():
            version, _ = _dispatch(db, ctx, principal, op, base_version)
        return _result(op, "applied", new_version=version)
    except ConflictError as exc:
        if exc.code == "version_conflict":
            return _result(op, "conflict", error={"code": exc.code, "message": exc.message, **(exc.details or {})},
                           server_state=_server_state(db, op["entity_type"] if op["entity_type"] != "case_note"
                                                      else "case", op["entity_id"]))
        return _result(op, "rejected", error={"code": exc.code, "message": exc.message})
    except NotFoundError as exc:
        return _result(op, "rejected", error={"code": exc.code, "message": exc.message})
    except AppError as exc:
        return _result(op, "rejected", error={"code": exc.code, "message": exc.message})


def process_batch(db: Session, ctx: RequestContext, principal: Principal, client_id: str, label: str | None,
                  operations: list[dict]) -> list[dict]:
    register_device(db, principal, client_id, label)
    db.commit()
    ctx.client_id = client_id
    results = []
    for op in operations:
        receipt = repo.get_receipt(db, client_id, op["idempotency_key"])
        if receipt:
            stored = json.loads(receipt.response_json)
            res = stored["outcome"]
            res["replayed"] = True
            if (receipt.entity_type, receipt.entity_id, receipt.action) != (op["entity_type"], op["entity_id"],
                                                                            op["action"]):
                res = _result(op, "rejected", error={"code": "idempotency_key_reused",
                                                     "message": "Key was already used for a different operation"})
            results.append(res)
            continue
        res = _run_one(db, ctx, principal, op, op.get("base_version"))
        db.add(SyncOperationReceipt(id=new_id(), client_id=client_id, idempotency_key=op["idempotency_key"],
                                    entity_type=op["entity_type"], entity_id=op["entity_id"], action=op["action"],
                                    status=res["status"], response_json=json.dumps({"operation": op, "outcome": res}),
                                    created_at=now_iso()))
        audit_service.record(db, ctx, principal, "sync", f"sync.{op['entity_type']}.{op['action']}",
                             target_type=op["entity_type"], target_id=op["entity_id"],
                             status="success" if res["status"] == "applied" else res["status"],
                             detail=f"key={op['idempotency_key'][:12]}")
        db.commit()
        results.append(res)
    return results


def resolve(db: Session, ctx: RequestContext, principal: Principal, client_id: str, key: str,
            resolution: str) -> dict:
    dev = repo.get_device(db, client_id)
    if not dev or dev.user_id != principal.id:
        raise NotFoundError("Device not found")
    receipt = repo.get_receipt(db, client_id, key)
    if not receipt:
        raise NotFoundError("Operation receipt not found")
    if receipt.status != "conflict":
        raise ConflictError("Only operations in conflict can be resolved", code="not_in_conflict")
    stored = json.loads(receipt.response_json)
    op = stored["operation"]
    ctx.client_id = client_id
    if resolution == "keep_server":
        outcome = _result(op, "resolved", server_state=_server_state(
            db, op["entity_type"] if op["entity_type"] != "case_note" else "case", op["entity_id"]))
        outcome["error"] = {"code": "resolved_keep_server", "message": "Client change discarded"}
    else:
        outcome = _run_one(db, ctx, principal, op, None)
        if outcome["status"] == "applied":
            outcome["status"] = "resolved"
        else:
            raise ConflictError("Client change could not be applied", code="resolution_failed",
                                details=outcome.get("error"))
    receipt.status = "resolved"
    receipt.response_json = json.dumps({"operation": op, "outcome": outcome, "resolution": resolution})
    audit_service.record(db, ctx, principal, "sync", "sync.resolve", target_type=op["entity_type"],
                         target_id=op["entity_id"], detail=f"resolution={resolution}")
    db.flush()
    return outcome


def _encode_cursor(ts: str, eid: str) -> str:
    return base64.urlsafe_b64encode(json.dumps([ts, eid]).encode()).decode()


def _decode_cursor(cursor: str | None) -> tuple[str, str]:
    if not cursor:
        return "", ""
    try:
        ts, eid = json.loads(base64.urlsafe_b64decode(cursor.encode()))
        return str(ts), str(eid)
    except Exception as exc:  # noqa: BLE001
        raise ValidationFailed("Invalid sync cursor") from exc


def _after(model, ts: str, eid: str):
    return (model.updated_at > ts) | ((model.updated_at == ts) & (model.id > eid))


def changes(db: Session, principal: Principal, client_id: str | None, cursor: str | None, limit: int) -> dict:
    ts, eid = _decode_cursor(cursor)
    scoped = "*" not in principal.scopes
    scopes = principal.scopes or {""}
    items: list[dict] = []

    def take(stmt, model):
        return db.scalars(stmt.where(_after(model, ts, eid)).order_by(model.updated_at, model.id).limit(limit + 1)).all()

    for a in take(select(Analysis), Analysis):
        items.append({"entity_type": "analysis", "entity_id": a.id, "version": a.version, "updated_at": a.updated_at,
                      "deleted": a.archived_at is not None,
                      "data": {"record_code": a.record_code, "case_id": a.case_id, "quality": a.quality,
                               "perceptual_hash": a.perceptual_hash, "reference_notes": a.reference_notes,
                               "reviewer_notes": a.reviewer_notes, "archived_at": a.archived_at}})
    rq = select(ReferenceImage)
    if scoped:
        rq = rq.where(ReferenceImage.jurisdiction_code.in_(scopes))
    for r in take(rq, ReferenceImage):
        items.append({"entity_type": "reference", "entity_id": r.id, "version": r.version, "updated_at": r.updated_at,
                      "deleted": r.status == "Archived",
                      "data": {"reference_code": r.reference_code, "label": r.label, "status": r.status,
                               "jurisdiction_code": r.jurisdiction_code, "perceptual_hash": r.perceptual_hash}})
    mq = select(Match).join(ReferenceImage, ReferenceImage.id == Match.reference_image_id)
    if scoped:
        mq = mq.where(ReferenceImage.jurisdiction_code.in_(scopes))
    for m in take(mq, Match):
        items.append({"entity_type": "match", "entity_id": m.id, "version": m.version, "updated_at": m.updated_at,
                      "deleted": False,
                      "data": {"match_code": m.match_code, "analysis_id": m.analysis_id,
                               "reference_image_id": m.reference_image_id, "review_status": m.review_status,
                               "similarity_score": m.similarity_score, "hamming_distance": m.hamming_distance,
                               "screening_priority": m.screening_priority}})
    cq = select(Case)
    if scoped:
        cq = cq.where(Case.jurisdiction.in_(scopes))
    for c in take(cq, Case):
        items.append({"entity_type": "case", "entity_id": c.id, "version": c.version, "updated_at": c.updated_at,
                      "deleted": False,
                      "data": {"case_number": c.case_number, "title": c.title, "status": c.status,
                               "priority": c.priority, "jurisdiction": c.jurisdiction}})
    items.sort(key=lambda i: (i["updated_at"], i["entity_id"]))
    has_more = len(items) > limit
    page = items[:limit]
    next_cursor = _encode_cursor(page[-1]["updated_at"], page[-1]["entity_id"]) if page else cursor
    if client_id:
        dev = repo.get_device(db, client_id)
        if dev and dev.user_id == principal.id and not dev.is_revoked:
            dev.last_pulled_cursor = next_cursor
            dev.last_seen_at = now_iso()
    return {"changes": page, "next_cursor": next_cursor, "has_more": has_more, "server_time": now_iso()}


def status(db: Session, principal: Principal, client_id: str | None) -> dict:
    dev = repo.get_device(db, client_id) if client_id else None
    if dev and dev.user_id != principal.id:
        dev = None
    return {"client_id": client_id, "registered": dev is not None, "revoked": bool(dev and dev.is_revoked),
            "last_seen_at": dev.last_seen_at if dev else None,
            "last_pulled_cursor": dev.last_pulled_cursor if dev else None,
            "pending_conflicts": repo.pending_conflicts(db, client_id) if dev else 0, "server_time": now_iso()}
