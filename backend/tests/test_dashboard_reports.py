from tests.helpers import screened_match


def test_dashboard_summary(client, auth):
    senior = auth("senior_reviewer")
    m = screened_match(client, senior, seed=1)
    client.post("/api/v1/cases", headers=auth("investigator"), json={"title": "t", "jurisdiction": "NG-KW"})
    d = client.get("/api/v1/dashboard/summary", headers=auth("viewer")).json()
    assert d["analyses_total"] == 1 and d["references_active"] == 1 and d["matches_pending_review"] == 1
    assert d["cases_by_status"]["Open"] == 1 and d["recent_matches"][0]["id"] == m["id"]
    assert d["unacknowledged_security_events"] == 0 and "Human review is mandatory" in d["notice"]


def test_screening_report(client, auth):
    senior = auth("senior_reviewer")
    m = screened_match(client, senior, seed=2)
    client.post(f"/api/v1/matches/{m['id']}/reviews", headers=senior,
                json={"decision": "Not Duplicate", "notes": "n"})
    r = client.get("/api/v1/reports/screening-summary", headers=auth("viewer")).json()
    assert r["matches_total"] == 1 and r["matches_by_review_status"] == {"Not Duplicate": 1}
    assert r["reviews_by_decision"] == {"Not Duplicate": 1} and "advisory" in r["notice"].lower()


def test_case_report_export(client, auth):
    inv = auth("investigator")
    case = client.post("/api/v1/cases", headers=inv, json={"title": "t", "jurisdiction": "NG-KW"}).json()
    client.post(f"/api/v1/cases/{case['id']}/notes", headers=inv, json={"body": "hello"})
    r = client.get(f"/api/v1/reports/cases/{case['id']}", headers=auth("viewer")).json()
    assert r["case"]["case_number"] == case["case_number"] and r["notes"][0]["body"] == "hello"
    assert [e["event"] for e in r["events"]][:1] == ["case.created"]
    assert client.get("/api/v1/reports/cases/nope", headers=inv).status_code == 404
