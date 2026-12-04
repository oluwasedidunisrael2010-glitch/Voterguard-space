from tests.conftest import PASSWORD


def test_user_management(client, auth):
    admin = auth("administrator")
    body = {"email": "new.reviewer@example.org", "display_name": "New", "password": PASSWORD,
            "roles": [{"role_code": "reviewer", "jurisdiction_scope": "ng-kw"}]}
    r = client.post("/api/v1/users", headers=admin, json=body)
    assert r.status_code == 201 and r.json()["roles"] == [{"role_code": "reviewer", "jurisdiction_scope": "NG-KW"}]
    assert "password" not in r.text
    assert client.post("/api/v1/users", headers=admin, json=body).status_code == 409
    assert client.post("/api/v1/users", headers=admin, json={**body, "email": "b@example.org", "password": "short"}).status_code == 422
    assert client.post("/api/v1/users", headers=admin, json={**body, "email": "c@example.org",
                                                            "roles": [{"role_code": "god"}]}).status_code == 422
    uid = r.json()["id"]
    upd = client.put(f"/api/v1/users/{uid}/roles", headers=admin, json={"roles": [{"role_code": "investigator"}]})
    assert upd.json()["roles"] == [{"role_code": "investigator", "jurisdiction_scope": "*"}]
    login = client.post("/api/v1/auth/login", json={"email": body["email"], "password": PASSWORD})
    assert login.status_code == 200
    assert client.get(f"/api/v1/users/{uid}", headers=admin).json()["email"] == body["email"]


def test_admin_cannot_lock_self_out(client, auth, db):
    admin = auth("administrator")
    me = client.get("/api/v1/auth/session", headers=admin).json()["user"]["id"]
    assert client.patch(f"/api/v1/users/{me}", headers=admin, json={"is_active": False}).status_code == 422
    assert client.put(f"/api/v1/users/{me}/roles", headers=admin,
                      json={"roles": [{"role_code": "viewer"}]}).status_code == 422


def test_non_admin_cannot_manage_users(client, auth):
    assert client.post("/api/v1/users", headers=auth("senior_reviewer"), json={}).status_code == 403


def test_settings_roundtrip_and_validation(client, auth):
    admin = auth("administrator")
    items = {s["key"]: s for s in client.get("/api/v1/settings", headers=admin).json()}
    assert items["screening.max_hamming_distance"]["value"] == 10 and items["screening.max_hamming_distance"]["is_default"]
    r = client.put("/api/v1/settings/screening.max_hamming_distance", headers=admin, json={"value": 6})
    assert r.status_code == 200 and r.json()["version"] == 1 and r.json()["value"] == 6
    stale = client.put("/api/v1/settings/screening.max_hamming_distance", headers=admin, json={"value": 7, "version": 5})
    assert stale.status_code == 409
    ok = client.put("/api/v1/settings/screening.max_hamming_distance", headers=admin, json={"value": 7, "version": 1})
    assert ok.json()["version"] == 2
    assert client.put("/api/v1/settings/screening.max_hamming_distance", headers=admin, json={"value": 99}).status_code == 422
    assert client.put("/api/v1/settings/screening.max_hamming_distance", headers=admin, json={"value": True}).status_code == 422
    assert client.put("/api/v1/settings/unknown.key", headers=admin, json={"value": 1}).status_code == 404
    assert client.put("/api/v1/settings/review.require_notes", headers=admin, json={"value": False}).status_code == 422
    assert client.put("/api/v1/settings/ai.enabled", headers=auth("senior_reviewer"), json={"value": False}).status_code == 403


def test_threshold_setting_drives_screening(client, auth):
    from tests.helpers import new_analysis, new_reference
    h = auth("senior_reviewer")
    new_reference(client, h, seed=21)
    a = new_analysis(client, h, seed=21, fmt="JPEG", quality=70)
    client.put("/api/v1/settings/screening.max_hamming_distance", headers=auth("administrator"), json={"value": 0})
    body = client.post("/api/v1/screening", headers=h, json={"analysis_id": a["id"]}).json()
    assert body["threshold"] == 0
