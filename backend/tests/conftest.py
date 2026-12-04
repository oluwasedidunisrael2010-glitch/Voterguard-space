import os
import shutil
import tempfile
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="voterguard-tests-")
os.environ.update({
    "DATABASE_URL": f"sqlite:///{_TMP}/test.db",
    "STORAGE_DIR": f"{_TMP}/storage",
    "JWT_SECRET": "test-secret-key-that-is-at-least-32-bytes-long",
    "ENVIRONMENT": "test",
    "AI_ENABLED": "false",
    "BOOTSTRAP_ADMIN_EMAIL": "",
    "BOOTSTRAP_ADMIN_PASSWORD": "",
    "LOGIN_MAX_FAILURES": "5",
})

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import app.models  # noqa: E402,F401
from app.database.base import Base  # noqa: E402
from app.database.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.schemas.users import RoleAssignment  # noqa: E402
from app.services import bootstrap, user_service  # noqa: E402

PASSWORD = "Str0ng-Passw0rd!"


@pytest.fixture(autouse=True)
def _fresh_state():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    storage = Path(os.environ["STORAGE_DIR"])
    shutil.rmtree(storage, ignore_errors=True)
    storage.mkdir(parents=True, exist_ok=True)
    with SessionLocal() as db:
        bootstrap.seed_rbac(db)
        db.commit()
    app.dependency_overrides.clear()
    yield
    app.dependency_overrides.clear()


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


@pytest.fixture
def client():
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def make_user(db):
    def _make(role: str, scope: str = "*", email: str | None = None) -> str:
        email = email or f"{role}-{scope.lower().replace('*', 'all')}@example.org"
        user_service.create_user(db, None, None, email=email, display_name=role.title(), password=PASSWORD,
                                 roles=[RoleAssignment(role_code=role, jurisdiction_scope=scope)])
        db.commit()
        return email
    return _make


@pytest.fixture
def auth(client, make_user):
    cache: dict = {}

    def _auth(role: str, scope: str = "*") -> dict:
        key = (role, scope)
        if key not in cache:
            email = make_user(role, scope)
            r = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
            assert r.status_code == 200, r.text
            cache[key] = {"Authorization": f"Bearer {r.json()['access_token']}"}
        return cache[key]
    return _auth
