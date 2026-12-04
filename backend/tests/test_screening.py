from app.services.image_analysis import hamming, similarity_from_distance
from tests.helpers import make_image, new_analysis, new_asset, new_reference, screened_match, upload


def test_hamming_and_similarity_math():
    assert hamming("0" * 16, "f" * 16) == 64
    assert hamming("0" * 16, "0" * 16) == 0
    assert hamming("00000000000000ff", "0000000000000000") == 8
    assert similarity_from_distance(0) == 100.0 and similarity_from_distance(64) == 0.0
    assert similarity_from_distance(16) == 75.0


def test_exact_sha_match(client, auth):
    h = auth("senior_reviewer")
    ref = new_reference(client, h, seed=1)
    data = make_image(1)
    asset = upload(client, h, data).json()           # byte-identical, different asset record
    analysis = client.post("/api/v1/analyses", headers=h, json={"asset_id": asset["id"]}).json()
    r = client.post("/api/v1/screening", headers=h, json={"analysis_id": analysis["id"]})
    assert r.status_code == 200
    body = r.json()
    m = body["matches"][0]
    assert m["match_type"] == "Exact SHA-256" and m["similarity_score"] == 100.0
    assert m["screening_priority"] == "High" and m["review_status"] == "Pending"
    assert m["reference_image_id"] == ref["id"] and m["hamming_distance"] == 0
    assert "not identity" in m["hash_findings"] and "not identity" in body["notice"]
    assert "advisory" in m["metadata_findings"].lower()


def test_perceptual_match_and_dissimilar_excluded(client, auth):
    h = auth("senior_reviewer")
    similar = new_reference(client, h, seed=21, label="similar")
    new_reference(client, h, seed=22, label="different")
    analysis = new_analysis(client, h, seed=21, fmt="JPEG", quality=65)
    body = client.post("/api/v1/screening", headers=h, json={"analysis_id": analysis["id"]}).json()
    assert body["candidates_evaluated"] == 2 and body["threshold"] == 10
    assert [m["reference_image_id"] for m in body["matches"]] == [similar["id"]]
    m = body["matches"][0]
    assert m["match_type"].startswith("Perceptual") and 0 <= m["hamming_distance"] <= 10
    assert m["similarity_score"] == round((1 - m["hamming_distance"] / 64) * 100, 2)


def test_threshold_override_and_limit(client, auth):
    h = auth("senior_reviewer")
    for s in (31, 32, 33):
        new_reference(client, h, seed=s)
    analysis = new_analysis(client, h, seed=31, fmt="JPEG", quality=70)
    wide = client.post("/api/v1/screening", headers=h,
                       json={"analysis_id": analysis["id"], "max_hamming_distance": 64, "limit": 2}).json()
    assert len(wide["matches"]) == 2
    distances = [m["hamming_distance"] for m in wide["matches"]]
    assert distances == sorted(distances)
    assert client.post("/api/v1/screening", headers=h,
                       json={"analysis_id": analysis["id"], "max_hamming_distance": 99}).status_code == 422


def test_rescreening_is_idempotent_and_archived_refs_ignored(client, auth):
    h = auth("senior_reviewer")
    ref = new_reference(client, h, seed=41)
    analysis = new_analysis(client, h, seed=41, fmt="JPEG", quality=70)
    first = client.post("/api/v1/screening", headers=h, json={"analysis_id": analysis["id"]}).json()
    second = client.post("/api/v1/screening", headers=h, json={"analysis_id": analysis["id"]}).json()
    assert first["matches"][0]["id"] == second["matches"][0]["id"]
    assert client.get("/api/v1/matches", headers=h).json()["total"] == 1
    client.delete(f"/api/v1/references/{ref['id']}", headers=auth("administrator"))
    third = client.post("/api/v1/screening", headers=h, json={"analysis_id": analysis["id"]}).json()
    assert third["matches"] == [] and third["candidates_evaluated"] == 0


def test_same_asset_never_matches_itself(client, auth):
    h = auth("senior_reviewer")
    asset = new_asset(client, h, seed=51)
    client.post("/api/v1/references", headers=h, json={"asset_id": asset["id"], "label": "r", "jurisdiction_code": "NG-KW"})
    analysis = client.post("/api/v1/analyses", headers=h, json={"asset_id": asset["id"]}).json()
    assert client.post("/api/v1/screening", headers=h, json={"analysis_id": analysis["id"]}).json()["matches"] == []


def test_screening_respects_jurisdiction_scope(client, auth):
    admin, scoped = auth("administrator"), auth("reviewer", "NG-LA")
    new_reference(client, admin, seed=61, jurisdiction="NG-KW")
    analysis = new_analysis(client, scoped, seed=61, fmt="JPEG", quality=70)
    body = client.post("/api/v1/screening", headers=scoped, json={"analysis_id": analysis["id"]}).json()
    assert body["matches"] == [] and body["candidates_evaluated"] == 0


def test_screening_permissions_and_unknown_analysis(client, auth):
    assert client.post("/api/v1/screening", headers=auth("viewer"), json={"analysis_id": "x"}).status_code == 403
    assert client.post("/api/v1/screening", headers=auth("reviewer"), json={"analysis_id": "x"}).status_code == 404


def test_matches_list_and_get(client, auth):
    h = auth("senior_reviewer")
    m = screened_match(client, h, seed=71)
    got = client.get(f"/api/v1/matches/{m['id']}", headers=auth("viewer")).json()
    assert got["match_code"].startswith("MT-") and got["reference_label"] == "Ref"
    assert "human review is mandatory" in got["notice"].lower()
    lst = client.get("/api/v1/matches", headers=auth("viewer"), params={"review_status": "Pending"}).json()
    assert lst["total"] == 1
    assert client.get("/api/v1/matches/nope", headers=h).status_code == 404
