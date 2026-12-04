from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.constants import ADVISORY_NOTICE, CASE_STATUSES
from app.models import Analysis, Case, Match, ReferenceImage, SecurityEvent, SecurityEventAcknowledgement
from app.repositories import matches as match_repo
from app.services import screening_service
from app.services.context import Principal


def summary(db: Session, principal: Principal) -> dict:
    week = (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    scoped = "*" not in principal.scopes
    scopes = principal.scopes or {""}

    def count(stmt):
        return db.scalar(stmt) or 0

    refs = select(func.count()).select_from(ReferenceImage).where(ReferenceImage.status == "Active")
    cases = select(Case.status, func.count()).group_by(Case.status)
    if scoped:
        refs = refs.where(ReferenceImage.jurisdiction_code.in_(scopes))
        cases = cases.where(Case.jurisdiction.in_(scopes))
    rows, _ = match_repo.list_matches(db, 5, 0, scopes=principal.scopes, queue_order=True,
                                      statuses=("Pending", "Needs More Information"))
    pending = match_repo.list_matches(db, 1, 0, scopes=principal.scopes, review_status="Pending")[1]
    escalated = match_repo.list_matches(db, 1, 0, scopes=principal.scopes, review_status="Escalated")[1]
    by_status = {s: 0 for s in CASE_STATUSES}
    by_status.update({s: n for s, n in db.execute(cases).all()})
    unacked = count(select(func.count()).select_from(SecurityEvent).where(
        SecurityEvent.severity.in_(("Warning", "Critical")),
        SecurityEvent.id.not_in(select(SecurityEventAcknowledgement.security_event_id)))) \
        if principal.has("security:read") else 0
    return {"analyses_total": count(select(func.count()).select_from(Analysis)),
            "analyses_last_7_days": count(select(func.count()).select_from(Analysis).where(Analysis.created_at >= week)),
            "references_active": count(refs), "matches_pending_review": pending, "matches_escalated": escalated,
            "cases_by_status": by_status, "unacknowledged_security_events": unacked,
            "recent_matches": [{k: v for k, v in screening_service.match_view(r).items()
                                if k in ("id", "match_code", "reference_code", "screening_priority",
                                         "review_status", "similarity_score", "created_at")} for r in rows],
            "notice": ADVISORY_NOTICE}
