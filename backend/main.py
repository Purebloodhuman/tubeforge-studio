"""FastAPI entry point for TubeForge Studio (unified YouTube downloader + GPU Whisper SRT studio)."""

from __future__ import annotations

import asyncio
import json
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncGenerator, Optional

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.background import BackgroundTask

from .config import (
    ALLOWED_MEDIA_EXTENSIONS,
    CLEANUP_INTERVAL_SECONDS,
    FRONTEND_DIST_DIR,
    MAX_UPLOAD_BYTES,
    MODEL_PRESETS,
    TEMP_TRANSCRIBE_DIR,
    register_bundled_ffmpeg,
)
from .schemas import (
    DownloadRequest,
    HealthResponse,
    JobCreateResponse,
    LocalFilePickResponse,
    TranscribeLocalPathRequest,
    TranscribeYouTubeRequest,
    YouTubeInfoRequest,
    YouTubeInfoResponse,
)
from .services.download_jobs import download_job_manager
from .services.file_picker import FilePickerError, pick_local_media_file
from .services.gpu_env import configure_cuda_dlls, get_system_capabilities
from .services.transcriber import transcriber_engine
from .services.transcription_jobs import transcription_job_manager
from .services.validator import InvalidURLError, normalize_youtube_url
from .services.youtube import ExtractionError, fetch_youtube_info
from .utils.filenames import build_content_disposition


async def _periodic_cleanup() -> None:
    while True:
        await asyncio.sleep(CLEANUP_INTERVAL_SECONDS)
        download_job_manager.cleanup_stale_jobs()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    register_bundled_ffmpeg()
    configure_cuda_dlls()
    download_job_manager.startup(asyncio.get_running_loop())
    download_job_manager.purge_all_temp_files()
    transcription_job_manager.startup()
    transcription_job_manager.cleanup_stale_temp()
    transcriber_engine.preload_default_model_if_cached("large-v3-turbo")
    sweeper = asyncio.create_task(_periodic_cleanup())
    try:
        yield
    finally:
        sweeper.cancel()
        try:
            await sweeper
        except asyncio.CancelledError:
            pass
        download_job_manager.shutdown()
        transcription_job_manager.shutdown()


app = FastAPI(
    title="TubeForge Studio",
    description="Unified local YouTube media downloader & GPU-accelerated Whisper SRT studio",
    version="0.4.1",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    caps = await asyncio.to_thread(get_system_capabilities)
    return HealthResponse(
        status="ok",
        gpu_name=caps["gpu_name"],
        vram_total_mb=caps["vram_total_mb"],
        cuda_available=caps["cuda_available"],
        cuda_device_count=caps["cuda_device_count"],
        ffmpeg_available=caps["ffmpeg_available"],
        ffmpeg_path=caps["ffmpeg_path"],
        ytdlp_version=caps["ytdlp_version"],
        loaded_model=transcriber_engine.loaded_model_name,
        active_transcription_job_id=transcription_job_manager.active_job_id,
        active_download_count=download_job_manager.active_count,
    )


@app.get("/api/models")
async def list_models():
    return {"models": list(MODEL_PRESETS.values())}


@app.post("/api/youtube/info", response_model=YouTubeInfoResponse)
async def youtube_info(req: YouTubeInfoRequest) -> YouTubeInfoResponse:
    try:
        return await asyncio.to_thread(fetch_youtube_info, req.url.strip(), req.force_refresh)
    except InvalidURLError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ExtractionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Unexpected error inspecting video: {exc}") from exc


# ---------------------------------------------------------------------------
# Media & Quick-Subtitle Download Routes (independent ThreadPoolExecutor)
# ---------------------------------------------------------------------------


@app.post("/api/downloads", response_model=JobCreateResponse)
async def start_download(payload: DownloadRequest) -> JobCreateResponse:
    try:
        normalize_youtube_url(payload.url)
    except InvalidURLError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if payload.mode == "subtitle" and not (payload.subtitle_lang or "").strip():
        raise HTTPException(status_code=400, detail="Please select a subtitle language.")

    job = download_job_manager.create_job(payload)
    return JobCreateResponse(job_id=job.job_id)


@app.get("/api/downloads/{job_id}/events")
async def stream_download_progress(job_id: str, request: Request) -> StreamingResponse:
    job = download_job_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Download job not found.")

    queue = download_job_manager.subscribe(job)

    async def event_generator() -> AsyncGenerator[str, None]:
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15.0)
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
                    continue

                yield f"data: {event.model_dump_json()}\n\n"
                if event.status in ("ready", "cancelled", "error"):
                    break
        finally:
            download_job_manager.unsubscribe(job, queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/api/downloads/{job_id}/file")
async def download_file(job_id: str) -> FileResponse:
    job = download_job_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Download job not found.")
    if job.status != "ready" or not job.file_path or not job.file_path.exists():
        raise HTTPException(
            status_code=409,
            detail="File is not ready or has already been downloaded and cleaned up.",
        )

    filename = job.filename or job.file_path.name
    headers = {
        "Content-Disposition": build_content_disposition(filename),
        "Cache-Control": "no-store",
    }
    return FileResponse(
        path=job.file_path,
        media_type="application/octet-stream",
        headers=headers,
        background=BackgroundTask(download_job_manager.cleanup_job_files, job.job_id),
    )


@app.delete("/api/downloads/{job_id}")
async def cancel_download(job_id: str) -> dict[str, bool]:
    cancelled = download_job_manager.cancel_job(job_id)
    if not cancelled:
        raise HTTPException(status_code=404, detail="Download job not found.")
    return {"cancelled": True}


# ---------------------------------------------------------------------------
# GPU Whisper Transcription & Editor Caption Routes (independent single-GPU queue)
# ---------------------------------------------------------------------------


@app.post("/api/transcribe/youtube", response_model=JobCreateResponse)
async def create_youtube_transcription_job(req: TranscribeYouTubeRequest) -> JobCreateResponse:
    try:
        normalize_youtube_url(req.url)
    except InvalidURLError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    job_id = transcription_job_manager.submit_youtube_job(
        url=req.url.strip(),
        mode=req.mode,
        model=req.model,
        device=req.device,
        language=req.language,
        chinese_script=req.chinese_script,
        vad_filter=req.vad_filter,
        caption_lang=req.caption_lang,
        caption_source=req.caption_source,
    )
    return JobCreateResponse(job_id=job_id)


@app.post("/api/transcribe/upload", response_model=JobCreateResponse)
async def create_upload_transcription_job(
    file: UploadFile = File(...),
    model: str = Form("large-v3-turbo"),
    device: str = Form("auto"),
    language: str = Form("auto"),
    chinese_script: str = Form("simplified"),
    vad_filter: bool = Form(True),
) -> JobCreateResponse:
    original_name = file.filename or "media.mp4"
    ext = Path(original_name).suffix.lower()
    if ext not in ALLOWED_MEDIA_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Unsupported file type '{ext or 'unknown'}'. "
                f"Supported formats: {', '.join(sorted(ALLOWED_MEDIA_EXTENSIONS))}"
            ),
        )
    if model not in MODEL_PRESETS:
        raise HTTPException(status_code=400, detail=f"Invalid Whisper model '{model}'.")
    if device not in ("auto", "cuda", "cpu"):
        raise HTTPException(status_code=400, detail="device must be auto, cuda, or cpu.")
    if chinese_script not in ("simplified", "traditional", "auto"):
        raise HTTPException(status_code=400, detail="chinese_script must be simplified, traditional, or auto.")

    job_id = uuid.uuid4().hex[:12]
    job_dir = TEMP_TRANSCRIBE_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    dest_path = job_dir / f"upload{ext}"

    total_written = 0
    try:
        with dest_path.open("wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                total_written += len(chunk)
                if total_written > MAX_UPLOAD_BYTES:
                    raise HTTPException(status_code=413, detail="Uploaded file exceeds 2 GB limit.")
                out.write(chunk)
    except HTTPException:
        dest_path.unlink(missing_ok=True)
        raise
    except Exception as exc:
        dest_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=f"Failed to save uploaded file: {exc}") from exc
    finally:
        await file.close()

    transcription_job_manager.submit_upload_job(
        job_id=job_id,
        uploaded_path=dest_path,
        original_filename=original_name,
        model=model,
        device=device,
        language=language,
        chinese_script=chinese_script,
        vad_filter=vad_filter,
    )
    return JobCreateResponse(job_id=job_id)


@app.post("/api/local/pick", response_model=LocalFilePickResponse)
async def pick_local_file() -> LocalFilePickResponse:
    try:
        picked = await asyncio.to_thread(pick_local_media_file)
    except FilePickerError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    if picked is None:
        return LocalFilePickResponse(cancelled=True)
    return LocalFilePickResponse(
        cancelled=False,
        path=picked["path"],
        name=picked["name"],
        size=picked["size"],
    )


@app.post("/api/transcribe/local-path", response_model=JobCreateResponse)
async def create_local_path_transcription_job(req: TranscribeLocalPathRequest) -> JobCreateResponse:
    raw_path = req.path.strip()
    if not raw_path:
        raise HTTPException(status_code=400, detail="File path cannot be empty.")

    local_path = Path(raw_path)
    if not local_path.exists() or not local_path.is_file():
        raise HTTPException(status_code=404, detail="Selected local file does not exist.")

    ext = local_path.suffix.lower()
    if ext not in ALLOWED_MEDIA_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Unsupported file type '{ext or 'unknown'}'. "
                f"Supported formats: {', '.join(sorted(ALLOWED_MEDIA_EXTENSIONS))}"
            ),
        )

    job_id = transcription_job_manager.submit_local_path_job(
        local_path=local_path,
        model=req.model,
        device=req.device,
        language=req.language,
        chinese_script=req.chinese_script,
        vad_filter=req.vad_filter,
    )
    return JobCreateResponse(job_id=job_id)


@app.get("/api/transcribe/{job_id}")
async def get_transcription_status(job_id: str):
    job = transcription_job_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Transcription job not found.")
    return {
        "job_id": job.job_id,
        "kind": job.kind,
        "status": job.status,
        "result": job.result,
        "error": job.error,
    }


@app.post("/api/transcribe/{job_id}/cancel")
async def cancel_transcription_job(job_id: str):
    ok = transcription_job_manager.cancel_job(job_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Transcription job not found.")
    return {"cancelled": True, "job_id": job_id}


def _format_sse(event_type: str, data: dict) -> str:
    return f"event: {event_type}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@app.get("/api/transcribe/{job_id}/events")
async def stream_transcription_events(job_id: str) -> StreamingResponse:
    loop = asyncio.get_running_loop()
    sub = transcription_job_manager.subscribe(job_id, loop)
    if sub is None:
        raise HTTPException(status_code=404, detail="Transcription job not found.")

    history, queue = sub
    terminal_events = {"complete", "cancelled", "error"}

    async def event_generator() -> AsyncGenerator[str, None]:
        try:
            finished = False
            for item in history:
                yield _format_sse(item["event"], item["data"])
                if item["event"] in terminal_events:
                    finished = True
            if finished:
                return

            while True:
                try:
                    item = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield _format_sse(item["event"], item["data"])
                    if item["event"] in terminal_events:
                        break
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            transcription_job_manager.unsubscribe(job_id, loop, queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# ---------------------------------------------------------------------------
# Serve production React build when present
# ---------------------------------------------------------------------------

if (FRONTEND_DIST_DIR / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST_DIR / "assets")), name="assets")


@app.get("/{full_path:path}")
async def serve_spa(full_path: str):
    if full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="API route not found")
    if FRONTEND_DIST_DIR.is_dir():
        candidate: Optional[Path] = FRONTEND_DIST_DIR / full_path if full_path else None
        if candidate and candidate.is_file():
            return FileResponse(candidate)
        index_html = FRONTEND_DIST_DIR / "index.html"
        if index_html.is_file():
            return FileResponse(index_html)
    return {
        "message": "TubeForge Studio backend is running. Build frontend (`cd frontend && npm run build`) or run Vite dev server.",
        "docs": "/docs",
    }
