"""Swappable ReconstructionEngine adapter interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class EngineError(RuntimeError):
    """Raised when the reconstruction engine is unreachable or fails a task."""


@dataclass
class EngineTaskStatus:
    state: str  # queued | running | complete | failed | cancelled | unknown
    progress_pct: int = 0
    error_message: str | None = None
    images_count: int | None = None
    processing_time_ms: int | None = None
    raw: dict[str, Any] = field(default_factory=dict)


class ReconstructionEngine(ABC):
    """Single adapter interface so NodeODM can later be swapped or pointed remotely."""

    engine_name: str = "abstract"

    @abstractmethod
    def health_check(self) -> dict[str, Any]:
        """Check engine reachability and return version/queue metadata."""

    @abstractmethod
    def get_options(self) -> list[dict[str, Any]]:
        """Return live option definitions reported by the running engine."""

    @abstractmethod
    def create_task(self, image_paths: list[Path], options: dict[str, Any]) -> str:
        """Upload images and start processing; return the engine's task ID."""

    @abstractmethod
    def get_status(self, engine_task_id: str) -> EngineTaskStatus:
        """Fetch current status/progress for a task."""

    @abstractmethod
    def get_logs(self, engine_task_id: str, line_offset: int = 0) -> list[str]:
        """Fetch console log lines starting at line_offset."""

    @abstractmethod
    def cancel_task(self, engine_task_id: str) -> bool:
        """Request cancellation of a running/queued task."""

    @abstractmethod
    def download_assets(self, engine_task_id: str, dest_dir: Path) -> list[Path]:
        """Download completed task outputs into dest_dir and return local file paths."""
