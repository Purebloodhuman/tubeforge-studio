"""Tests for YouTube URL validation, host allowlist, and normalization."""

import pytest

from backend.services.validator import InvalidURLError, extract_video_id, normalize_youtube_url


@pytest.mark.parametrize(
    "raw_url,expected_id",
    [
        ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("http://youtube.com/watch?v=dQw4w9WgXcQ&t=42s", "dQw4w9WgXcQ"),
        ("https://youtu.be/dQw4w9WgXcQ?si=abc123", "dQw4w9WgXcQ"),
        ("youtu.be/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://www.youtube.com/shorts/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://m.youtube.com/live/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://music.youtube.com/watch?v=dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
    ],
)
def test_valid_youtube_urls(raw_url: str, expected_id: str) -> None:
    vid, canonical = normalize_youtube_url(raw_url)
    assert vid == expected_id
    assert canonical == f"https://www.youtube.com/watch?v={expected_id}"


@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "https://vimeo.com/123456789",
        "http://127.0.0.1:8000/api/health",
        "file:///C:/Windows/System32/cmd.exe",
        "https://www.youtube.com/playlist?list=PL1234567890",
        "https://www.youtube.com/watch?v=short",
    ],
)
def test_invalid_youtube_urls(bad_url: str) -> None:
    with pytest.raises(InvalidURLError):
        extract_video_id(bad_url)
