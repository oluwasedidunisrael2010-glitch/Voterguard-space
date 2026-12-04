"""Pure image helpers: validation, hashing, metadata and technical quality. No identification of any kind."""
import hashlib
import io
import re
from dataclasses import dataclass, field
from typing import Any

from PIL import Image, ImageFilter, ImageOps, ImageStat

from app.core.errors import ValidationFailed

PHASH_ALGORITHM = "dhash-64-v1"
ALLOWED_MIME = {"image/jpeg", "image/png", "image/webp"}
_EXT_FOR_MIME = {"image/jpeg": {".jpg", ".jpeg"}, "image/png": {".png"}, "image/webp": {".webp"}}
Image.MAX_IMAGE_PIXELS = 100_000_000


def detect_mime(data: bytes) -> str | None:
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def open_verified(data: bytes) -> Image.Image:
    try:
        with Image.open(io.BytesIO(data)) as probe:
            probe.verify()
        img = Image.open(io.BytesIO(data))
        img.load()
        return img
    except Exception as exc:  # noqa: BLE001
        raise ValidationFailed("File is not a valid, decodable image") from exc


def dhash(img: Image.Image) -> str:
    """64-bit difference hash ('dhash-64-v1'): 9x8 grayscale, horizontal gradient bits, 16 hex chars."""
    gray = ImageOps.exif_transpose(img).convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    px = list(gray.tobytes())
    bits = 0
    for row in range(8):
        for col in range(8):
            bits = (bits << 1) | (1 if px[row * 9 + col] > px[row * 9 + col + 1] else 0)
    return f"{bits:016x}"


def hamming(a: str, b: str) -> int:
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def similarity_from_distance(distance: int) -> float:
    return round((1 - distance / 64) * 100, 2)


def _clean(v: Any, limit: int = 100) -> str | None:
    if v is None:
        return None
    s = re.sub(r"[\x00-\x1f\x7f]", "", str(v.decode(errors="ignore") if isinstance(v, bytes) else v)).strip()
    return s[:limit] or None


def extract_metadata(data: bytes) -> dict[str, Any]:
    """Technical metadata only. GPS coordinates are never extracted or stored, only their presence."""
    img = open_verified(data)
    meta: dict[str, Any] = {"format": img.format, "mode": img.mode, "width": img.width, "height": img.height,
                            "exif_present": False, "exif_tag_count": 0, "gps_present": False,
                            "icc_profile_present": bool(img.info.get("icc_profile")),
                            "text_chunk_count": sum(1 for k, v in img.info.items() if isinstance(v, str))}
    try:
        exif = img.getexif()
        if exif:
            ifd = exif.get_ifd(0x8769) if hasattr(exif, "get_ifd") else {}
            meta["exif_present"] = True
            meta["exif_tag_count"] = len(exif) + len(ifd)
            meta["gps_present"] = 0x8825 in exif
            meta["device_make"] = _clean(exif.get(0x010F))
            meta["device_model"] = _clean(exif.get(0x0110))
            meta["software"] = _clean(exif.get(0x0131))
            meta["datetime"] = _clean(exif.get(0x0132))
            meta["datetime_original"] = _clean(ifd.get(0x9003))
            meta["orientation"] = exif.get(0x0112)
    except Exception:  # noqa: BLE001
        meta["exif_error"] = True
    return {k: v for k, v in meta.items() if v is not None}


def metadata_availability(meta: dict[str, Any]) -> str:
    if meta.get("exif_tag_count", 0) >= 5 and (meta.get("datetime_original") or meta.get("device_model")):
        return "Available"
    if meta.get("exif_tag_count", 0) > 0 or meta.get("text_chunk_count", 0) > 0 or meta.get("icc_profile_present"):
        return "Partial"
    return "Unavailable"


_LABELS = {3: "High", 2: "Acceptable", 1: "Low Quality", 0: "Degraded"}


def _rate(value: float, t3: float, t2: float, t1: float) -> int:
    return 3 if value >= t3 else 2 if value >= t2 else 1 if value >= t1 else 0


@dataclass
class AnalysisResult:
    sha256: str
    perceptual_hash: str
    quality: str
    metadata: dict[str, Any]
    availability: str
    checks: list[tuple[str, str, str]] = field(default_factory=list)
    findings: list[tuple[str, str, str, str]] = field(default_factory=list)


def analyze(data: bytes, filename: str, stored_sha256: str | None = None) -> AnalysisResult:
    img = open_verified(data)
    meta = extract_metadata(data)
    availability = metadata_availability(meta)
    gray = ImageOps.exif_transpose(img).convert("L")
    short_side = min(img.size)
    res_rating = _rate(short_side, 720, 360, 160)
    edge_var = ImageStat.Stat(gray.filter(ImageFilter.FIND_EDGES)).var[0]
    sharp_rating = _rate(edge_var, 150, 40, 10)
    stat = ImageStat.Stat(gray)
    mean, std = stat.mean[0], stat.stddev[0]
    bright_rating = 3 if 60 <= mean <= 200 else 2 if 35 <= mean <= 225 else 1 if 15 <= mean <= 240 else 0
    exposure_rating = min(bright_rating, _rate(std, 40, 20, 10))
    ratings = [res_rating, sharp_rating, exposure_rating]
    overall = min(sum(ratings) // len(ratings), min(ratings) + 1)

    def status(r: int) -> str:
        return "Pass" if r >= 3 else "Advisory" if r == 2 else "Warning"

    checks = [
        ("Resolution", status(res_rating), f"Shortest side {short_side}px ({img.width}x{img.height})."),
        ("Sharpness", status(sharp_rating), f"Edge-variance sharpness indicator {edge_var:.1f}."),
        ("Exposure", status(exposure_rating), f"Mean luminance {mean:.1f}/255, contrast (std) {std:.1f}."),
    ]
    ratio = img.width / img.height
    checks.append(("Aspect ratio", "Pass" if 0.4 <= ratio <= 2.5 else "Advisory", f"Aspect ratio {ratio:.2f}."))
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    mime = detect_mime(data)
    ext_ok = mime is not None and ext in _EXT_FOR_MIME.get(mime, set())
    checks.append(("Format consistency", "Pass" if ext_ok else "Advisory",
                   "Filename extension matches detected format." if ext_ok else
                   f"Filename extension '{ext or 'none'}' does not match detected format {mime}."))
    checks.append(("Metadata presence", "Pass" if availability == "Available" else "Advisory",
                   f"Embedded capture metadata: {availability.lower()}."))
    digest = sha256_hex(data)
    if stored_sha256 is not None:
        ok = digest == stored_sha256
        checks.append(("Hash integrity", "Pass" if ok else "Warning",
                       "Stored SHA-256 matches file content." if ok else "Stored SHA-256 does not match file content."))
    findings: list[tuple[str, str, str, str]] = []
    for name, st, detail in checks:
        if st != "Pass":
            findings.append(("Technical", "Warning" if st == "Warning" else "Info", f"{name}: {st.lower()}", detail))
    if availability == "Unavailable":
        findings.append(("Metadata", "Info", "No embedded capture metadata found",
                         "Absence of metadata is common (e.g. messaging apps strip it) and is not by itself "
                         "indicative of anything."))
    if meta.get("software"):
        findings.append(("Metadata", "Info", "Editing/processing software tag present",
                         f"Software tag: {meta['software']}. Many ordinary tools write this tag."))
    summary = {k: v for k, v in meta.items() if k in {
        "format", "mode", "width", "height", "exif_present", "exif_tag_count", "gps_present", "device_make",
        "device_model", "software", "datetime", "datetime_original", "icc_profile_present"}}
    return AnalysisResult(sha256=digest, perceptual_hash=dhash(img), quality=_LABELS[overall], metadata=summary,
                          availability=availability, checks=checks, findings=findings)
