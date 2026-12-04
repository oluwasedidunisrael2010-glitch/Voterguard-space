from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.security import decode_access_token
from app.core.utils import now_iso
from app.database.session import get_db
from app.models import AuthSession, User
from app.repositories import users as users_repo
from app.services import audit_service, security_service
from app.services.ai_adapter import AIAdapter, build_adapter
from app.services.context import Principal, RequestContext

_bearer = HTTPBearer(auto_error=False)


def get_ctx(request: Request) -> RequestContext:
    return RequestContext(request_id=getattr(request.state, "request_id", None),
                          client_id=request.headers.get("X-Client-Id"),
                          ip=request.client.host if request.client else None)


def get_principal(creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
                  db: Session = Depends(get_db)) -> Principal:
    """Identity, roles and permissions are always resolved server-side from the database."""
    if creds is None:
        raise UnauthorizedError("Authentication required")
    claims = decode_access_token(creds.credentials)
    session = db.get(AuthSession, claims["sid"])
    if (not session or session.user_id != claims["sub"] or session.revoked_at
            or session.expires_at <= now_iso()):
        raise UnauthorizedError("Session is no longer valid")
    user: User | None = users_repo.get(db, claims["sub"])
    if not user or not user.is_active:
        raise UnauthorizedError("Account is inactive")
    assigned = users_repo.assignments(db, user.id)
    roles = sorted({code for code, _ in assigned})
    scopes = {(s or "*").upper() if (s or "*") != "*" else "*" for _, s in assigned}
    return Principal(user=user, roles=roles, permissions=users_repo.permissions_for(db, roles), scopes=scopes,
                     session_id=session.id, session_expires_at=session.expires_at)


def require(*permissions: str):
    def dependency(principal: Principal = Depends(get_principal), db: Session = Depends(get_db),
                   ctx: RequestContext = Depends(get_ctx)) -> Principal:
        missing = [p for p in permissions if not principal.has(p)]
        if missing:
            security_service.record(db, "authz.denied", "Warning", "rbac",
                                    f"Permission denied: {','.join(missing)}", actor_id=principal.id)
            audit_service.record(db, ctx, principal, "authz", "authz.denied", status="denied",
                                 detail=f"missing={missing}")
            db.commit()
            raise ForbiddenError("You do not have permission to perform this action", code="permission_denied")
        return principal

    return dependency


def get_ai_adapter() -> AIAdapter:
    return build_adapter(get_settings())
