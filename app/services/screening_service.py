import json
from sqlalchemy.orm import Session

from app.core.constants import ADVISORY_NOTICE
from app.core.errors import NotFoundError
from app.core.utils import make_code, new_id, now_iso
from app.models import Match
from app.repositories import analyses as analysis_repo
from app.repositories import matches as repo
from app.repositories import references as ref_repo
from app.services import asset_service, audit_service, image_analysis, settings_service
from app.services.context import Principal, RequestContext

ALGORITHM_VERSION = "screen-v1"


def priority_for(distance: int, exact: bool) -> str:
    if exact or distance <= 4:
        return "High"
    return "Medium" if distance <= 8 else "Low"


def hash_finding_text(distance: int, exact: bool) -> str:
    if exact:
        return ("Files are byte-identical (matching SHA-256). Similarity is not identity of people; reviewer "
                "judgement is required.")
    return (f"Perceptual hashes differ by {distance} of 64 bits. This indicates visual similarity of image "
            "structure only; similarity is not identity.")


def metadata_finding_text(a_meta: dict, r_meta: dict) -> str:
    def cmp(label: str, key: str) -> str:
        a, b = a_meta.get(key), r_meta.get(key)
        if a is None or b is None:
            return f"{label}: not comparable."
        return f"{label}: {'same' if a == b else 'different'}."

    dims = "Dimensions: same." if (a_meta.get("width"), a_meta.get("height")) == (
        r_meta.get("width"), r_meta.get("height")) else "Dimensions: different."
    return " ".join([cmp("Capture timestamp", "datetime_original"), cmp("Device model", "device_model"),
                     cmp("Software tag", "software"), dims, "Metadata is easily absent or altered; advisory only."])


def match_view(row, notice: bool = True) -> dict:
    m, rec, ref_code, label, jur, c_asset, c_phash, c_sha, c_fname, r_asset, r_phash, r_sha = row
    return {"id": m.id, "match_code": m.match_code, "analysis_id": m.analysis_id, "analysis_record_code": rec,
            "reference_image_id": m.reference_image_id, "reference_code": ref_code, "reference_label": label,
            "jurisdiction_code": jur, "match_type": m.match_type, "similarity_score": m.similarity_score,
            "hamming_distance": m.hamming_distance, "algorithm_version": m.algorithm_version,
            "screening_priority": m.screening_priority, "review_status": m.review_status,
            "hash_findings": m.hash_findings, "metadata_findings": m.metadata_findings,
            "ai_findings": m.ai_findings, "created_at": m.created_at, "updated_at": m.updated_at,
            "version": m.version, "candidate_asset_id": c_asset, "reference_asset_id": r_asset,
            "candidate_sha256": c_sha, "reference_sha256": r_sha, "candidate_phash": c_phash,
            "reference_phash": r_phash, "candidate_file_name": c_fname, "notice": ADVISORY_NOTICE}


def ai_findings_text(db: Session, analysis_id: str) -> str:
    a = analysis_repo.latest_completed_assessment(db, analysis_id)
    if not a:
        return ""
    conf = f" (model-reported score {a.confidence:.2f})" if a.confidence is not None else ""
    return f"Advisory AI assessment by {a.model_name} {a.model_version}{conf}: {a.assessment[:400]}"


def run(db: Session, ctx: RequestContext, principal: Principal, *, analysis_id: str,
        jurisdiction_codes: list[str] | None, max_distance: int | None, limit: int) -> dict:
    analysis = analysis_repo.get(db, analysis_id)
    if not analysis:
        raise NotFoundError("Analysis not found")
    threshold = max_distance if max_distance is not None else settings_service.get_value(
        db, "screening.max_hamming_distance")
    analysis_asset = analysis_repo.asset_for(db, analysis)
    a_meta = json.loads(analysis.metadata_summary_json or "{}")
    ai_text = ai_findings_text(db, analysis.id)
    candidates = ref_repo.screening_candidates(db, scopes=principal.scopes, jurisdiction_codes=jurisdiction_codes)
    now = now_iso()
    hits = []
    evaluated = 0
    for ref, ref_sha in candidates:
        if ref.asset_id == analysis.asset_id or ref.phash_algorithm != analysis.phash_algorithm:
            continue
        evaluated += 1
        exact = ref_sha == analysis_asset.sha256_hash
        dist = image_analysis.hamming(analysis.perceptual_hash, ref.perceptual_hash)
        if not exact and dist > threshold:
            continue
        hits.append((0 if exact else dist, ref, exact))
    hits.sort(key=lambda h: (h[0], h[1].reference_code))
    out_ids = []
    for dist, ref, exact in hits[:limit]:
        asset = asset_service.get_asset_or_404(db, ref.asset_id)
        try:
            r_meta = image_analysis.extract_metadata(asset_service.read_bytes(asset))
        except Exception:  # noqa: BLE001
            r_meta = {}
        if exact:
            dist = image_analysis.hamming(analysis.perceptual_hash, ref.perceptual_hash)
        fields = dict(match_type="Exact SHA-256" if exact else "Perceptual Hash (dHash)",
                      similarity_score=100.0 if exact else image_analysis.similarity_from_distance(dist),
                      hamming_distance=dist, algorithm_version=f"{ALGORITHM_VERSION}+{analysis.phash_algorithm}",
                      screening_priority=priority_for(dist, exact), hash_findings=hash_finding_text(dist, exact),
                      metadata_findings=metadata_finding_text(a_meta, r_meta), ai_findings=ai_text)
        existing = repo.get_pair(db, analysis.id, ref.id)
        if existing:
            if any(getattr(existing, k) != v for k, v in fields.items()):
                for k, v in fields.items():
                    setattr(existing, k, v)
                existing.version += 1
                existing.updated_at = now
            out_ids.append(existing.id)
        else:
            m = Match(id=new_id(), match_code=make_code("MT"), analysis_id=analysis.id, reference_image_id=ref.id,
                      review_status="Pending", created_at=now, updated_at=now, version=1, **fields)
            db.add(m)
            out_ids.append(m.id)
    db.flush()
    audit_service.record(db, ctx, principal, "screening", "screening.run", target_type="analysis",
                         target_id=analysis.id,
                         detail=f"evaluated={evaluated} candidates={len(out_ids)} threshold={threshold}")
    db.flush()
    matches = []
    for mid in out_ids:
        row = repo.get_with_context(db, mid, principal.scopes)
        if row:
            matches.append(match_view(row))
    return {"analysis_id": analysis.id, "candidates_evaluated": evaluated, "threshold": threshold,
            "matches": matches, "notice": ADVISORY_NOTICE}
