from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.routers.deps import get_ctx, require
from app.schemas.settings import SettingOut, SettingUpdate
from app.services import settings_service
from app.services.context import Principal, RequestContext

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("", response_model=list[SettingOut])
def list_settings(db: Session = Depends(get_db), _: Principal = Depends(require("settings:read"))):
    return settings_service.get_all(db)


@router.get("/{key}", response_model=SettingOut)
def get_setting(key: str, db: Session = Depends(get_db), _: Principal = Depends(require("settings:read"))):
    return settings_service.get_one(db, key)


@router.put("/{key}", response_model=SettingOut)
def put_setting(key: str, body: SettingUpdate, db: Session = Depends(get_db),
                ctx: RequestContext = Depends(get_ctx), principal: Principal = Depends(require("settings:write"))):
    result = settings_service.update(db, ctx, principal, key, body.value, body.version)
    db.commit()
    return result
