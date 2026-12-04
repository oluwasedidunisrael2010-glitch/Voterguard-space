import re
from pathlib import Path

from app.core.config import get_settings
from tests.helpers import make_image, new_analysis, new_asset, upload


def test_create_analysis_is_server_generated(client, auth):
    h = auth("reviewer")
    a = new_analysis(client, h, seed=1)
    assert re.fullmatch(r"[0-9a-f]{16}", a["perceptual_hash"]) and a["phash_algorithm"] == "dhash-64-v1"
    assert a["quality"] in {"High", "Acceptable", "Low Quality", "Degraded"}
    assert a["record_code"].startswith("AN-") and a["version"] == 1
    assert len(a["sha256_hash"]) == 64
    names = {c["name"] for c in a["checks"]}
    assert {"Resolution", "Sharpness", "Exposure", "Metadata presence", "Hash integrity"} <= names
    assert all(c["status"] in {"Pass", "Advisory", "Warning"} for c in a["checks"])
    assert next(c for c in a["checks"] if c["name"] == "Hash integrity")["status"] == "Pass"
    assert a["metadata_availability"] in {"Available", "Partial", "Unavailable"}
    assert any(f["category"] == "Metadata" for f in a["findings"])
    assert "Similarity is not identity" in a["notice"]
    assert any(t["event"] == "analysis.create" for t in a["timeline"])


def test_dhash_is_stable_across_reencoding(client, auth):
    from app.services.image_analysis import hamming
    h = auth("reviewer")
    a = new_analysis(client, h, seed=9, fmt="PNG")
    b = new_analysis(client, h, seed=9, fmt="JPEG", quality=60)
    c = new_analysis(client, h, seed=10, fmt="PNG")
    assert hamming(a["perceptual_hash"], b["perceptual_hash"]) <= 6
    assert hamming(a["perceptual_hash"], c["perceptual_hash"]) > 10


def test_client_cannot_supply_server_generated_fields(client, auth):
    h = auth("reviewer")
    asset = new_asset(client, h)
    r = client.post("/api/v1/analyses", headers=h, json={"asset_id": asset["id"], "perceptual_hash": "0" * 16,
                                                         "quality": "High"})
    assert r.status_code == 422
    a = new_analysis(client, h, seed=2)
    r = client.patch(f"/api/v1/analyses/{a['id']}", headers=h, json={"quality": "High"})
    assert r.status_code == 422


def test_unknown_asset_and_missing_analysis(client, auth):
    h = auth("reviewer")
    assert client.post("/api/v1/analyses", headers=h, json={"asset_id": "nope"}).status_code == 404
    assert client.get("/api/v1/analyses/nope", headers=h).status_code == 404


def test_patch_notes_version_and_conflict(client, auth):
    h = auth("reviewer")
    a = new_analysis(client, h, seed=3)
    r = client.patch(f"/api/v1/analyses/{a['id']}", headers=h,
                     json={"reviewer_notes": "Looks blurry.", "version": 1})
    assert r.status_code == 200 and r.json()["version"] == 2 and r.json()["reviewer_notes"] == "Looks blurry."
    stale = client.patch(f"/api/v1/analyses/{a['id']}", headers=h, json={"reviewer_notes": "x", "version": 1})
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "version_conflict"
    assert stale.json()["error"]["details"]["current_version"] == 2
    tl = client.get(f"/api/v1/analyses/{a['id']}", headers=h).json()["timeline"]
    assert [t["event"] for t in tl].count("analysis.update") == 1


def test_viewer_cannot_patch_but_can_read(client, auth):
    a = new_analysis(client, auth("reviewer"), seed=4)
    assert client.patch(f"/api/v1/analyses/{a['id']}", headers=auth("viewer"),
                        json={"reviewer_notes": "x"}).status_code == 403
    assert client.get(f"/api/v1/analyses/{a['id']}", headers=auth("viewer")).status_code == 200


def test_list_filters_pagination_and_archive(client, auth):
    h = auth("reviewer")
    items = [new_analysis(client, h, seed=s) for s in (11, 12, 13)]
    page = client.get("/api/v1/analyses", headers=h, params={"limit": 2}).json()
    assert page["total"] == 3 and len(page["items"]) == 2
    client.patch(f"/api/v1/analyses/{items[0]['id']}", headers=h, json={"archived": True})
    assert client.get("/api/v1/analyses", headers=h).json()["total"] == 2
    assert client.get("/api/v1/analyses", headers=h, params={"include_archived": True}).json()["total"] == 3


def test_integrity_mismatch_blocks_analysis_and_raises_critical_event(client, auth):
    h = auth("reviewer")
    asset = new_asset(client, h, seed=5)
    path = next(p for p in Path(get_settings().storage_dir).rglob("*.bin"))
    path.write_bytes(make_image(99))
    r = client.post("/api/v1/analyses", headers=h, json={"asset_id": asset["id"]})
    assert r.status_code == 409 and r.json()["error"]["code"] == "integrity_mismatch"
    ev = client.get("/api/v1/security/events", headers=auth("administrator"),
                    params={"severity": "Critical"}).json()
    assert ev["total"] == 1 and ev["items"][0]["event_type"] == "asset.integrity_mismatch"


def test_analysis_can_link_to_case(client, auth):
    inv = auth("investigator")
    case = client.post("/api/v1/cases", headers=inv, json={"title": "t", "jurisdiction": "NG-KW"}).json()
    asset = new_asset(client, inv, seed=6)
    a = client.post("/api/v1/analyses", headers=inv, json={"asset_id": asset["id"], "case_id": case["id"]}).json()
    assert a["case_id"] == case["id"]
    assert a["id"] in client.get(f"/api/v1/cases/{case['id']}", headers=inv).json()["analysis_ids"]
