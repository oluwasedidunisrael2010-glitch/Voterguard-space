from tests.conftest import PASSWORD


def _failed_login(client, email):
    client.post("/api/v1/auth/login", json={"email": email, "password": "wrong-password-123"})


def test_failed_login_creates_warning_event(client, make_user, auth):
    _failed_login(client, make_user("viewer"))
    r = client.get("/api/v1/security/events", headers=auth("administrator")).json()
    assert r["total"] == 1
    ev = r["items"][0]
    assert ev["severity"] == "Warning" and ev["event_type"] == "auth.login_failed" and ev["acknowledged"] is False
    assert "@" not in ev["message_redacted"]


def test_acknowledge_flow(client, make_user, auth):
    _failed_login(client, make_user("viewer", email="v@example.org"))
    admin = auth("administrator")
    ev = client.get("/api/v1/security/events", headers=admin).json()["items"][0]
    r = client.post(f"/api/v1/security/events/{ev['id']}/acknowledgements", headers=admin,
                    json={"notes": "Known user mistyped."})
    assert r.status_code == 201 and r.json()["notes"] == "Known user mistyped."
    assert client.post(f"/api/v1/security/events/{ev['id']}/acknowledgements", headers=admin, json={}).status_code == 409
    after = client.get("/api/v1/security/events", headers=admin, params={"acknowledged": True}).json()
    assert after["total"] == 1 and after["items"][0]["acknowledgements"][0]["notes"] == "Known user mistyped."
    assert client.get("/api/v1/security/events", headers=admin, params={"acknowledged": False}).json()["total"] == 0
    assert client.post("/api/v1/security/events/nope/acknowledgements", headers=admin, json={}).status_code == 404


def test_reviewer_cannot_read_or_ack(client, make_user, auth):
    _failed_login(client, make_user("viewer"))
    ev = client.get("/api/v1/security/events", headers=auth("administrator")).json()["items"][0]
    rev = auth("reviewer")
    assert client.get("/api/v1/security/events", headers=rev).status_code == 403
    assert client.post(f"/api/v1/security/events/{ev['id']}/acknowledgements", headers=rev,
                       json={}).status_code == 403


def test_refresh_token_reuse_raises_critical_event(client, make_user, auth):
    email = make_user("reviewer", email="r@example.org")
    t = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD}).json()
    client.post("/api/v1/auth/refresh", json={"refresh_token": t["refresh_token"]})
    client.post("/api/v1/auth/refresh", json={"refresh_token": t["refresh_token"]})
    crit = client.get("/api/v1/security/events", headers=auth("administrator"),
                      params={"severity": "Critical"}).json()
    assert crit["total"] == 1 and crit["items"][0]["event_type"] == "auth.refresh_reuse"
