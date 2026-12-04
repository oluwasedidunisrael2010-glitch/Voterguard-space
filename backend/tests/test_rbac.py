import pytest

from app.core.permissions import ROLE_DEFINITIONS
from tests.helpers import new_analysis, new_asset, new_reference, upload, make_image


def test_role_catalogue_matches_spec():
    assert set(ROLE_DEFINITIONS) == {"viewer", "reviewer", "senior_reviewer", "investigator", "administrator"}
    viewer = ROLE_DEFINITIONS["viewer"]["permissions"]
    assert not any(p.split(":")[1] in {"create", "update", "delete", "override"} for p in viewer)


@pytest.mark.parametrize("role,expected", [("viewer", 403), ("reviewer", 201), ("senior_reviewer", 201),
                                           ("investigator", 201), ("administrator", 201)])
def test_upload_permission(client, auth, role, expected):
    assert upload(client, auth(role), make_image(1)).status_code == expected


@pytest.mark.parametrize("role,expected", [("viewer", 403), ("reviewer", 403), ("investigator", 403),
                                           ("senior_reviewer", 201), ("administrator", 201)])
def test_reference_create_permission(client, auth, role, expected):
    asset = new_asset(client, auth("administrator"))
    r = client.post("/api/v1/references", headers=auth(role),
                    json={"asset_id": asset["id"], "label": "x", "jurisdiction_code": "NG-KW"})
    assert r.status_code == expected


@pytest.mark.parametrize("role,expected", [("viewer", 403), ("reviewer", 403), ("senior_reviewer", 403),
                                           ("investigator", 201), ("administrator", 201)])
def test_case_create_permission(client, auth, role, expected):
    r = client.post("/api/v1/cases", headers=auth(role), json={"title": "t", "jurisdiction": "NG-KW"})
    assert r.status_code == expected


@pytest.mark.parametrize("path", ["/api/v1/audit/events", "/api/v1/security/events", "/api/v1/users",
                                  "/api/v1/settings"])
def test_admin_only_endpoints_denied_to_reviewer(client, auth, path):
    assert client.get(path, headers=auth("reviewer")).status_code == 403
    assert client.get(path, headers=auth("administrator")).status_code == 200


def test_unauthenticated_everywhere(client):
    for path in ("/api/v1/analyses", "/api/v1/matches", "/api/v1/cases", "/api/v1/references",
                 "/api/v1/dashboard/summary", "/api/v1/sync/status"):
        assert client.get(path).status_code == 401


def test_denial_is_logged_to_audit_and_security(client, auth):
    assert client.get("/api/v1/audit/events", headers=auth("viewer")).status_code == 403
    admin = auth("administrator")
    ev = client.get("/api/v1/security/events", headers=admin, params={"event_type": "authz.denied"}).json()
    assert ev["total"] == 1 and ev["items"][0]["severity"] == "Warning"
    aud = client.get("/api/v1/audit/events", headers=admin, params={"action": "authz.denied"}).json()
    assert aud["total"] == 1 and aud["items"][0]["status"] == "denied"


def test_jurisdiction_scope_limits_references_and_cases(client, auth):
    admin, senior_kw = auth("administrator"), auth("senior_reviewer", "NG-KW")
    ref_la = new_reference(client, admin, seed=2, jurisdiction="NG-LA")
    ref_kw = new_reference(client, admin, seed=3, jurisdiction="NG-KW")
    ids = {r["id"] for r in client.get("/api/v1/references", headers=senior_kw).json()["items"]}
    assert ref_kw["id"] in ids and ref_la["id"] not in ids
    assert client.get(f"/api/v1/references/{ref_la['id']}", headers=senior_kw).status_code == 404
    asset = new_asset(client, admin, seed=4)
    r = client.post("/api/v1/references", headers=senior_kw,
                    json={"asset_id": asset["id"], "label": "x", "jurisdiction_code": "NG-LA"})
    assert r.status_code == 404
    case = client.post("/api/v1/cases", headers=admin, json={"title": "t", "jurisdiction": "NG-LA"}).json()
    assert client.get(f"/api/v1/cases/{case['id']}", headers=auth("investigator", "NG-KW")).status_code == 404
