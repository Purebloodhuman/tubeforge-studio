"""Tests for Chinese OpenCC conversion, Pinyin detection, VTT/SRT parsing, and cue serialization."""

from backend.config import MODEL_PRESETS
from backend.services.chinese import (
    clean_chinese_cue_text,
    convert_chinese_text,
    is_likely_pinyin_text,
)
from backend.services.srt import cues_to_srt, cues_to_vtt, parse_vtt_or_srt
from backend.services.transcriber import get_optimal_cpu_threads


def test_opencc_and_artifact_cleanup() -> None:
    assert convert_chinese_text("繁體中文測試", "simplified") == "繁体中文测试"
    cleaned = clean_chinese_cue_text("你好０世界！?", "simplified")
    assert "０" not in cleaned
    assert "你好，世界" in cleaned


def test_pinyin_detection() -> None:
    assert is_likely_pinyin_text(["Nǐ hǎo, huānyíng lái dào zhèlǐ xuéxí Zhōngwén."]) is True
    assert is_likely_pinyin_text(["你好，欢迎来到这里学习中文，今天天气真不错。"]) is False


def test_vtt_dedup_and_srt_vtt_export() -> None:
    sample_vtt = """WEBVTT

00:00:01.000 --> 00:00:03.000
Hello world

00:00:03.000 --> 00:00:05.000
Hello world
Second line
"""
    cues = parse_vtt_or_srt(sample_vtt)
    assert len(cues) == 2
    assert cues[0]["text"] == "Hello world"
    assert cues[1]["text"] == "Second line"

    srt = cues_to_srt(cues)
    assert "00:00:01,000 --> 00:00:03,000" in srt
    vtt = cues_to_vtt(cues)
    assert vtt.startswith("WEBVTT")
    assert "00:00:01.000 --> 00:00:03.000" in vtt


def test_whisper_presets_and_cpu_threads() -> None:
    assert MODEL_PRESETS["large-v3-turbo"]["cuda_compute"] == "int8_float16"
    assert MODEL_PRESETS["medium"]["cuda_compute"] == "int8_float16"
    threads = get_optimal_cpu_threads()
    assert 4 <= threads <= 16
