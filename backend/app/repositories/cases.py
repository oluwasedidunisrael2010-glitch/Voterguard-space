from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Case, CaseAnalysis, CaseEvent, CaseEvidence, CaseMatch, CaseNote
from app.repositories.base import paginate


def get(db: Session, case_id: str) -> Case | None:
    return db.get(Case, case_id)


def list_cases(db: Session, limit: int, offset: int, *, scopes: set[str], status=None, priority=None,
               jurisdiction=None, lead_investigator_id=None, q=None):
    stmt = select(Case).order_by(Case.updated_at.desc(), Case.id)
    if "*" not in scopes:
        stmt = stmt.where(Case.jurisdiction.in_(scopes or {""}))
    if status:
        stmt = stmt.where(Case.status == status)
    if priority:
        stmt = stmt.where(Case.priority == priority)
    if jurisdiction:
        stmt = stmt.where(Case.jurisdiction == jurisdiction.upper())
    if lead_investigator_id:
        stmt = stmt.where(Case.lead_investigator_id == lead_investigator_id)
    if q:
        stmt = stmt.where(Case.title.like(f"%{q.strip()}%") | Case.case_number.like(f"%{q.strip()}%"))
    return paginate(db, stmt, limit, offset)


def analysis_ids(db: Session, case_id: str) -> list[str]:
    return list(db.scalars(select(CaseAnalysis.analysis_id).where(CaseAnalysis.case_id == case_id)
                           .order_by(CaseAnalysis.linked_at)).all())


def match_ids(db: Session, case_id: str) -> list[str]:
    return list(db.scalars(select(CaseMatch.match_id).where(CaseMatch.case_id == case_id)
                           .order_by(CaseMatch.linked_at)).all())


def notes(db: Session, case_id: str):
    return db.scalars(select(CaseNote).where(CaseNote.case_id == case_id)
                      .order_by(CaseNote.created_at, CaseNote.id)).all()


def evidence(db: Session, case_id: str):
    return db.scalars(select(CaseEvidence).where(CaseEvidence.case_id == case_id)
                      .order_by(CaseEvidence.added_at, CaseEvidence.id)).all()


def events(db: Session, case_id: str, limit: int, offset: int):
    stmt = select(CaseEvent).where(CaseEvent.case_id == case_id).order_by(CaseEvent.created_at, CaseEvent.id)
    return paginate(db, stmt, limit, offset)


def cases_for_match(db: Session, match_id: str) -> list[str]:
    return list(db.scalars(select(CaseMatch.case_id).where(CaseMatch.match_id == match_id)).all())
