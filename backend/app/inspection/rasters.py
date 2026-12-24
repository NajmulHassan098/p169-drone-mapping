"""Real raster & point-cloud inspection helpers (no fake data or placeholder stats)."""

from __future__ import annotations

import json
import math
import shutil
import subprocess
from pathlib import Path
from typing import Any


class InspectionUnavailableError(RuntimeError):
    """Raised when required geospatial tools (GDAL / rasterio / laspy) are not installed."""


def _elevation_color(norm: float) -> tuple[int, int, int]:
    """Simple perceptual blue -> teal -> green -> yellow -> brown terrain ramp (0..1)."""
    t = max(0.0, min(1.0, norm))
    stops = [
        (0.0, (44, 123, 182)),
        (0.25, (102, 194, 165)),
        (0.5, (171, 221, 164)),
        (0.75, (253, 174, 97)),
        (1.0, (166, 97, 26)),
    ]
    for i in range(len(stops) - 1):
        t0, c0 = stops[i]
        t1, c1 = stops[i + 1]
        if t <= t1:
            f = (t - t0) / (t1 - t0) if t1 > t0 else 0.0
            return (
                int(round(c0[0] + (c1[0] - c0[0]) * f)),
                int(round(c0[1] + (c1[1] - c0[1]) * f)),
                int(round(c0[2] + (c1[2] - c0[2]) * f)),
            )
    return stops[-1][1]


def get_raster_info(path: Path, *, output_type: str) -> dict[str, Any]:
    """Inspect a real GeoTIFF via gdalinfo -json."""
    if not shutil.which("gdalinfo"):
        raise InspectionUnavailableError(
            "GDAL (gdalinfo) is not installed on this machine, so raster bounds and elevation "
            "statistics cannot be computed here. Run inside Docker Compose or install GDAL."
        )
    proc = subprocess.run(
        ["gdalinfo", "-json", "-stats", str(path)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"gdalinfo failed: {proc.stderr.strip()[:500]}")

    info = json.loads(proc.stdout)
    wgs84 = info.get("wgs84Extent")
    bands = info.get("bands") or []
    min_val = None
    max_val = None
    if bands and isinstance(bands[0], dict):
        min_val = bands[0].get("minimum")
        max_val = bands[0].get("maximum")

    legend: list[dict[str, Any]] = []
    if output_type in ("dsm", "dtm") and isinstance(min_val, (int, float)) and isinstance(max_val, (int, float)):
        for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
            r, g, b = _elevation_color(frac)
            val = min_val + (max_val - min_val) * frac
            legend.append({"value": round(float(val), 2), "color": f"rgb({r},{g},{b})"})

    return {
        "driver": info.get("driverShortName"),
        "size": info.get("size"),
        "crs_wkt": (info.get("coordinateSystem") or {}).get("wkt"),
        "wgs84_extent": wgs84,
        "min_value": min_val,
        "max_value": max_val,
        "legend_stops": legend,
    }


def _tile_bounds_mercator(z: int, x: int, y: int) -> tuple[float, float, float, float]:
    """Return Web Mercator (EPSG:3857) bounds (left, bottom, right, top) for XYZ tile."""
    origin_shift = 20037508.342789244
    n = 2**z
    tile_span = (2 * origin_shift) / n
    left = -origin_shift + x * tile_span
    right = left + tile_span
    top = origin_shift - y * tile_span
    bottom = top - tile_span
    return left, bottom, right, top


def render_raster_tile_png(
    path: Path,
    *,
    output_type: str,
    z: int,
    x: int,
    y: int,
    tile_size: int = 256,
) -> bytes:
    """Render a real 256x256 PNG XYZ tile from a GeoTIFF using rasterio."""
    try:
        import io

        import numpy as np
        import rasterio
        from PIL import Image
        from rasterio.enums import Resampling
        from rasterio.vrt import WarpedVRT
    except ImportError as exc:
        raise InspectionUnavailableError(
            "rasterio/numpy are not installed on this machine, so raster map tiles cannot be "
            "rendered here. Use the Docker image or install geospatial extras."
        ) from exc

    left, bottom, right, top = _tile_bounds_mercator(z, x, y)
    transform = rasterio.transform.from_bounds(left, bottom, right, top, tile_size, tile_size)

    with rasterio.open(path) as src:
        with WarpedVRT(src, crs="EPSG:3857", resampling=Resampling.bilinear) as vrt:
            win = rasterio.windows.from_bounds(left, bottom, right, top, transform=vrt.transform)
            if output_type == "orthomosaic" and vrt.count >= 3:
                data = vrt.read(
                    [1, 2, 3],
                    window=win,
                    out_shape=(3, tile_size, tile_size),
                    boundless=True,
                    fill_value=0,
                )
                mask = vrt.read_masks(
                    1,
                    window=win,
                    out_shape=(tile_size, tile_size),
                    boundless=True,
                    fill_value=0,
                )
                rgba = np.zeros((tile_size, tile_size, 4), dtype=np.uint8)
                rgba[..., 0] = np.clip(data[0], 0, 255).astype(np.uint8)
                rgba[..., 1] = np.clip(data[1], 0, 255).astype(np.uint8)
                rgba[..., 2] = np.clip(data[2], 0, 255).astype(np.uint8)
                rgba[..., 3] = np.where(mask > 0, 255, 0).astype(np.uint8)
            else:
                band = vrt.read(
                    1,
                    window=win,
                    out_shape=(tile_size, tile_size),
                    boundless=True,
                    fill_value=math.nan,
                ).astype(np.float64)
                nodata = vrt.nodata
                valid = np.isfinite(band)
                if nodata is not None and math.isfinite(nodata):
                    valid &= band != nodata
                rgba = np.zeros((tile_size, tile_size, 4), dtype=np.uint8)
                if np.any(valid):
                    vmin = float(np.nanpercentile(band[valid], 2))
                    vmax = float(np.nanpercentile(band[valid], 98))
                    span = vmax - vmin if vmax > vmin else 1.0
                    ys, xs = np.where(valid)
                    for r_idx, c_idx in zip(ys.tolist(), xs.tolist()):
                        r, g, b = _elevation_color((float(band[r_idx, c_idx]) - vmin) / span)
                        rgba[r_idx, c_idx] = (r, g, b, 220)

    out_buf = io.BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(out_buf, format="PNG")
    return out_buf.getvalue()


def sample_point_cloud(path: Path, *, max_points: int = 20000) -> dict[str, Any]:
    """Read a real decimated sample from a LAS/LAZ file using laspy."""
    try:
        import laspy
        import numpy as np
    except ImportError as exc:
        raise InspectionUnavailableError(
            "laspy is not installed on this machine, so browser 3D point cloud preview is "
            "unavailable here. Download the LAZ/LAS file or run inside Docker."
        ) from exc

    las = laspy.read(str(path))
    total = len(las.points)
    if total == 0:
        return {"total_points": 0, "sampled_points": 0, "positions": [], "colors": [], "bounds": None}

    step = max(1, math.ceil(total / max(100, min(max_points, 100000))))
    xs = np.asarray(las.x[::step], dtype=np.float64)
    ys = np.asarray(las.y[::step], dtype=np.float64)
    zs = np.asarray(las.z[::step], dtype=np.float64)

    cx = float(np.mean(xs))
    cy = float(np.mean(ys))
    cz = float(np.mean(zs))
    positions = np.column_stack((xs - cx, zs - cz, -(ys - cy))).astype(np.float32).ravel().tolist()

    has_rgb = hasattr(las, "red") and hasattr(las, "green") and hasattr(las, "blue")
    if has_rgb:
        r = np.asarray(las.red[::step], dtype=np.float32)
        g = np.asarray(las.green[::step], dtype=np.float32)
        b = np.asarray(las.blue[::step], dtype=np.float32)
        scale = 65535.0 if max(float(r.max()), float(g.max()), float(b.max())) > 255.0 else 255.0
        colors = np.column_stack((r / scale, g / scale, b / scale)).ravel().tolist()
    else:
        zmin = float(zs.min())
        zspan = float(zs.max()) - zmin if float(zs.max()) > zmin else 1.0
        rgb_list: list[float] = []
        for zval in zs.tolist():
            rr, gg, bb = _elevation_color((zval - zmin) / zspan)
            rgb_list.extend([rr / 255.0, gg / 255.0, bb / 255.0])
        colors = rgb_list

    return {
        "total_points": int(total),
        "sampled_points": int(len(xs)),
        "center": {"x": cx, "y": cy, "z": cz},
        "bounds": {
            "min_z": float(zs.min()),
            "max_z": float(zs.max()),
        },
        "positions": positions,
        "colors": colors,
    }
