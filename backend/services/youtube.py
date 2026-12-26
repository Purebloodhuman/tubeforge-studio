"""Unified YouTube metadata, quality tier, subtitle inspection, audio download, and caption fetch via yt-dlp."""

from __future__ import annotations

import copy
import re
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import yt_dlp

from ..schemas import (
    CaptionTrackInfo,
    SubtitlesInfo,
    VideoQualityOption,
    YouTubeInfoResponse,
)
from ..utils.filenames import sanitize_filename
from .chinese import convert_chinese_text, is_chinese_lang, is_likely_pinyin_text
from .srt import cues_to_srt, parse_vtt_or_srt
from .validator import normalize_youtube_url

_QUALITY_TIERS = (2160, 1440, 1080, 720, 480, 360, 240, 144)
_CJK_CHAR_RE = re.compile(r"[\u4e00-\u9fff]")

# Short-lived in-memory cache of raw (process=False) yt-dlp manifests keyed by video_id
_MANIFEST_CACHE_TTL_SECONDS = 300.0
_MANIFEST_CACHE_MAX_ENTRIES = 32
_MANIFEST_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}
_MANIFEST_CACHE_LOCK = threading.Lock()


def set_cached_raw_info(video_id: str, raw_info: Dict[str, Any]) -> None:
    """Cache a deep copy of a raw (process=False) yt-dlp manifest for fast download reuse."""
    if not video_id or not isinstance(raw_info, dict):
        return
    now = time.monotonic()
    snapshot = copy.deepcopy(raw_info)
    with _MANIFEST_CACHE_LOCK:
        # Evict expired entries and enforce bounded cache size
        expired = [k for k, (ts, _) in _MANIFEST_CACHE.items() if (now - ts) >= _MANIFEST_CACHE_TTL_SECONDS]
        for k in expired:
            _MANIFEST_CACHE.pop(k, None)
        if len(_MANIFEST_CACHE) >= _MANIFEST_CACHE_MAX_ENTRIES and video_id not in _MANIFEST_CACHE:
            oldest_key = min(_MANIFEST_CACHE.items(), key=lambda item: item[1][0])[0]
            _MANIFEST_CACHE.pop(oldest_key, None)
        _MANIFEST_CACHE[video_id] = (now, snapshot)


def get_cached_raw_info(video_id: str) -> Optional[Dict[str, Any]]:
    """Return a fresh deep copy of a cached manifest if still within TTL, else None."""
    if not video_id:
        return None
    now = time.monotonic()
    with _MANIFEST_CACHE_LOCK:
        entry = _MANIFEST_CACHE.get(video_id)
        if not entry:
            return None
        ts, data = entry
        if (now - ts) >= _MANIFEST_CACHE_TTL_SECONDS:
            _MANIFEST_CACHE.pop(video_id, None)
            return None
        return copy.deepcopy(data)


def invalidate_cached_raw_info(video_id: str) -> None:
    """Remove a cached manifest (e.g. if a cached stream URL expired or returned 403)."""
    if not video_id:
        return
    with _MANIFEST_CACHE_LOCK:
        _MANIFEST_CACHE.pop(video_id, None)

_LANGUAGE_NAMES = {
    "en": "English",
    "en-US": "English (US)",
    "en-GB": "English (UK)",
    "en-orig": "English (Original)",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "ja": "Japanese",
    "ko": "Korean",
    "zh-Hans": "Chinese (Simplified)",
    "zh-Hant": "Chinese (Traditional)",
    "zh-CN": "Chinese (Simplified)",
    "zh-TW": "Chinese (Traditional)",
    "pt": "Portuguese",
    "pt-BR": "Portuguese (Brazil)",
    "ru": "Russian",
    "ar": "Arabic",
    "hi": "Hindi",
    "it": "Italian",
    "vi": "Vietnamese",
    "th": "Thai",
    "id": "Indonesian",
    "ms": "Malay",
    "tr": "Turkish",
    "pl": "Polish",
    "nl": "Dutch",
}


class ExtractionError(RuntimeError):
    """User-friendly media extraction error."""


def map_ytdlp_error(exc: Exception) -> str:
    """Translate raw yt-dlp exceptions into clear, actionable messages."""
    raw = str(exc)
    lower = raw.lower()

    if "private video" in lower:
        return "This video is private and cannot be downloaded."
    if "members-only" in lower or "join this channel" in lower:
        return "This video is restricted to channel members."
    if "sign in to confirm your age" in lower or "age-restricted" in lower:
        return "This video is age-restricted and requires YouTube authentication."
    if "sign in to confirm you" in lower or "not a bot" in lower:
        return (
            "YouTube requested bot verification for this request. "
            "Try again shortly or update yt-dlp (pip install -U yt-dlp)."
        )
    if "video unavailable" in lower or "has been removed" in lower or "deleted" in lower:
        return "This video is unavailable or has been removed from YouTube."
    if "not available in your country" in lower or "geo" in lower:
        return "This video is region-locked and not available from your location."
    if "live event will begin" in lower or "premieres in" in lower:
        return "This livestream or premiere has not started yet."
    if "ffmpeg" in lower and ("not installed" in lower or "not found" in lower):
        return "FFmpeg was not found on PATH. Please install FFmpeg to merge or convert media."
    if "http error 429" in lower or "too many requests" in lower:
        return "YouTube temporarily rate-limited requests. Please wait a moment and try again."

    cleaned = raw.replace("ERROR:", "").strip()
    return cleaned or "Failed to extract video information from YouTube."


def base_ydl_opts(timeout: int = 25) -> Dict[str, Any]:
    return {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "socket_timeout": timeout,
        "concurrent_fragment_downloads": 8,
        "js_runtimes": {"node": {"path": None}, "deno": {"path": None}},
        "remote_components": ["ejs:github"],
    }


def _format_duration(seconds: int | None) -> str:
    if seconds is None or seconds < 0:
        return "0:00"
    total = int(seconds)
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def _format_upload_date(raw_date: str | None) -> str | None:
    if raw_date and len(raw_date) == 8 and raw_date.isdigit():
        return f"{raw_date[:4]}-{raw_date[4:6]}-{raw_date[6:8]}"
    return raw_date


def _quality_tag(height: int) -> str:
    if height >= 2160:
        return "4K"
    if height >= 1440:
        return "2K"
    if height >= 1080:
        return "FHD"
    if height >= 720:
        return "HD"
    return "SD"


def _estimate_stream_bytes(fmt: dict[str, Any], duration: int | None) -> int | None:
    size = fmt.get("filesize") or fmt.get("filesize_approx")
    if isinstance(size, (int, float)) and size > 0:
        return int(size)
    tbr = fmt.get("tbr") or fmt.get("vbr") or fmt.get("abr")
    if isinstance(tbr, (int, float)) and tbr > 0 and duration and duration > 0:
        return int((tbr * 1000 / 8) * duration)
    return None


def _is_hls_format(fmt: dict[str, Any]) -> bool:
    proto = str(fmt.get("protocol") or "").lower()
    return "m3u8" in proto


def _stream_sort_key(fmt: dict[str, Any]) -> tuple[int, float, float, float]:
    """Approximate yt-dlp's default stream ranking: prefer direct HTTPS, higher fps, known filesize/bitrate."""
    has_exact_size = 1 if isinstance(fmt.get("filesize"), (int, float)) and fmt["filesize"] > 0 else 0
    fps = float(fmt.get("fps") or 0)
    tbr = float(fmt.get("tbr") or fmt.get("vbr") or fmt.get("abr") or 0)
    size = float(fmt.get("filesize") or fmt.get("filesize_approx") or 0)
    return (has_exact_size, fps, tbr, size)


def _pick_best_audio_bytes(formats: list[dict[str, Any]], preferred_ext: str, duration: int | None) -> int:
    candidates = [
        f
        for f in formats
        if f.get("vcodec") == "none" and f.get("acodec") not in (None, "none")
    ]
    direct = [f for f in candidates if not _is_hls_format(f)]
    base_pool = direct or candidates
    preferred = [f for f in base_pool if f.get("ext") == preferred_ext]
    pool = preferred or base_pool
    if not pool:
        return 0
    best = max(pool, key=lambda f: (1 if not _is_hls_format(f) else 0, float(f.get("abr") or f.get("tbr") or 0)))
    return _estimate_stream_bytes(best, duration) or 0


def _pick_tier_video_stream(group: list[dict[str, Any]], video_format: str) -> dict[str, Any]:
    """Mirror _build_video_format_selector priority so UI MB estimates match downloaded streams."""
    direct = [f for f in group if not _is_hls_format(f)]
    if video_format == "webm":
        pools = (
            [f for f in direct if f.get("ext") == "webm"],
            direct,
            [f for f in group if f.get("ext") == "webm"],
            group,
        )
    else:
        pools = (
            [f for f in direct if str(f.get("vcodec", "")).startswith("avc1")],
            [f for f in direct if f.get("ext") == "mp4"],
            direct,
            [f for f in group if str(f.get("vcodec", "")).startswith("avc1")],
            [f for f in group if f.get("ext") == "mp4"],
            group,
        )
    for pool in pools:
        if pool:
            return max(pool, key=_stream_sort_key)
    return group[0]


def _extract_video_qualities(formats: list[dict[str, Any]], duration: int | None) -> list[VideoQualityOption]:
    video_streams = [
        f
        for f in formats
        if f.get("vcodec") not in (None, "none")
        and isinstance(f.get("height"), int)
        and f["height"] >= 144
    ]
    if not video_streams:
        return []

    audio_m4a = _pick_best_audio_bytes(formats, "m4a", duration)
    audio_webm = _pick_best_audio_bytes(formats, "webm", duration)

    buckets: dict[int, list[dict[str, Any]]] = {}
    for fmt in video_streams:
        h = int(fmt["height"])
        matched_tier = next((t for t in _QUALITY_TIERS if abs(h - t) <= 16), h)
        buckets.setdefault(matched_tier, []).append(fmt)

    options: list[VideoQualityOption] = []
    for height in sorted(buckets.keys(), reverse=True):
        group = buckets[height]
        fps_values = [int(round(f["fps"])) for f in group if isinstance(f.get("fps"), (int, float))]
        max_fps = max(fps_values) if fps_values else None

        best_mp4 = _pick_tier_video_stream(group, "mp4")
        mp4_video_bytes = _estimate_stream_bytes(best_mp4, duration)
        mp4_has_audio = best_mp4.get("acodec") not in (None, "none")
        approx_mp4 = (
            (mp4_video_bytes + (0 if mp4_has_audio else audio_m4a))
            if mp4_video_bytes
            else None
        )

        best_webm = _pick_tier_video_stream(group, "webm")
        webm_video_bytes = _estimate_stream_bytes(best_webm, duration)
        webm_has_audio = best_webm.get("acodec") not in (None, "none")
        approx_webm = (
            (webm_video_bytes + (0 if webm_has_audio else audio_webm))
            if webm_video_bytes
            else None
        )

        options.append(
            VideoQualityOption(
                height=height,
                label=f"{height}p",
                tag=_quality_tag(height),
                fps=max_fps,
                approx_size_mp4=approx_mp4,
                approx_size_webm=approx_webm,
            )
        )

    return options


def _pick_best_ext(formats: Any) -> str:
    if not isinstance(formats, list):
        return "vtt"
    exts = [f.get("ext", "") for f in formats if isinstance(f, dict)]
    for pref in ("vtt", "srt", "ttml"):
        if pref in exts:
            return pref
    return exts[0] if exts else "vtt"


def _extract_subtitle_group(raw_subs: Any, is_auto: bool) -> list[CaptionTrackInfo]:
    if not isinstance(raw_subs, dict):
        return []

    tracks: list[CaptionTrackInfo] = []
    for lang, items in raw_subs.items():
        if not lang or lang == "live_chat":
            continue
        name: str | None = None
        if isinstance(items, list):
            for entry in items:
                if isinstance(entry, dict) and entry.get("name"):
                    name = str(entry["name"])
                    break
        if not name:
            name = _LANGUAGE_NAMES.get(lang, lang)

        low_name = f"{lang} {name}".lower()
        is_zh = is_chinese_lang(lang)
        likely_pinyin = is_zh and any(tok in low_name for tok in ("pinyin", "romanized", "latn"))

        tracks.append(
            CaptionTrackInfo(
                lang=lang,
                name=name,
                is_auto=is_auto,
                ext=_pick_best_ext(items),
                is_chinese=is_zh,
                likely_pinyin=likely_pinyin,
            )
        )

    # Sort: Chinese first, then English, then alphabetical by display name
    def sort_key(t: CaptionTrackInfo) -> tuple[int, str]:
        low = t.lang.lower()
        if t.is_chinese:
            return (0, t.name.lower())
        if low in ("en", "en-orig", "en-us", "en-gb"):
            return (1, t.name.lower())
        if low.startswith("en-"):
            return (2, t.name.lower())
        return (3, t.name.lower())

    tracks.sort(key=sort_key)
    return tracks


def parse_video_info(info: dict[str, Any], canonical_url: str) -> YouTubeInfoResponse:
    """Transform a raw yt-dlp info dictionary into a unified API response."""
    duration = info.get("duration")
    if isinstance(duration, float):
        duration = int(duration)

    formats = info.get("formats") or []
    qualities = _extract_video_qualities(formats, duration)

    manual_subs = _extract_subtitle_group(info.get("subtitles"), is_auto=False)
    auto_subs = _extract_subtitle_group(info.get("automatic_captions"), is_auto=True)
    all_captions = manual_subs + auto_subs

    zh_tracks = [t for t in all_captions if t.is_chinese]
    zh_manual = [t for t in zh_tracks if not t.is_auto]
    has_zh = len(zh_tracks) > 0

    title = str(info.get("title") or "Untitled Video")
    channel = str(info.get("channel") or info.get("uploader") or "Unknown Channel")
    title_has_cjk = bool(_CJK_CHAR_RE.search(title))

    warning: Optional[str] = None
    if zh_tracks and all(t.likely_pinyin for t in zh_tracks):
        warning = (
            "YouTube only lists Pinyin/romanized Chinese captions. "
            "Use GPU Whisper Transcription for real Simplified/Traditional Hanzi."
        )
    elif not zh_manual and zh_tracks:
        warning = (
            "Only YouTube auto-generated Chinese captions are listed (often Pinyin-only or unpunctuated). "
            "GPU Whisper Transcription is recommended."
        )
    elif not zh_tracks and title_has_cjk:
        warning = (
            "No Chinese captions found on YouTube. "
            "GPU Whisper Transcription will generate Hanzi directly from the audio."
        )

    return YouTubeInfoResponse(
        id=str(info.get("id") or ""),
        url=canonical_url,
        webpage_url=str(info.get("webpage_url") or canonical_url),
        title=title,
        channel=channel,
        uploader=info.get("uploader") or info.get("channel"),
        duration=duration,
        duration_string=info.get("duration_string") or _format_duration(duration),
        thumbnail=info.get("thumbnail"),
        view_count=info.get("view_count"),
        upload_date=_format_upload_date(info.get("upload_date")),
        is_live=bool(info.get("is_live")),
        video_qualities=qualities,
        subtitles=SubtitlesInfo(manual=manual_subs, auto=auto_subs),
        captions=all_captions,
        has_chinese_captions=has_zh,
        chinese_caption_warning=warning,
    )


def fetch_youtube_info(raw_url: str, force_refresh: bool = False) -> YouTubeInfoResponse:
    """Validate URL, return cached metadata in ~1ms if warm, else fetch and cache the raw manifest."""
    video_id, canonical_url = normalize_youtube_url(raw_url)
    if not force_refresh:
        cached = get_cached_raw_info(video_id)
        if cached is not None:
            return parse_video_info(cached, canonical_url)

    ydl_opts = {
        **base_ydl_opts(timeout=20),
        "skip_download": True,
        "extract_flat": False,
    }
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(canonical_url, download=False, process=False)
    except Exception as exc:
        raise ExtractionError(map_ytdlp_error(exc)) from exc

    if not isinstance(info, dict):
        raise ExtractionError("Could not read metadata for this YouTube video.")

    set_cached_raw_info(video_id, info)
    return parse_video_info(info, canonical_url)


def download_youtube_audio_for_whisper(
    raw_url: str,
    dest_dir: Path,
    progress_cb: Optional[Callable[[int, str], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> Tuple[Path, Dict[str, Any]]:
    """Download speech-optimized M4A audio for Whisper using cached manifest + 403 fallback client."""
    video_id, canonical_url = normalize_youtube_url(raw_url)
    dest_dir.mkdir(parents=True, exist_ok=True)
    out_template = str(dest_dir / "source.%(ext)s")

    def hook(d: Dict[str, Any]) -> None:
        if cancel_event and cancel_event.is_set():
            raise InterruptedError("Download cancelled by user")
        status = d.get("status")
        if status == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            downloaded = d.get("downloaded_bytes") or 0
            pct = int(min(100, (downloaded / total) * 100)) if total else 0
            speed = str(d.get("_speed_str") or "").strip()
            msg = f"Downloading audio ({pct}%)" + (f" • {speed}" if speed else "")
            if progress_cb:
                progress_cb(pct, msg)
        elif status == "finished":
            if progress_cb:
                progress_cb(100, "Audio download finished")

    # Whisper downsamples to 16 kHz mono WAV; <=160k AAC (.m4a) avoids oversized 5.1ch tracks and decodes 2.4x faster
    whisper_audio_fmt = "bestaudio[abr<=160][ext=m4a]/bestaudio[abr<=160]/bestaudio[ext=m4a]/bestaudio/best"
    primary_opts: Dict[str, Any] = {
        **base_ydl_opts(timeout=30),
        "format": whisper_audio_fmt,
        "outtmpl": out_template,
        "progress_hooks": [hook],
        "retries": 3,
        "fragment_retries": 3,
        "overwrites": True,
    }
    fallback_opts: Dict[str, Any] = {
        **base_ydl_opts(timeout=30),
        "format": whisper_audio_fmt,
        "outtmpl": out_template,
        "progress_hooks": [hook],
        "retries": 3,
        "fragment_retries": 3,
        "overwrites": True,
        "extractor_args": {"youtube": {"player_client": ["android_vr", "web"]}},
    }

    info = None
    downloaded_path = None
    last_exc: Optional[Exception] = None

    # Fast path: reuse cached raw manifest from /api/youtube/info
    cached_raw = get_cached_raw_info(video_id)
    if cached_raw is not None:
        if cancel_event and cancel_event.is_set():
            raise InterruptedError("Download cancelled by user")
        try:
            with yt_dlp.YoutubeDL(primary_opts) as ydl:
                info = ydl.process_ie_result(cached_raw, download=True)
                downloaded_path = Path(ydl.prepare_filename(info))
        except InterruptedError:
            raise
        except Exception:
            invalidate_cached_raw_info(video_id)
            info = None
            downloaded_path = None

    if info is None or downloaded_path is None:
        for idx, ydl_opts in enumerate((primary_opts, fallback_opts)):
            if cancel_event and cancel_event.is_set():
                raise InterruptedError("Download cancelled by user")
            try:
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    info = ydl.extract_info(canonical_url, download=True)
                    downloaded_path = Path(ydl.prepare_filename(info))
                break
            except InterruptedError:
                raise
            except Exception as exc:
                last_exc = exc
                if idx == 0 and "403" in str(exc):
                    if progress_cb:
                        progress_cb(5, "Retrying YouTube audio stream with fallback client...")
                    continue
                raise ExtractionError(map_ytdlp_error(exc)) from exc

    if info is None or downloaded_path is None:
        raise ExtractionError(map_ytdlp_error(last_exc or RuntimeError("Audio download failed.")))

    if not downloaded_path.exists():
        matches = [p for p in dest_dir.glob("source.*") if p.is_file() and not p.name.endswith(".part")]
        if not matches:
            raise ExtractionError("Downloaded audio file could not be found on disk.")
        downloaded_path = matches[0]

    meta = {
        "id": str(info.get("id") or ""),
        "title": info.get("title") or "YouTube Video",
        "duration": info.get("duration"),
        "uploader": info.get("uploader") or info.get("channel"),
    }
    return downloaded_path, meta


def _choose_caption_track(
    tracks: List[CaptionTrackInfo],
    caption_lang: Optional[str],
    caption_source: Optional[str],
    preferred_language: str,
    video_language: Optional[str],
) -> Optional[CaptionTrackInfo]:
    if not tracks:
        return None

    pool = tracks
    if caption_source in ("manual", "auto"):
        want_auto = caption_source == "auto"
        scoped = [t for t in tracks if t.is_auto == want_auto]
        if scoped:
            pool = scoped

    if caption_lang:
        for t in pool:
            if t.lang.lower() == caption_lang.lower():
                return t
        for t in tracks:
            if t.lang.lower() == caption_lang.lower():
                return t

    if preferred_language and preferred_language != "auto":
        pref = preferred_language.lower()
        exact = [t for t in pool if t.lang.lower() == pref or t.lang.lower().startswith(f"{pref}-")]
        if exact:
            non_pinyin = [t for t in exact if not t.likely_pinyin]
            return non_pinyin[0] if non_pinyin else exact[0]

    if video_language:
        vlang = video_language.lower()
        exact = [t for t in pool if t.lang.lower() == vlang or t.lang.lower().startswith(f"{vlang}-")]
        if exact:
            non_pinyin = [t for t in exact if not t.likely_pinyin]
            return non_pinyin[0] if non_pinyin else exact[0]

    non_pinyin = [t for t in pool if not t.likely_pinyin]
    return non_pinyin[0] if non_pinyin else pool[0]


def fetch_youtube_captions_for_editor(
    raw_url: str,
    dest_dir: Path,
    caption_lang: Optional[str],
    caption_source: Optional[str],
    preferred_language: str,
    chinese_script: str,
    cancel_event: Optional[threading.Event] = None,
) -> Dict[str, Any]:
    """Fetch an existing YouTube caption track, deduplicate rolling lines, detect Pinyin, and apply OpenCC."""
    video_id, canonical_url = normalize_youtube_url(raw_url)
    dest_dir.mkdir(parents=True, exist_ok=True)
    if cancel_event and cancel_event.is_set():
        raise InterruptedError("Cancelled by user")

    info = get_cached_raw_info(video_id)
    if info is None:
        inspect_opts = {
            **base_ydl_opts(timeout=20),
            "skip_download": True,
        }
        try:
            with yt_dlp.YoutubeDL(inspect_opts) as ydl:
                info = ydl.extract_info(canonical_url, download=False, process=False)
            if isinstance(info, dict):
                set_cached_raw_info(video_id, info)
        except Exception as exc:
            raise ExtractionError(map_ytdlp_error(exc)) from exc

    parsed = parse_video_info(info or {}, canonical_url)
    chosen = _choose_caption_track(
        tracks=parsed.captions,
        caption_lang=caption_lang,
        caption_source=caption_source,
        preferred_language=preferred_language,
        video_language=(info or {}).get("language"),
    )
    if not chosen:
        raise ExtractionError(
            "This YouTube video has no captions available. Use GPU Whisper Transcription instead."
        )

    if cancel_event and cancel_event.is_set():
        raise InterruptedError("Cancelled by user")

    dl_opts = {
        **base_ydl_opts(timeout=20),
        "skip_download": True,
        "writesubtitles": not chosen.is_auto,
        "writeautomaticsub": chosen.is_auto,
        "subtitleslangs": [chosen.lang],
        "subtitlesformat": "vtt/srt/best",
        "outtmpl": str(dest_dir / "subs.%(ext)s"),
    }
    sub_fetched = False
    cached_for_sub = get_cached_raw_info(video_id)
    if cached_for_sub is not None:
        try:
            with yt_dlp.YoutubeDL(dl_opts) as ydl:
                ydl.process_ie_result(cached_for_sub, download=True)
            sub_fetched = any(
                p.is_file() and p.suffix.lower() in {".vtt", ".srt"}
                for p in dest_dir.glob("subs.*")
            )
        except Exception:
            invalidate_cached_raw_info(video_id)
            sub_fetched = False

    if not sub_fetched:
        try:
            with yt_dlp.YoutubeDL(dl_opts) as ydl:
                ydl.download([canonical_url])
        except Exception as exc:
            raise ExtractionError(map_ytdlp_error(exc)) from exc

    sub_files = [p for p in dest_dir.glob("subs.*") if p.is_file() and p.suffix.lower() in {".vtt", ".srt"}]
    if not sub_files:
        raise ExtractionError(
            f"Could not retrieve subtitle file for language '{chosen.lang}'. Try GPU Whisper Transcription instead."
        )

    raw_text = sub_files[0].read_text(encoding="utf-8", errors="replace")
    cues = parse_vtt_or_srt(raw_text)
    if not cues:
        raise ExtractionError(
            "Downloaded YouTube caption track was empty. Try GPU Whisper Transcription instead."
        )

    pinyin_warning = None
    if is_chinese_lang(chosen.lang):
        if chosen.likely_pinyin or is_likely_pinyin_text([c["text"] for c in cues]):
            pinyin_warning = (
                "Pinyin-only Chinese captions detected! YouTube did not provide Hanzi for this track. "
                "Switch to GPU Whisper Transcription to generate real Simplified/Traditional Chinese Hanzi."
            )
        elif chinese_script in ("simplified", "traditional"):
            for cue in cues:
                cue["text"] = convert_chinese_text(cue["text"], chinese_script)

    title = parsed.title
    lang_tag = sanitize_filename(chosen.lang, fallback="sub", max_length=24)
    return {
        "title": title,
        "filename": f"{sanitize_filename(title, fallback='subtitles')}.{lang_tag}.srt",
        "detected_language": chosen.lang,
        "language_probability": 1.0,
        "source_mode": "captions",
        "is_auto_caption": chosen.is_auto,
        "pinyin_warning": pinyin_warning,
        "cues": cues,
        "srt": cues_to_srt(cues),
    }
