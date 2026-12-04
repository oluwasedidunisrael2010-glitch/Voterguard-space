import pytest

from tests.helpers import new_analysis, screened_match


@pytest.fixture
def case(client, auth):
    r = client.post("/api/v1/cases", headers=auth("investigator"),
                    json={"title": "Batch 7 duplicates", "summary": "s", "jurisdiction": "ng-kw", "priority": "High"})
    assert r.status_code == 201, r.text
    return r.json()


def test_create_case(case):
    assert case["case_number"].startswith("CASE-") and case["status"] == "Open" and case["version"] == 1
    assert case["jurisdiction"] == "NG-KW" and case["priority"] == "High"
    assert "human review is mandatory" in case["notice"].lower()


def test_create_validation(client, auth):
    h = auth("investigator")
    assert client.post("/api/v1/cases", headers=h, json={"title": "", "jurisdiction": "X"}).status_code == 422
    assert client.post("/api/v1/cases", headers=h, json={"title": "t", "jurisdiction": "X",
                                                         "priority": "Whenever"}).status_code == 422
    assert client.post("/api/v1/cases", headers=h, json={"title": "t", "jurisdiction": "X",
                                                         "lead_investigator_id": "ghost"}).status_code == 422
    assert client.post("/api/v1/cases", headers=h, json={"title": "t", "jurisdiction": "X",
                                                         "analysis_ids": ["ghost"]}).status_code == 404


def test_list_and_filters(client, auth, case):
    h = auth("viewer")
    assert client.get("/api/v1/cases", headers=h).json()["total"] == 1
    assert client.get("/api/v1/cases", headers=h, params={"status": "Closed"}).json()["total"] == 0
    assert client.get("/api/v1/cases", headers=h, params={"priority": "High"}).json()["total"] == 1
    assert client.get("/api/v1/cases", headers=h, params={"q": "Batch"}).json()["total"] == 1
    assert client.get(f"/api/v1/cases/{case['id']}", headers=h).status_code == 200
    assert client.get("/api/v1/cases/nope", headers=h).status_code == 404


def test_status_transitions(client, auth, case):
    h = auth("investigator")
    url = f"/api/v1/cases/{case['id']}"
    r = client.patch(url, headers=h, json={"status": "Pending Review", "version": 1})
    assert r.status_code == 200 and r.json()["status"] == "Pending Review" and r.json()["version"] == 2
    assert client.patch(url, headers=h, json={"status": "Escalated"}).status_code == 200
    bad = client.patch(url, headers=h, json={"status": "Open"})
    assert bad.status_code == 409 and bad.json()["error"]["code"] == "invalid_transition"
    assert client.patch(url, headers=h, json={"status": "Resolved"}).status_code == 200
    closed = client.patch(url, headers=h, json={"status": "Closed"}).json()
    assert closed["closed_at"]
    assert client.patch(url, headers=h, json={"status": "Open"}).status_code == 409
    events = client.get(f"{url}/events", headers=h).json()["items"]
    assert [e["event"] for e in events][0] == "case.created"
    assert sum(e["event"] == "case.status_changed" for e in events) == 4


def test_version_conflict(client, auth, case):
    h = auth("investigator")
    url = f"/api/v1/cases/{case['id']}"
    assert client.patch(url, headers=h, json={"title": "new", "version": 1}).status_code == 200
    r = client.patch(url, headers=h, json={"title": "newer", "version": 1})
    assert r.status_code == 409 and r.json()["error"]["details"]["current_version"] == 2


def test_notes_and_evidence(client, auth, case):
    inv = auth("investigator")
    url = f"/api/v1/cases/{case['id']}"
    assert client.post(f"{url}/notes", headers=inv, json={"body": "  "}).status_code == 422
    note = client.post(f"{url}/notes", headers=inv, json={"body": "Called registry office."})
    assert note.status_code == 201 and note.json()["body"] == "Called registry office."
    assert client.post(f"{url}/notes", headers=auth("reviewer"), json={"body": "reviewer note"}).status_code == 201
    assert client.post(f"{url}/notes", headers=auth("viewer"), json={"body": "x"}).status_code == 403

    a = new_analysis(client, inv, seed=1)
    ev = {"evidence_type": "Image Analysis", "reference_id": a["id"], "title": "Photo A", "summary": "s"}
    assert client.post(f"{url}/evidence", headers=auth("reviewer"), json=ev).status_code == 403
    assert client.post(f"{url}/evidence", headers=inv, json=ev).status_code == 201
    assert client.post(f"{url}/evidence", headers=inv, json={**ev, "reference_id": "ghost"}).status_code == 404
    assert client.post(f"{url}/evidence", headers=inv, json={**ev, "evidence_type": "Selfie"}).status_code == 422

    detail = client.get(url, headers=inv).json()
    assert len(detail["notes"]) == 2 and len(detail["evidence"]) == 1


def test_match_pair_evidence_and_linking(client, auth, case):
    inv, senior = auth("investigator"), auth("senior_reviewer")
    m = screened_match(client, senior, seed=5)
    url = f"/api/v1/cases/{case['id']}"
    assert client.post(f"{url}/evidence", headers=inv, json={
        "evidence_type": "Match Pair", "reference_id": m["id"], "title": "pair"}).status_code == 201
    r = client.patch(url, headers=inv, json={"link_match_ids": [m["id"]], "link_analysis_ids": [m["analysis_id"]]})
    assert r.json()["match_ids"] == [m["id"]] and r.json()["analysis_ids"] == [m["analysis_id"]]


def test_closed_case_rejects_notes(client, auth, case):
    inv = auth("investigator")
    url = f"/api/v1/cases/{case['id']}"
    client.patch(url, headers=inv, json={"status": "Closed"})
    r = client.post(f"{url}/notes", headers=inv, json={"body": "late"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "case_closed"


def test_events_are_append_only(db, case):
    from app.models import CaseEvent
    from app.models.reviews import ImmutableRecordError
    ev = db.query(CaseEvent).first()
    ev.detail = "x"
    with pytest.raises(ImmutableRecordError):
        db.flush()
