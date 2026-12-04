from app.core.security import create_access_token
from tests.conftest import PASSWORD


def login(client, email, password=PASSWORD):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def test_login_and_session(client, make_user):
    email = make_user("reviewer")
    r = login(client, email)
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer" and body["refresh_token"]
    s = client.get("/api/v1/auth/session", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert s.status_code == 200
    data = s.json()
    assert data["roles"] == ["reviewer"] and "review:create" in data["permissions"]
    assert "review:override" not in data["permissions"]
    assert "Human review is mandatory" in data["notice"]


def test_login_email_is_case_insensitive(client, make_user):
    email = make_user("viewer", email="Mixed.Case@Example.org")
    assert login(client, email.lower()).status_code == 200


def test_bad_password_and_unknown_user(client, make_user):
    email = make_user("viewer")
    assert login(client, email, "wrong-password-123").status_code == 401
    assert login(client, "nobody@example.org").status_code == 401


def test_requires_token(client):
    assert client.get("/api/v1/auth/session").status_code == 401
    assert client.get("/api/v1/auth/session", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_refresh_rotates_and_reuse_revokes_everything(client, make_user):
    email = make_user("reviewer")
    first = login(client, email).json()
    second = client.post("/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]})
    assert second.status_code == 200
    new = second.json()
    assert new["refresh_token"] != first["refresh_token"]
    # old access token's session was revoked by rotation
    assert client.get("/api/v1/auth/session",
                      headers={"Authorization": f"Bearer {first['access_token']}"}).status_code == 401
    # replaying the old refresh token is treated as theft: all sessions die
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]}).status_code == 401
    assert client.get("/api/v1/auth/session",
                      headers={"Authorization": f"Bearer {new['access_token']}"}).status_code == 401


def test_logout_invalidates_session(client, make_user):
    tokens = login(client, make_user("viewer")).json()
    h = {"Authorization": f"Bearer {tokens['access_token']}"}
    assert client.post("/api/v1/auth/logout", headers=h).status_code == 200
    assert client.get("/api/v1/auth/session", headers=h).status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}).status_code == 401


def test_token_for_unknown_session_rejected(client, make_user, db):
    from app.repositories import users as repo
    email = make_user("viewer")
    user = repo.get_by_email(db, email)
    token, _ = create_access_token(user.id, "no-such-session")
    assert client.get("/api/v1/auth/session", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_deactivated_user_loses_access(client, auth, make_user):
    admin = auth("administrator")
    email = make_user("reviewer", email="gone@example.org")
    tokens = login(client, email).json()
    users = client.get("/api/v1/users", headers=admin).json()["items"]
    uid = next(u["id"] for u in users if u["email"] == email)
    assert client.patch(f"/api/v1/users/{uid}", headers=admin, json={"is_active": False}).status_code == 200
    assert client.get("/api/v1/auth/session",
                      headers={"Authorization": f"Bearer {tokens['access_token']}"}).status_code == 401
    assert login(client, email).status_code == 401


def test_lockout_after_repeated_failures(client, make_user):
    email = make_user("viewer")
    for _ in range(5):
        assert login(client, email, "wrong-password-123").status_code == 401
    assert login(client, email).status_code == 429


def test_client_supplied_role_headers_are_ignored(client, auth):
    h = {**auth("viewer"), "X-Role": "administrator", "X-User-Role": "administrator"}
    assert client.get("/api/v1/audit/events", headers=h).status_code == 403
