from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.routers.deps import get_ctx, get_principal
from app.schemas.auth import LoginRequest, RefreshRequest, SessionInfo, TokenPair
from app.schemas.common import Message
from app.services import auth_service
from app.services.context import Principal, RequestContext

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenPair)
def login(body: LoginRequest, db: Session = Depends(get_db), ctx: RequestContext = Depends(get_ctx)):
    result = auth_service.login(db, ctx, body.email, body.password, body.client_id)
    db.commit()
    return result


@router.post("/refresh", response_model=TokenPair)
def refresh(body: RefreshRequest, db: Session = Depends(get_db), ctx: RequestContext = Depends(get_ctx)):
    result = auth_service.refresh(db, ctx, body.refresh_token)
    db.commit()
    return result


@router.post("/logout", response_model=Message)
def logout(db: Session = Depends(get_db), ctx: RequestContext = Depends(get_ctx),
           principal: Principal = Depends(get_principal)):
    auth_service.logout(db, ctx, principal)
    db.commit()
    return Message(status="logged_out")


@router.get("/session", response_model=SessionInfo)
def session(principal: Principal = Depends(get_principal)):
    return auth_service.session_info(principal)
