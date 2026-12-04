from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.constants import ADVISORY_NOTICE
from app.core.utils import now_iso
from app.models import Match, ReferenceImage, Review
from app.repositories import cases as case_repo
from app.services import audit_service, case_service
from app.services.context import Principal, RequestContext


def screening_summary(db: Session, ctx: RequestContext, principal: Principal, created_from: str | None,
                      created_to: str | None) -> dict:
    def window(stmt, col):
        if created_from:
            stmt = stmt.where(col >= created_from)
        if created_to:
            stmt = stmt.where(col <= created_to)
        return stmt

    mq = select(Match.screening_priority, Match.review_status, func.count()).join(
        ReferenceImage, ReferenceImage.id == Match.reference_image_id).group_by(
        Match.screening_priority, Match.review_status)
    if "*" not in principal.scopes:
        mq = mq.where(ReferenceImage.jurisdiction_code.in_(principal.scopes or {""}))
    mq = window(mq, Match.created_at)
    by_priority: dict[str, int] = {}
    by_status: dict[str, int] = {}
    total = 0
    for pr, st, n in db.execute(mq).all():
        by_priority[pr] = by_priority.get(pr, 0) + n
        by_status[st] = by_status.get(st, 0) + n
        total += n
    rq = window(select(Review.decision, func.count()).group_by(Review.decision), Review.created_at)
    audit_service.record(db, ctx, principal, "report", "report.screening_summary", detail="generated")
    return {"generated_at": now_iso(), "window": {"from": created_from, "to": created_to}, "matches_total": total,
            "matches_by_priority": by_priority, "matches_by_review_status": by_status,
            "reviews_by_decision": {d: n for d, n in db.execute(rq).all()}, "notice": ADVISORY_NOTICE}


def case_export(db: Session, ctx: RequestContext, principal: Principal, case_id: str) -> dict:
    case = case_service.get_or_404(db, principal, case_id)
    events, _ = case_repo.events(db, case.id, 1000, 0)
    audit_service.record(db, ctx, principal, "report", "report.case_export", target_type="case",
                         target_id=case.id, case_id=case.id)
    detail = case_service.detail_view(db, case)
    return {"generated_at": now_iso(), "case": {k: v for k, v in detail.items() if k not in ("notes", "evidence", "events")},
            "notes": [{"author_id": n.author_id, "body": n.body, "created_at": n.created_at} for n in detail["notes"]],
            "evidence": [{"type": e.evidence_type, "reference_id": e.reference_id, "title": e.title,
                          "summary": e.summary, "added_at": e.added_at} for e in detail["evidence"]],
            "events": [{"event": e.event, "detail": e.detail, "actor_id": e.actor_id, "created_at": e.created_at}
                       for e in events], "notice": ADVISORY_NOTICE}
