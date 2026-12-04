from tests.helpers import new_asset, new_reference


def test_reference_crud_and_soft_delete(client, auth):
    h = auth("senior_reviewer")
    ref = new_reference(client, h, seed=1, label="Registry batch 7")
    assert ref["status"] == "Active" and ref["reference_code"].startswith("REF-") and ref["version"] == 1
    assert len(ref["perceptual_hash"]) == 16 and ref["jurisdiction_code"] == "NG-KW"

    got = client.get(f"/api/v1/references/{ref['id']}", headers=auth("viewer"))
    assert got.status_code == 200 and got.json()["label"] == "Registry batch 7"

    upd = client.patch(f"/api/v1/references/{ref['id']}", headers=h,
                       json={"label": "Renamed", "status": "Flagged for Review", "version": 1})
    assert upd.status_code == 200 and upd.json()["version"] == 2 and upd.json()["status"] == "Flagged for Review"

    stale = client.patch(f"/api/v1/references/{ref['id']}", headers=h, json={"label": "x", "version": 1})
    assert stale.status_code == 409

    deleted = client.delete(f"/api/v1/references/{ref['id']}", headers=auth("administrator"))
    assert deleted.status_code == 200
    assert deleted.json()["status"] == "Archived" and deleted.json()["archived_at"]
    default = client.get("/api/v1/references", headers=h).json()
    assert default["total"] == 0
    archived = client.get("/api/v1/references", headers=h, params={"status": "Archived"}).json()
    assert archived["total"] == 1
    # record still exists (soft delete)
    assert client.get(f"/api/v1/references/{ref['id']}", headers=h).status_code == 200

    restored = client.patch(f"/api/v1/references/{ref['id']}", headers=h, json={"status": "Active"})
    assert restored.json()["status"] == "Active" and restored.json()["archived_at"] is None


def test_delete_requires_permission(client, auth):
    ref = new_reference(client, auth("senior_reviewer"))
    assert client.delete(f"/api/v1/references/{ref['id']}", headers=auth("senior_reviewer")).status_code == 403
    assert client.delete(f"/api/v1/references/{ref['id']}", headers=auth("reviewer")).status_code == 403


def test_validation(client, auth):
    h = auth("senior_reviewer")
    asset = new_asset(client, h)
    assert client.post("/api/v1/references", headers=h, json={"asset_id": asset["id"], "label": "",
                                                              "jurisdiction_code": "X"}).status_code == 422
    assert client.post("/api/v1/references", headers=h, json={"asset_id": "nope", "label": "a",
                                                              "jurisdiction_code": "X"}).status_code == 404
    ref = new_reference(client, h, seed=2)
    assert client.patch(f"/api/v1/references/{ref['id']}", headers=h, json={"status": "Bogus"}).status_code == 422
    assert client.get("/api/v1/references/nope", headers=h).status_code == 404


def test_filters(client, auth):
    h = auth("senior_reviewer")
    new_reference(client, h, seed=1, jurisdiction="NG-KW", label="alpha")
    new_reference(client, h, seed=2, jurisdiction="NG-LA", label="beta")
    assert client.get("/api/v1/references", headers=h, params={"jurisdiction_code": "ng-la"}).json()["total"] == 1
    assert client.get("/api/v1/references", headers=h, params={"q": "alp"}).json()["total"] == 1
