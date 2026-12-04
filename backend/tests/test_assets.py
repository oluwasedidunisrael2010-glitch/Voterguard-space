import hashlib
import io
from pathlib import Path

from PIL import Image

from app.core.config import get_settings
from tests.helpers import make_image, new_asset, upload


def test_upload_each_supported_format(client, auth):
    h = auth("reviewer")
    for fmt, mime in (("PNG", "image/png"), ("JPEG", "image/jpeg"), ("WEBP", "image/webp")):
        data = make_image(5, fmt)
        r = upload(client, h, data, fmt)
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["mime_type"] == mime
        assert body["sha256_hash"] == hashlib.sha256(data).hexdigest()
        assert (body["width"], body["height"]) == (320, 240)
        assert body["file_size_bytes"] == len(data)
        assert body["metadata"]["format"] == fmt
        assert body["content_url"].endswith(f"/{body['id']}/content")


def test_rejects_non_image_even_with_image_mime(client, auth):
    r = upload(client, auth("reviewer"), b"<html>not an image</html>", "PNG", filename="x.png")
    assert r.status_code == 415


def test_rejects_gif_by_magic_bytes(client, auth):
    buf = io.BytesIO()
    Image.new("RGB", (10, 10)).save(buf, format="GIF")
    r = upload(client, auth("reviewer"), buf.getvalue(), "PNG", filename="x.png", mime="image/png")
    assert r.status_code == 415


def test_rejects_declared_mime_mismatch(client, auth):
    r = upload(client, auth("reviewer"), make_image(1, "PNG"), "PNG", mime="image/jpeg")
    assert r.status_code == 415
    r = upload(client, auth("reviewer"), make_image(1, "PNG"), "PNG", mime="application/pdf")
    assert r.status_code == 415


def test_rejects_truncated_image_with_valid_magic(client, auth):
    r = upload(client, auth("reviewer"), make_image(1, "PNG")[:60], "PNG")
    assert r.status_code == 422


def test_rejects_empty_and_oversize(client, auth):
    h = auth("reviewer")
    assert upload(client, h, b"", "PNG").status_code == 422
    big = b"\x89PNG\r\n\x1a\n" + b"\0" * (get_settings().max_upload_bytes + 1)
    r = upload(client, h, big, "PNG")
    assert r.status_code == 413 and r.json()["error"]["code"] == "payload_too_large"


def test_filename_is_sanitised_and_never_used_as_path(client, auth):
    r = upload(client, auth("reviewer"), make_image(2), "PNG", filename="../../etc/pass wd?.png")
    assert r.status_code == 201
    name = r.json()["original_filename"]
    assert "/" not in name and ".." not in name.replace("..", "", 0) or name == "pass_wd_.png"
    storage = Path(get_settings().storage_dir)
    stored = [p for p in storage.rglob("*") if p.is_file()]
    assert len(stored) == 1 and stored[0].suffix == ".bin"


def test_get_asset_and_content(client, auth):
    h = auth("reviewer")
    data = make_image(7, "JPEG")
    asset = upload(client, h, data, "JPEG").json()
    assert client.get(f"/api/v1/assets/{asset['id']}", headers=auth("viewer")).json()["id"] == asset["id"]
    r = client.get(f"/api/v1/assets/{asset['id']}/content", headers=auth("viewer"))
    assert r.status_code == 200 and r.content == data
    assert r.headers["content-type"] == "image/jpeg"
    assert r.headers["x-content-type-options"] == "nosniff"
    assert "no-store" in r.headers["cache-control"]


def test_content_requires_auth_and_exists(client, auth):
    asset = new_asset(client, auth("reviewer"))
    assert client.get(f"/api/v1/assets/{asset['id']}/content").status_code == 401
    assert client.get("/api/v1/assets/nope/content", headers=auth("viewer")).status_code == 404


def test_exif_metadata_extracted_without_gps_coordinates(client, auth):
    img = Image.new("RGB", (400, 300), (120, 120, 120))
    exif = Image.Exif()
    exif[0x010F], exif[0x0110], exif[0x0131], exif[0x0132] = "AcmeCam", "X100", "EditorPro", "2026:01:02 03:04:05"
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif)
    r = upload(client, auth("reviewer"), buf.getvalue(), "JPEG")
    meta = r.json()["metadata"]
    assert meta["exif_present"] and meta["device_model"] == "X100" and meta["software"] == "EditorPro"
    assert "gps_latitude" not in meta and meta["gps_present"] is False
