"""Tests for chunked uploads, content validation, EXIF GPS, duplicates, and image limits."""

from __future__ import annotations

import hashlib
import io

from fastapi.testclient import TestClient
from PIL import Image

from tests.conftest import make_jpeg_bytes


def _chunked_upload(client: TestClient, project_id: str, filename: str, data: bytes, chunk_size: int = 1024):
    sha = hashlib.sha256(data).hexdigest()
    init_resp = client.post(
        f"/api/v1/projects/{project_id}/uploads/init",
        json={
            "filename": filename,
            "total_size_bytes": len(data),
            "chunk_size_bytes": chunk_size,
            "expected_sha256": sha,
        },
    )
    assert init_resp.status_code == 201, init_resp.text
    upload_id = init_resp.json()["id"]
    total_chunks = init_resp.json()["total_chunks"]

    for idx in range(total_chunks):
        part = data[idx * chunk_size : (idx + 1) * chunk_size]
        put_resp = client.put(
            f"/api/v1/projects/{project_id}/uploads/{upload_id}/chunks/{idx}",
            content=part,
        )
        assert put_resp.status_code == 200, put_resp.text

    return client.post(f"/api/v1/projects/{project_id}/uploads/{upload_id}/complete")


def test_fake_extension_rejected_by_magic_bytes(client: TestClient) -> None:
    proj = client.post("/api/v1/projects", json={"name": "Fake ext test"}).json()
    resp = _chunked_upload(client, proj["id"], "not_a_photo.jpg", b"%PDF-1.7 fake content")
    assert resp.status_code == 200
    body = resp.json()
    assert body["is_valid"] is False
    assert body["mime_detected"] == "application/pdf"
    assert "renaming another file type" in body["validation_error"].lower()


def test_project_rejects_invalid_or_geographic_crs(client: TestClient) -> None:
    invalid = client.post(
        "/api/v1/projects",
        json={"name": "Invalid CRS", "requested_crs": "not-a-crs"},
    )
    geographic = client.post(
        "/api/v1/projects",
        json={"name": "Geographic CRS", "requested_crs": "EPSG:4326"},
    )
    assert invalid.status_code == 422
    assert geographic.status_code == 422


def test_corrupt_jpeg_rejected(client: TestClient) -> None:
    proj = client.post("/api/v1/projects", json={"name": "Corrupt test"}).json()
    bad_jpeg = b"\xff\xd8\xff\xe0" + b"\x00" * 128
    resp = _chunked_upload(client, proj["id"], "corrupt.jpg", bad_jpeg)
    assert resp.status_code == 200
    body = resp.json()
    assert body["is_valid"] is False
    assert "corrupt" in body["validation_error"].lower()


def test_low_resolution_rejected(client: TestClient) -> None:
    proj = client.post("/api/v1/projects", json={"name": "Low res test"}).json()
    tiny = make_jpeg_bytes(width=320, height=240)
    resp = _chunked_upload(client, proj["id"], "tiny.jpg", tiny)
    assert resp.status_code == 200
    body = resp.json()
    assert body["is_valid"] is False
    assert "too low" in body["validation_error"].lower()


def test_duplicate_detected_and_too_few_images_blocks_job(client: TestClient) -> None:
    proj = client.post("/api/v1/projects", json={"name": "Dup test"}).json()
    img1 = make_jpeg_bytes(color=(10, 20, 30), gps_lat_lon=(33.746, 72.787))
    img2 = make_jpeg_bytes(color=(40, 50, 60), gps_lat_lon=(33.747, 72.788))

    r1 = _chunked_upload(client, proj["id"], "a.jpg", img1)
    r2 = _chunked_upload(client, proj["id"], "a_copy.jpg", img1)
    r3 = _chunked_upload(client, proj["id"], "b.jpg", img2)
    assert r1.json()["is_valid"] is True
    assert r2.json()["is_duplicate"] is True
    assert r2.json()["is_valid"] is False
    assert r3.json()["is_valid"] is True

    val = client.post(f"/api/v1/projects/{proj['id']}/validate").json()
    assert val["valid_images"] == 2
    assert val["duplicate_count"] == 1
    assert val["can_process"] is False
    assert val["detected_epsg"] == "EPSG:32643"  # UTM Zone 43N around Taxila/Islamabad

    job_resp = client.post(f"/api/v1/projects/{proj['id']}/jobs", json={})
    assert job_resp.status_code == 400
    assert "at least 3" in job_resp.json()["detail"].lower()


def test_missing_gps_sets_scale_unknown(client: TestClient) -> None:
    proj = client.post("/api/v1/projects", json={"name": "No GPS test"}).json()
    for i, color in enumerate(((10, 10, 10), (20, 20, 20), (30, 30, 30))):
        r = _chunked_upload(client, proj["id"], f"img_{i}.jpg", make_jpeg_bytes(color=color))
        assert r.json()["is_valid"] is True

    val = client.post(f"/api/v1/projects/{proj['id']}/validate").json()
    assert val["valid_images"] == 3
    assert val["gps_present_count"] == 0
    assert val["can_process"] is True
    assert any(issue["code"] == "scale_unknown" for issue in val["issues_summary"])

    proj_after = client.get(f"/api/v1/projects/{proj['id']}").json()
    assert proj_after["scale_known"] is False
    assert proj_after["resolved_crs"] is None


def test_checksum_mismatch_rejected(client: TestClient) -> None:
    proj = client.post("/api/v1/projects", json={"name": "Checksum test"}).json()
    data = make_jpeg_bytes()
    init_resp = client.post(
        f"/api/v1/projects/{proj['id']}/uploads/init",
        json={
            "filename": "bad_sum.jpg",
            "total_size_bytes": len(data),
            "chunk_size_bytes": len(data),
            "expected_sha256": "0" * 64,
        },
    )
    upload_id = init_resp.json()["id"]
    client.put(f"/api/v1/projects/{proj['id']}/uploads/{upload_id}/chunks/0", content=data)
    complete = client.post(f"/api/v1/projects/{proj['id']}/uploads/{upload_id}/complete")
    assert complete.status_code == 400
    assert "checksum" in complete.json()["detail"].lower()


def test_tiff_upload_is_valid_and_assembled_from_multiple_chunks(client: TestClient) -> None:
    proj = client.post("/api/v1/projects", json={"name": "TIFF upload test"}).json()
    image = Image.new("RGB", (800, 600), color=(30, 80, 120))
    buffer = io.BytesIO()
    image.save(buffer, format="TIFF")
    data = buffer.getvalue()

    resp = _chunked_upload(
        client,
        proj["id"],
        "generated-photo.tiff",
        data,
        chunk_size=256 * 1024,
    )

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["is_valid"] is True
    assert body["mime_detected"] == "image/tiff"
    assert body["width_px"] == 800
    assert body["height_px"] == 600
    assert body["size_bytes"] == len(data)


def test_incomplete_upload_can_resume_the_same_session(client: TestClient) -> None:
    proj = client.post("/api/v1/projects", json={"name": "Resume upload test"}).json()
    data = make_jpeg_bytes(width=1200, height=900)
    chunk_size = 512
    init_resp = client.post(
        f"/api/v1/projects/{proj['id']}/uploads/init",
        json={
            "filename": "resumed.jpg",
            "total_size_bytes": len(data),
            "chunk_size_bytes": chunk_size,
            "expected_sha256": hashlib.sha256(data).hexdigest(),
        },
    )
    assert init_resp.status_code == 201, init_resp.text
    session = init_resp.json()
    upload_id = session["id"]

    first_chunk = client.put(
        f"/api/v1/projects/{proj['id']}/uploads/{upload_id}/chunks/0",
        content=data[:chunk_size],
    )
    assert first_chunk.status_code == 200, first_chunk.text
    assert first_chunk.json()["received_chunks"] == [0]

    incomplete = client.post(f"/api/v1/projects/{proj['id']}/uploads/{upload_id}/complete")
    assert incomplete.status_code == 400
    assert "upload is incomplete" in incomplete.json()["detail"].lower()
    assert "missing chunk(s)" in incomplete.json()["detail"].lower()

    for idx in range(1, session["total_chunks"]):
        start = idx * chunk_size
        resumed = client.put(
            f"/api/v1/projects/{proj['id']}/uploads/{upload_id}/chunks/{idx}",
            content=data[start : start + chunk_size],
        )
        assert resumed.status_code == 200, resumed.text

    complete = client.post(f"/api/v1/projects/{proj['id']}/uploads/{upload_id}/complete")
    assert complete.status_code == 200, complete.text
    assert complete.json()["is_valid"] is True
    assert complete.json()["sha256"] == hashlib.sha256(data).hexdigest()
