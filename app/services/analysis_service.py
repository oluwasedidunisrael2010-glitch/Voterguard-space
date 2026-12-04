import json
from typing import Any

from sqlalchemy.orm import Session

from app.core.constants import ADVISORY_NOTICE
from app.core.errors import ConflictError, NotFoundError
from app.core.utils import make_code, new_id, now_iso
from app.models import Analysis, AnalysisCheck, AnalysisFinding, CaseAnalysis
from app.repositories import analyses as repo
from app.repositories import cases as case_repo
from app.services import asset_service, audit_service, image_analysis, security_service
from app.services.context import Principal, RequestContext

_UNSET: Any = object()


def get_or_404(db: Session, analysis_id: str) -> Analysis:
    a = repo.get(db, analysis_id)
    if not a:
        raise NotFoundError("Analysis not found")
    return a


def _check_case(db: Session, principal: Principal, case_id: str):
    case = case_repo.get(db, case_id)
    if not case or not principal.can_access_jurisdiction(case.jurisdiction):
        raise NotFoundError("Case not found")
    return case


def create(db: Session, ctx: RequestContext, principal: Principal, *, asset_id: str, case_id: str | None,
           reference_notes: str) -> Analysis:
    asset = asset_service.get_asset_or_404(db, asset_id)
    case = _check_case(db, principal, case_id) if case_id else None
    data = asset_service.read_bytes(asset)
    if image_analysis.sha256_hex(data) != asset.sha256_hash:
        security_service.record(db, "asset.integrity_mismatch", "Critical", "analysis",
                                f"Stored SHA-256 mismatch for asset {asset.id}", actor_id=principal.id)
        audit_service.record(db, ctx, principal, "analysis", "analysis.create", target_type="asset",
                             target_id=asset.id, status="failure", detail="asset integrity mismatch")
        db.commit()
        raise ConflictError("Asset integrity check failed", code="integrity_mismatch")
    result = image_analysis.analyze(data, asset.original_filename, asset.sha256_hash)
    now = now_iso()
    row = Analysis(id=new_id(), record_code=make_code("AN"), asset_id=asset.id, case_id=case_id,
                   reference_notes=reference_notes.strip(), reviewer_notes="", perceptual_hash=result.perceptual_hash,
                   phash_algorithm=image_analysis.PHASH_ALGORITHM, quality=result.quality,
                   metadata_availability=result.availability, metadata_summary_json=json.dumps(result.metadata),
                   created_by=principal.id, created_at=now, updated_at=now, version=1)
    db.add(row)
    db.flush()
    for name, st, detail in result.checks:
        db.add(AnalysisCheck(id=new_id(), analysis_id=row.id, name=name, status=st, detail=detail, created_at=now))
    for cat, sev, summary, detail in result.findings:
        db.add(AnalysisFinding(id=new_id(), analysis_id=row.id, category=cat, severity=sev, summary=summary,
                               detail=detail, created_at=now))
    if case:
        db.add(CaseAnalysis(case_id=case.id, analysis_id=row.id, linked_by=principal.id, linked_at=now))
    audit_service.record(db, ctx, principal, "analysis", "analysis.create", target_type="analysis",
                         target_id=row.id, case_id=case_id, detail=f"quality={row.quality} record={row.record_code}")
    db.flush()
    return row


def update(db: Session, ctx: RequestContext | None, principal: Principal, analysis_id: str, *,
           reference_notes: str | None = None, reviewer_notes: str | None = None, case_id: Any = _UNSET,
           archived: bool | None = None, version: int | None = None) -> Analysis:
    a = get_or_404(db, analysis_id)
    if version is not None and version != a.version:
        raise ConflictError("Analysis was modified since it was read", code="version_conflict",
                            details={"current_version": a.version, "entity": "analysis"})
    changed: list[str] = []
    if reference_notes is not None:
        a.reference_notes = reference_notes.strip()
        changed.append("reference_notes")
    if reviewer_notes is not None:
        a.reviewer_notes = reviewer_notes.strip()
        changed.append("reviewer_notes")
    if case_id is not _UNSET and case_id != a.case_id:
        if case_id:
            case = _check_case(db, principal, case_id)
            if db.get(CaseAnalysis, (case.id, a.id)) is None:
                db.add(CaseAnalysis(case_id=case.id, analysis_id=a.id, linked_by=principal.id, linked_at=now_iso()))
        a.case_id = case_id
        changed.append("case_id")
    if archived is not None and archived != (a.archived_at is not None):
        a.archived_at = now_iso() if archived else None
        changed.append("archived")
    if changed:
        a.version += 1
        a.updated_at = now_iso()
        audit_service.record(db, ctx, principal, "analysis", "analysis.update", target_type="analysis",
                             target_id=a.id, case_id=a.case_id, detail=f"fields={changed}")
    db.flush()
    return a


def _assessment_out(r, include_raw: bool) -> dict:
    return {"id": r.id, "analysis_id": r.analysis_id, "provider": r.provider, "model_name": r.model_name,
            "model_version": r.model_version, "assessment": r.assessment, "confidence": r.confidence,
            "confidence_semantics": r.confidence_semantics, "limitations": json.loads(r.limitations_json),
            "status": r.status, "processing_time_ms": r.processing_time_ms, "assessed_at": r.assessed_at,
            "created_at": r.created_at,
            "raw_result": json.loads(r.raw_result_json) if include_raw and r.raw_result_json else None,
            "advisory_only": True}


def assessment_view(r, principal: Principal) -> dict:
    return _assessment_out(r, principal.has("ai:read_raw"))


def summary_view(a: Analysis, asset) -> dict:
    return {"id": a.id, "record_code": a.record_code, "asset_id": a.asset_id, "case_id": a.case_id,
            "perceptual_hash": a.perceptual_hash, "phash_algorithm": a.phash_algorithm, "quality": a.quality,
            "metadata_availability": a.metadata_availability, "created_by": a.created_by,
            "created_at": a.created_at, "updated_at": a.updated_at, "version": a.version,
            "archived_at": a.archived_at, "sha256_hash": asset.sha256_hash if asset else "",
            "file_name": asset.original_filename if asset else "", "mime_type": asset.mime_type if asset else "",
            "width": asset.width if asset else 0, "height": asset.height if asset else 0,
            "file_size_bytes": asset.file_size_bytes if asset else 0}


def detail_view(db: Session, principal: Principal, a: Analysis) -> dict:
    asset = repo.asset_for(db, a)
    timeline = [{"timestamp": e.created_at, "event": e.action, "actor_id": e.actor_id, "detail": e.detail_redacted}
                for e in repo.timeline_events(db, a.id)]
    assessments = repo.assessments(db, a.id)
    timeline += [{"timestamp": r.created_at, "event": f"ai_assessment.{r.status}", "actor_id": None,
                  "detail": f"{r.provider}/{r.model_name}"} for r in assessments]
    timeline.sort(key=lambda t: t["timestamp"])
    return {**summary_view(a, asset),
            "reference_notes": a.reference_notes, "reviewer_notes": a.reviewer_notes,
            "metadata_summary": json.loads(a.metadata_summary_json or "{}"),
            "checks": repo.checks(db, a.id), "findings": repo.findings(db, a.id),
            "ai_assessments": [_assessment_out(r, principal.has("ai:read_raw")) for r in assessments],
            "timeline": timeline, "notice": ADVISORY_NOTICE}
