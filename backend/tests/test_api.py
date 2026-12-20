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


def test_local_file_picker_endpoint() -> None:
    with patch("backend.main.pick_local_media_file", return_value=None):
        with TestClient(app) as client:
            resp = client.post("/api/local/pick")
            assert resp.status_code == 200
            assert resp.json()["cancelled"] is True

    fake_pick = {"path": r"C:\Media\demo.mp4", "name": "demo.mp4", "size": 123456}
    with patch("backend.main.pick_local_media_file", return_value=fake_pick):
        with TestClient(app) as client:
            resp = client.post("/api/local/pick")
            assert resp.status_code == 200
            body = resp.json()
            assert body["cancelled"] is False
            assert body["path"] == fake_pick["path"]
            assert body["name"] == "demo.mp4"
            assert body["size"] == 123456


def test_local_path_transcription_validation_and_zero_copy_streaming(tmp_path: Path) -> None:
    missing = tmp_path / "does_not_exist.mp4"
    bad_ext = tmp_path / "notes.txt"
    bad_ext.write_text("not media", encoding="utf-8")
    media_file = tmp_path / "local_clip.mp4"
    media_file.write_bytes(b"original-media-bytes")

    with TestClient(app) as client:
        r_missing = client.post("/api/transcribe/local-path", json={"path": str(missing)})
        assert r_missing.status_code == 404

        r_bad = client.post("/api/transcribe/local-path", json={"path": str(bad_ext)})
        assert r_bad.status_code == 400

    sample_cue = {
        "index": 1,
        "start": 0.0,
        "end": 1.5,
        "start_tc": "00:00:00,000",
        "end_tc": "00:00:01,500",
        "text": "Hello streamed world",
    }

    def fake_extract(src: Path, dst: Path, cancel_event=None):
        assert src == media_file
        dst.write_bytes(b"RIFF0000WAVE")

    def fake_transcribe(**kwargs):
        assert kwargs.get("device_preference") == "cpu"
        cues_cb = kwargs.get("cues_cb")
        if cues_cb:
            cues_cb([sample_cue])
        return {
            "detected_language": "en",
            "language_probability": 0.99,
            "duration": 1.5,
            "device": "cuda",
            "compute_type": "int8_float16",
            "model": "large-v3-turbo",
            "chinese_script": "simplified",
            "cues": [sample_cue],
            "srt": "1\n00:00:00,000 --> 00:00:01,500\nHello streamed world\n",
        }

    with (
        patch("backend.services.transcription_jobs.extract_audio_wav", side_effect=fake_extract),
        patch("backend.services.transcription_jobs.probe_duration", return_value=1.5),
        patch("backend.services.transcription_jobs.transcriber_engine.transcribe", side_effect=fake_transcribe),
    ):
        with TestClient(app) as client:
            r_bad_dev = client.post(
                "/api/transcribe/local-path",
                json={"path": str(media_file), "device": "tpu"},
            )
            assert r_bad_dev.status_code == 422

            start = client.post(
                "/api/transcribe/local-path",
                json={"path": str(media_file), "device": "cpu"},
            )
            assert start.status_code == 200
            job_id = start.json()["job_id"]

            raw_lines: list[str] = []
            with client.stream("GET", f"/api/transcribe/{job_id}/events") as sse:
                assert sse.status_code == 200
                for line in sse.iter_lines():
                    raw_lines.append(line)

            joined = "\n".join(raw_lines)
            assert "event: cues" in joined
            assert "Hello streamed world" in joined
            assert "event: complete" in joined
            assert '"source_mode": "local"' in joined

    # Zero-copy guarantee: the user's original local media file must NEVER be deleted
    assert media_file.exists()
    assert media_file.read_bytes() == b"original-media-bytes"
