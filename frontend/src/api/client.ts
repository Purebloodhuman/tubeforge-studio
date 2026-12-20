import type {
  AudioBitrate,
  AudioFormat,
  ChineseScript,
  ComputeDevice,
  DownloadMode,
  DownloadStatusEvent,
  HealthInfo,
  LocalFilePickResponse,
  ModelSize,
  SrtCue,
  SubtitleFormat,
  SubtitleSource,
  TranscribeResult,
  VideoFormat,
  YouTubeInfo,
} from '../types/studio';

async function handleJsonResponse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (body?.detail) {
        detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail);
      }
    } catch {
      // ignore non-json error body
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export async function fetchHealth(): Promise<HealthInfo> {
  const res = await fetch('/api/health');
  return handleJsonResponse<HealthInfo>(res);
}

export async function inspectYouTubeUrl(
  url: string,
  forceRefresh = false
): Promise<YouTubeInfo> {
  const res = await fetch('/api/youtube/info', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ url, force_refresh: forceRefresh }),
  });
  return handleJsonResponse<YouTubeInfo>(res);
}

export async function pickLocalMediaFile(): Promise<LocalFilePickResponse> {
  const res = await fetch('/api/local/pick', {
    method: 'POST',
  });
  return handleJsonResponse<LocalFilePickResponse>(res);
}

// ---------------------------------------------------------------------------
// Media & Quick Subtitle Download API
// ---------------------------------------------------------------------------

export interface StartDownloadPayload {
  url: string;
  mode: DownloadMode;
  quality?: number | null;
  video_format?: VideoFormat;
  audio_format?: AudioFormat;
  audio_bitrate?: AudioBitrate;
  subtitle_lang?: string | null;
  subtitle_source?: SubtitleSource;
  subtitle_format?: SubtitleFormat;
  chinese_script?: ChineseScript;
}

export async function startDownloadJob(payload: StartDownloadPayload): Promise<{ job_id: string }> {
  const res = await fetch('/api/downloads', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return handleJsonResponse<{ job_id: string }>(res);
}

export async function cancelDownloadJob(jobId: string): Promise<void> {
  await fetch(`/api/downloads/${encodeURIComponent(jobId)}`, { method: 'DELETE' });
}

export function getDownloadFileUrl(jobId: string): string {
  return `/api/downloads/${encodeURIComponent(jobId)}/file`;
}

export function subscribeToDownload(
  jobId: string,
  onEvent: (ev: DownloadStatusEvent) => void,
  onStreamError: (message: string) => void
): () => void {
  const es = new EventSource(`/api/downloads/${encodeURIComponent(jobId)}/events`);
  let terminal = false;

  es.onmessage = (evt: MessageEvent) => {
    try {
      const data = JSON.parse(evt.data) as DownloadStatusEvent;
      if (data.status === 'ready' || data.status === 'cancelled' || data.status === 'error') {
        terminal = true;
        es.close();
      }
      onEvent(data);
    } catch {
      // ignore malformed keepalive
    }
  };

  es.onerror = () => {
    if (!terminal) {
      es.close();
      onStreamError('Lost connection to download progress stream.');
    }
  };

  return () => {
    terminal = true;
    es.close();
  };
}

// ---------------------------------------------------------------------------
// GPU Whisper Transcription & Editor Captions API
// ---------------------------------------------------------------------------

export async function startYouTubeTranscription(params: {
  url: string;
  mode: 'audio' | 'captions';
  model: ModelSize;
  device: ComputeDevice;
  language: string;
  chinese_script: ChineseScript;
  vad_filter: boolean;
  caption_lang?: string | null;
  caption_source?: SubtitleSource | null;
}): Promise<{ job_id: string }> {
  const res = await fetch('/api/transcribe/youtube', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(params),
  });
  return handleJsonResponse<{ job_id: string }>(res);
}

export async function startUploadTranscription(params: {
  file: File;
  model: ModelSize;
  device: ComputeDevice;
  language: string;
  chinese_script: ChineseScript;
  vad_filter: boolean;
}): Promise<{ job_id: string }> {
  const form = new FormData();
  form.append('file', params.file);
  form.append('model', params.model);
  form.append('device', params.device);
  form.append('language', params.language);
  form.append('chinese_script', params.chinese_script);
  form.append('vad_filter', String(params.vad_filter));

  const res = await fetch('/api/transcribe/upload', {
    method: 'POST',
    body: form,
  });
  return handleJsonResponse<{ job_id: string }>(res);
}

export async function startLocalPathTranscription(params: {
  path: string;
  model: ModelSize;
  device: ComputeDevice;
  language: string;
  chinese_script: ChineseScript;
  vad_filter: boolean;
}): Promise<{ job_id: string }> {
  const res = await fetch('/api/transcribe/local-path', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(params),
  });
  return handleJsonResponse<{ job_id: string }>(res);
}

export async function cancelTranscriptionJob(jobId: string): Promise<void> {
  await fetch(`/api/transcribe/${encodeURIComponent(jobId)}/cancel`, { method: 'POST' });
}

export interface TranscribeStreamCallbacks {
  onProgress: (payload: { stage: string; percent: number; message: string }) => void;
  onLanguage: (payload: { language: string; probability: number }) => void;
  onCues?: (payload: { cues: SrtCue[] }) => void;
  onComplete: (result: TranscribeResult) => void;
  onCancelled: (payload: { message: string }) => void;
  onError: (payload: { message: string }) => void;
}

export function subscribeToTranscription(
  jobId: string,
  callbacks: TranscribeStreamCallbacks
): () => void {
  const es = new EventSource(`/api/transcribe/${encodeURIComponent(jobId)}/events`);
  let terminal = false;

  es.addEventListener('progress', (evt: MessageEvent) => {
    try {
      callbacks.onProgress(JSON.parse(evt.data));
    } catch {
      // ignore
    }
  });

  es.addEventListener('language', (evt: MessageEvent) => {
    try {
      callbacks.onLanguage(JSON.parse(evt.data));
    } catch {
      // ignore
    }
  });

  es.addEventListener('cues', (evt: MessageEvent) => {
    try {
      callbacks.onCues?.(JSON.parse(evt.data));
    } catch {
      // ignore
    }
  });

  es.addEventListener('complete', (evt: MessageEvent) => {
    terminal = true;
    es.close();
    try {
      callbacks.onComplete(JSON.parse(evt.data));
    } catch {
      callbacks.onError({ message: 'Failed to parse completed transcription payload.' });
    }
  });

  es.addEventListener('cancelled', (evt: MessageEvent) => {
    terminal = true;
    es.close();
    try {
      callbacks.onCancelled(JSON.parse(evt.data));
    } catch {
      callbacks.onCancelled({ message: 'Job cancelled.' });
    }
  });

  es.addEventListener('error', (evt: Event) => {
    if (terminal) return;
    const msgEvent = evt as MessageEvent;
    if (msgEvent.data) {
      terminal = true;
      es.close();
      try {
        callbacks.onError(JSON.parse(msgEvent.data));
      } catch {
        callbacks.onError({ message: String(msgEvent.data) });
      }
    } else if (es.readyState === EventSource.CLOSED) {
      terminal = true;
      callbacks.onError({ message: 'Connection to transcription stream was closed.' });
    }
  });

  return () => {
    terminal = true;
    es.close();
  };
}
