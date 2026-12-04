import uuid

from tests.helpers import new_analysis, new_reference, screened_match

CID = "device-tablet-01"


def key():
    return uuid.uuid4().hex


def op(entity_type, entity_id, action, payload=None, base_version=None, idem=None):
    return {"idempotency_key": idem or key(), "entity_type": entity_type, "entity_id": entity_id,
            "action": action, "base_version": base_version, "payload": payload or {}}


def batch(client, h, ops, cid=CID):
    return client.post("/api/v1/sync/batch", headers=h, json={"client_id": cid, "device_label": "Tablet", "operations": ops})


def test_batch_applies_and_registers_device(client, auth):
    h = auth("reviewer")
    a = new_analysis(client, h, seed=1)
    r = batch(client, h, [op("analysis", a["id"], "update", {"reviewer_notes": "offline note"}, 1)])
    assert r.status_code == 200
    res = r.json()["results"][0]
    assert res["status"] == "applied" and res["new_version"] == 2 and res["replayed"] is False
    assert client.get(f"/api/v1/analyses/{a['id']}", headers=h).json()["reviewer_notes"] == "offline note"
    st = client.get("/api/v1/sync/status", headers=h, params={"client_id": CID}).json()
    assert st["registered"] and not st["revoked"] and st["pending_conflicts"] == 0


def test_idempotent_replay_does_not_reapply(client, auth):
    h = auth("investigator")
    case = client.post("/api/v1/cases", headers=h, json={"title": "t", "jurisdiction": "NG-KW"}).json()
    note_op = op("case_note", case["id"], "create", {"body": "from the field"})
    first = batch(client, h, [note_op]).json()["results"][0]
    again = batch(client, h, [note_op]).json()["results"][0]
    assert first["status"] == "applied" and again["status"] == "applied" and again["replayed"] is True
    assert len(client.get(f"/api/v1/cases/{case['id']}", headers=h).json()["notes"]) == 1


def test_key_reuse_for_different_operation_rejected(client, auth):
    h = auth("reviewer")
    a, b = new_analysis(client, h, seed=1), new_analysis(client, h, seed=2)
    k = key()
    batch(client, h, [op("analysis", a["id"], "update", {"reviewer_notes": "x"}, idem=k)])
    r = batch(client, h, [op("analysis", b["id"], "update", {"reviewer_notes": "y"}, idem=k)]).json()["results"][0]
    assert r["status"] == "rejected" and r["error"]["code"] == "idempotency_key_reused"


def test_conflict_then_resolve_apply_client(client, auth):
    h = auth("reviewer")
    a = new_analysis(client, h, seed=3)
    client.patch(f"/api/v1/analyses/{a['id']}", headers=h, json={"reviewer_notes": "server edit"})
    k = key()
    res = batch(client, h, [op("analysis", a["id"], "update", {"reviewer_notes": "offline edit"}, 1, idem=k)]).json()["results"][0]
    assert res["status"] == "conflict" and res["error"]["code"] == "version_conflict"
    assert res["server_state"]["version"] == 2 and res["server_state"]["reviewer_notes"] == "server edit"
    assert client.get("/api/v1/sync/status", headers=h, params={"client_id": CID}).json()["pending_conflicts"] == 1
    r = client.post("/api/v1/sync/resolve", headers=h, json={"client_id": CID, "idempotency_key": k,
                                                              "resolution": "apply_client"})
    assert r.status_code == 200 and r.json()["status"] == "resolved"
    assert client.get(f"/api/v1/analyses/{a['id']}", headers=h).json()["reviewer_notes"] == "offline edit"
    assert client.get("/api/v1/sync/status", headers=h, params={"client_id": CID}).json()["pending_conflicts"] == 0
    # resolving twice is refused
    assert client.post("/api/v1/sync/resolve", headers=h, json={"client_id": CID, "idempotency_key": k,
                                                                 "resolution": "keep_server"}).status_code == 409


def test_conflict_resolve_keep_server(client, auth):
    h = auth("reviewer")
    a = new_analysis(client, h, seed=4)
    client.patch(f"/api/v1/analyses/{a['id']}", headers=h, json={"reviewer_notes": "server edit"})
    k = key()
    batch(client, h, [op("analysis", a["id"], "update", {"reviewer_notes": "offline"}, 1, idem=k)])
    r = client.post("/api/v1/sync/resolve", headers=h, json={"client_id": CID, "idempotency_key": k,
                                                              "resolution": "keep_server"})
    assert r.status_code == 200
    assert client.get(f"/api/v1/analyses/{a['id']}", headers=h).json()["reviewer_notes"] == "server edit"


def test_offline_review_decision_and_match_conflict(client, auth):
    senior, rev = auth("senior_reviewer"), auth("reviewer")
    m = screened_match(client, senior, seed=5)
    ok = batch(client, rev, [op("review", m["id"], "create",
                                {"decision": "Not Duplicate", "notes": "Offline review."}, 1)]).json()["results"][0]
    assert ok["status"] == "applied"
    stale = batch(client, rev, [op("review", m["id"], "create",
                                   {"decision": "Confirmed Duplicate", "notes": "late"}, 1)]).json()["results"][0]
    assert stale["status"] == "rejected" or stale["status"] == "conflict"
    assert client.get(f"/api/v1/matches/{m['id']}", headers=rev).json()["review_status"] == "Not Duplicate"


def test_rbac_enforced_inside_batch(client, auth):
    rev = auth("reviewer")
    case = client.post("/api/v1/cases", headers=auth("investigator"), json={"title": "t", "jurisdiction": "NG-KW"}).json()
    r = batch(client, rev, [op("case", case["id"], "update", {"title": "hijack"}, 1)]).json()["results"][0]
    assert r["status"] == "rejected" and r["error"]["code"] == "permission_denied"
    assert client.post("/api/v1/sync/batch", headers=auth("viewer"),
                       json={"client_id": CID, "operations": [op("case", "x", "update")]}).status_code == 403


def test_server_generated_entities_cannot_be_synced(client, auth):
    h = auth("reviewer")
    r = batch(client, h, [op("analysis", "new-id", "create", {"quality": "High"}),
                          op("analysis", "x", "update", {"perceptual_hash": "0" * 16})]).json()["results"]
    assert r[0]["status"] == "rejected" and r[0]["error"]["code"] == "unsupported_operation"
    assert r[1]["status"] == "rejected"


def test_device_bound_to_user_and_revocation(client, auth, db):
    batch(client, auth("reviewer"), [op("analysis", "x", "update", {"reviewer_notes": "n"})])
    other = batch(client, auth("senior_reviewer"), [op("analysis", "x", "update", {"reviewer_notes": "n"})])
    assert other.status_code == 403 and other.json()["error"]["code"] == "device_owner_mismatch"
    from app.models import SyncDevice
    db.get(SyncDevice, CID).is_revoked = 1
    db.commit()
    r = batch(client, auth("reviewer"), [op("analysis", "x", "update", {"reviewer_notes": "n"})])
    assert r.status_code == 403 and r.json()["error"]["code"] == "device_revoked"


def test_batch_validation(client, auth):
    h = auth("reviewer")
    assert client.post("/api/v1/sync/batch", headers=h, json={"client_id": CID, "operations": []}).status_code == 422
    assert client.post("/api/v1/sync/batch", headers=h, json={
        "client_id": CID, "operations": [{**op("analysis", "x", "update"), "idempotency_key": "short"}]}).status_code == 422


def test_changes_cursor_pagination(client, auth):
    h = auth("senior_reviewer")
    new_reference(client, h, seed=1)
    for s in (2, 3):
        new_analysis(client, h, seed=s)
    client.post("/api/v1/cases", headers=auth("investigator"), json={"title": "t", "jurisdiction": "NG-KW"})
    first = client.get("/api/v1/sync/changes", headers=h, params={"limit": 2, "client_id": CID}).json()
    assert len(first["changes"]) == 2 and first["has_more"] is True
    seen = list(first["changes"])
    cursor = first["next_cursor"]
    while True:
        page = client.get("/api/v1/sync/changes", headers=h, params={"limit": 2, "cursor": cursor}).json()
        seen += page["changes"]
        cursor = page["next_cursor"]
        if not page["has_more"]:
            break
    kinds = sorted(c["entity_type"] for c in seen)
    assert kinds == ["analysis", "analysis", "case", "reference"]
    stamps = [(c["updated_at"], c["entity_id"]) for c in seen]
    assert stamps == sorted(stamps) and len({c["entity_id"] for c in seen}) == 4
    # nothing new after the final cursor
    empty = client.get("/api/v1/sync/changes", headers=h, params={"cursor": cursor}).json()
    assert empty["changes"] == [] and empty["has_more"] is False
    # an edit surfaces again with a higher version
    a = next(c for c in seen if c["entity_type"] == "analysis")
    client.patch(f"/api/v1/analyses/{a['entity_id']}", headers=h, json={"reviewer_notes": "changed"})
    again = client.get("/api/v1/sync/changes", headers=h, params={"cursor": cursor}).json()
    assert [(c["entity_id"], c["version"]) for c in again["changes"]] == [(a["entity_id"], 2)]


def test_changes_scoped_and_bad_cursor(client, auth):
    new_reference(client, auth("administrator"), seed=1, jurisdiction="NG-LA")
    scoped = auth("reviewer", "NG-KW")
    assert client.get("/api/v1/sync/changes", headers=scoped).json()["changes"] == []
    assert client.get("/api/v1/sync/changes", headers=scoped, params={"cursor": "###"}).status_code == 422


def test_status_for_unregistered_device(client, auth):
    st = client.get("/api/v1/sync/status", headers=auth("reviewer"), params={"client_id": "unknown-dev"}).json()
    assert st["registered"] is False and st["pending_conflicts"] == 0 and st["server_time"]
