"""Filename sanitisation utilities."""

from __future__ import annotations

import re
from pathlib import PurePath

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".tif", ".tiff"}
_SAFE_STEM_RE = re.compile(r"[^A-Za-z0-9._-]+")


def sanitise_filename(raw_name: str, max_length: int = 120) -> str:
    """Strip directory components and unsafe characters while keeping a safe extension."""
    # Handle both POSIX and Windows separators regardless of server OS.
    base = PurePath(raw_name.replace("\\", "/")).name.strip()
    base = base.replace("\x00", "")
    if not base:
        return "upload.bin"

    stem = PurePath(base).stem
    suffix = PurePath(base).suffix.lower()
    safe_stem = _SAFE_STEM_RE.sub("_", stem).strip("._-") or "image"
    safe_suffix = re.sub(r"[^a-z0-9.]", "", suffix)[:12]
    max_stem = max(1, max_length - len(safe_suffix))
    return f"{safe_stem[:max_stem]}{safe_suffix}"
