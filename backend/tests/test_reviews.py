import pytest

from app.models import Review
from app.models.reviews import ImmutableRecordError
from tests.helpers import screened_match


@pytest.fixture
def match(client, auth):
    return screened_match(client, auth("senior_reviewer"), seed=1)


def post_review(client, h, mid, decision="Not Duplicate", notes="Different background and pose.", **kw):
    return client.post(f"/api/v1/matches/{mid}/reviews", headers=h, json={"decision": decision, "notes": notes, **kw})


def test_queue_lists_pending_by_priority(client, auth, match):
    q = client.get("/api/v1/reviews/queue", headers=auth("viewer")).json()
    assert q["total"] == 1 and q["items"][0]["id"] == match["id"]


def test_decision_requires_notes(client, auth, match):
    h = auth("reviewer")
    assert post_review(client, h, match["id"], notes="").status_code == 422
    assert post_review(client, h, match["id"], notes="   ").status_code == 422
    assert client.post(f"/api/v1/matches/{match['id']}/reviews", headers=h,
                       json={"decision": "Not Duplicate"}).status_code == 422
    assert post_review(client, h, match["id"], decision="Maybe").status_code == 422


def test_record_decision_updates_match_and_queue(client, auth, match):
    h = auth("reviewer")
    r = post_review(client, h, match["id"], decision="Needs More Information", notes="Need a clearer scan.")
    assert r.status_code == 201
    body = r.json()
    assert body["match_review_status"] == "Needs More Information" and body["match_version"] == 2
    assert body["review"]["match_version_at_decision"] == 1 and body["review"]["is_override"] is False
    assert "Human review is mandatory" in body["notice"]
    # still in queue (needs more info), then finalise
    assert client.get("/api/v1/reviews/queue", headers=h).json()["total"] == 1
    assert post_review(client, h, match["id"], decision="Confirmed Duplicate", notes="Same capture.").status_code == 201
    assert client.get("/api/v1/reviews/queue", headers=h).json()["total"] == 0
    hist = client.get(f"/api/v1/matches/{match['id']}/reviews", headers=h).json()
    assert [x["decision"] for x in hist] == ["Needs More Information", "Confirmed Duplicate"]


def test_second_decision_needs_override(client, auth, match):
    h = auth("reviewer")
    assert post_review(client, h, match["id"]).status_code == 201
    again = post_review(client, h, match["id"], decision="Confirmed Duplicate")
    assert again.status_code == 409 and again.json()["error"]["code"] == "decision_exists"


def test_override_flow_and_permissions(client, auth, match):
    rev, senior = auth("reviewer"), auth("senior_reviewer")
    body = {"decision": "Confirmed Duplicate", "notes": "Second look shows same capture."}
    assert client.post(f"/api/v1/matches/{match['id']}/overrides", headers=senior, json=body).status_code == 409  # nothing yet
    first = post_review(client, rev, match["id"]).json()["review"]
    assert client.post(f"/api/v1/matches/{match['id']}/overrides", headers=rev, json=body).status_code == 403
    r = client.post(f"/api/v1/matches/{match['id']}/overrides", headers=senior, json=body)
    assert r.status_code == 201
    review = r.json()["review"]
    assert review["is_override"] is True and review["supersedes_review_id"] == first["id"]
    assert r.json()["match_review_status"] == "Confirmed Duplicate"
    same = client.post(f"/api/v1/matches/{match['id']}/overrides", headers=senior, json=body)
    assert same.status_code == 409
    hist = client.get(f"/api/v1/matches/{match['id']}/reviews", headers=senior).json()
    assert len(hist) == 2 and hist[0]["decision"] == "Not Duplicate"  # history preserved


def test_escalation(client, auth, match):
    rev, senior, inv = auth("reviewer"), auth("senior_reviewer"), auth("investigator")
    assert client.post(f"/api/v1/matches/{match['id']}/escalations", headers=rev,
                       json={"notes": "n"}).status_code == 403
    assert post_review(client, rev, match["id"], decision="Escalated").status_code == 403
    assert client.post(f"/api/v1/matches/{match['id']}/escalations", headers=senior, json={"notes": ""}).status_code == 422
    r = client.post(f"/api/v1/matches/{match['id']}/escalations", headers=inv, json={"notes": "Needs legal view."})
    assert r.status_code == 201 and r.json()["match_review_status"] == "Escalated"
    assert client.post(f"/api/v1/matches/{match['id']}/escalations", headers=senior,
                       json={"notes": "again"}).status_code == 409
    assert client.get("/api/v1/reviews/queue", headers=senior).json()["total"] == 0
    assert client.get("/api/v1/reviews/queue", headers=senior,
                      params={"include_escalated": True}).json()["total"] == 1
    # senior can resolve an escalated match through an override
    ov = client.post(f"/api/v1/matches/{match['id']}/overrides", headers=senior,
                     json={"decision": "Not Duplicate", "notes": "Escalation reviewed."})
    assert ov.status_code == 201


def test_stale_match_version_conflicts(client, auth, match):
    h = auth("reviewer")
    assert post_review(client, h, match["id"], match_version=5).status_code == 409
    assert post_review(client, h, match["id"], match_version=1).status_code == 201


def test_reviews_are_immutable(client, auth, match, db):
    post_review(client, auth("reviewer"), match["id"])
    review = db.query(Review).one()
    review.notes = "tampered"
    with pytest.raises(ImmutableRecordError):
        db.flush()
    db.rollback()
    db.delete(db.query(Review).one())
    with pytest.raises(ImmutableRecordError):
        db.flush()


def test_viewer_cannot_review_and_unknown_match(client, auth, match):
    assert post_review(client, auth("viewer"), match["id"]).status_code == 403
    assert post_review(client, auth("reviewer"), "nope").status_code == 404


def test_review_events_flow_into_linked_case(client, auth, match):
    inv = auth("investigator")
    case = client.post("/api/v1/cases", headers=inv, json={"title": "t", "jurisdiction": "NG-KW",
                                                           "match_ids": [match["id"]]}).json()
    post_review(client, auth("reviewer"), match["id"])
    events = client.get(f"/api/v1/cases/{case['id']}/events", headers=inv).json()["items"]
    assert any(e["event"] == "match.create" for e in events)
