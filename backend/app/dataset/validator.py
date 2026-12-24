"""Content-based image validation, EXIF/GPS parsing, and projected CRS detection."""

from __future__ import annotations

import hashlib
import io
import math
import statistics
from dataclasses import dataclass
from typing import Any

from PIL import ExifTags, Image, UnidentifiedImageError

JPEG_MAGIC = b"\xff\xd8\xff"
TIFF_MAGIC_LE = b"II*\x00"
TIFF_MAGIC_BE = b"MM\x00*"

SUPPORTED_MIMES = {"image/jpeg", "image/tiff"}

# Map GPS EXIF tag IDs once.
_GPS_TAGS = ExifTags.GPSTAGS
_EXIF_TAGS = ExifTags.TAGS


@dataclass
class ImageInspectionResult:
    sha256: str
    size_bytes: int
    mime_detected: str
    width_px: int | None
    height_px: int | None
    gps_lat: float | None
    gps_lon: float | None
    gps_alt: float | None
    camera_make_model: str | None
    is_valid: bool
    validation_error: str | None


def detect_mime_from_bytes(data: bytes) -> str:
    """Detect real file type from magic bytes (never trust filename extensions alone)."""
    if len(data) >= 3 and data[:3] == JPEG_MAGIC:
        return "image/jpeg"
    if len(data) >= 4 and data[:4] in (TIFF_MAGIC_LE, TIFF_MAGIC_BE):
        return "image/tiff"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    if data.startswith(b"PK\x03\x04"):
        return "application/zip"
    return "application/octet-stream"


def _rational_to_float(val: Any) -> float | None:
    try:
        if isinstance(val, tuple) and len(val) == 2:
            denom = float(val[1])
            return None if denom == 0 else float(val[0]) / denom
        return float(val)
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def _dms_to_decimal(dms: Any, ref: str | None) -> float | None:
    if not isinstance(dms, (tuple, list)) or len(dms) != 3:
        return None
    deg = _rational_to_float(dms[0])
    minutes = _rational_to_float(dms[1])
    seconds = _rational_to_float(dms[2])
    if deg is None or minutes is None or seconds is None:
        return None
    if any(math.isnan(v) or math.isinf(v) for v in (deg, minutes, seconds)):
        return None
    decimal = deg + (minutes / 60.0) + (seconds / 3600.0)
    if ref and ref.upper().strip() in ("S", "W"):
        decimal = -decimal
    return decimal


def _extract_exif_metadata(img: Image.Image) -> tuple[float | None, float | None, float | None, str | None]:
    lat: float | None = None
    lon: float | None = None
    alt: float | None = None
    camera: str | None = None

    try:
        exif = img.getexif()
    except Exception:  # noqa: BLE001
        return lat, lon, alt, camera

    if not exif:
        return lat, lon, alt, camera

    make = str(exif.get(271, "") or "").strip()
    model = str(exif.get(272, "") or "").strip()
    if make or model:
        camera = f"{make} {model}".strip()[:200]

    # Try Pillow's get_ifd for GPSInfo (tag 0x8825 = 34853).
    gps_raw = None
    try:
        gps_raw = exif.get_ifd(34853)
    except Exception:  # noqa: BLE001
        gps_raw = exif.get(34853)

    if isinstance(gps_raw, dict) and gps_raw:
        gps = {_GPS_TAGS.get(k, k): v for k, v in gps_raw.items()}
        parsed_lat = _dms_to_decimal(gps.get("GPSLatitude"), gps.get("GPSLatitudeRef"))
        parsed_lon = _dms_to_decimal(gps.get("GPSLongitude"), gps.get("GPSLongitudeRef"))
        if parsed_lat is not None and -90.0 <= parsed_lat <= 90.0:
            lat = parsed_lat
        if parsed_lon is not None and -180.0 <= parsed_lon <= 180.0:
            lon = parsed_lon
        if "GPSAltitude" in gps:
            parsed_alt = _rational_to_float(gps.get("GPSAltitude"))
            if parsed_alt is not None:
                alt_ref = gps.get("GPSAltitudeRef", 0)
                if alt_ref in (1, b"\x01"):
                    parsed_alt = -parsed_alt
                alt = parsed_alt

    return lat, lon, alt, camera


def inspect_image_bytes(
    data: bytes,
    *,
    min_width_px: int = 640,
    min_height_px: int = 480,
) -> ImageInspectionResult:
    """Validate real image contents, readability, dimensions, and EXIF GPS/camera data."""
    digest = hashlib.sha256(data).hexdigest()
    size = len(data)
    mime = detect_mime_from_bytes(data)

    if mime not in SUPPORTED_MIMES:
        return ImageInspectionResult(
            sha256=digest,
            size_bytes=size,
            mime_detected=mime,
            width_px=None,
            height_px=None,
            gps_lat=None,
            gps_lon=None,
            gps_alt=None,
            camera_make_model=None,
            is_valid=False,
            validation_error=(
                f"Unsupported file content ({mime}). Only real JPG and TIFF images are accepted; "
                "renaming another file type to .jpg or .tif will not work."
            ),
        )

    try:
        with Image.open(io.BytesIO(data)) as img:
            img.verify()
        # Re-open after verify() to read dimensions and EXIF safely.
        with Image.open(io.BytesIO(data)) as img:
            width, height = img.size
            lat, lon, alt, camera = _extract_exif_metadata(img)
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
        return ImageInspectionResult(
            sha256=digest,
            size_bytes=size,
            mime_detected=mime,
            width_px=None,
            height_px=None,
            gps_lat=None,
            gps_lon=None,
            gps_alt=None,
            camera_make_model=None,
            is_valid=False,
            validation_error="This image appears corrupt or truncated and could not be decoded. Please re-upload it.",
        )

    if width < min_width_px or height < min_height_px:
        return ImageInspectionResult(
            sha256=digest,
            size_bytes=size,
            mime_detected=mime,
            width_px=width,
            height_px=height,
            gps_lat=lat,
            gps_lon=lon,
            gps_alt=alt,
            camera_make_model=camera,
            is_valid=False,
            validation_error=(
                f"Image resolution ({width}x{height} px) is too low for mapping. "
                f"Minimum required is {min_width_px}x{min_height_px} px."
            ),
        )

    return ImageInspectionResult(
        sha256=digest,
        size_bytes=size,
        mime_detected=mime,
        width_px=width,
        height_px=height,
        gps_lat=lat,
        gps_lon=lon,
        gps_alt=alt,
        camera_make_model=camera,
        is_valid=True,
        validation_error=None,
    )


def detect_utm_epsg_from_points(points_lat_lon: list[tuple[float, float]]) -> str | None:
    """Choose a suitable UTM projected EPSG code from median GPS coordinates."""
    if not points_lat_lon:
        return None
    med_lat = statistics.median(lat for lat, _ in points_lat_lon)
    med_lon = statistics.median(lon for _, lon in points_lat_lon)
    zone = int(math.floor((med_lon + 180.0) / 6.0)) + 1
    zone = max(1, min(60, zone))
    if med_lat >= 0:
        return f"EPSG:{32600 + zone}"
    return f"EPSG:{32700 + zone}"
