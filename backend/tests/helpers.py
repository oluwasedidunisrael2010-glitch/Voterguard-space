import io
import random

from PIL import Image, ImageDraw

MIME = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp"}
EXT = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp"}


def make_image(seed: int = 1, fmt: str = "PNG", size=(320, 240), quality: int = 90) -> bytes:
    rng = random.Random(seed)
    img = Image.new("RGB", size, (rng.randint(60, 200),) * 3)
    d = ImageDraw.Draw(img)
    for _ in range(25):
        x0, y0 = rng.randint(0, size[0] - 30), rng.randint(0, size[1] - 30)
        x1, y1 = x0 + rng.randint(20, size[0] // 2), y0 + rng.randint(20, size[1] // 2)
        d.rectangle([x0, y0, x1, y1], fill=(rng.randint(0, 255), rng.randint(0, 255), rng.randint(0, 255)))
    buf = io.BytesIO()
    kwargs = {"quality": quality} if fmt in ("JPEG", "WEBP") else {}
    img.save(buf, format=fmt, **kwargs)
    return buf.getvalue()


def upload(client, headers, data: bytes, fmt: str = "PNG", filename: str | None = None, mime: str | None = None):
    return client.post("/api/v1/assets", headers=headers, files={
        "file": (filename or f"photo.{EXT[fmt]}", data, mime or MIME[fmt])})


def new_asset(client, headers, seed=1, fmt="PNG", **kw) -> dict:
    r = upload(client, headers, make_image(seed, fmt, **kw), fmt)
    assert r.status_code == 201, r.text
    return r.json()


def new_analysis(client, headers, seed=1, fmt="PNG", **kw) -> dict:
    asset = new_asset(client, headers, seed, fmt, **kw)
    r = client.post("/api/v1/analyses", headers=headers, json={"asset_id": asset["id"]})
    assert r.status_code == 201, r.text
    return r.json()


def new_reference(client, headers, seed=1, fmt="PNG", jurisdiction="NG-KW", label="Ref", **kw) -> dict:
    asset = new_asset(client, headers, seed, fmt, **kw)
    r = client.post("/api/v1/references", headers=headers,
                    json={"asset_id": asset["id"], "label": label, "jurisdiction_code": jurisdiction})
    assert r.status_code == 201, r.text
    return r.json()


def screened_match(client, senior, seed=1) -> dict:
    """Creates a reference + a near-identical analysis (re-encoded JPEG) and returns the resulting match."""
    new_reference(client, senior, seed=seed, fmt="PNG")
    analysis = new_analysis(client, senior, seed=seed, fmt="JPEG", quality=70)
    r = client.post("/api/v1/screening", headers=senior, json={"analysis_id": analysis["id"]})
    assert r.status_code == 200, r.text
    assert r.json()["matches"], r.json()
    return r.json()["matches"][0]
