"""API tests for health, URL validation, download job lifecycle/cleanup, and transcription endpoints."""

from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import app


def test_health_and_models() -> None:
    with TestClient(app) as client:
        resp = client.get("/api/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ok"
        assert "cuda_available" in body
        assert "ffmpeg_available" in body
        assert "ytdlp_version" in body
        assert body["active_download_count"] == 0

        models = client.get("/api/models")
        assert models.status_code == 200
        ids = [m["id"] for m in models.json()["models"]]
        assert {"small", "medium", "large-v3-turbo", "large-v3"} == set(ids)


def test_invalid_urls_rejected() -> None:
    with TestClient(app) as client:
        r1 = client.post("/api/youtube/info", json={"url": "https://example.com/video"})
        assert r1.status_code == 400

        r2 = client.post("/api/downloads", json={"url": "https://example.com/video", "mode": "video"})
        assert r2.status_code == 400

        r3 = client.post(
            "/api/downloads",
            json={"url": "https://youtu.be/dQw4w9WgXcQ", "mode": "subtitle"},
        )
        assert r3.status_code == 400

        r4 = client.post(
            "/api/transcribe/youtube",
            json={"url": "https://example.com/video", "mode": "audio"},
        )
        assert r4.status_code == 400


def test_download_lifecycle_and_temp_cleanup() -> None:
    created_paths: list[Path] = []

    def fake_run_download(request, temp_dir: Path, cancel_event, on_progress):
        temp_dir.mkdir(parents=True, exist_ok=True)
        out = temp_dir / "sample.mp4"
        out.write_bytes(b"fake-video-bytes")
        created_paths.append(out)
        on_progress("downloading", 50.0, "10.0 MB/s", "00:02", "Downloading video stream...")
        return out, "Demo Video [1080p].mp4"

    with patch("backend.services.download_jobs.run_download_job", side_effect=fake_run_download):
        with TestClient(app) as client:
            start = client.post(
                "/api/downloads",
                json={
                    "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                    "mode": "video",
                    "quality": 1080,
                    "video_format": "mp4",
                },
            )
            assert start.status_code == 200
            job_id = start.json()["job_id"]

            # Stream SSE until terminal ready event
            events = []
            with client.stream("GET", f"/api/downloads/{job_id}/events") as sse:
                assert sse.status_code == 200
                for line in sse.iter_lines():
                    if line.startswith("data: "):
                        events.append(line)

            assert any('"status":"ready"' in ev for ev in events)

            # Download the ready file and verify immediate cleanup afterwards
            dl = client.get(f"/api/downloads/{job_id}/file")
            assert dl.status_code == 200
            assert dl.content == b"fake-video-bytes"
            assert "Demo Video [1080p].mp4" in dl.headers.get("content-disposition", "")

            assert created_paths and not created_paths[0].exists()


def test_transcription_upload_rejects_unsupported_extension() -> None:
    with TestClient(app) as client:
        resp = client.post(
            "/api/transcribe/upload",
            files={"file": ("notes.txt", b"hello", "text/plain")},
        )
        assert resp.status_code == 400
