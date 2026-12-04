"""Adapter for the private Hugging Face service fronting Smaug. No weights, no secrets exposed to clients."""
import base64
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

from app.core.config import Settings


class AIUnavailable(Exception):
    pass


class AIAdapterError(Exception):
    pass


@dataclass
class AIResult:
    model_name: str
    model_version: str
    assessment: str
    confidence: float | None
    limitations: list[str] = field(default_factory=list)
    raw: Any = None
    processing_time_ms: int | None = None


class AIAdapter(Protocol):
    provider: str
    model_name: str

    def assess(self, *, image_bytes: bytes, mime_type: str, task: str, context: dict[str, Any]) -> AIResult: ...


class DisabledAdapter:
    provider = "disabled"
    model_name = "none"

    def assess(self, **_: Any) -> AIResult:
        raise AIUnavailable("AI assessment is not configured")


class HuggingFaceSmaugAdapter:
    provider = "huggingface-private"

    def __init__(self, url: str, token: str, model_name: str = "smaug", timeout: float = 30.0,
                 transport: httpx.BaseTransport | None = None):
        self._url, self._token, self.model_name, self._timeout = url, token, model_name, timeout
        self._transport = transport

    def assess(self, *, image_bytes: bytes, mime_type: str, task: str, context: dict[str, Any]) -> AIResult:
        payload = {"inputs": {"image_b64": base64.b64encode(image_bytes).decode(), "mime_type": mime_type,
                              "task": task, "context": context},
                   "parameters": {"constraints": ["no_facial_recognition", "no_identification", "no_fraud_claims",
                                                  "advisory_only"]}}
        started = time.perf_counter()
        try:
            with httpx.Client(timeout=self._timeout, transport=self._transport) as client:
                resp = client.post(self._url, json=payload, headers={"Authorization": f"Bearer {self._token}"})
        except httpx.HTTPError as exc:
            raise AIAdapterError(f"AI service request failed: {type(exc).__name__}") from exc
        elapsed = int((time.perf_counter() - started) * 1000)
        if resp.status_code >= 400:
            raise AIAdapterError(f"AI service returned HTTP {resp.status_code}")
        try:
            body = resp.json()
        except ValueError as exc:
            raise AIAdapterError("AI service returned a non-JSON response") from exc
        data = body[0] if isinstance(body, list) and body else body
        if not isinstance(data, dict):
            raise AIAdapterError("Unexpected AI service response shape")
        text = data.get("assessment") or data.get("generated_text")
        if not isinstance(text, str) or not text.strip():
            raise AIAdapterError("AI service response contained no assessment")
        conf = data.get("confidence")
        conf = float(conf) if isinstance(conf, (int, float)) and not isinstance(conf, bool) else None
        if conf is not None:
            conf = min(1.0, max(0.0, conf))
        lims = data.get("limitations")
        return AIResult(model_name=str(data.get("model_name") or self.model_name),
                        model_version=str(data.get("model_version") or resp.headers.get("x-model-revision")
                                          or "unknown"),
                        assessment=text.strip(), confidence=conf,
                        limitations=[str(x) for x in lims] if isinstance(lims, list) else [], raw=body,
                        processing_time_ms=elapsed)


def build_adapter(settings: Settings) -> AIAdapter:
    if settings.ai_enabled and settings.ai_service_url and settings.ai_service_token:
        return HuggingFaceSmaugAdapter(settings.ai_service_url, settings.ai_service_token.get_secret_value(),
                                       settings.ai_model_name, settings.ai_timeout_seconds)
    return DisabledAdapter()
