from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.database.session import get_db
from app.repositories import users as repo
from app.routers.deps import get_ctx, require
from app.schemas.common import Page
from app.schemas.users import DirectoryEntry, RolesUpdate, UserCreate, UserOut, UserUpdate
from app.services import user_service
from app.services.context import Principal, RequestContext

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=Page[UserOut])
def list_users(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), q: str | None = None,
               db: Session = Depends(get_db), _: Principal = Depends(require("user:read"))):
    rows, total = repo.list_users(db, limit, offset, q)
    return {"items": [user_service.user_view(db, u) for u in rows], "total": total, "limit": limit, "offset": offset}


@router.post("", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, db: Session = Depends(get_db), ctx: RequestContext = Depends(get_ctx),
                principal: Principal = Depends(require("user:manage"))):
    user = user_service.create_user(db, ctx, principal, email=body.email, display_name=body.display_name,
                                    password=body.password, title=body.title, department=body.department,
                                    roles=body.roles)
    db.commit()
    return user_service.user_view(db, user)


@router.get("/directory", response_model=list[DirectoryEntry])
def directory(db: Session = Depends(get_db), _: Principal = Depends(require("dashboard:read"))):
    """Minimal name directory (no emails) so any signed-in user can see who acted on a record."""
    rows, _total = repo.list_users(db, 500, 0)
    return [{"id": u.id, "display_name": u.display_name, "title": u.title, "department": u.department,
             "roles": [code for code, _s in repo.assignments(db, u.id)]} for u in rows if u.is_active]


@router.get("/{user_id}", response_model=UserOut)
def get_user(user_id: str, db: Session = Depends(get_db), _: Principal = Depends(require("user:read"))):
    user = repo.get(db, user_id)
    if not user:
        raise NotFoundError("User not found")
    return user_service.user_view(db, user)


@router.patch("/{user_id}", response_model=UserOut)
def update_user(user_id: str, body: UserUpdate, db: Session = Depends(get_db),
                ctx: RequestContext = Depends(get_ctx), principal: Principal = Depends(require("user:manage"))):
    user = user_service.update_user(db, ctx, principal, user_id, fields_set=body.model_fields_set,
                                    **body.model_dump(exclude_unset=False))
    db.commit()
    return user_service.user_view(db, user)


@router.put("/{user_id}/roles", response_model=UserOut)
def set_roles(user_id: str, body: RolesUpdate, db: Session = Depends(get_db),
              ctx: RequestContext = Depends(get_ctx), principal: Principal = Depends(require("user:manage"))):
    user = user_service.set_roles(db, ctx, principal, user_id, body.roles)
    db.commit()
    return user_service.user_view(db, user)
