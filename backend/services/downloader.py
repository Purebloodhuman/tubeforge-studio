"""Video, audio, and direct subtitle download via yt-dlp + FFmpeg (with optional OpenCC for Chinese subs)."""

from __future__ import annotations

import subprocess
import threading
from pathlib import Path
from typing import Any, Callable

import yt_dlp

from ..config import get_ffmpeg_path
from ..schemas import DownloadRequest
from ..utils.filenames import sanitize_filename
from .chinese import convert_chinese_text, is_chinese_lang
from .srt import cues_to_srt, cues_to_vtt, parse_vtt_or_srt
from .validator import normalize_youtube_url
from .youtube import (
    ExtractionError,
    base_ydl_opts,
    get_cached_raw_info,
    invalidate_cached_raw_info,
    map_ytdlp_error,
)

ProgressCallback = Callable[[str, float, str, str, str], None]

_IGNORED_TEMP_SUFFIXES = (".part", ".ytdl", ".temp")


class DownloadCancelled(Exception):
    """Raised internally inside yt-dlp hooks when a user aborts a download job."""


def _format_speed(speed_bps: float | None) -> str:
    if not speed_bps or speed_bps <= 0:
        return "—"
    mbps = speed_bps / (1024 * 1024)
    if mbps >= 1.0:
        return f"{mbps:.1f} MB/s"
    kbps = speed_bps / 1024
    return f"{kbps:.0f} KB/s"


def _format_eta(seconds: float | int | None) -> str:
    if seconds is None or seconds < 0:
        return "—"
    total = int(seconds)
    mins, secs = divmod(total, 60)
    hours, mins = divmod(mins, 60)
    if hours > 0:
        return f"{hours}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def _build_video_format_selector(quality: int | None, video_format: str) -> str:
    h_filter = f"[height<={quality}]" if quality else ""
    t_filter = (
        f"[height>={max(144, quality - 16)}][height<={quality + 16}]"
        if quality
        else ""
    )
    no_hls = "[protocol!=m3u8_native][protocol!=m3u8]"

    if video_format == "webm":
        parts = []
        if t_filter:
            parts.append(f"bestvideo{t_filter}[ext=webm]{no_hls}+bestaudio[ext=webm]{no_hls}")
            parts.append(f"bestvideo{t_filter}[ext=webm]+bestaudio[ext=webm]")
            parts.append(f"bestvideo{t_filter}{no_hls}+bestaudio{no_hls}")
        parts.extend(
            [
                f"bestvideo{h_filter}[ext=webm]{no_hls}+bestaudio[ext=webm]{no_hls}",
                f"bestvideo{h_filter}[ext=webm]+bestaudio[ext=webm]",
                f"bestvideo{h_filter}+bestaudio",
                f"best{h_filter}/best",
            ]
        )
        return "/".join(parts)

    parts = []
    if t_filter:
        # Match requested resolution tier first (avc1 for 1080p and below; av01/mp4 or vp9 for 1440p/4K)
        parts.append(f"bestvideo{t_filter}[vcodec^=avc1]{no_hls}+bestaudio[ext=m4a]{no_hls}")
        parts.append(f"bestvideo{t_filter}[ext=mp4]{no_hls}+bestaudio[ext=m4a]{no_hls}")
        parts.append(f"bestvideo{t_filter}{no_hls}+bestaudio[ext=m4a]{no_hls}")
        parts.append(f"bestvideo{t_filter}{no_hls}+bestaudio{no_hls}")
        parts.append(f"bestvideo{t_filter}[vcodec^=avc1]+bestaudio[ext=m4a]")
        parts.append(f"bestvideo{t_filter}[ext=mp4]+bestaudio[ext=m4a]")
    parts.extend(
        [
            f"bestvideo{h_filter}[vcodec^=avc1]{no_hls}+bestaudio[ext=m4a]{no_hls}",
            f"bestvideo{h_filter}[ext=mp4]{no_hls}+bestaudio[ext=m4a]{no_hls}",
            f"bestvideo{h_filter}[vcodec^=avc1]+bestaudio[ext=m4a]",
            f"bestvideo{h_filter}[ext=mp4]+bestaudio[ext=m4a]",
            f"bestvideo{h_filter}+bestaudio",
            f"best{h_filter}/best",
        ]
    )
    return "/".join(parts)


def _build_audio_format_selector(audio_format: str, audio_bitrate: str) -> str:
    """Prefer native M4A audio (zero-reencode copy for M4A Best; faster AAC decode for MP3)."""
    if audio_format == "m4a" and audio_bitrate == "best":
        return "bestaudio[ext=m4a]/bestaudio/best"
    if audio_format == "mp3" and audio_bitrate in ("128", "192"):
        return f"bestaudio[abr<={audio_bitrate}][ext=m4a]/bestaudio[ext=m4a]/bestaudio/best"
    return "bestaudio[ext=m4a]/bestaudio/best"


def _find_output_file(temp_dir: Path, preferred_ext: str) -> Path | None:
    files = [
        p
        for p in temp_dir.iterdir()
        if p.is_file() and not p.name.endswith(_IGNORED_TEMP_SUFFIXES)
    ]
    if not files:
        return None

    expected_suffix = f".{preferred_ext.lower()}"
    matching = [p for p in files if p.suffix.lower() == expected_suffix]
    pool = matching or files
    return max(pool, key=lambda p: p.stat().st_mtime)


def run_download_job(
    request: DownloadRequest,
    temp_dir: Path,
    cancel_event: threading.Event,
    on_progress: ProgressCallback,
) -> tuple[Path, str]:
    """Execute a video, audio, or direct subtitle download into temp_dir.

    Returns (output_file_path, user_facing_download_filename).
    """
    video_id, canonical_url = normalize_youtube_url(request.url)
    ffmpeg_path = get_ffmpeg_path()

    if request.mode == "subtitle" and not (request.subtitle_lang or "").strip():
        raise ExtractionError("Please choose a subtitle language to download.")

    if not ffmpeg_path and request.mode in ("audio", "video"):
        raise ExtractionError(
            "FFmpeg was not detected on PATH. Please install FFmpeg for video merging and audio conversion."
        )

    temp_dir.mkdir(parents=True, exist_ok=True)
    on_progress("preparing", 2.0, "—", "—", "Extracting stream manifest...")

    if cancel_event.is_set():
        raise DownloadCancelled()

    stream_state: dict[str, Any] = {"seen_files": [], "last_pct": 2.0}

    def progress_hook(data: dict[str, Any]) -> None:
        if cancel_event.is_set():
            raise DownloadCancelled()

        status = data.get("status")
        filename = str(data.get("filename") or "")
        if filename and filename not in stream_state["seen_files"]:
            stream_state["seen_files"].append(filename)

        stream_idx = max(1, len(stream_state["seen_files"]))

        if status == "downloading":
            total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
            downloaded = data.get("downloaded_bytes") or 0
            raw_pct = (downloaded / total * 100.0) if total > 0 else 0.0
            raw_pct = max(0.0, min(100.0, raw_pct))

            if request.mode == "video":
                if stream_idx == 1:
                    overall_pct = 4.0 + raw_pct * 0.78
                    stage = "Downloading video stream..."
                else:
                    overall_pct = 82.0 + raw_pct * 0.14
                    stage = "Downloading audio stream..."
            elif request.mode == "audio":
                overall_pct = 4.0 + raw_pct * 0.84
                stage = "Downloading audio stream..."
            else:
                overall_pct = 10.0 + raw_pct * 0.70
                stage = "Downloading subtitle track..."

            overall_pct = max(stream_state["last_pct"], min(96.0, overall_pct))
            stream_state["last_pct"] = overall_pct
            on_progress(
                "downloading",
                round(overall_pct, 1),
                _format_speed(data.get("speed")),
                _format_eta(data.get("eta")),
                stage,
            )
        elif status == "finished":
            if request.mode == "video" and stream_idx == 1:
                stream_state["last_pct"] = max(stream_state["last_pct"], 82.0)
                on_progress("downloading", 82.0, "—", "—", "Video stream complete, fetching audio...")
            else:
                stream_state["last_pct"] = max(stream_state["last_pct"], 96.0)
                on_progress("merging", 96.0, "FFmpeg", "—", "Preparing final file...")

    def postprocessor_hook(data: dict[str, Any]) -> None:
        if cancel_event.is_set():
            raise DownloadCancelled()
        pp_status = data.get("status")
        if pp_status in ("started", "processing"):
            if request.mode == "video":
                stage = f"Merging video + audio into {request.video_format.upper()} via FFmpeg..."
            elif request.mode == "audio":
                stage = f"Converting audio to {request.audio_format.upper()} via FFmpeg..."
            else:
                stage = f"Converting subtitles to .{request.subtitle_format.upper()}..."
            on_progress("merging", 98.0, "FFmpeg", "Finalizing", stage)

    outtmpl = str(temp_dir / "media.%(ext)s")
    ydl_opts: dict[str, Any] = {
        **base_ydl_opts(timeout=30),
        "outtmpl": outtmpl,
        "progress_hooks": [progress_hook],
        "postprocessor_hooks": [postprocessor_hook],
        "retries": 3,
        "fragment_retries": 3,
        "overwrites": True,
    }
    if ffmpeg_path:
        ydl_opts["ffmpeg_location"] = str(Path(ffmpeg_path).parent)

    if request.mode == "video":
        ydl_opts["format"] = _build_video_format_selector(request.quality, request.video_format)
        ydl_opts["merge_output_format"] = request.video_format
        preferred_ext = request.video_format
    elif request.mode == "audio":
        ydl_opts["format"] = _build_audio_format_selector(request.audio_format, request.audio_bitrate)
        quality_arg = "0" if request.audio_bitrate == "best" else request.audio_bitrate
        ydl_opts["postprocessors"] = [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": request.audio_format,
                "preferredquality": quality_arg,
            }
        ]
        if request.audio_format == "mp3":
            # LAME fast preset (q=7): ~2.1x faster MP3 encoding with clean bitrate output
            ydl_opts["postprocessor_args"] = {"ffmpeg": ["-compression_level", "7"]}
        preferred_ext = request.audio_format
    else:
        ydl_opts["skip_download"] = True
        ydl_opts["writesubtitles"] = request.subtitle_source == "manual"
        ydl_opts["writeautomaticsub"] = request.subtitle_source == "auto"
        ydl_opts["subtitleslangs"] = [request.subtitle_lang]
        ydl_opts["subtitlesformat"] = "vtt/srt/best"
        if ffmpeg_path:
            ydl_opts["postprocessors"] = [
                {
                    "key": "FFmpegSubtitlesConvertor",
                    "format": request.subtitle_format,
                }
            ]
        preferred_ext = request.subtitle_format

    info: dict[str, Any] | None = None
    cached_raw = get_cached_raw_info(video_id)
    if cached_raw is not None:
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.process_ie_result(cached_raw, download=True)
            if not _find_output_file(temp_dir, preferred_ext):
                info = None
        except DownloadCancelled:
            raise
        except Exception:
            if cancel_event.is_set():
                raise DownloadCancelled()
            # Cached stream URL may have expired; invalidate and retry with fresh extraction
            invalidate_cached_raw_info(video_id)
            info = None

    if info is None:
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(canonical_url, download=True)
        except DownloadCancelled:
            raise
        except Exception as exc:
            if cancel_event.is_set():
                raise DownloadCancelled() from exc
            raise ExtractionError(map_ytdlp_error(exc)) from exc

    if cancel_event.is_set():
        raise DownloadCancelled()

    output_path = _find_output_file(temp_dir, preferred_ext)
    if not output_path or not output_path.exists():
        if request.mode == "subtitle":
            raise ExtractionError(
                f"No {request.subtitle_source} subtitles were returned for language '{request.subtitle_lang}'."
            )
        raise ExtractionError("Download finished, but no output file was produced.")

    # For direct Chinese subtitle downloads, optionally apply OpenCC conversion and clean format serialization
    if request.mode == "subtitle":
        want_opencc = (
            is_chinese_lang(request.subtitle_lang)
            and request.chinese_script in ("simplified", "traditional")
            and output_path.suffix.lower() in (".vtt", ".srt")
        )
        if want_opencc:
            raw_text = output_path.read_text(encoding="utf-8", errors="replace")
            cues = parse_vtt_or_srt(raw_text)
            if cues:
                for cue in cues:
                    cue["text"] = convert_chinese_text(cue["text"], request.chinese_script)
                converted_path = temp_dir / f"converted.{request.subtitle_format}"
                rendered = cues_to_vtt(cues) if request.subtitle_format == "vtt" else cues_to_srt(cues)
                converted_path.write_text(rendered, encoding="utf-8")
                output_path = converted_path
        elif ffmpeg_path and output_path.suffix.lower() != f".{request.subtitle_format}":
            converted_path = output_path.with_suffix(f".{request.subtitle_format}")
            on_progress(
                "merging",
                98.0,
                "FFmpeg",
                "Finalizing",
                f"Converting subtitles to .{request.subtitle_format.upper()}...",
            )
            proc = subprocess.run(
                [ffmpeg_path, "-y", "-i", str(output_path), str(converted_path)],
                capture_output=True,
                text=True,
                check=False,
            )
            if proc.returncode == 0 and converted_path.exists() and converted_path.stat().st_size > 0:
                output_path = converted_path

    raw_title = str((info or {}).get("title") or "youtube_media")
    safe_stem = sanitize_filename(raw_title)
    actual_ext = output_path.suffix.lstrip(".") or preferred_ext

    if request.mode == "video":
        q_suffix = f" [{request.quality}p]" if request.quality else ""
        download_filename = f"{safe_stem}{q_suffix}.{actual_ext}"
    elif request.mode == "audio":
        br_suffix = "" if request.audio_bitrate == "best" else f" [{request.audio_bitrate}k]"
        download_filename = f"{safe_stem}{br_suffix}.{actual_ext}"
    else:
        lang_tag = sanitize_filename(request.subtitle_lang or "sub", fallback="sub", max_length=24)
        download_filename = f"{safe_stem}.{lang_tag}.{actual_ext}"

    return output_path, download_filename
