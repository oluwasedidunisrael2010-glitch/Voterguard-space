from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.routers.deps import require
from app.schemas.dashboard import DashboardSummary
from app.services import dashboard_service
from app.services.context import Principal

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummary)
def summary(db: Session = Depends(get_db), principal: Principal = Depends(require("dashboard:read"))):
    return dashboard_service.summary(db, principal)
