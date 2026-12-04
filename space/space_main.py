"""Hugging Face Space entry point: VoterGuard API + advisory AI detector in ONE free Gradio Space.

  /api/v1/...      VoterGuard backend        /health/live, /health/ready
  /ai/             Gradio detector UI        POST /ai/assess  (called by the backend, token-protected)

Space secrets to set: JWT_SECRET, BOOTSTRAP_ADMIN_EMAIL, BOOTSTRAP_ADMIN_PASSWORD, CORS_ORIGINS
(optional: DETECTOR_MODEL, SERVICE_TOKEN).
"""
import os
import secrets

PORT = int(os.getenv("PORT", "7860"))
DATA = "/data" if os.path.isdir("/data") and os.access("/data", os.W_OK) else "/tmp"   # /data only with persistent storage

os.environ.setdefault("DATABASE_URL", f"sqlite:///{DATA}/voterguard.db")
os.environ.setdefault("STORAGE_DIR", f"{DATA}/storage")
os.environ.setdefault("ENVIRONMENT", "production")
os.environ.setdefault("AI_ENABLED", "true")
os.environ.setdefault("AI_TIMEOUT_SECONDS", "120")           # first call downloads the model
os.environ.setdefault("AI_MODEL_NAME", os.getenv("DETECTOR_MODEL", "abacusai/Smaug-AI-Image-Detector"))
_token = os.getenv("SERVICE_TOKEN") or secrets.token_urlsafe(32)
os.environ["AI_SERVICE_TOKEN"] = _token
os.environ["AI_SERVICE_URL"] = f"http://127.0.0.1:{PORT}/ai/assess"

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402

command.upgrade(Config("alembic.ini"), "head")

import uvicorn  # noqa: E402

from app.main import app as api  # noqa: E402
from detector import build_detector_app  # noqa: E402


@api.get("/", include_in_schema=False)
def root():
    return {"service": "VoterGuard", "status": "ok", "api": "/api/v1", "ai_ui": "/ai/"}


api.mount("/ai", build_detector_app(_token))

if __name__ == "__main__":
    uvicorn.run(api, host="0.0.0.0", port=PORT)
