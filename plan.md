# TubeForge Studio — Unified YouTube Downloader & GPU Subtitle Studio (`plan.md`)

## 1. Project Overview

**TubeForge Studio** merges all capabilities of **`youtube_download` (TubeFetch MK-I)** and **`youtube_srt` (SubForge SRT Studio)** into a single local Windows web application under a new folder (`c:\Users\kmin3\Desktop\Antigravity\youtube_studio`), leaving both original projects untouched.

With one launcher, one `yt-dlp` environment, and one browser tab, you can:
1. **Paste a YouTube link once** and inspect video metadata, available resolutions/sizes, and all caption tracks in a single `yt-dlp` pass.
2. **Download YouTube Video** (up to 4K / 60fps in MP4 or WebM) or **Extract Audio** (MP3 / M4A with selectable bitrate) directly to your browser's Downloads folder with zero leftover temp clutter.
3. **Generate GPU-accelerated `.srt` / `.vtt` subtitles** from YouTube links or local audio/video files using local **`faster-whisper`** on your NVIDIA RTX 4050 (6 GB VRAM), with **OpenCC** Simplified/Traditional Chinese normalization, **jieba** word-aware CJK cue splitting, and Whisper artifact cleanup.
4. **Fetch Existing YouTube Subtitles** using a searchable manual/auto track picker with Pinyin-only detection — and either **Open in the Interactive SRT Editor** or **Quick-Download directly as `.srt` / `.vtt`**.
5. **Run media downloads and GPU Whisper transcription independently** at the same time (up to 3 concurrent downloads alongside 1 locked GPU transcription job).

---

## 2. Locked Design Decisions

| Decision | Choice |
| :--- | :--- |
| **Location** | New combined folder `c:\Users\kmin3\Desktop\Antigravity\youtube_studio` (`youtube_download` and `youtube_srt` remain untouched) |
| **Visual Theme** | **Midnight Bento Glass** (from `youtube_srt`) enhanced with TubeFetch's **24-segment LED progress meter** and tabular **Speed / ETA / Est. Output** telemetry in the download tray |
| **YouTube Subtitles Overlap** | Searchable Manual & Auto track picker + Pinyin/OpenCC detection with **both** actions side-by-side: **Open in Editor** and **Quick Download (`.srt` / `.vtt`)** |
| **Concurrency** | **Independent queues**: `DownloadManager` (`max_workers=3`, CPU/network) and `TranscriptionManager` (`max_workers=1`, GPU VRAM lock) run simultaneously without blocking each other |
| **Tech Stack** | **FastAPI + Uvicorn** backend + **Vite + React 19 + TypeScript + Tailwind CSS v4** frontend (built to `frontend/dist` and served directly by FastAPI for daily use) |

---

## 3. Target Environment

| Component | Spec | Role |
| :--- | :--- | :--- |
| **OS** | Windows | One-click `start.bat` launcher opening `http://127.0.0.1:<port>` |
| **GPU** | NVIDIA GeForce RTX 4050 Laptop (6 GB VRAM) | `faster-whisper` CUDA acceleration via pip-installed `nvidia-cublas-cu12` & `nvidia-cudnn-cu12` (automatic CPU `int8` fallback) |
| **Python** | 3.13.x (`backend/.venv`) | FastAPI, `yt-dlp`, `faster-whisper`, `opencc`, `jieba`, `pytest` |
| **Node.js** | v24.x | Vite + React + TypeScript frontend build |
| **FFmpeg** | Full build on `PATH` | Video/audio muxing, MP3/M4A conversion, subtitle conversion, 16 kHz mono WAV extraction, `ffprobe` duration probing |

---

## 4. Complete Feature Parity Matrix (Zero Features Lost)

### 4.1 From `youtube_download` (TubeFetch MK-I)
- **Strict YouTube URL validation & normalization (`validator.py`)**
  - Host allowlist (`youtube.com`, `www.youtube.com`, `m.youtube.com`, `music.youtube.com`, `youtu.be`, `www.youtu.be`, `youtube-nocookie.com`, `www.youtube-nocookie.com`) for localhost SSRF hygiene.
  - Supports scheme-less paste (`youtu.be/...`), `/watch?v=`, `/shorts/`, `/embed/`, `/live/`, `/v/`; rejects playlist-only URLs with clear guidance.
  - Friendly `yt-dlp` error mapper (`private`, `members-only`, `age-restricted`, `bot check`, `unavailable/deleted`, `region-locked`, `upcoming live/premiere`, `missing FFmpeg`, `HTTP 429`).
- **Full Video Metadata & Quality Tiers**
  - Thumbnail, title, channel, duration (`duration_string`), view count, upload date (`YYYY-MM-DD`), live indicator, and external **Open Source** link.
  - URL bar **Paste from clipboard** & **Clear** buttons + **Skeleton loading** preview during inspection.
  - Dynamic resolution buckets (`2160p 4K`, `1440p 2K`, `1080p FHD`, `720p HD`, `480p / 360p / 240p / 144p SD`), max **FPS badge** (`60fps`), and per-container **estimated output size** (`MP4` vs `WebM`).
- **Video Download Mode**
  - Dynamic quality selector + container selector (`MP4` preferring H.264/avc1 + M4A with VP9/AV1 fallback, or `WebM`).
  - Live **Est. Output** size readout before starting.
  - Filename format: `<Title> [<height>p].<ext>`.
- **Audio Extraction Mode**
  - Format selector (`MP3` / `M4A`) + bitrate selector (`Best`, `320 kbps`, `192 kbps`, `128 kbps`).
  - Filename format: `<Title> [<bitrate>k].<ext>` (omits suffix for `Best`).
- **Direct Subtitle Download**
  - Manual (Official) and Auto-generated track groups with searchable language filter across **all** tracks (no 40-track cap).
  - Format selector: **`.srt`** or **`.vtt`** (with FFmpeg fallback conversion if `skip_download=True` returns VTT).
  - Filename format: `<Title>.<lang>.<ext>`.
- **Download Streaming, Safety & Cleanup**
  - Live SSE progress (`queued` → `preparing` → `downloading` → `merging` → `ready` / `cancelled` / `error`) with **24-segment LED meter**, percentage, transfer speed (`MB/s` / `KB/s`), ETA, stage text, and **Abort** button.
  - UUID-validated download job IDs (prevents path traversal).
  - Windows-safe filename sanitization (NFKC normalization, strips illegal chars, guards reserved device names `CON`/`PRN`/`AUX`/`NUL`/`COM1-9`/`LPT1-9`) + **RFC 5987 Unicode `Content-Disposition`** header.
  - **Zero Temp Clutter:** streams completed file directly to browser Downloads and deletes temp folder immediately via Starlette `BackgroundTask`, plus startup/shutdown purge and a periodic 10-minute TTL sweeper (30-minute TTL for abandoned jobs).

### 4.2 From `youtube_srt` (SubForge SRT Studio)
- **Dual Input Sources**
  - **YouTube Link** (auto-inspects pasted URLs after 550 ms debounce, plus manual Inspect trigger).
  - **Local File Upload** (drag-and-drop or file picker for `.mp4`, `.mkv`, `.mov`, `.webm`, `.avi`, `.m4v`, `.flv`, `.ts`, `.mp3`, `.wav`, `.m4a`, `.flac`, `.ogg`, `.opus`, `.aac`, `.wma` up to 2 GB).
- **GPU Whisper Audio-to-SRT Pipeline**
  - Windows CUDA DLL auto-registration (`nvidia/cublas/bin`, `nvidia/cudnn/bin`) + automatic CPU `int8` fallback.
  - YouTube audio download with automatic `403` fallback client (`android_vr`, `web`) + `js_runtimes` / `remote_components` support.
  - FFmpeg 16 kHz mono WAV extraction + `ffprobe` duration check.
  - **4 VRAM-aware model presets** for 6 GB VRAM:
    - `small` (`float16`, ~1.5 GB)
    - `medium` (`float16`, ~3.0 GB)
    - `large-v3-turbo` (`float16`, ~3.5 GB — **default**)
    - `large-v3` (`int8_float16`, ~4.5 GB)
  - Model caching with explicit unload + `gc.collect()` before model switching.
  - **Silero VAD filter** toggle (`vad_filter=True` default).
  - **Spoken Language selector** (`Auto-detect` + Mandarin `zh`, Cantonese `yue`, English, Japanese, Korean, Spanish, French, German, Vietnamese, Thai, Indonesian, Malay).
  - **Chinese Hanzi & Cue Hygiene (`chinese.py` + `srt.py`):**
    - `Simplified (简体中文 • OpenCC t2s)` with minimal single-token prompt (`简体中文。`).
    - `Traditional (繁體中文 • OpenCC s2twp)` with minimal single-token prompt (`繁體中文。`).
    - `Auto (Raw Whisper Output)`.
    - Whisper full-width pause artifact cleanup (`０`/`Ｖ`/`\ufffd`), CJK inter-space removal, crisp Chinese punctuation normalization.
    - Word-level timestamp cue splitting with natural pauses, DTW leading/trailing orphan re-attachment, **jieba word-aware CJK boundary splitting** (avoiding dangling modifiers), and cross-segment micro-duration / outro hallucination filtering.
  - Live SSE progress (`queued` → `downloading` → `extracting` → `loading_model` → `language` event with detected language + confidence → `transcribing` % → `completed` with cues + raw SRT) + cooperative Cancel.
- **Merged Existing YouTube Captions Flow**
  - Searchable track dropdown grouping **Manual (Official)** and **Auto-generated** tracks, flagging likely Pinyin Chinese tracks right in the list and displaying the amber Chinese caption warning banner.
  - Post-fetch CJK-vs-Latin heuristic detects Pinyin-only captions and shows a **one-click "Switch to GPU Whisper Transcription"** button.
  - Applies OpenCC Simplified/Traditional conversion when Chinese captions are fetched.
  - Side-by-side actions:
    1. **Open in SRT Editor** — parses VTT/SRT with rolling-caption deduplication, converts script via OpenCC, and loads directly into the editor.
    2. **Quick Download (`.srt` / `.vtt`)** — downloads immediately to browser Downloads via the download pipeline (respecting selected `.srt`/`.vtt` format and optional OpenCC normalization).
- **Interactive SRT Editor (Right Panel)**
  - **Cue-by-Cue Editor:** edit start/end timestamps & text, live char count per cue, insert cue below, delete cue, automatic renumbering.
  - **Raw `.srt` View Toggle:** edit raw SRT directly and sync back to cues.
  - **Find & Replace** drawer with live replacement counter.
  - **UTF-8 BOM** toggle (for Windows media players).
  - **Copy to Clipboard**, **Download `.srt`**, and **Download `.vtt`** (client-side WebVTT export of edited cues).

---

## 5. Unified UI Layout & User Flow (Midnight Bento Glass + LED Telemetry)

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│ HEADER: TubeForge Studio     [RTX 4050 • CUDA] [FFmpeg OK] [yt-dlp 2025.x]   │
├──────────────────────────────────────┬───────────────────────────────────────┤
│ LEFT COLUMN (5/12)                   │ RIGHT COLUMN (7/12)                   │
│                                      │                                       │
│ 1. Source Tabs                       │ Interactive SRT Editor                │
│    [ YouTube Link ] [ Local File ]   │  • Title + Detected Lang + Cue Count  │
│                                      │  • [Cue Editor] [Raw .srt] [Find]     │
│ 2. URL Input (Paste/Clear/Inspect)   │  • [Copy] [Download .srt] [.vtt]      │
│    └─ Inspected Video Preview Card   │  • UTF-8 BOM toggle                   │
│       (Thumb, Duration, Channel,     │  • Scrollable cue cards or raw editor │
│        Views, Date, Open Source,     │                                       │
│        Chinese Caption Warning)      │                                       │
│                                      │                                       │
│ 3. Action Tabs (for YouTube)         │                                       │
│    [ Video ] [ Audio ] [ Subtitles ] │                                       │
│    • Video: Quality + MP4/WebM + Est │                                       │
│    • Audio: MP3/M4A + Bitrate        │                                       │
│    • Subtitles:                      │                                       │
│        - GPU Whisper (Model/Lang/    │                                       │
│          OpenCC/VAD)                 │                                       │
│        - Existing Captions (Search   │                                       │
│          Manual/Auto + .srt/.vtt +   │                                       │
│          Open in Editor / Download)  │                                       │
│                                      │                                       │
│ 4. Independent Live Progress Trays   │                                       │
│    • Download Tray (24-seg LED bar,  │                                       │
│      Speed, ETA, Stage, Abort)       │                                       │
│    • GPU Transcription Tray (Stage,  │                                       │
│      Progress %, Lang Badge, Cancel) │                                       │
└──────────────────────────────────────┴───────────────────────────────────────┘
```

### Key UX Details
- **Same-video chaining:** Downloading a `1080p MP4` does not clear the inspected video card. Switching from **Video** → **Subtitles** immediately lets you generate or fetch subtitles for the same video without re-pasting or re-inspecting.
- **Local File tab:** Hides the Video/Audio YouTube download tabs and directly shows the **GPU Whisper Transcription** settings + Generate button.
- **Concurrent progress visibility:** Because downloads and Whisper jobs run independently:
  - Starting a Video/Audio download opens the **Download Tray** (with the 24-segment LED meter, speed, ETA, and Abort button) and does **not** disable the Whisper transcription button.
  - Starting a Whisper transcription opens the **Transcription Tray** (stage, percentage, detected language badge, Cancel button) and does **not** disable starting a Video/Audio download.
  - When a download reaches `ready`, the frontend automatically triggers the browser download via `GET /api/downloads/{job_id}/file` and shows a brief "Saved to Downloads" confirmation state.

---

## 6. Project Structure

```text
youtube_studio/
├── plan.md
├── README.md
├── start.bat                             # One-click Windows launcher (setup check, build check, free port, open browser)
├── .gitignore
├── backend/
│   ├── requirements.txt                  # Unified Python deps (FastAPI, yt-dlp, faster-whisper, OpenCC, jieba, CUDA, pytest, httpx)
│   ├── __init__.py
│   ├── main.py                           # FastAPI app, lifespan cleanup, REST + SSE routes, SPA static serving
│   ├── config.py                         # Paths, URL host allowlist, download/GPU concurrency, model VRAM presets, upload limits
│   ├── schemas.py                        # Combined Pydantic schemas (Health, Unified YouTubeInfo, Download, Transcription, Cues)
│   ├── utils/
│   │   ├── __init__.py
│   │   └── filenames.py                  # Windows-safe sanitize_filename + RFC 5987 Content-Disposition
│   ├── services/
│   │   ├── __init__.py
│   │   ├── validator.py                  # YouTube URL validation, host allowlist & canonical normalization
│   │   ├── gpu_env.py                    # Windows CUDA DLL registration, GPU/VRAM detection, FFmpeg/yt-dlp checks
│   │   ├── youtube.py                    # Unified yt-dlp service: combined info (qualities + captions + Pinyin), audio download w/ 403 fallback, caption fetch
│   │   ├── downloader.py                 # Video/Audio/Subtitle yt-dlp + FFmpeg download execution with progress & cancel hooks
│   │   ├── media.py                      # FFmpeg 16 kHz mono WAV extraction & ffprobe duration check
│   │   ├── chinese.py                    # Whisper prompts, OpenCC (t2s/s2twp), jieba word boundaries, artifact cleanup, Pinyin detector
│   │   ├── srt.py                        # Timestamp helpers, word-aware cue splitting, postprocess hygiene, VTT/SRT parser & serializer
│   │   ├── transcriber.py                # faster-whisper CUDA/CPU wrapper, model cache & safe VRAM unload
│   │   ├── download_jobs.py              # ThreadPoolExecutor(max_workers=3) download job lifecycle, SSE pub/sub, immediate + TTL temp cleanup
│   │   └── transcription_jobs.py         # ThreadPoolExecutor(max_workers=1) GPU job queue, SSE pub/sub, temp cleanup
│   ├── tests/
│   │   ├── test_validator.py             # URL parsing, allowlist, playlist rejection
│   │   ├── test_extractor.py             # Quality tiers, size estimation, subtitle sorting, Pinyin warnings, error mapping
│   │   ├── test_filenames.py             # Windows reserved names, Unicode RFC 5987 headers
│   │   ├── test_srt_chinese.py           # Cue splitting, jieba boundaries, OpenCC, VTT/SRT deduplication
│   │   └── test_api.py                   # Health, info, download SSE + file cleanup, transcription SSE + cancel, concurrent jobs
│   └── temp/                             # Gitignored; temp/downloads/ and temp/transcribe/ auto-cleaned
└── frontend/
    ├── package.json                      # React 19, Vite 6, TypeScript 5.7, Tailwind CSS v4, @phosphor-icons/react
    ├── vite.config.ts                    # Dev proxy /api -> http://127.0.0.1:8000
    ├── tsconfig.json
    ├── index.html
    └── src/
        ├── main.tsx
        ├── index.css                     # Midnight Bento Glass theme + 24-segment LED meter styles
        ├── App.tsx                       # Unified state: shared source/inspection + independent download & transcription streams
        ├── types/
        │   └── studio.ts                 # Shared TypeScript interfaces for Health, VideoInfo, Downloads, Transcription, Cues
        ├── api/
        │   └── client.ts                 # REST + SSE client helpers for /api/youtube/info, /api/downloads/*, /api/transcribe/*
        ├── utils/
        │   └── media.ts                  # Duration/size/date formatting, SRT & VTT serialization/parsing, browser file download
        └── components/
            ├── Header.tsx                # App branding + live CUDA GPU, FFmpeg, yt-dlp status pills
            ├── SourceInput.tsx           # YouTube URL (Paste/Clear/Auto-inspect/Skeleton/Rich Preview) & Local File Upload tabs
            ├── ActionPanel.tsx           # 3-way YouTube Action Tabs: Video | Audio | Subtitles
            ├── VideoOptions.tsx          # Resolution tiers (FPS + est. size), MP4/WebM toggle, Download Video CTA
            ├── AudioOptions.tsx          # MP3/M4A format, bitrate selector (Best/320/192/128), Download Audio CTA
            ├── SubtitleOptions.tsx       # GPU Whisper panel + Existing YouTube Captions panel (searchable Manual/Auto, Open in Editor & Quick Download .srt/.vtt)
            ├── DownloadProgressTray.tsx  # 24-segment LED meter, speed, ETA, stage, Abort button, completion notice
            ├── TranscribeProgressTray.tsx# Whisper stage progress, detected language badge, Pinyin warning + one-click GPU switch, Cancel button
            └── SrtEditor.tsx             # Cue editor, Raw .srt toggle, Find & Replace, UTF-8 BOM, Copy, Download .srt & .vtt
```

---

## 7. Unified API Contract

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Returns GPU name, VRAM, CUDA availability, FFmpeg path/status, `yt-dlp` version, loaded Whisper model, active transcription job ID, and active download count |
| `GET` | `/api/models` | Lists available Whisper model presets (`small`, `medium`, `large-v3-turbo`, `large-v3`) with VRAM estimates |
| `POST` | `/api/youtube/info` | Validates URL via host allowlist, performs a **single** `yt-dlp` inspection, returns title, channel, duration, view count, upload date, `is_live`, `video_qualities` (with MP4/WebM size estimates & FPS), `subtitles` (`manual` + `auto` with `is_chinese` & `likely_pinyin`), and `chinese_caption_warning` |
| `POST` | `/api/downloads` | Starts a Video (`quality`, `video_format`), Audio (`audio_format`, `audio_bitrate`), or Quick Subtitle (`subtitle_lang`, `subtitle_source`, `subtitle_format`, optional `chinese_script`) download job → returns `{ job_id }` |
| `GET` | `/api/downloads/{job_id}/events` | SSE stream emitting `queued`, `preparing`, `downloading`, `merging`, `ready`, `cancelled`, `error` with `percent`, `speed`, `eta`, `stage`, `filename` |
| `GET` | `/api/downloads/{job_id}/file` | Streams completed file with RFC 5987 Unicode `Content-Disposition` and deletes temp folder immediately via `BackgroundTask` |
| `DELETE` | `/api/downloads/{job_id}` | Aborts an active download job and cleans up its temp directory |
| `POST` | `/api/transcribe/youtube` | Starts a YouTube transcription or "Open in Editor" caption job (`url`, `mode: "audio" \| "captions"`, `model`, `language`, `chinese_script`, `vad_filter`, `caption_lang`, `caption_source`) → returns `{ job_id }` |
| `POST` | `/api/transcribe/upload` | Accepts `multipart/form-data` (`file` up to 2 GB + transcription options) → returns `{ job_id }` |
| `GET` | `/api/transcribe/{job_id}` | Polls current transcription job status/result |
| `GET` | `/api/transcribe/{job_id}/events` | SSE stream emitting `progress`, `language`, `complete` (with structured `cues` + raw `srt`), `cancelled`, `error` |
| `POST` | `/api/transcribe/{job_id}/cancel` | Cooperatively cancels a queued or running transcription job |

---

## 8. Implementation Phases

### Phase 1: Project Scaffold & Environment Setup
1. Create `c:\Users\kmin3\Desktop\Antigravity\youtube_studio` directory structure, `.gitignore`, and `backend/requirements.txt`.
2. Create `backend/.venv` and install all dependencies (FastAPI, Uvicorn, `yt-dlp`, `faster-whisper`, `opencc-python-reimplemented`, `jieba`, `nvidia-cublas-cu12`, `nvidia-cudnn-cu12`, `python-multipart`, `pytest`, `httpx`).
3. Verify CUDA GPU detection (`ctranslate2` sees RTX 4050) and FFmpeg/`yt-dlp` availability.

### Phase 2: Unified Backend Services
1. Port and unify `config.py`, `schemas.py`, `utils/filenames.py`, and `services/validator.py`.
2. Merge `youtube_download/app/services/extractor.py` + `youtube_srt/backend/services/youtube.py` into `backend/services/youtube.py`:
   - Single `yt-dlp` inspection producing **both** `video_qualities` and full `manual`/`auto` caption lists with Pinyin checks.
   - Retain `js_runtimes` / `remote_components`, `403` fallback client for audio downloads, and friendly `map_ytdlp_error`.
3. Port `downloader.py` (video, audio, and direct `.srt`/`.vtt` subtitle downloads with optional OpenCC conversion on Chinese direct subtitle downloads).
4. Port `gpu_env.py`, `media.py`, `chinese.py`, `srt.py`, and `transcriber.py` intact (preserving all jieba word-boundary splitting, DTW orphan fixes, and VRAM safeguards).
5. Implement independent job managers:
   - `download_jobs.py` (`max_workers=3`, UUID validation, immediate `BackgroundTask` file deletion, startup/shutdown purge, 10-min periodic TTL sweeper).
   - `transcription_jobs.py` (`max_workers=1`, GPU lock, event history replay for late SSE subscribers, temp cleanup).
6. Wire all endpoints and lifespan startup/shutdown tasks in `backend/main.py`.

### Phase 3: Unified React Frontend (Midnight Bento Glass + LED Telemetry)
1. Scaffold `frontend/` with Vite + React 19 + TypeScript + Tailwind CSS v4 + `@phosphor-icons/react`.
2. Build Midnight Bento Glass styling in `index.css` plus the 24-segment cyan/emerald LED meter styles for downloads.
3. Implement components:
   - `Header.tsx`: CUDA GPU, FFmpeg, and `yt-dlp` live badges.
   - `SourceInput.tsx`: YouTube URL (Paste/Clear/Auto-inspect/Skeleton/Rich Video Card with views, upload date, duration, Open Source link, Pinyin warning) and Local File dropzone.
   - `ActionPanel.tsx` + `VideoOptions.tsx` + `AudioOptions.tsx` + `SubtitleOptions.tsx` (with searchable Manual/Auto subtitle list and side-by-side **Open in Editor** + **Quick Download `.srt`/`.vtt`**).
   - `DownloadProgressTray.tsx` (24-segment LED meter, speed, ETA, Abort) and `TranscribeProgressTray.tsx` (stage progress, detected language badge, Pinyin GPU switch, Cancel) operating independently.
   - `SrtEditor.tsx`: Cue editor, Raw `.srt` view, Find & Replace, UTF-8 BOM, Copy, Download `.srt`, and Download `.vtt`.
4. Build production bundle (`npm run build` → `frontend/dist`) and verify FastAPI static serving.

### Phase 4: Launcher, Tests & End-to-End Verification
1. Create `start.bat` and `README.md`.
2. Write and run automated `pytest` suite (`backend/tests/`):
   - URL validation & SSRF allowlist
   - Metadata quality tiers, size estimates, subtitle sorting, Pinyin detection, error mapping
   - Windows filename sanitization & RFC 5987 headers
   - SRT/Chinese cue splitting & VTT parsing
   - FastAPI API routes (health, downloads SSE + temp cleanup, transcription SSE + cancel)
3. Run end-to-end live verification against the running local server:
   - `/api/health` confirms RTX 4050 CUDA + FFmpeg + `yt-dlp`.
   - Inspect a YouTube URL once → verify video qualities + manual/auto captions + Pinyin warnings appear together.
   - Download a YouTube video (MP4) and audio (MP3) → verify 24-segment LED progress, browser download, and immediate temp deletion.
   - Run a GPU Whisper transcription **while** a media download is active → confirm both progress independently without VRAM errors.
   - Test Existing YouTube Captions both ways: **Open in SRT Editor** (with OpenCC + `.srt`/`.vtt` export) and **Quick Download**.
   - Test Local File upload → Whisper transcription → SRT editing & export.
