"""Tests for unified YouTube metadata parsing, quality tiers, subtitle grouping, and filenames."""

from backend.services.youtube import map_ytdlp_error, parse_video_info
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
