"""Tests for unified YouTube metadata parsing, quality tiers, subtitle grouping, and filenames."""

from unittest.mock import patch

from backend.services.downloader import _build_audio_format_selector
from backend.services.transcriber import is_model_cached_locally
from backend.services.youtube import (
    base_ydl_opts,
    fetch_youtube_info,
    get_cached_raw_info,
    invalidate_cached_raw_info,
    map_ytdlp_error,
    parse_video_info,
    set_cached_raw_info,
)
from backend.utils.filenames import build_content_disposition, sanitize_filename


def test_parse_video_info_qualities_and_subtitles() -> None:
    raw = {
        "id": "dQw4w9WgXcQ",
        "title": "测试视频: 1080p & 4K",
        "channel": "Demo Channel",
        "duration": 120,
        "view_count": 123456,
        "upload_date": "20260115",
        "thumbnail": "https://i.ytimg.com/vi/dQw4w9WgXcQ/maxresdefault.jpg",
        "formats": [
            {"vcodec": "avc1.640028", "acodec": "none", "height": 1080, "fps": 60, "ext": "mp4", "filesize": 50_000_000},
            {"vcodec": "vp9", "acodec": "none", "height": 2160, "fps": 60, "ext": "webm", "filesize": 120_000_000},
            {"vcodec": "none", "acodec": "mp4a.40.2", "ext": "m4a", "abr": 128, "filesize": 2_000_000},
            {"vcodec": "none", "acodec": "opus", "ext": "webm", "abr": 160, "filesize": 2_500_000},
        ],
        "subtitles": {
            "en": [{"ext": "vtt", "name": "English"}],
            "zh-Hans": [{"ext": "vtt", "name": "Chinese (Simplified)"}],
        },
        "automatic_captions": {
            "zh-Latn": [{"ext": "vtt", "name": "Chinese (Pinyin)"}],
            "live_chat": [{"ext": "json"}],
        },
    }

    parsed = parse_video_info(raw, "https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    assert parsed.id == "dQw4w9WgXcQ"
    assert parsed.upload_date == "2026-01-15"
    assert parsed.duration_string == "2:00"
    assert [q.height for q in parsed.video_qualities] == [2160, 1080]
    assert parsed.video_qualities[0].tag == "4K"
    assert parsed.video_qualities[1].approx_size_mp4 == 52_000_000
    assert [t.lang for t in parsed.subtitles.manual] == ["zh-Hans", "en"]
    assert [t.lang for t in parsed.subtitles.auto] == ["zh-Latn"]
    assert parsed.subtitles.auto[0].likely_pinyin is True
    assert parsed.has_chinese_captions is True


def test_map_ytdlp_error_messages() -> None:
    assert "private" in map_ytdlp_error(RuntimeError("ERROR: Private video")).lower()
    assert "bot verification" in map_ytdlp_error(RuntimeError("Sign in to confirm you're not a bot")).lower()
    assert "rate-limited" in map_ytdlp_error(RuntimeError("HTTP Error 429: Too Many Requests")).lower()


def test_windows_filename_sanitization_and_disposition() -> None:
    assert sanitize_filename("CON") == "CON_file"
    assert sanitize_filename('Bad:Title/With*Chars?<>|"') == "Bad Title With Chars"
    header = build_content_disposition("简体中文 [1080p].mp4")
    assert "filename*=UTF-8''" in header
    assert "%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87" in header


def test_manifest_cache_isolation_and_download_optimizations() -> None:
    assert base_ydl_opts().get("concurrent_fragment_downloads") == 8
    assert _build_audio_format_selector("m4a", "best") == "bestaudio[ext=m4a]/bestaudio/best"
    assert "abr<=192" in _build_audio_format_selector("mp3", "192")
    assert "abr<=128" in _build_audio_format_selector("mp3", "128")

    raw = {"id": "abc12345678", "title": "Cached Video", "formats": [{"ext": "m4a"}]}
    set_cached_raw_info("abc12345678", raw)

    # Mutating original or returned copy must not corrupt cached snapshot
    raw["title"] = "Mutated Original"
    first = get_cached_raw_info("abc12345678")
    assert first is not None
    assert first["title"] == "Cached Video"
    first["title"] = "Mutated Copy"

    second = get_cached_raw_info("abc12345678")
    assert second is not None
    assert second["title"] == "Cached Video"

    invalidate_cached_raw_info("abc12345678")
    assert get_cached_raw_info("abc12345678") is None


def test_fetch_youtube_info_uses_cache_unless_force_refresh() -> None:
    vid = "dQw4w9WgXcQ"
    cached_raw = {
        "id": vid,
        "title": "Instant Cached Info",
        "channel": "Demo",
        "duration": 60,
        "formats": [],
        "subtitles": {},
        "automatic_captions": {},
    }
    set_cached_raw_info(vid, cached_raw)
    try:
        with patch("backend.services.youtube.yt_dlp.YoutubeDL") as mock_ydl:
            info = fetch_youtube_info(f"https://www.youtube.com/watch?v={vid}", force_refresh=False)
            assert info.title == "Instant Cached Info"
            mock_ydl.assert_not_called()
    finally:
        invalidate_cached_raw_info(vid)


def test_is_model_cached_locally_safe_bool() -> None:
    assert is_model_cached_locally("definitely-not-a-real-whisper-model-xyz") is False


def test_video_size_ignores_inflated_hls_and_matches_true_tier() -> None:
    raw = {
        "id": "dQw4w9WgXcQ",
        "title": "4K HLS vs HTTPS Size Check",
        "channel": "Demo",
        "duration": 200,
        "formats": [
            # Real direct HTTPS streams
            {"format_id": "401", "vcodec": "av01.0.12M.08", "acodec": "none", "height": 2160, "fps": 25, "ext": "mp4", "protocol": "https", "filesize": 240_000_000, "tbr": 9000},
            {"format_id": "137", "vcodec": "avc1.640028", "acodec": "none", "height": 1080, "fps": 25, "ext": "mp4", "protocol": "https", "filesize": 80_000_000, "tbr": 3000},
            {"format_id": "140", "vcodec": "none", "acodec": "mp4a.40.2", "ext": "m4a", "protocol": "https", "filesize": 3_000_000, "abr": 128},
            # Inflated HLS m3u8_native streams (no exact filesize, huge peak tbr)
            {"format_id": "625", "vcodec": "vp09.00.50.08", "acodec": "none", "height": 2160, "fps": 25, "ext": "mp4", "protocol": "m3u8_native", "filesize": None, "tbr": 19117},
            {"format_id": "270", "vcodec": "avc1.640028", "acodec": "none", "height": 1080, "fps": 25, "ext": "mp4", "protocol": "m3u8_native", "filesize": None, "tbr": 4688},
        ],
    }
    parsed = parse_video_info(raw, "https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    by_h = {q.height: q for q in parsed.video_qualities}
    assert by_h[2160].approx_size_mp4 == 243_000_000
    assert by_h[1080].approx_size_mp4 == 83_000_000
