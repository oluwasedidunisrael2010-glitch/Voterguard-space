from sqlalchemy.orm import Session

from app.core.constants import ADVISORY_NOTICE, OPEN_REVIEW_STATUSES
from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.core.utils import new_id, now_iso
from app.models import Match, Review
from app.repositories import cases as case_repo
from app.repositories import matches as match_repo
from app.repositories import reviews as repo
from app.services import audit_service, case_service
from app.services.context import Principal, RequestContext

FINAL = ("Confirmed Duplicate", "Not Duplicate")


def _load(db: Session, principal: Principal, match_id: str) -> Match:
    row = match_repo.get_with_context(db, match_id, principal.scopes)
    if not row:
        raise NotFoundError("Match not found")
    return row[0]


def _record(db: Session, ctx: RequestContext | None, principal: Principal, match: Match, decision: str, notes: str,
            match_version: int | None, is_override: bool, action: str) -> dict:
    if match_version is not None and match_version != match.version:
        raise ConflictError("Match changed since it was read", code="version_conflict",
                            details={"current_version": match.version, "entity": "match",
                                     "current_review_status": match.review_status})
    prior = repo.latest(db, match.id)
    review = Review(id=new_id(), match_id=match.id, reviewer_id=principal.id, decision=decision, notes=notes.strip(),
                    is_override=1 if is_override else 0,
                    supersedes_review_id=prior.id if (is_override and prior) else None, created_at=now_iso(),
                    match_version_at_decision=match.version)
    db.add(review)
    previous_status = match.review_status
    match.review_status = decision
    match.version += 1
    match.updated_at = review.created_at
    db.flush()
    audit_service.record(db, ctx, principal, "review", action, target_type="match", target_id=match.id,
                         detail=f"{previous_status} -> {decision}")
    for cid in case_repo.cases_for_match(db, match.id):
        case_service.add_event(db, cid, principal.id, f"match.{action.split('.')[-1]}",
                               f"{match.match_code}: {decision}")
    db.flush()
    return {"review": review, "match_review_status": match.review_status, "match_version": match.version,
            "notice": ADVISORY_NOTICE}


def create_review(db: Session, ctx: RequestContext | None, principal: Principal, match_id: str, decision: str,
                  notes: str, match_version: int | None = None) -> dict:
    match = _load(db, principal, match_id)
    if decision == "Escalated" and not principal.has("review:escalate"):
        raise ForbiddenError("Escalation requires the review:escalate permission", code="permission_denied")
    if match.review_status not in OPEN_REVIEW_STATUSES:
        raise ConflictError("Match already has a decision; an override is required to change it",
                            code="decision_exists", details={"review_status": match.review_status})
    return _record(db, ctx, principal, match, decision, notes, match_version, False, "review.create")


def override(db: Session, ctx: RequestContext | None, principal: Principal, match_id: str, decision: str,
             notes: str, match_version: int | None = None) -> dict:
    match = _load(db, principal, match_id)
    if match.review_status == "Pending":
        raise ConflictError("Nothing to override: match has no prior decision", code="no_prior_decision")
    if decision == match.review_status:
        raise ConflictError("Override must change the current decision", code="decision_unchanged")
    return _record(db, ctx, principal, match, decision, notes, match_version, True, "review.override")


def escalate(db: Session, ctx: RequestContext | None, principal: Principal, match_id: str, notes: str,
             match_version: int | None = None) -> dict:
    match = _load(db, principal, match_id)
    if match.review_status == "Escalated":
        raise ConflictError("Match is already escalated", code="already_escalated")
    return _record(db, ctx, principal, match, "Escalated", notes, match_version,
                   match.review_status in FINAL, "review.escalate")


def history(db: Session, principal: Principal, match_id: str):
    _load(db, principal, match_id)
    return repo.for_match(db, match_id)
