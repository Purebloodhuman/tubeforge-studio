"""Unified Pydantic request and response schemas for TubeForge Studio."""

from __future__ import annotations

from typing import List, Literal, Optional
from pydantic import BaseModel, Field

ChineseScript = Literal["simplified", "traditional", "auto"]
TranscribeMode = Literal["audio", "captions"]
ModelSize = Literal["small", "medium", "large-v3-turbo", "large-v3"]
ComputeDevice = Literal["auto", "cuda", "cpu"]
DownloadMode = Literal["video", "audio", "subtitle"]
SubtitleSource = Literal["manual", "auto"]


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    gpu_name: Optional[str] = None
    vram_total_mb: Optional[int] = None
    cuda_available: bool = False
    cuda_device_count: int = 0
    ffmpeg_available: bool = False
    ffmpeg_path: Optional[str] = None
    ytdlp_version: str = "unknown"
    loaded_model: Optional[str] = None
    active_transcription_job_id: Optional[str] = None
    active_download_count: int = 0


class YouTubeInfoRequest(BaseModel):
    url: str = Field(..., min_length=5, max_length=2048)
    force_refresh: bool = False


class VideoQualityOption(BaseModel):
    height: int
    label: str
    tag: str
    fps: Optional[int] = None
    approx_size_mp4: Optional[int] = None
    approx_size_webm: Optional[int] = None


class CaptionTrackInfo(BaseModel):
    lang: str
    name: str
    is_auto: bool = False
    ext: str = "vtt"
    is_chinese: bool = False
    likely_pinyin: bool = False


class SubtitlesInfo(BaseModel):
    manual: List[CaptionTrackInfo] = Field(default_factory=list)
    auto: List[CaptionTrackInfo] = Field(default_factory=list)


class YouTubeInfoResponse(BaseModel):
    id: str
    url: str
    webpage_url: str
    title: str
    channel: str
    uploader: Optional[str] = None
    duration: Optional[int] = None
    duration_string: str = "0:00"
    thumbnail: Optional[str] = None
    view_count: Optional[int] = None
    upload_date: Optional[str] = None
    is_live: bool = False
    video_qualities: List[VideoQualityOption] = Field(default_factory=list)
    subtitles: SubtitlesInfo = Field(default_factory=SubtitlesInfo)
    captions: List[CaptionTrackInfo] = Field(default_factory=list)
    has_chinese_captions: bool = False
    chinese_caption_warning: Optional[str] = None


class DownloadRequest(BaseModel):
    url: str = Field(..., min_length=5, max_length=2048)
    mode: DownloadMode = "video"
    # Video options
    quality: Optional[int] = Field(default=1080, ge=144, le=4320)
    video_format: Literal["mp4", "webm"] = "mp4"
    # Audio options
    audio_format: Literal["mp3", "m4a"] = "mp3"
    audio_bitrate: Literal["best", "320", "192", "128"] = "192"
    # Direct subtitle download options
    subtitle_lang: Optional[str] = Field(default=None, max_length=32)
    subtitle_source: SubtitleSource = "manual"
    subtitle_format: Literal["srt", "vtt"] = "srt"
    chinese_script: ChineseScript = "auto"


class JobCreateResponse(BaseModel):
    job_id: str


class DownloadStatusEvent(BaseModel):
    job_id: str
    mode: DownloadMode = "video"
    status: Literal["queued", "preparing", "downloading", "merging", "ready", "cancelled", "error"]
    percent: float = 0.0
    speed: str = "—"
    eta: str = "—"
    stage: str = ""
    filename: Optional[str] = None
    error: Optional[str] = None


class SrtCue(BaseModel):
    index: int
    start: float
    end: float
    start_tc: str
    end_tc: str
    text: str


class TranscribeYouTubeRequest(BaseModel):
    url: str = Field(..., min_length=5, max_length=2048)
    mode: TranscribeMode = "audio"
    model: ModelSize = "large-v3-turbo"
    device: ComputeDevice = "auto"
    language: str = "auto"
    chinese_script: ChineseScript = "simplified"
    vad_filter: bool = True
    caption_lang: Optional[str] = None
    caption_source: Optional[SubtitleSource] = None


class LocalFilePickResponse(BaseModel):
    cancelled: bool = False
    path: Optional[str] = None
    name: Optional[str] = None
    size: Optional[int] = None


class TranscribeLocalPathRequest(BaseModel):
    path: str = Field(..., min_length=1, max_length=4096)
    model: ModelSize = "large-v3-turbo"
    device: ComputeDevice = "auto"
    language: str = "auto"
    chinese_script: ChineseScript = "simplified"
    vad_filter: bool = True
