from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.routers.deps import get_ctx, require
from app.services import report_service
from app.services.context import Principal, RequestContext

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/screening-summary")
def screening_summary(created_from: str | None = None, created_to: str | None = None,
                      db: Session = Depends(get_db), ctx: RequestContext = Depends(get_ctx),
                      principal: Principal = Depends(require("report:read"))) -> dict[str, Any]:
    result = report_service.screening_summary(db, ctx, principal, created_from, created_to)
    db.commit()
    return result


@router.get("/cases/{case_id}")
def case_report(case_id: str, db: Session = Depends(get_db), ctx: RequestContext = Depends(get_ctx),
                principal: Principal = Depends(require("report:read"))) -> dict[str, Any]:
    result = report_service.case_export(db, ctx, principal, case_id)
    db.commit()
    return result
