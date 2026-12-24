#!/usr/bin/env python3
"""
Phase 1 baseline runner for P169.

Connects to a running NodeODM instance via PyODM, verifies option names directly
against the live node (never hardcoded from memory), runs the approved dataset
twice (by default), downloads all output assets, measures runtime/disk/RAM
(where accessible), and optionally inspects outputs with GDAL/PDAL.

Status: Not yet executed on real hardware. Run this on a host with Docker and
at least 16 GB RAM (8 GB bare minimum for brighton_beach only).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pyodm import Node
from pyodm.exceptions import NodeConnectionError, NodeResponseError, TaskFailedError

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".tif", ".tiff"}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def find_images(images_dir: Path) -> list[Path]:
    if not images_dir.is_dir():
        raise FileNotFoundError(f"Images directory not found: {images_dir}")
    images = sorted(
        p for p in images_dir.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
    )
    if not images:
        raise ValueError(f"No JPG/TIFF images found in {images_dir}")
    return images


def dir_size_bytes(path: Path) -> int:
    total = 0
    for root, _, files in os.walk(path):
        for name in files:
            fp = Path(root) / name
            try:
                total += fp.stat().st_size
            except OSError:
                pass
    return total


def parse_memory_to_mb(mem_str: str) -> float | None:
    """Parse docker stats memory token such as '1.42GiB' or '512MiB' to MB."""
    s = mem_str.strip()
    units = [
        ("GiB", 1024.0),
        ("MiB", 1.0),
        ("KiB", 1.0 / 1024.0),
        ("GB", 1000.0),
        ("MB", 1.0),
        ("KB", 1.0 / 1000.0),
        ("B", 1.0 / (1024.0 * 1024.0)),
    ]
    for suffix, mult in units:
        if s.endswith(suffix):
            try:
                return float(s[: -len(suffix)].strip()) * mult
            except ValueError:
                return None
    return None


class DockerRamSampler:
    """Polls `docker stats` in the background to measure peak container RAM."""

    def __init__(self, container_name: str, interval_s: float = 2.0) -> None:
        self.container_name = container_name
        self.interval_s = interval_s
        self.peak_mb: float | None = None
        self.samples: int = 0
        self.errors: list[str] = []
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if not self.container_name or not shutil.which("docker"):
            self.errors.append("docker CLI not available or --docker-container not set")
            return
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5.0)

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                out = subprocess.check_output(
                    [
                        "docker",
                        "stats",
                        "--no-stream",
                        "--format",
                        "{{.MemUsage}}",
                        self.container_name,
                    ],
                    text=True,
                    stderr=subprocess.STDOUT,
                    timeout=10,
                ).strip()
                if out:
                    used = out.split("/", 1)[0].strip()
                    mb = parse_memory_to_mb(used)
                    if mb is not None:
                        self.samples += 1
                        if self.peak_mb is None or mb > self.peak_mb:
                            self.peak_mb = mb
            except Exception as exc:  # noqa: BLE001
                if len(self.errors) < 5:
                    self.errors.append(str(exc))
            self._stop.wait(self.interval_s)


def run_cli_check(cmd: list[str]) -> dict[str, Any]:
    if not shutil.which(cmd[0]):
        return {"available": False, "command": " ".join(cmd), "output": None}
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        return {
            "available": True,
            "command": " ".join(cmd),
            "returncode": proc.returncode,
            "output": proc.stdout[:20000],
            "stderr": proc.stderr[:4000],
        }
    except Exception as exc:  # noqa: BLE001
        return {"available": True, "command": " ".join(cmd), "error": str(exc)}


def serialize_node_option(opt: Any) -> dict[str, Any]:
    """Convert a PyODM NodeOption object (or dict) into a JSON-serialisable dict."""
    if isinstance(opt, dict):
        return opt
    return {
        "name": getattr(opt, "name", None),
        "type": getattr(opt, "type", None),
        "value": getattr(opt, "value", None),
        "domain": getattr(opt, "domain", None),
        "help": getattr(opt, "help", None),
    }


def verify_and_build_options(
    node_options: list[dict[str, Any]], requested: dict[str, Any]
) -> dict[str, Any]:
    """Check requested option names directly against NodeODM's live /options list."""
    available_names = {opt.get("name") for opt in node_options if isinstance(opt, dict)}
    verified: dict[str, Any] = {}
    missing: list[str] = []
    for key, val in requested.items():
        if key in available_names:
            verified[key] = val
        else:
            missing.append(key)
    if missing:
        raise ValueError(
            "These option names were not reported by the running NodeODM /options endpoint: "
            f"{missing}. Check live options JSON saved in the run directory."
        )
    return verified


def inspect_outputs(output_dir: Path) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    for path in sorted(output_dir.rglob("*")):
        if not path.is_file():
            continue
        suffix = path.suffix.lower()
        if suffix in {".tif", ".tiff"}:
            checks.append(
                {
                    "file": str(path.relative_to(output_dir)),
                    "tool": "gdalinfo",
                    "result": run_cli_check(["gdalinfo", "-json", str(path)]),
                }
            )
        elif suffix in {".laz", ".las"}:
            checks.append(
                {
                    "file": str(path.relative_to(output_dir)),
                    "tool": "pdal info --summary",
                    "result": run_cli_check(["pdal", "info", "--summary", str(path)]),
                }
            )
    return checks


def run_once(
    node: Node,
    images: list[Path],
    options: dict[str, Any],
    run_dir: Path,
    run_index: int,
    docker_container: str,
) -> dict[str, Any]:
    run_dir.mkdir(parents=True, exist_ok=True)
    assets_dir = run_dir / "assets"
    log_path = run_dir / "nodeodm_console.log"

    record: dict[str, Any] = {
        "run_index": run_index,
        "started_at": utc_now_iso(),
        "ended_at": None,
        "runtime_seconds": None,
        "input_image_count": len(images),
        "input_bytes": sum(p.stat().st_size for p in images),
        "options": options,
        "status": "starting",
        "task_uuid": None,
        "task_info": None,
        "peak_ram_mb": None,
        "ram_samples": 0,
        "ram_errors": [],
        "output_disk_bytes": None,
        "output_files": [],
        "inspection": [],
        "error": None,
    }

    sampler = DockerRamSampler(docker_container)
    t0 = time.monotonic()
    sampler.start()
    try:
        print(f"[Run {run_index}] Submitting {len(images)} images to NodeODM...")
        task = node.create_task([str(p) for p in images], options=options)
        record["task_uuid"] = task.uuid
        print(f"[Run {run_index}] Task UUID: {task.uuid}")

        def on_info(info: Any) -> None:
            print(f"[Run {run_index}] Progress: {info.progress:.1f}% | Status: {info.status}")

        task.wait_for_completion(status_callback=on_info)
        info = task.info()
        record["status"] = "complete"
        record["task_info"] = {
            "status": str(info.status),
            "progress": info.progress,
            "processing_time_ms": getattr(info, "processing_time", None),
            "images_count": getattr(info, "images_count", None),
            "date_created": str(getattr(info, "date_created", "")),
        }

        try:
            lines = task.output()
            log_path.write_text("\n".join(str(line) for line in lines), encoding="utf-8")
        except Exception as exc:  # noqa: BLE001
            record["log_error"] = str(exc)

        print(f"[Run {run_index}] Downloading assets to {assets_dir}...")
        assets_dir.mkdir(parents=True, exist_ok=True)
        task.download_assets(str(assets_dir))

        files_list = []
        for fp in sorted(assets_dir.rglob("*")):
            if fp.is_file():
                files_list.append(
                    {
                        "path": str(fp.relative_to(assets_dir)),
                        "size_bytes": fp.stat().st_size,
                    }
                )
        record["output_files"] = files_list
        record["output_disk_bytes"] = dir_size_bytes(assets_dir)
        record["inspection"] = inspect_outputs(assets_dir)

    except (TaskFailedError, NodeConnectionError, NodeResponseError, Exception) as exc:  # noqa: BLE001
        record["status"] = "failed"
        record["error"] = f"{type(exc).__name__}: {exc}"
        print(f"[Run {run_index}] FAILED: {record['error']}", file=sys.stderr)
    finally:
        sampler.stop()
        record["runtime_seconds"] = round(time.monotonic() - t0, 2)
        record["ended_at"] = utc_now_iso()
        record["peak_ram_mb"] = round(sampler.peak_mb, 2) if sampler.peak_mb is not None else None
        record["ram_samples"] = sampler.samples
        record["ram_errors"] = sampler.errors

    (run_dir / "summary.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    return record


def compare_runs(runs: list[dict[str, Any]]) -> dict[str, Any]:
    if len(runs) < 2:
        return {"note": "Fewer than 2 runs executed; no comparison computed."}
    a, b = runs[0], runs[1]
    files_a = {f["path"]: f["size_bytes"] for f in a.get("output_files", [])}
    files_b = {f["path"]: f["size_bytes"] for f in b.get("output_files", [])}
    only_a = sorted(set(files_a) - set(files_b))
    only_b = sorted(set(files_b) - set(files_a))
    size_diffs = {
        k: {"run_1_bytes": files_a[k], "run_2_bytes": files_b[k], "delta_bytes": files_b[k] - files_a[k]}
        for k in sorted(set(files_a) & set(files_b))
        if files_a[k] != files_b[k]
    }
    return {
        "runtime_delta_s": (
            round(b["runtime_seconds"] - a["runtime_seconds"], 2)
            if a.get("runtime_seconds") is not None and b.get("runtime_seconds") is not None
            else None
        ),
        "peak_ram_delta_mb": (
            round(b["peak_ram_mb"] - a["peak_ram_mb"], 2)
            if a.get("peak_ram_mb") is not None and b.get("peak_ram_mb") is not None
            else None
        ),
        "only_in_run_1": only_a,
        "only_in_run_2": only_b,
        "size_differences": size_diffs,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="P169 Phase 1 NodeODM/PyODM baseline runner")
    parser.add_argument("--images-dir", type=Path, required=True, help="Folder of JPG/TIFF images")
    parser.add_argument("--out-dir", type=Path, default=Path("phase1_results"), help="Output directory")
    parser.add_argument("--host", default="localhost", help="NodeODM hostname")
    parser.add_argument("--port", type=int, default=3000, help="NodeODM port")
    parser.add_argument("--token", default="", help="Optional NodeODM auth token")
    parser.add_argument("--runs", type=int, default=2, help="Number of repeated runs (default: 2)")
    parser.add_argument(
        "--docker-container",
        default="",
        help="Optional local Docker container name (e.g. nodeodm) to sample peak RAM via docker stats",
    )
    parser.add_argument(
        "--options-json",
        default='{"dsm": true, "dtm": true, "pc-classify": true, "pc-las": true}',
        help="JSON dict of ODM options (verified against live /options endpoint before running)",
    )
    parser.add_argument(
        "--list-options-only",
        action="store_true",
        help="Query and save NodeODM /info and /options without running processing",
    )
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    node = Node(args.host, args.port, token=args.token, timeout=60)

    node_info = node.info()
    raw_options = node.options()
    live_options = [serialize_node_option(opt) for opt in raw_options]
    (args.out_dir / "nodeodm_info.json").write_text(
        json.dumps(
            {
                "version": getattr(node_info, "version", None),
                "task_queue_count": getattr(node_info, "task_queue_count", None),
                "max_parallel_tasks": getattr(node_info, "max_parallel_tasks", None),
                "engine_version": getattr(node_info, "engine_version", None),
                "engine": getattr(node_info, "engine", None),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    (args.out_dir / "nodeodm_live_options.json").write_text(
        json.dumps(live_options, indent=2), encoding="utf-8"
    )
    print(f"Connected to NodeODM {getattr(node_info, 'version', '?')} (saved live /options).")

    if args.list_options_only:
        return 0

    images = find_images(args.images_dir)
    requested_options = json.loads(args.options_json)
    verified_options = verify_and_build_options(live_options, requested_options)

    runs: list[dict[str, Any]] = []
    for idx in range(1, args.runs + 1):
        run_dir = args.out_dir / f"run_{idx}"
        runs.append(run_once(node, images, verified_options, run_dir, idx, args.docker_container))

    comparison = compare_runs(runs)
    combined = {
        "generated_at": utc_now_iso(),
        "host": args.host,
        "port": args.port,
        "images_dir": str(args.images_dir),
        "runs": runs,
        "comparison": comparison,
    }
    (args.out_dir / "baseline_combined.json").write_text(json.dumps(combined, indent=2), encoding="utf-8")
    print(f"Done. Combined report saved to {args.out_dir / 'baseline_combined.json'}")
    return 0 if all(r["status"] == "complete" for r in runs) else 1


if __name__ == "__main__":
    raise SystemExit(main())
