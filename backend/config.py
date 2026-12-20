"""Application configuration, VRAM presets, concurrency limits, and URL allowlist."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any, Dict

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent
TEMP_DIR = BASE_DIR / "temp"
TEMP_DOWNLOADS_DIR = TEMP_DIR / "downloads"
TEMP_TRANSCRIBE_DIR = TEMP_DIR / "transcribe"
FRONTEND_DIST_DIR = PROJECT_ROOT / "frontend" / "dist"
BUNDLED_FFMPEG_DIR = PROJECT_ROOT / "tools" / "ffmpeg" / "bin"

TEMP_DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
TEMP_TRANSCRIBE_DIR.mkdir(parents=True, exist_ok=True)

# Independent concurrency & cleanup policy
MAX_CONCURRENT_DOWNLOADS = 3
MAX_CONCURRENT_TRANSCRIPTIONS = 1  # Strict single-GPU lock for 6 GB VRAM safety
JOB_TTL_SECONDS = 30 * 60          # 30 minutes for abandoned completed/errored jobs
CLEANUP_INTERVAL_SECONDS = 10 * 60  # Periodic sweeper every 10 minutes

# Host allowlist for YouTube URLs (localhost SSRF hygiene)
ALLOWED_YOUTUBE_HOSTS = frozenset({
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtu.be",
    "www.youtu.be",
    "youtube-nocookie.com",
    "www.youtube-nocookie.com",
})

MODEL_PRESETS: Dict[str, Dict[str, Any]] = {
    "small": {
        "id": "small",
        "label": "small (~1.5 GB VRAM)",
        "vram_gb": 1.5,
        "cuda_compute": "float16",
        "cpu_compute": "int8",
        "description": "Fastest local model for clear speech",
    },
    "medium": {
        "id": "medium",
        "label": "medium (~1.8 GB VRAM • int8_float16)",
        "vram_gb": 1.8,
        "cuda_compute": "int8_float16",
        "cpu_compute": "int8",
        "description": "Balanced speed and Hanzi accuracy",
    },
    "large-v3-turbo": {
        "id": "large-v3-turbo",
        "label": "large-v3-turbo (~2.0 GB VRAM • int8_float16)",
        "vram_gb": 2.0,
        "cuda_compute": "int8_float16",
        "cpu_compute": "int8",
        "description": "Recommended: best speed and Chinese accuracy for 6 GB GPU",
    },
    "large-v3": {
        "id": "large-v3",
        "label": "large-v3 (~4.5 GB VRAM • int8_float16)",
        "vram_gb": 4.5,
        "cuda_compute": "int8_float16",
        "cpu_compute": "int8",
        "description": "Maximum accuracy for accents and background music",
    },
}

ALLOWED_MEDIA_EXTENSIONS = {
    ".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v", ".flv", ".ts",
    ".mp3", ".wav", ".m4a", ".flac", ".ogg", ".opus", ".aac", ".wma",
}

MAX_UPLOAD_BYTES = 2 * 1024 * 1024 * 1024  # 2 GB


def register_bundled_ffmpeg() -> str | None:
    """If a portable FFmpeg is bundled in tools/ffmpeg/bin, prepend it to PATH."""
    if BUNDLED_FFMPEG_DIR.is_dir():
        bundled = BUNDLED_FFMPEG_DIR / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
        if bundled.is_file():
            dir_str = str(BUNDLED_FFMPEG_DIR.resolve())
            current_path = os.environ.get("PATH", "")
            if dir_str.lower() not in current_path.lower():
                os.environ["PATH"] = dir_str + os.pathsep + current_path
            return str(bundled.resolve())
    return None


def get_ffmpeg_path() -> str | None:
    """Return the path to the ffmpeg executable (bundled tools/ffmpeg/bin or system PATH)."""
    bundled = register_bundled_ffmpeg()
    if bundled:
        return bundled
    return shutil.which("ffmpeg")
