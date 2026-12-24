"""NodeODM implementation of ReconstructionEngine using PyODM (Option C ready)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pyodm import Node
from pyodm.exceptions import NodeConnectionError, NodeResponseError, TaskFailedError
from pyodm.types import TaskStatus

from app.config import settings
from app.reconstruction.base import EngineError, EngineTaskStatus, ReconstructionEngine


_STATUS_MAP = {
    TaskStatus.QUEUED: "queued",
    TaskStatus.RUNNING: "running",
    TaskStatus.COMPLETED: "complete",
    TaskStatus.FAILED: "failed",
    TaskStatus.CANCELED: "cancelled",
}


def _serialize_option(opt: Any) -> dict[str, Any]:
    if isinstance(opt, dict):
        return opt
    return {
        "name": getattr(opt, "name", None),
        "type": getattr(opt, "type", None),
        "value": getattr(opt, "value", None),
        "domain": getattr(opt, "domain", None),
        "help": getattr(opt, "help", None),
    }


class NodeODMEngine(ReconstructionEngine):
    """Connects to local or remote NodeODM via HTTP using PyODM."""

    engine_name = "nodeodm"

    def __init__(
        self,
        host: str | None = None,
        port: int | None = None,
        token: str | None = None,
        timeout: int | None = None,
    ) -> None:
        self.host = host or settings.nodeodm_host
        self.port = port or settings.nodeodm_port
        self.token = token if token is not None else settings.nodeodm_token
        self.timeout = timeout or settings.nodeodm_timeout_seconds
        self._node = Node(self.host, self.port, token=self.token, timeout=self.timeout)

    def health_check(self) -> dict[str, Any]:
        try:
            info = self._node.info()
            return {
                "reachable": True,
                "engine": self.engine_name,
                "host": self.host,
                "port": self.port,
                "version": getattr(info, "version", None),
                "engine_version": getattr(info, "engine_version", None),
                "task_queue_count": getattr(info, "task_queue_count", None),
                "max_parallel_tasks": getattr(info, "max_parallel_tasks", None),
            }
        except (NodeConnectionError, NodeResponseError, OSError) as exc:
            return {
                "reachable": False,
                "engine": self.engine_name,
                "host": self.host,
                "port": self.port,
                "error": f"Cannot reach NodeODM at {self.host}:{self.port}: {exc}",
            }

    def get_options(self) -> list[dict[str, Any]]:
        try:
            return [_serialize_option(o) for o in self._node.options()]
        except (NodeConnectionError, NodeResponseError, OSError) as exc:
            raise EngineError(f"Failed to query NodeODM /options: {exc}") from exc

    def create_task(self, image_paths: list[Path], options: dict[str, Any]) -> str:
        try:
            task = self._node.create_task([str(p) for p in image_paths], options=options)
            return str(task.uuid)
        except (NodeConnectionError, NodeResponseError, OSError) as exc:
            raise EngineError(f"Failed to create NodeODM task: {exc}") from exc

    def get_status(self, engine_task_id: str) -> EngineTaskStatus:
        try:
            task = self._node.get_task(engine_task_id)
            info = task.info()
            raw_status = getattr(info, "status", None)
            mapped = _STATUS_MAP.get(raw_status, "unknown")
            progress = int(round(float(getattr(info, "progress", 0) or 0)))
            progress = max(0, min(100, progress))
            return EngineTaskStatus(
                state=mapped,
                progress_pct=progress,
                error_message=getattr(info, "last_error", None) or None,
                images_count=getattr(info, "images_count", None),
                processing_time_ms=getattr(info, "processing_time", None),
                raw={"status": str(raw_status)},
            )
        except (NodeConnectionError, NodeResponseError, TaskFailedError, OSError) as exc:
            raise EngineError(f"Failed to query NodeODM task {engine_task_id}: {exc}") from exc

    def get_logs(self, engine_task_id: str, line_offset: int = 0) -> list[str]:
        try:
            task = self._node.get_task(engine_task_id)
            lines = task.output(line=line_offset)
            return [str(line) for line in (lines or [])]
        except (NodeConnectionError, NodeResponseError, OSError) as exc:
            raise EngineError(f"Failed to fetch logs for task {engine_task_id}: {exc}") from exc

    def cancel_task(self, engine_task_id: str) -> bool:
        try:
            task = self._node.get_task(engine_task_id)
            return bool(task.cancel())
        except (NodeConnectionError, NodeResponseError, OSError) as exc:
            raise EngineError(f"Failed to cancel NodeODM task {engine_task_id}: {exc}") from exc

    def download_assets(self, engine_task_id: str, dest_dir: Path) -> list[Path]:
        try:
            dest_dir.mkdir(parents=True, exist_ok=True)
            task = self._node.get_task(engine_task_id)
            task.download_assets(str(dest_dir))
            return sorted(p for p in dest_dir.rglob("*") if p.is_file())
        except (NodeConnectionError, NodeResponseError, OSError) as exc:
            raise EngineError(f"Failed to download assets for task {engine_task_id}: {exc}") from exc


def build_engine() -> ReconstructionEngine:
    return NodeODMEngine()
