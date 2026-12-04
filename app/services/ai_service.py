import json
import re
import time

from sqlalchemy.orm import Session

from app.core.constants import AI_CONFIDENCE_SEMANTICS, AI_STANDARD_LIMITATIONS
from app.core.utils import new_id, now_iso
from app.models import AIAssessment
from app.repositories import matches as match_repo
from app.services import analysis_service, asset_service, audit_service, screening_service, settings_service
from app.services.ai_adapter import AIAdapter, AIAdapterError, AIUnavailable
from app.services.context import Principal, RequestContext

_FORBIDDEN = re.compile(r"\b(fraud\w*|misconduct|identif(?:y|ied|ies|ication)|same (?:person|individual)|"
                        r"facial recognition|face match\w*|illegal|criminal|rigg(?:ed|ing)|guilty)\b", re.I)
WITHHELD = ("[Provider text withheld: it contained language outside the advisory technical scope. "
            "Raw response is retained for authorized review.]")


def assess(db: Session, ctx: RequestContext, principal: Principal, adapter: AIAdapter, analysis_id: str,
           task: str) -> AIAssessment:
    analysis = analysis_service.get_or_404(db, analysis_id)
    asset = asset_service.get_asset_or_404(db, analysis.asset_id)
    row = AIAssessment(id=new_id(), analysis_id=analysis.id, provider=adapter.provider, model_name=adapter.model_name,
                       model_version="n/a", assessment="", confidence=None,
                       confidence_semantics=AI_CONFIDENCE_SEMANTICS,
                       limitations_json=json.dumps(AI_STANDARD_LIMITATIONS), raw_result_json=None,
                       input_sha256=asset.sha256_hash, status="pending", created_at=now_iso())
    db.add(row)
    db.flush()
    started = time.perf_counter()
    enabled = settings_service.get_value(db, "ai.enabled")
    try:
        if not enabled:
            raise AIUnavailable("AI assessments are disabled in settings")
        res = adapter.assess(image_bytes=asset_service.read_bytes(asset), mime_type=asset.mime_type, task=task,
                             context={"quality": analysis.quality, "metadata_availability":
                                      analysis.metadata_availability})
        limitations = list(AI_STANDARD_LIMITATIONS) + [x for x in res.limitations if x not in AI_STANDARD_LIMITATIONS]
        text = res.assessment
        if _FORBIDDEN.search(text):
            text = WITHHELD
            limitations.append("governance_filter_applied")
        row.model_name, row.model_version = res.model_name, res.model_version
        row.assessment, row.confidence = text, res.confidence
        row.limitations_json = json.dumps(limitations)
        row.raw_result_json = json.dumps(res.raw)
        row.processing_time_ms = res.processing_time_ms
        row.status = "completed"
        row.assessed_at = now_iso()
    except AIUnavailable as exc:
        row.status, row.assessment = "unavailable", f"AI assessment unavailable: {exc}"
        row.confidence_semantics = "not_applicable"
    except AIAdapterError as exc:
        row.status, row.assessment = "failed", f"AI assessment failed: {exc}"
        row.confidence_semantics = "not_applicable"
        row.processing_time_ms = int((time.perf_counter() - started) * 1000)
    db.flush()
    if row.status == "completed":
        text = screening_service.ai_findings_text(db, analysis.id)
        for m in match_repo.for_analysis(db, analysis.id):
            m.ai_findings, m.version, m.updated_at = text, m.version + 1, now_iso()
    audit_service.record(db, ctx, principal, "ai", "ai_assessment.create", target_type="analysis",
                         target_id=analysis.id, status="success" if row.status == "completed" else row.status,
                         detail=f"provider={row.provider} status={row.status}")
    db.flush()
    return row
