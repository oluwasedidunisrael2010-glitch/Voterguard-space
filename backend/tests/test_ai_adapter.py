import json

import httpx
import pytest

from app.routers.deps import get_ai_adapter
from app.main import app
from app.services.ai_adapter import AIAdapterError, AIResult, AIUnavailable, HuggingFaceSmaugAdapter
from tests.helpers import make_image, new_analysis, screened_match


class FakeAdapter:
    provider = "fake-private"
    model_name = "smaug-test"

    def __init__(self, text="Image shows moderate compression artefacts.", confidence=0.82, error=None):
        self.text, self.confidence, self.error, self.calls = text, confidence, error, []

    def assess(self, *, image_bytes, mime_type, task, context):
        self.calls.append((len(image_bytes), mime_type, task, context))
        if self.error:
            raise self.error
        return AIResult(model_name="smaug-test", model_version="rev-42", assessment=self.text,
                        confidence=self.confidence, limitations=["Low resolution input"],
                        raw={"generated_text": self.text, "secret_field": "raw-only"}, processing_time_ms=123)


def use(adapter):
    app.dependency_overrides[get_ai_adapter] = lambda: adapter
    return adapter


def test_unconfigured_adapter_persists_unavailable(client, auth):
    h = auth("reviewer")
    a = new_analysis(client, h, seed=1)
    r = client.post(f"/api/v1/analyses/{a['id']}/ai-assessments", headers=h)
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "unavailable" and body["confidence"] is None and body["provider"] == "disabled"
    assert body["advisory_only"] is True
    detail = client.get(f"/api/v1/analyses/{a['id']}", headers=h).json()
    assert len(detail["ai_assessments"]) == 1


def test_completed_assessment_persists_all_fields(client, auth):
    h = auth("senior_reviewer")
    fake = use(FakeAdapter())
    a = new_analysis(client, h, seed=2)
    body = client.post(f"/api/v1/analyses/{a['id']}/ai-assessments", headers=h, json={"task": "technical_advisory"}).json()
    assert body["status"] == "completed" and body["model_version"] == "rev-42" and body["confidence"] == 0.82
    assert body["processing_time_ms"] == 123 and body["assessed_at"]
    assert "Low resolution input" in body["limitations"]
    assert any("Similarity is not identity" in x for x in body["limitations"])
    assert "not a probability of identity" in body["confidence_semantics"]
    assert body["raw_result"]["secret_field"] == "raw-only"      # senior reviewers may see raw
    assert fake.calls and fake.calls[0][1] == "image/png"
    listed = client.get(f"/api/v1/analyses/{a['id']}/ai-assessments", headers=h).json()
    assert listed[0]["id"] == body["id"]


def test_raw_response_hidden_from_regular_reviewers(client, auth):
    use(FakeAdapter())
    h = auth("reviewer")
    a = new_analysis(client, h, seed=3)
    body = client.post(f"/api/v1/analyses/{a['id']}/ai-assessments", headers=h).json()
    assert body["status"] == "completed" and body["raw_result"] is None
    assert client.get(f"/api/v1/analyses/{a['id']}", headers=h).json()["ai_assessments"][0]["raw_result"] is None


def test_governance_filter_withholds_out_of_scope_language(client, auth):
    use(FakeAdapter(text="This is clearly fraud; same person as record 7."))
    h = auth("senior_reviewer")
    a = new_analysis(client, h, seed=4)
    body = client.post(f"/api/v1/analyses/{a['id']}/ai-assessments", headers=h).json()
    assert body["status"] == "completed"
    assert "fraud" not in body["assessment"].lower() and "withheld" in body["assessment"]
    assert "governance_filter_applied" in body["limitations"]


def test_adapter_failure_is_recorded(client, auth):
    use(FakeAdapter(error=AIAdapterError("AI service returned HTTP 502")))
    h = auth("reviewer")
    a = new_analysis(client, h, seed=5)
    body = client.post(f"/api/v1/analyses/{a['id']}/ai-assessments", headers=h).json()
    assert body["status"] == "failed" and "502" in body["assessment"] and body["confidence"] is None


def test_setting_can_disable_ai(client, auth):
    fake = use(FakeAdapter())
    client.put("/api/v1/settings/ai.enabled", headers=auth("administrator"), json={"value": False})
    h = auth("reviewer")
    a = new_analysis(client, h, seed=6)
    body = client.post(f"/api/v1/analyses/{a['id']}/ai-assessments", headers=h).json()
    assert body["status"] == "unavailable" and fake.calls == []


def test_ai_findings_propagate_to_matches(client, auth):
    h = auth("senior_reviewer")
    m = screened_match(client, h, seed=7)
    use(FakeAdapter(text="Comparable composition."))
    client.post(f"/api/v1/analyses/{m['analysis_id']}/ai-assessments", headers=h)
    got = client.get(f"/api/v1/matches/{m['id']}", headers=h).json()
    assert "Comparable composition." in got["ai_findings"] and got["version"] == m["version"] + 1


def test_permissions_and_missing_analysis(client, auth):
    a = new_analysis(client, auth("reviewer"), seed=8)
    assert client.post(f"/api/v1/analyses/{a['id']}/ai-assessments", headers=auth("viewer")).status_code == 403
    assert client.post("/api/v1/analyses/nope/ai-assessments", headers=auth("reviewer")).status_code == 404


def _hf(handler):
    return HuggingFaceSmaugAdapter("https://hf.internal/smaug", "hf_SECRET_TOKEN", timeout=5,
                                   transport=httpx.MockTransport(handler))


def test_hf_adapter_request_and_parsing():
    seen = {}

    def handler(request: httpx.Request):
        seen["auth"], seen["body"] = request.headers["authorization"], json.loads(request.content)
        return httpx.Response(200, json=[{"generated_text": "Technical note.", "confidence": 1.7,
                                          "model_version": "v9", "limitations": ["a"]}],
                              headers={"x-model-revision": "r1"})

    res = _hf(handler).assess(image_bytes=make_image(1), mime_type="image/png", task="t", context={})
    assert seen["auth"] == "Bearer hf_SECRET_TOKEN"
    assert "no_facial_recognition" in seen["body"]["parameters"]["constraints"]
    assert res.assessment == "Technical note." and res.confidence == 1.0 and res.model_version == "v9"
    assert res.limitations == ["a"] and res.processing_time_ms is not None


@pytest.mark.parametrize("response", [httpx.Response(500, text="boom"), httpx.Response(200, text="not json"),
                                      httpx.Response(200, json={"foo": "bar"}), httpx.Response(200, json=[1, 2])])
def test_hf_adapter_errors(response):
    with pytest.raises(AIAdapterError):
        _hf(lambda r: response).assess(image_bytes=b"x", mime_type="image/png", task="t", context={})


def test_hf_adapter_network_error_never_leaks_token():
    def handler(request):
        raise httpx.ConnectError("boom hf_SECRET_TOKEN")

    with pytest.raises(AIAdapterError) as exc:
        _hf(handler).assess(image_bytes=b"x", mime_type="image/png", task="t", context={})
    assert "hf_SECRET_TOKEN" not in str(exc.value)


def test_build_adapter_selection():
    from app.core.config import Settings
    from app.services.ai_adapter import DisabledAdapter, build_adapter
    assert isinstance(build_adapter(Settings(ai_enabled=False)), DisabledAdapter)
    assert isinstance(build_adapter(Settings(ai_enabled=True, ai_service_url="https://x", ai_service_token="t")),
                      HuggingFaceSmaugAdapter)
    with pytest.raises(AIUnavailable):
        DisabledAdapter().assess()
