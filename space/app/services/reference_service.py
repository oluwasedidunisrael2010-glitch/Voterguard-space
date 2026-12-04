from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.core.utils import make_code, new_id, now_iso
from app.models import Asset, ReferenceImage
from app.repositories import references as repo
from app.services import asset_service, audit_service, image_analysis
from app.services.context import Principal, RequestContext


def view(db: Session, ref: ReferenceImage) -> dict:
    asset = db.get(Asset, ref.asset_id)
    d = {c.name: getattr(ref, c.name) for c in ReferenceImage.__table__.columns}
    d.update(sha256_hash=asset.sha256_hash if asset else "", file_name=asset.original_filename if asset else "",
             width=asset.width if asset else 0, height=asset.height if asset else 0,
             file_size_bytes=asset.file_size_bytes if asset else 0)
    return d


def get_or_404(db: Session, principal: Principal, ref_id: str) -> ReferenceImage:
    ref = repo.get(db, ref_id)
    if not ref or not principal.can_access_jurisdiction(ref.jurisdiction_code):
        raise NotFoundError("Reference image not found")
    return ref


def create(db: Session, ctx: RequestContext, principal: Principal, *, asset_id: str, label: str,
           jurisdiction_code: str, notes: str) -> ReferenceImage:
    if not principal.can_access_jurisdiction(jurisdiction_code):
        raise NotFoundError("Jurisdiction is outside your assigned scope")
    asset = asset_service.get_asset_or_404(db, asset_id)
    result = image_analysis.analyze(asset_service.read_bytes(asset), asset.original_filename, asset.sha256_hash)
    now = now_iso()
    ref = ReferenceImage(id=new_id(), reference_code=make_code("REF"), asset_id=asset.id, label=label.strip(),
                         jurisdiction_code=jurisdiction_code, perceptual_hash=result.perceptual_hash,
                         phash_algorithm=image_analysis.PHASH_ALGORITHM, quality=result.quality,
                         metadata_availability=result.availability, status="Active", notes=notes.strip(),
                         added_by=principal.id, created_at=now, updated_at=now, version=1)
    db.add(ref)
    audit_service.record(db, ctx, principal, "reference", "reference.create", target_type="reference",
                         target_id=ref.id, detail=f"code={ref.reference_code} jurisdiction={jurisdiction_code}")
    db.flush()
    return ref


def update(db: Session, ctx: RequestContext | None, principal: Principal, ref_id: str, *, label=None, notes=None,
           status=None, version=None) -> ReferenceImage:
    ref = get_or_404(db, principal, ref_id)
    if version is not None and version != ref.version:
        raise ConflictError("Reference was modified since it was read", code="version_conflict",
                            details={"current_version": ref.version, "entity": "reference"})
    changed = []
    if label is not None:
        ref.label = label.strip()
        changed.append("label")
    if notes is not None:
        ref.notes = notes.strip()
        changed.append("notes")
    if status is not None and status != ref.status:
        ref.status = status
        ref.archived_at = now_iso() if status == "Archived" else None
        changed.append("status")
    if changed:
        ref.version += 1
        ref.updated_at = now_iso()
        audit_service.record(db, ctx, principal, "reference", "reference.update", target_type="reference",
                             target_id=ref.id, detail=f"fields={changed}")
    db.flush()
    return ref


def archive(db: Session, ctx: RequestContext, principal: Principal, ref_id: str) -> ReferenceImage:
    ref = get_or_404(db, principal, ref_id)
    if ref.status != "Archived":
        ref.status = "Archived"
        ref.archived_at = now_iso()
        ref.updated_at = ref.archived_at
        ref.version += 1
        audit_service.record(db, ctx, principal, "reference", "reference.archive", target_type="reference",
                             target_id=ref.id, detail="soft-delete")
    db.flush()
    return ref
