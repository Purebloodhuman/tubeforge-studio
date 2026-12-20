"""Dedicated single-GPU transcription job queue (max_workers=1) with SSE event history replay."""

from __future__ import annotations

import asyncio
import shutil
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..config import MAX_CONCURRENT_TRANSCRIPTIONS, TEMP_TRANSCRIBE_DIR
from ..utils.filenames import sanitize_filename
from .media import extract_audio_wav, probe_duration
from .transcriber import transcriber_engine
from .youtube import download_youtube_audio_for_whisper, fetch_youtube_captions_for_editor


@dataclass
class TranscriptionJobState:
    job_id: str
    kind: str  # "youtube" | "upload" | "local"
    status: str = "queued"  # queued | running | completed | cancelled | error
    cancel_event: threading.Event = field(default_factory=threading.Event)
    events: List[Dict[str, Any]] = field(default_factory=list)
    subscribers: List[Tuple[asyncio.AbstractEventLoop, asyncio.Queue]] = field(default_factory=list)
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    created_at: float = field(default_factory=time.time)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def emit(self, event_type: str, data: Dict[str, Any]) -> None:
        payload = {"event": event_type, "data": data}
        with self.lock:
            self.events.append(payload)
            subs = list(self.subscribers)
        for loop, queue in subs:
            try:
                loop.call_soon_threadsafe(queue.put_nowait, payload)
            except Exception:
                pass


class TranscriptionJobManager:
    """Runs GPU Whisper & editor caption jobs sequentially (1 GPU job at a time)."""

    def __init__(self, temp_root: Path = TEMP_TRANSCRIBE_DIR) -> None:
        self.temp_root = temp_root
        self._executor: Optional[ThreadPoolExecutor] = None
        self._jobs: Dict[str, TranscriptionJobState] = {}
        self._lock = threading.Lock()
        self._active_job_id: Optional[str] = None
        self.startup()

    def startup(self) -> None:
        with self._lock:
            if self._executor is None or getattr(self._executor, "_shutdown", False):
                self._executor = ThreadPoolExecutor(
                    max_workers=MAX_CONCURRENT_TRANSCRIPTIONS,
                    thread_name_prefix="tubeforge-gpu",
                )

    def _get_executor(self) -> ThreadPoolExecutor:
        if self._executor is None or getattr(self._executor, "_shutdown", False):
            self.startup()
        assert self._executor is not None
        return self._executor

    @property
    def active_job_id(self) -> Optional[str]:
        return self._active_job_id

    def cleanup_stale_temp(self) -> None:
        self.temp_root.mkdir(parents=True, exist_ok=True)
        for child in self.temp_root.iterdir():
            try:
                if child.is_dir():
                    shutil.rmtree(child, ignore_errors=True)
                else:
                    child.unlink(missing_ok=True)
            except Exception:
                pass

    def get_job(self, job_id: str) -> Optional[TranscriptionJobState]:
        with self._lock:
            return self._jobs.get(job_id)

    def subscribe(
        self, job_id: str, loop: asyncio.AbstractEventLoop
    ) -> Optional[Tuple[List[Dict[str, Any]], asyncio.Queue]]:
        job = self.get_job(job_id)
        if not job:
            return None
        queue: asyncio.Queue = asyncio.Queue()
        with job.lock:
            history = list(job.events)
            if job.status in ("queued", "running"):
                job.subscribers.append((loop, queue))
        return history, queue

    def unsubscribe(
        self, job_id: str, loop: asyncio.AbstractEventLoop, queue: asyncio.Queue
    ) -> None:
        job = self.get_job(job_id)
        if not job:
            return
        with job.lock:
            job.subscribers = [(l, q) for (l, q) in job.subscribers if q is not queue]

    def cancel_job(self, job_id: str) -> bool:
        job = self.get_job(job_id)
        if not job:
            return False
        job.cancel_event.set()
        if job.status == "queued":
            job.status = "cancelled"
            job.emit("cancelled", {"message": "Job cancelled before starting."})
        return True

    def submit_youtube_job(
        self,
        url: str,
        mode: str,
        model: str,
        language: str,
        chinese_script: str,
        vad_filter: bool,
        caption_lang: Optional[str],
        caption_source: Optional[str] = None,
        device: str = "auto",
    ) -> str:
        job_id = uuid.uuid4().hex[:12]
        job = TranscriptionJobState(job_id=job_id, kind="youtube")
        with self._lock:
            self._jobs[job_id] = job

        job.emit("progress", {"stage": "queued", "percent": 2, "message": "Queued transcription job..."})
        self._get_executor().submit(
            self._run_youtube_job,
            job,
            url,
            mode,
            model,
            device,
            language,
            chinese_script,
            vad_filter,
            caption_lang,
            caption_source,
        )
        return job_id

    def submit_upload_job(
        self,
        job_id: str,
        uploaded_path: Path,
        original_filename: str,
        model: str,
        language: str,
        chinese_script: str,
        vad_filter: bool,
        device: str = "auto",
    ) -> str:
        job = TranscriptionJobState(job_id=job_id, kind="upload")
        with self._lock:
            self._jobs[job_id] = job

        job.emit("progress", {"stage": "queued", "percent": 5, "message": "Upload received, queued for transcription..."})
        self._get_executor().submit(
            self._run_upload_job,
            job,
            uploaded_path,
            original_filename,
            model,
            device,
            language,
            chinese_script,
            vad_filter,
        )
        return job_id

    def submit_local_path_job(
        self,
        local_path: Path,
        model: str,
        language: str,
        chinese_script: str,
        vad_filter: bool,
        device: str = "auto",
    ) -> str:
        job_id = uuid.uuid4().hex[:12]
        job = TranscriptionJobState(job_id=job_id, kind="local")
        with self._lock:
            self._jobs[job_id] = job

        job.emit(
            "progress",
            {"stage": "queued", "percent": 5, "message": "Local file linked (zero-copy), queued for transcription..."},
        )
        self._get_executor().submit(
            self._run_local_path_job,
            job,
            local_path,
            model,
            device,
            language,
            chinese_script,
            vad_filter,
        )
        return job_id

    def _run_youtube_job(
        self,
        job: TranscriptionJobState,
        url: str,
        mode: str,
        model: str,
        device: str,
        language: str,
        chinese_script: str,
        vad_filter: bool,
        caption_lang: Optional[str],
        caption_source: Optional[str],
    ) -> None:
        job_dir = self.temp_root / job.job_id
        started = time.time()
        self._active_job_id = job.job_id
        try:
            if job.cancel_event.is_set():
                raise InterruptedError("Cancelled by user")

            job.status = "running"

            if mode == "captions":
                job.emit(
                    "progress",
                    {"stage": "fetching_captions", "percent": 30, "message": "Fetching existing YouTube captions..."},
                )
                res = fetch_youtube_captions_for_editor(
                    raw_url=url,
                    dest_dir=job_dir,
                    caption_lang=caption_lang,
                    caption_source=caption_source,
                    preferred_language=language,
                    chinese_script=chinese_script,
                    cancel_event=job.cancel_event,
                )
                res["elapsed_seconds"] = round(time.time() - started, 2)
                job.result = res
                job.status = "completed"
                job.emit("progress", {"stage": "completed", "percent": 100, "message": "Captions ready!"})
                job.emit("complete", res)
                return

            job.emit("progress", {"stage": "downloading", "percent": 5, "message": "Connecting to YouTube..."})

            def dl_progress(pct: int, msg: str) -> None:
                mapped = 5 + int((pct / 100) * 20)
                job.emit("progress", {"stage": "downloading", "percent": mapped, "message": msg})

            audio_path, meta = download_youtube_audio_for_whisper(
                raw_url=url,
                dest_dir=job_dir,
                progress_cb=dl_progress,
                cancel_event=job.cancel_event,
            )

            job.emit(
                "progress",
                {"stage": "extracting", "percent": 28, "message": "Normalizing audio with FFmpeg (16 kHz mono WAV)..."},
            )
            wav_path = job_dir / "audio_16k.wav"
            extract_audio_wav(audio_path, wav_path, cancel_event=job.cancel_event)
            duration = meta.get("duration") or probe_duration(wav_path)

            def on_stage(stage: str, pct: int, msg: str) -> None:
                job.emit("progress", {"stage": stage, "percent": pct, "message": msg})

            def on_lang(lang: str, prob: float) -> None:
                job.emit("language", {"language": lang, "probability": round(prob, 4)})

            def on_cues(batch_cues: List[Dict[str, Any]]) -> None:
                job.emit("cues", {"cues": batch_cues})

            result = transcriber_engine.transcribe(
                wav_path=wav_path,
                model_name=model,
                device_preference=device,
                language=language,
                chinese_script=chinese_script,
                vad_filter=vad_filter,
                duration=duration,
                stage_cb=on_stage,
                language_cb=on_lang,
                cues_cb=on_cues,
                cancel_event=job.cancel_event,
            )

            title = meta.get("title") or "YouTube Video"
            result["title"] = title
            result["filename"] = f"{sanitize_filename(title, fallback='subtitles')}.srt"
            result["source_mode"] = "audio"
            result["elapsed_seconds"] = round(time.time() - started, 2)

            job.result = result
            job.status = "completed"
            job.emit(
                "progress",
                {"stage": "completed", "percent": 100, "message": f"Completed in {result['elapsed_seconds']}s"},
            )
            job.emit("complete", result)

        except InterruptedError as exc:
            job.status = "cancelled"
            job.emit("cancelled", {"message": str(exc) or "Job cancelled."})
        except Exception as exc:
            job.status = "error"
            job.error = str(exc)
            job.emit("error", {"message": str(exc)})
        finally:
            self._active_job_id = None
            shutil.rmtree(job_dir, ignore_errors=True)

    def _run_upload_job(
        self,
        job: TranscriptionJobState,
        uploaded_path: Path,
        original_filename: str,
        model: str,
        device: str,
        language: str,
        chinese_script: str,
        vad_filter: bool,
    ) -> None:
        job_dir = uploaded_path.parent
        started = time.time()
        self._active_job_id = job.job_id
        try:
            if job.cancel_event.is_set():
                raise InterruptedError("Cancelled by user")

            job.status = "running"
            job.emit(
                "progress",
                {"stage": "extracting", "percent": 18, "message": "Extracting 16 kHz mono audio with FFmpeg..."},
            )

            wav_path = job_dir / "audio_16k.wav"
            extract_audio_wav(uploaded_path, wav_path, cancel_event=job.cancel_event)
            duration = probe_duration(wav_path)

            def on_stage(stage: str, pct: int, msg: str) -> None:
                job.emit("progress", {"stage": stage, "percent": pct, "message": msg})

            def on_lang(lang: str, prob: float) -> None:
                job.emit("language", {"language": lang, "probability": round(prob, 4)})

            def on_cues(batch_cues: List[Dict[str, Any]]) -> None:
                job.emit("cues", {"cues": batch_cues})

            result = transcriber_engine.transcribe(
                wav_path=wav_path,
                model_name=model,
                device_preference=device,
                language=language,
                chinese_script=chinese_script,
                vad_filter=vad_filter,
                duration=duration,
                stage_cb=on_stage,
                language_cb=on_lang,
                cues_cb=on_cues,
                cancel_event=job.cancel_event,
            )

            stem = Path(original_filename).stem or "uploaded_media"
            result["title"] = original_filename
            result["filename"] = f"{sanitize_filename(stem, fallback='subtitles')}.srt"
            result["source_mode"] = "upload"
            result["elapsed_seconds"] = round(time.time() - started, 2)

            job.result = result
            job.status = "completed"
            job.emit(
                "progress",
                {"stage": "completed", "percent": 100, "message": f"Completed in {result['elapsed_seconds']}s"},
            )
            job.emit("complete", result)

        except InterruptedError as exc:
            job.status = "cancelled"
            job.emit("cancelled", {"message": str(exc) or "Job cancelled."})
        except Exception as exc:
            job.status = "error"
            job.error = str(exc)
            job.emit("error", {"message": str(exc)})
        finally:
            self._active_job_id = None
            shutil.rmtree(job_dir, ignore_errors=True)

    def _run_local_path_job(
        self,
        job: TranscriptionJobState,
        local_path: Path,
        model: str,
        device: str,
        language: str,
        chinese_script: str,
        vad_filter: bool,
    ) -> None:
        job_dir = self.temp_root / job.job_id
        started = time.time()
        self._active_job_id = job.job_id
        try:
            if job.cancel_event.is_set():
                raise InterruptedError("Cancelled by user")

            job.status = "running"
            job_dir.mkdir(parents=True, exist_ok=True)
            job.emit(
                "progress",
                {
                    "stage": "extracting",
                    "percent": 18,
                    "message": "Extracting 16 kHz mono audio directly from disk (zero-copy)...",
                },
            )

            wav_path = job_dir / "audio_16k.wav"
            extract_audio_wav(local_path, wav_path, cancel_event=job.cancel_event)
            duration = probe_duration(wav_path)

            def on_stage(stage: str, pct: int, msg: str) -> None:
                job.emit("progress", {"stage": stage, "percent": pct, "message": msg})

            def on_lang(lang: str, prob: float) -> None:
                job.emit("language", {"language": lang, "probability": round(prob, 4)})

            def on_cues(batch_cues: List[Dict[str, Any]]) -> None:
                job.emit("cues", {"cues": batch_cues})

            result = transcriber_engine.transcribe(
                wav_path=wav_path,
                model_name=model,
                device_preference=device,
                language=language,
                chinese_script=chinese_script,
                vad_filter=vad_filter,
                duration=duration,
                stage_cb=on_stage,
                language_cb=on_lang,
                cues_cb=on_cues,
                cancel_event=job.cancel_event,
            )

            stem = local_path.stem or "local_media"
            result["title"] = local_path.name
            result["filename"] = f"{sanitize_filename(stem, fallback='subtitles')}.srt"
            result["source_mode"] = "local"
            result["elapsed_seconds"] = round(time.time() - started, 2)

            job.result = result
            job.status = "completed"
            job.emit(
                "progress",
                {"stage": "completed", "percent": 100, "message": f"Completed in {result['elapsed_seconds']}s"},
            )
            job.emit("complete", result)

        except InterruptedError as exc:
            job.status = "cancelled"
            job.emit("cancelled", {"message": str(exc) or "Job cancelled."})
        except Exception as exc:
            job.status = "error"
            job.error = str(exc)
            job.emit("error", {"message": str(exc)})
        finally:
            self._active_job_id = None
            # IMPORTANT: Only delete the temporary WAV working folder — NEVER touch local_path!
            shutil.rmtree(job_dir, ignore_errors=True)

    def shutdown(self) -> None:
        with self._lock:
            for job in self._jobs.values():
                job.cancel_event.set()
            if self._executor is not None:
                self._executor.shutdown(wait=False, cancel_futures=True)
                self._executor = None
        self.cleanup_stale_temp()


transcription_job_manager = TranscriptionJobManager()
