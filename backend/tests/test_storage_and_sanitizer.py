"""Tests for filename sanitisation and LocalDiskStorage path security."""

from __future__ import annotations

import pytest

from app.dataset.sanitizer import sanitise_filename
from app.storage.local import LocalDiskStorage, PathSecurityError


def test_sanitise_filename_strips_paths_and_unsafe_chars() -> None:
    assert sanitise_filename("../../etc/passwd") == "passwd"
    assert sanitise_filename("C:\\Users\\demo\\My Photo (1).JPG") == "My_Photo_1.jpg"
    assert sanitise_filename("   \x00bad..name.tif ") == "bad..name.tif"


def test_storage_creates_project_layout(storage: LocalDiskStorage) -> None:
    storage.ensure_project_layout("proj-1")
    for sub in ("inputs/chunks", "inputs/images", "outputs/raw", "logs", "report"):
        assert (storage.root / "proj-1" / sub).is_dir()


def test_storage_blocks_path_traversal(storage: LocalDiskStorage) -> None:
    with pytest.raises(PathSecurityError):
        storage.write_bytes("../escape.txt", b"boom")
    with pytest.raises(PathSecurityError):
        storage.write_bytes("/abs/path.txt", b"boom")
    with pytest.raises(PathSecurityError):
        storage.write_bytes("proj-1/../../escape.txt", b"boom")
