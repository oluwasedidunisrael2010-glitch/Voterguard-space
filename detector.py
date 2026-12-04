"""Advisory AI-image check mounted inside the VoterGuard Space (Gradio UI at /ai/, JSON endpoint POST /ai/assess).

Uses Abacus.AI's Smaug-AI-Image-Detector (abacusai/Smaug-AI-Image-Detector, Apache-2.0), a dedicated image model.
Output is a technical signal for a human reviewer, never proof. No identification of people.
"""
import base64
import binascii
import hmac
 os
import sys
import threading

import gradio as gr
from fastapi import FastAPI, Header, HTTPException
from PIL import Image
from pydantic import BaseModel

MODEL_ID = os.getenv("DETECTOR_MODEL", "abacusai/Smaug-AI-Image-Detector")
MODEL_REVISION = os.getenv("DETECTOR_REVISION") or None
CROPS = int(os.getenv("SMAUG_CROPS", "3"))         # 1 = ~3x faster on CPU, slightly less thorough
MAX_BYTES = 16 * 1024 * 1024
_detector = None
_lock = threading.Lock()

LIMITATIONS = [
    "Score is evidence, not proof; never the sole basis for decisions about people or their records.",
    "Brand-new or detector-evading generators may be missed.",
    "A real photo with a small AI-edited region may be scored as real.",
    "Accuracy varies with compression, resizing and editing.",
    "Reviewer judgement is required.",
]


def _load():
    """Loads Abacus.AI's Smaug-AI-Image-Detector (downloads ~1 GB on first use; CPU, Apple Silicon or NVIDIA GPU)."""
    global _detector
    with _lock:
        if _detector is None:
            from huggingface_hub import snapshot_download
            path = snapshot_download(MODEL_ID, revision=MODEL_REVISION)
            if path not in sys.path:
                sys.path.insert(0, path)
            from smaug_image_detect import SmaugImageDetect   # ships inside the model repo
            _detector = SmaugImageDetect.from_pretrained(path)
        return _detector


def classify(img: Image.Image) -> tuple[float, dict]:
    """Returns (probability the image is AI-generated, 0..1) and a small score dict."""
    if os.getenv("VG_FAKE_CLASSIFIER"):          # test mode only: no model download
        return 0.37, {"ai_generated": 0.37, "real": 0.63}
    det = _load()
    rgb = img.convert("RGB")
    p = float(det(rgb, crops=CROPS) if CROPS != 3 else det(rgb))
    p = min(1.0, max(0.0, p))
    return p, {"ai_generated": round(p, 4), "real": round(1 - p, 4)}


def describe(p: float) -> str:
    band = "low" if p < 0.35 else "inconclusive" if p < 0.65 else "elevated"
    return (f"Smaug-AI-Image-Detector estimates a {p:.0%} probability that this image is AI-generated ({band}; the "
            "model's default decision threshold is 0.5). This is a technical signal about the image file only. It "
            "says nothing about who is pictured or why the image was submitted, and it can be wrong in both "
            "directions, so a human reviewer must weigh it.")


class AssessBody(BaseModel):
    inputs: dict
    parameters: dict | None = None


def build_detector_app(service_token: str | None) -> FastAPI:
    app = FastAPI(title="VoterGuard AI detector")

    if not os.getenv("VG_FAKE_CLASSIFIER"):       # warm the model in the background so the first request is fast
        def _warm():
            try:
                _load()
            except Exception as exc:  # noqa: BLE001
                print(f"[detector] model warm-up failed: {type(exc).__name__}: {exc}", flush=True)
        threading.Thread(target=_warm, daemon=True).start()

    @app.get("/health")
    def health():
        return {"status": "ok", "model": MODEL_ID}

    @app.post("/assess")
    def assess(body: AssessBody, authorization: str | None = Header(default=None)):
        if service_token:
            supplied = (authorization or "").removeprefix("Bearer ").strip()
            if not hmac.compare_digest(supplied, service_token):
                raise HTTPException(401, "invalid token")
        try:
            raw = base64.b64decode(body.inputs.get("image_b64", ""), validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(422, "image_b64 is not valid base64")
        if not raw or len(raw) > MAX_BYTES:
            raise HTTPException(422, "image missing or too large")
        try:
            img = Image.open(io.BytesIO(raw))
            img.load()
        except Exception:
            raise HTTPException(422, "not a decodable image")
        try:
            p, scores = classify(img)
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(502, f"classifier error: {type(exc).__name__}")
        return {"assessment": describe(p), "confidence": round(p, 4), "model_name": MODEL_ID,
                "model_version": MODEL_REVISION or "main", "limitations": LIMITATIONS,
                "scores": scores}

    def _ui(img):
        if img is None:
            return {"error": "Upload an image"}
        p, scores = classify(img)
        return {"summary": describe(p), "scores": scores}

    demo = gr.Interface(fn=_ui, inputs=gr.Image(type="pil", label="Image"), outputs=gr.JSON(label="Advisory result"),
                        title="VoterGuard advisory AI-image check (Smaug)", flagging_mode="never",
                        description="Technical hint only. Not proof. No identification of people.")
    return gr.mount_gradio_app(app, demo, path="/")
