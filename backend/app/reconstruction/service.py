"""Helpers to map requested outputs to verified engine options and catalogue outputs."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.db.models import Job, Output, Project

# Logical output types requested by users -> candidate NodeODM option keys.
# Verified strictly against live /options before sending to NodeODM.
DEFAULT_OPTIONS_BY_OUTPUT: dict[str, dict[str, Any]] = {
    "orthomosaic": {},  # Produced by default in ODM when georeferenced
    "dsm": {"dsm": True},
    "dtm": {"dtm": True, "pc-classify": True},
    "pointcloud": {"pc-las": True},
    "mesh": {},  # Produced by default unless skip-3dmodel is set
}

# Candidate relative paths to inspect after downloading NodeODM assets.
# Always verified against the real downloaded folder tree (never assumed blindly).
OUTPUT_PATTERNS: dict[str, list[tuple[str, str]]] = {
    "orthomosaic": [("odm_orthophoto/odm_orthophoto.tif", "tif")],
    "dsm": [("odm_dem/dsm.tif", "tif")],
    "dtm": [("odm_dem/dtm.tif", "tif")],
    "pointcloud": [
        ("odm_georeferencing/odm_georeferenced_model.laz", "laz"),
        ("odm_georeferencing/odm_georeferenced_model.las", "las"),
    ],
    "mesh": [
        ("odm_texturing/odm_textured_model_geo.obj", "obj"),
        ("odm_texturing/odm_textured_model.obj", "obj"),
        ("odm_texturing/odm_textured_model_geo.glb", "glb"),
    ],
}


def build_verified_options(
    live_options: list[dict[str, Any]],
    requested_outputs: list[str],
    extra_options: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build an option dictionary containing only keys reported by live NodeODM /options."""
    available_names = {o.get("name") for o in live_options if isinstance(o, dict) and o.get("name")}
    merged: dict[str, Any] = {}
    for out_type in requested_outputs:
        merged.update(DEFAULT_OPTIONS_BY_OUTPUT.get(out_type, {}))
    if extra_options:
        merged.update(extra_options)

    unknown = sorted(k for k in merged if k not in available_names)
    if unknown:
        raise ValueError(
            f"Unsupported engine option(s) not reported by running NodeODM instance: {unknown}"
        )
    return merged


def catalogue_downloaded_outputs(
    project: Project,
    job: Job,
    raw_dir: Path,
    storage_prefix: str,
) -> list[Output]:
    """Inspect real downloaded files and record available (or honestly unavailable) Output rows."""
    results: list[Output] = []
    for out_type in job.requested_outputs:
        found_path: Path | None = None
        found_fmt: str = "bin"
        for rel_path, fmt in OUTPUT_PATTERNS.get(out_type, []):
            candidate = raw_dir / rel_path
            if candidate.is_file():
                found_path = candidate
                found_fmt = fmt
                break

        if found_path is not None:
            rel = found_path.relative_to(raw_dir).as_posix()
            results.append(
                Output(
                    project_id=project.id,
                    job_id=job.id,
                    output_type=out_type,
                    format=found_fmt,
                    storage_key=f"{storage_prefix}/{rel}",
                    size_bytes=found_path.stat().st_size,
                    crs=project.resolved_crs,
                    metadata_json={"source_rel_path": rel},
                    available=True,
                    unavailable_reason=None,
                )
            )
        else:
            reason = f"'{out_type}' was not produced by the engine for this dataset."
            if not project.scale_known and out_type in ("orthomosaic", "dsm", "dtm"):
                reason = (
                    f"'{out_type}' could not be produced because the images lack sufficient GPS/GCP "
                    "coordinates for georeferencing."
                )
            results.append(
                Output(
                    project_id=project.id,
                    job_id=job.id,
                    output_type=out_type,
                    format="none",
                    storage_key=None,
                    size_bytes=None,
                    crs=None,
                    metadata_json={},
                    available=False,
                    unavailable_reason=reason,
                )
            )
    return results
