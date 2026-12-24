"""Local disk implementation of StorageBackend with strict path-traversal protection."""

from __future__ import annotations

import os
import shutil
from pathlib import Path, PurePosixPath
from typing import BinaryIO

from app.storage.base import PROJECT_SUBDIRS, StorageBackend


class PathSecurityError(ValueError):
    """Raised when a storage key attempts to escape the storage root."""


class LocalDiskStorage(StorageBackend):
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _safe_path(self, storage_key: str) -> Path:
        normalised = storage_key.replace("\\", "/").strip()
        if not normalised or normalised.startswith("/"):
            raise PathSecurityError(f"Invalid storage key: {storage_key!r}")
        pure = PurePosixPath(normalised)
        if any(part in ("", ".", "..") for part in pure.parts):
            raise PathSecurityError(f"Path traversal blocked in storage key: {storage_key!r}")
        candidate = (self.root / Path(*pure.parts)).resolve()
        try:
            candidate.relative_to(self.root)
        except ValueError as exc:
            raise PathSecurityError(f"Storage key escapes root: {storage_key!r}") from exc
        return candidate

    def ensure_project_layout(self, project_id: str) -> None:
        for rel in PROJECT_SUBDIRS:
            path = self._safe_path(f"{project_id}/{rel}")
            path.mkdir(parents=True, exist_ok=True)

    def write_bytes(self, storage_key: str, data: bytes) -> int:
        path = self._safe_path(storage_key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return len(data)

    def read_bytes(self, storage_key: str) -> bytes:
        return self._safe_path(storage_key).read_bytes()

    def open_read(self, storage_key: str) -> BinaryIO:
        return self._safe_path(storage_key).open("rb")

    def exists(self, storage_key: str) -> bool:
        return self._safe_path(storage_key).is_file()

    def delete(self, storage_key: str) -> None:
        path = self._safe_path(storage_key)
        if path.is_file():
            path.unlink()

    def delete_tree(self, storage_prefix: str) -> None:
        path = self._safe_path(storage_prefix)
        if path.exists():
            shutil.rmtree(path)

    def resolve_local_path(self, storage_key: str) -> Path:
        return self._safe_path(storage_key)

    def directory_size_bytes(self, storage_prefix: str) -> int:
        base = self._safe_path(storage_prefix)
        if not base.exists():
            return 0
        total = 0
        for dirpath, _, filenames in os.walk(base):
            for name in filenames:
                try:
                    total += (Path(dirpath) / name).stat().st_size
                except OSError:
                    continue
        return total


def build_storage(storage_root: Path) -> StorageBackend:
    return LocalDiskStorage(storage_root)
