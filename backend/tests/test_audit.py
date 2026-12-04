import pytest

from app.models import AuditEvent
from app.models.reviews import ImmutableRecordError
from tests.helpers import make_image, new_asset, upload


def test_upload_is_audited_with_request_id(client, auth):
    h = auth("reviewer")
    r = upload(client, h, make_image(1))
    rid = r.headers["X-Request-ID"]
    events = client.get("/api/v1/audit/events", headers=auth("administrator"),
                        params={"action": "asset.upload"}).json()
    assert events["total"] == 1
    ev = events["items"][0]
    assert ev["request_id"] == rid and ev["status"] == "success" and ev["target_type"] == "asset"
    assert ev["target_id"] == r.json()["id"] and ev["actor_role_snapshot"] == "reviewer" and ev["created_at"]


def test_failed_login_is_audited_without_credentials(client, make_user, auth):
    email = make_user("viewer")
    client.post("/api/v1/auth/login", json={"email": email, "password": "wrong-password-123"})
    items = client.get("/api/v1/audit/events", headers=auth("administrator"),
                       params={"action": "auth.login", "status": "failure"}).json()["items"]
    assert len(items) == 1
    assert email not in str(items[0]) and "wrong-password" not in str(items[0])


def test_filters_and_pagination(client, auth):
    h, admin = auth("reviewer"), auth("administrator")
    for s in (1, 2, 3):
        new_asset(client, h, seed=s)
    page = client.get("/api/v1/audit/events", headers=admin, params={"action": "asset.upload", "limit": 2}).json()
    assert page["total"] == 3 and len(page["items"]) == 2
    assert page["items"][0]["created_at"] >= page["items"][1]["created_at"]
    assert client.get("/api/v1/audit/events", headers=admin, params={"category": "nope"}).json()["total"] == 0


def test_only_authorised_roles_read_audit(client, auth):
    for role, code in (("viewer", 403), ("reviewer", 403), ("senior_reviewer", 403), ("investigator", 200),
                       ("administrator", 200)):
        assert client.get("/api/v1/audit/events", headers=auth(role)).status_code == code


def test_no_write_endpoints_for_audit(client, auth):
    admin = auth("administrator")
    assert client.post("/api/v1/audit/events", headers=admin, json={}).status_code == 405
    assert client.delete("/api/v1/audit/events", headers=admin).status_code == 405


def test_audit_records_are_append_only(client, auth, db):
    new_asset(client, auth("reviewer"))
    ev = db.query(AuditEvent).first()
    ev.status = "tampered"
    with pytest.raises(ImmutableRecordError):
        db.flush()
    db.rollback()
    db.delete(db.query(AuditEvent).first())
    with pytest.raises(ImmutableRecordError):
        db.flush()
