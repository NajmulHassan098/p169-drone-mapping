"""Abstract storage interface so local disk can later be swapped for S3/GCS/MinIO."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import BinaryIO


PROJECT_SUBDIRS = (
    "inputs/chunks",
    "inputs/images",
    "outputs/raw",
    "outputs/cog",
    "outputs/pointcloud",
    "outputs/contours",
    "logs",
    "report",
)


class StorageBackend(ABC):
    """All file access in the platform goes through this interface."""

    @abstractmethod
    def ensure_project_layout(self, project_id: str) -> None:
        """Create inputs/, outputs/, logs/, report/ subfolders for a project."""

    @abstractmethod
    def write_bytes(self, storage_key: str, data: bytes) -> int:
        """Persist raw bytes at storage_key and return byte count written."""

    @abstractmethod
    def read_bytes(self, storage_key: str) -> bytes:
        """Read all bytes stored at storage_key."""

    @abstractmethod
    def open_read(self, storage_key: str) -> BinaryIO:
        """Open a binary read stream for download or inspection."""

    @abstractmethod
    def exists(self, storage_key: str) -> bool:
        """Return True if storage_key exists."""

    @abstractmethod
    def delete(self, storage_key: str) -> None:
        """Delete a single file if present."""

    @abstractmethod
    def delete_tree(self, storage_prefix: str) -> None:
        """Delete a directory tree (e.g. temp chunks or deleted project)."""

    @abstractmethod
    def resolve_local_path(self, storage_key: str) -> Path:
        """Return a safe local filesystem path for tools like PyODM/GDAL/PDAL."""

    @abstractmethod
    def directory_size_bytes(self, storage_prefix: str) -> int:
        """Return total bytes stored under storage_prefix."""
