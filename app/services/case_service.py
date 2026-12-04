from typing import Any

from sqlalchemy.orm import Session

from app.core.constants import ADVISORY_NOTICE
from app.core.errors import ConflictError, NotFoundError, ValidationFailed
from app.core.utils import make_code, new_id, now_iso
from app.models import Analysis, Case, CaseAnalysis, CaseEvent, CaseEvidence, CaseMatch, CaseNote, Match, Review
from app.repositories import cases as repo
from app.repositories import matches as match_repo
from app.repositories import users as user_repo
from app.services import audit_service
from app.services.context import Principal, RequestContext

TRANSITIONS: dict[str, set[str]] = {
    "Open": {"Pending Review", "Escalated", "Resolved", "Closed"},
    "Pending Review": {"Open", "Escalated", "Resolved", "Closed"},
    "Escalated": {"Pending Review", "Resolved", "Closed"},
    "Resolved": {"Open", "Closed"},
    "Closed": set(),
}


def add_event(db: Session, case_id: str, actor_id: str, event: str, detail: str = "") -> None:
    db.add(CaseEvent(id=new_id(), case_id=case_id, actor_id=actor_id, event=event, detail=detail[:1000],
                     created_at=now_iso()))


def get_or_404(db: Session, principal: Principal, case_id: str) -> Case:
    case = repo.get(db, case_id)
    if not case or not principal.can_access_jurisdiction(case.jurisdiction):
        raise NotFoundError("Case not found")
    return case


def _check_lead(db: Session, user_id: str) -> None:
    u = user_repo.get(db, user_id)
    if not u or not u.is_active:
        raise ValidationFailed("Lead investigator must be an existing, active user")


def _link(db: Session, principal: Principal, case: Case, analysis_ids: list[str], match_ids: list[str]) -> list[str]:
    linked = []
    now = now_iso()
    for aid in dict.fromkeys(analysis_ids):
        if not db.get(Analysis, aid):
            raise NotFoundError(f"Analysis {aid} not found")
        if not db.get(CaseAnalysis, (case.id, aid)):
            db.add(CaseAnalysis(case_id=case.id, analysis_id=aid, linked_by=principal.id, linked_at=now))
            linked.append(f"analysis:{aid}")
    for mid in dict.fromkeys(match_ids):
        if not match_repo.get_with_context(db, mid, principal.scopes):
            raise NotFoundError(f"Match {mid} not found")
        if not db.get(CaseMatch, (case.id, mid)):
            db.add(CaseMatch(case_id=case.id, match_id=mid, linked_by=principal.id, linked_at=now))
            linked.append(f"match:{mid}")
    db.flush()
    return linked


def create(db: Session, ctx: RequestContext, principal: Principal, *, title: str, summary: str, jurisdiction: str,
           priority: str, lead_investigator_id: str | None, analysis_ids: list[str],
           match_ids: list[str]) -> Case:
    if not principal.can_access_jurisdiction(jurisdiction):
        raise NotFoundError("Jurisdiction is outside your assigned scope")
    if lead_investigator_id:
        _check_lead(db, lead_investigator_id)
    now = now_iso()
    case = Case(id=new_id(), case_number=make_code("CASE"), title=title.strip(), summary=summary.strip(),
                jurisdiction=jurisdiction, status="Open", priority=priority,
                lead_investigator_id=lead_investigator_id, created_by=principal.id, created_at=now, updated_at=now,
                version=1)
    db.add(case)
    db.flush()
    linked = _link(db, principal, case, analysis_ids, match_ids)
    add_event(db, case.id, principal.id, "case.created", f"{case.case_number} priority={priority}")
    if linked:
        add_event(db, case.id, principal.id, "case.items_linked", ", ".join(linked))
    audit_service.record(db, ctx, principal, "case", "case.create", target_type="case", target_id=case.id,
                         case_id=case.id, detail=case.case_number)
    db.flush()
    return case


_UNSET: Any = object()


def update(db: Session, ctx: RequestContext | None, principal: Principal, case_id: str, *, title=None, summary=None,
           status=None, priority=None, lead_investigator_id: Any = _UNSET, link_analysis_ids=(),
           link_match_ids=(), version: int | None = None) -> Case:
    case = get_or_404(db, principal, case_id)
    if version is not None and version != case.version:
        raise ConflictError("Case was modified since it was read", code="version_conflict",
                            details={"current_version": case.version, "entity": "case"})
    changed: list[str] = []
    if title is not None:
        case.title = title.strip()
        changed.append("title")
    if summary is not None:
        case.summary = summary.strip()
        changed.append("summary")
    if priority is not None and priority != case.priority:
        add_event(db, case.id, principal.id, "case.priority_changed", f"{case.priority} -> {priority}")
        case.priority = priority
        changed.append("priority")
    if lead_investigator_id is not _UNSET and lead_investigator_id != case.lead_investigator_id:
        if lead_investigator_id:
            _check_lead(db, lead_investigator_id)
        add_event(db, case.id, principal.id, "case.lead_changed", f"{case.lead_investigator_id} -> {lead_investigator_id}")
        case.lead_investigator_id = lead_investigator_id
        changed.append("lead_investigator_id")
    if status is not None and status != case.status:
        if status not in TRANSITIONS[case.status]:
            raise ConflictError(f"Invalid status transition {case.status} -> {status}", code="invalid_transition",
                                details={"allowed": sorted(TRANSITIONS[case.status])})
        add_event(db, case.id, principal.id, "case.status_changed", f"{case.status} -> {status}")
        case.status = status
        case.closed_at = now_iso() if status == "Closed" else None
        changed.append("status")
    linked = _link(db, principal, case, list(link_analysis_ids), list(link_match_ids))
    if linked:
        add_event(db, case.id, principal.id, "case.items_linked", ", ".join(linked))
        changed.append("links")
    if changed:
        case.version += 1
        case.updated_at = now_iso()
        audit_service.record(db, ctx, principal, "case", "case.update", target_type="case", target_id=case.id,
                             case_id=case.id, detail=f"fields={changed}")
    db.flush()
    return case


def add_note(db: Session, ctx: RequestContext | None, principal: Principal, case_id: str, body: str) -> CaseNote:
    case = get_or_404(db, principal, case_id)
    if case.status == "Closed":
        raise ConflictError("Case is closed", code="case_closed")
    note = CaseNote(id=new_id(), case_id=case.id, author_id=principal.id, body=body.strip(), created_at=now_iso())
    db.add(note)
    case.updated_at = note.created_at
    add_event(db, case.id, principal.id, "case.note_added", f"note={note.id}")
    audit_service.record(db, ctx, principal, "case", "case.note.add", target_type="case", target_id=case.id,
                         case_id=case.id, detail=f"note={note.id}")
    db.flush()
    return note


def add_evidence(db: Session, ctx: RequestContext, principal: Principal, case_id: str, *, evidence_type: str,
                 reference_id: str, title: str, summary: str) -> CaseEvidence:
    case = get_or_404(db, principal, case_id)
    if case.status == "Closed":
        raise ConflictError("Case is closed", code="case_closed")
    if evidence_type in ("Image Analysis", "Metadata Extract"):
        exists = db.get(Analysis, reference_id) is not None
    elif evidence_type == "Match Pair":
        exists = match_repo.get_with_context(db, reference_id, principal.scopes) is not None
    else:
        exists = db.get(Review, reference_id) is not None
    if not exists:
        raise NotFoundError(f"Referenced {evidence_type} record not found")
    ev = CaseEvidence(id=new_id(), case_id=case.id, evidence_type=evidence_type, reference_id=reference_id,
                      title=title.strip(), summary=summary.strip(), added_by=principal.id, added_at=now_iso())
    db.add(ev)
    case.updated_at = ev.added_at
    add_event(db, case.id, principal.id, "case.evidence_added", f"{evidence_type}: {title.strip()}")
    audit_service.record(db, ctx, principal, "case", "case.evidence.add", target_type="case", target_id=case.id,
                         case_id=case.id, detail=f"{evidence_type} ref={reference_id}")
    db.flush()
    return ev


def detail_view(db: Session, case: Case) -> dict:
    d = {c.name: getattr(case, c.name) for c in Case.__table__.columns}
    d.update(analysis_ids=repo.analysis_ids(db, case.id), match_ids=repo.match_ids(db, case.id),
             notes=repo.notes(db, case.id), evidence=repo.evidence(db, case.id), notice=ADVISORY_NOTICE,
             events=repo.events(db, case.id, 500, 0)[0])
    return d
