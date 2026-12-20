export type SourceTab = 'youtube' | 'upload';
export type ActionTab = 'video' | 'audio' | 'subtitles';
export type SubtitleSubMode = 'whisper' | 'captions';
export type ChineseScript = 'simplified' | 'traditional' | 'auto';
export type ModelSize = 'small' | 'medium' | 'large-v3-turbo' | 'large-v3';
export type ComputeDevice = 'auto' | 'cuda' | 'cpu';
export type VideoFormat = 'mp4' | 'webm';
export type AudioFormat = 'mp3' | 'm4a';
export type AudioBitrate = 'best' | '320' | '192' | '128';
export type SubtitleFormat = 'srt' | 'vtt';
export type SubtitleSource = 'manual' | 'auto';
export type DownloadMode = 'video' | 'audio' | 'subtitle';

export interface HealthInfo {
  status: string;
  gpu_name: string | null;
  vram_total_mb: number | null;
  cuda_available: boolean;
  cuda_device_count: number;
  ffmpeg_available: boolean;
  ffmpeg_path: string | null;
  ytdlp_version: string;
  loaded_model: string | null;
  active_transcription_job_id: string | null;
  active_download_count: number;
}

export interface VideoQualityOption {
  height: number;
  label: string;
  tag: string;
  fps: number | null;
  approx_size_mp4: number | null;
  approx_size_webm: number | null;
}

export interface CaptionTrackInfo {
  lang: string;
  name: string;
  is_auto: boolean;
  ext: string;
  is_chinese: boolean;
  likely_pinyin: boolean;
}

export interface SubtitlesInfo {
  manual: CaptionTrackInfo[];
  auto: CaptionTrackInfo[];
}

export interface YouTubeInfo {
  id: string;
  url: string;
  webpage_url: string;
  title: string;
  channel: string;
  uploader: string | null;
  duration: number | null;
  duration_string: string;
  thumbnail: string | null;
  view_count: number | null;
  upload_date: string | null;
  is_live: boolean;
  video_qualities: VideoQualityOption[];
  subtitles: SubtitlesInfo;
  captions: CaptionTrackInfo[];
  has_chinese_captions: boolean;
  chinese_caption_warning: string | null;
}

export interface DownloadStatusEvent {
  job_id: string;
  mode: DownloadMode;
  status: 'queued' | 'preparing' | 'downloading' | 'merging' | 'ready' | 'cancelled' | 'error';
  percent: number;
  speed: string;
  eta: string;
  stage: string;
  filename: string | null;
  error: string | null;
}

export interface SrtCue {
  index: number;
  start: number;
  end: number;
  start_tc: string;
  end_tc: string;
  text: string;
}

export interface LocalFileInfo {
  path: string;
  name: string;
  size: number;
}

export interface LocalFilePickResponse {
  cancelled: boolean;
  path?: string | null;
  name?: string | null;
  size?: number | null;
}

export interface TranscribeResult {
  title: string;
  filename: string;
  detected_language: string;
  language_probability: number;
  duration?: number | null;
  device?: string;
  compute_type?: string;
  model?: string;
  chinese_script?: ChineseScript;
  source_mode?: 'audio' | 'captions' | 'upload' | 'local';
  is_auto_caption?: boolean;
  pinyin_warning?: string | null;
  elapsed_seconds: number;
  cues: SrtCue[];
  srt: string;
}

export interface TranscribeProgressState {
  status: 'idle' | 'running' | 'completed' | 'cancelled' | 'error';
  stage: string;
  percent: number;
  message: string;
  detectedLanguage?: string;
  languageProbability?: number;
  error?: string;
}
