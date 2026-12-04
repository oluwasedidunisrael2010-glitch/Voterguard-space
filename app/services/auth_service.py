import hashlib
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import TooManyRequestsError, UnauthorizedError
from app.core.security import (burn_password_check, create_access_token, generate_refresh_token, hash_token,
                               verify_password)
from app.core.utils import new_id, now_iso
from app.models import AuthSession, User
from app.repositories import audit as audit_repo
from app.repositories import users as users_repo
from app.services import audit_service, security_service
from app.services.context import Principal, RequestContext


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _email_key(email: str) -> str:
    return hashlib.sha256(email.strip().lower().encode()).hexdigest()[:16]


def _issue(db: Session, user: User, client_id: str | None) -> dict:
    s = get_settings()
    raw = generate_refresh_token()
    now = datetime.now(timezone.utc)
    expires = now + timedelta(days=s.refresh_token_ttl_days)
    session = AuthSession(id=new_id(), user_id=user.id, refresh_token_hash=hash_token(raw), client_id=client_id,
                          expires_at=_iso(expires), created_at=_iso(now), last_used_at=_iso(now))
    db.add(session)
    db.flush()
    access, _ = create_access_token(user.id, session.id)
    return {"access_token": access, "refresh_token": raw, "token_type": "bearer",
            "expires_in": s.access_token_ttl_minutes * 60, "refresh_expires_at": session.expires_at}


def login(db: Session, ctx: RequestContext, email: str, password: str, client_id: str | None) -> dict:
    s = get_settings()
    key = _email_key(email)
    since = _iso(datetime.now(timezone.utc) - timedelta(minutes=s.login_lockout_minutes))
    if audit_repo.count_failures(db, "auth.login", key, since) >= s.login_max_failures:
        security_service.record(db, "auth.lockout", "Warning", "auth", "Login attempt rejected: account throttled")
        audit_service.record(db, ctx, None, "auth", "auth.login", target_type="login_key", target_id=key,
                             status="failure", detail="throttled")
        db.commit()
        raise TooManyRequestsError("Too many failed attempts. Try again later.")
    user = users_repo.get_by_email(db, email)
    ok = bool(user and user.is_active and verify_password(password, user.password_hash))
    if not user:
        burn_password_check(password)
    if not ok:
        audit_service.record(db, ctx, None, "auth", "auth.login", target_type="login_key", target_id=key,
                             status="failure", detail="invalid credentials", actor_id=user.id if user else None)
        security_service.record(db, "auth.login_failed", "Warning", "auth", "Failed login attempt",
                                actor_id=user.id if user else None)
        db.commit()
        raise UnauthorizedError("Invalid credentials")
    tokens = _issue(db, user, client_id or ctx.client_id)
    user.last_active_at = now_iso()
    audit_service.record(db, ctx, None, "auth", "auth.login", target_type="user", target_id=user.id,
                         actor_id=user.id)
    return tokens


def refresh(db: Session, ctx: RequestContext, raw_token: str) -> dict:
    session = db.scalar(select(AuthSession).where(AuthSession.refresh_token_hash == hash_token(raw_token)))
    if not session:
        raise UnauthorizedError("Invalid refresh token")
    now = now_iso()
    if session.revoked_at:
        # Reuse of a rotated/revoked token: treat as possible theft and kill every session of the user.
        for sess in db.scalars(select(AuthSession).where(AuthSession.user_id == session.user_id,
                                                         AuthSession.revoked_at.is_(None))):
            sess.revoked_at = now
        security_service.record(db, "auth.refresh_reuse", "Critical", "auth",
                                "Revoked refresh token presented; all sessions revoked", actor_id=session.user_id)
        audit_service.record(db, ctx, None, "auth", "auth.refresh", target_type="session", target_id=session.id,
                             status="failure", detail="refresh token reuse", actor_id=session.user_id)
        db.commit()
        raise UnauthorizedError("Invalid refresh token")
    user = users_repo.get(db, session.user_id)
    if session.expires_at <= now or not user or not user.is_active:
        raise UnauthorizedError("Refresh token expired")
    session.revoked_at = now
    tokens = _issue(db, user, session.client_id)
    audit_service.record(db, ctx, None, "auth", "auth.refresh", target_type="user", target_id=user.id,
                         actor_id=user.id)
    return tokens


def logout(db: Session, ctx: RequestContext, principal: Principal) -> None:
    session = db.get(AuthSession, principal.session_id)
    if session and not session.revoked_at:
        session.revoked_at = now_iso()
    audit_service.record(db, ctx, principal, "auth", "auth.logout", target_type="session",
                         target_id=principal.session_id)


def session_info(principal: Principal) -> dict:
    from app.core.constants import ADVISORY_NOTICE
    u = principal.user
    return {"user": {"id": u.id, "email": u.email, "display_name": u.display_name, "title": u.title,
                     "department": u.department, "is_active": bool(u.is_active)},
            "roles": sorted(principal.roles), "permissions": sorted(principal.permissions),
            "jurisdiction_scopes": sorted(principal.scopes), "session_id": principal.session_id,
            "session_expires_at": principal.session_expires_at, "notice": ADVISORY_NOTICE}
