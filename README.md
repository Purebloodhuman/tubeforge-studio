# TubeForge Studio

Unified local Windows desktop web application combining **YouTube 4K video, audio, and subtitle downloading** with **GPU/CPU-accelerated `faster-whisper` transcription**, **OpenCC Chinese script normalization**, and a **live-streaming interactive SRT/VTT subtitle editor**.

**Website:** https://purebloodhuman.github.io/tubeforge-studio/ · **Releases:** [GitHub Releases](https://github.com/Purebloodhuman/tubeforge-studio/releases/latest) · **License:** [GPL-3.0](LICENSE)

---

## Features

- **Instant YouTube Inspection & Metadata Cache:** Paste any YouTube link (instant 0 ms inspect on Paste / `Ctrl+V` with 5-minute cached metadata lookup) to load video resolutions/sizes, FPS, channel/views/upload date, and all manual/auto caption tracks with Chinese Pinyin detection.
- **Video Download:** Dynamic resolution picker (up to true 4K / 60fps in MP4 & WebM or Best Available) with accurate direct-HTTPS output size estimates, 24-segment LED progress meter (cyan download → amber FFmpeg merge → emerald ready), transfer speed/ETA, mid-download Abort, and immediate temp cleanup.
- **Audio Extraction:** **MP3** and **M4A (AAC)** extraction (zero-reencode native `.m4a` copy + fast LAME MP3 encoding) with selectable bitrates (`Best`, `320`, `192`, `128 kbps`) and estimated output size.
- **GPU & CPU Whisper Subtitle Generation:** Local `faster-whisper` (`small`, `medium`, `large-v3-turbo`, `large-v3` tuned for 6 GB VRAM with `int8_float16`, language-safe batched GPU inference, single-pass language detection, and silent background warm-up when cached locally) from YouTube URLs or **zero-copy native local file picker** (plus drag-and-drop fallback up to 2 GB). Includes an in-app **Compute Device selector (`Auto` / `GPU CUDA` / `CPU int8`)**, smart default model (`large-v3-turbo` on GPU, `small` on CPU-only PCs), Silero VAD, contextual OpenCC Simplified/Traditional Chinese script selector (shown only for Auto-detect & Chinese), and `jieba` word-aware cue splitting.
- **Merged Existing YouTube Captions:** Searchable Manual & Auto track picker with Pinyin-only detection, OpenCC conversion (for Chinese tracks), and side-by-side **Open in Editor** and **Quick Download (`.srt` / `.vtt`)**.
- **Live-Streaming Interactive SRT/VTT Editor:** Cues stream live into the editor as Whisper finishes each segment, with cue-by-cue editing, Raw `.srt` view, Find & Replace, UTF-8 BOM toggle, Copy to Clipboard, and `.srt` + `.vtt` export.
- **Independent Concurrency:** Download up to 3 media files simultaneously while a Whisper transcription runs in its dedicated queue.

---

## Quick Start for Users (Windows 10/11 64-bit — No Node.js Required)

**Download Page:** https://purebloodhuman.github.io/tubeforge-studio/

- **Option A — Windows Installer (Recommended):** Download **`TubeForge-Studio-Setup-v0.4.2-Windows.exe`** from [GitHub Releases](https://github.com/Purebloodhuman/tubeforge-studio/releases/latest) and run it. Installs cleanly per-user into `%LOCALAPPDATA%\TubeForge Studio` (no Admin UAC prompt), creates **Desktop**, **Start Menu**, **Update yt-dlp**, and **Uninstall** shortcuts, and preserves your Python environment on upgrades.
- **Option B — Portable ZIP:** Download **`TubeForge-Studio-v0.4.2-Windows.zip`**, unzip it anywhere (e.g. `C:\Apps\TubeForge-Studio`), and double-click **`start.bat`**.
- **First-time automatic setup (`setup.ps1`):**
  - Checks **Python 3.11–3.13** and **FFmpeg** (installing via `winget` if missing, or using bundled `tools\ffmpeg\bin` if present).
  - Creates `backend\.venv` and installs core Python packages.
  - **Auto-detects NVIDIA GPU (`nvidia-smi`):** installs CUDA 12 libraries (~1.2 GB) only if an NVIDIA GPU is present; otherwise skips CUDA for a fast CPU-only (`int8`) setup.
  - Opens **TubeForge Studio** in a standalone desktop window (Edge/Chrome app mode) on the first available local port (`8000+`).
- **Windows SmartScreen note:** Because TubeForge Studio is a free, unsigned open-source app, Windows may show *"Windows protected your PC"* on first run. Click **More info → Run anyway** (or inspect the full source code in this repository).

### Launch Options
```bat
start.bat              :: Standalone desktop window on first free port (8000+)
start.bat 8010         :: Use a specific port
start.bat --browser    :: Open in your normal browser tab instead of app window
```

### Setup Overrides (Optional)
```powershell
powershell -ExecutionPolicy Bypass -File setup.ps1 -CpuOnly    # Skip CUDA even on NVIDIA GPUs
powershell -ExecutionPolicy Bypass -File setup.ps1 -ForceCuda  # Force install CUDA libraries
```

---

## Developer Setup (Cloning the GitHub Repo)

If you clone the source repo directly (where `frontend/dist` is gitignored), you’ll also need **Node.js 20+** so `setup.ps1` can build the React frontend on first run:

```bat
git clone https://github.com/Purebloodhuman/tubeforge-studio.git
cd tubeforge-studio
start.bat
```

### Building Release Artifacts (Portable ZIP + Windows `.exe` Installer)
Run this script to build `frontend/dist`, package the portable `.zip`, and compile the Inno Setup 6 `.exe` installer (install Inno Setup via `winget install JRSoftware.InnoSetup` if needed):

```powershell
# Standard portable ZIP + Inno Setup .exe installer
powershell -ExecutionPolicy Bypass -File scripts\build_release.ps1 -Version v0.4.2

# Portable ZIP only (skip Inno Setup .exe compilation)
powershell -ExecutionPolicy Bypass -File scripts\build_release.ps1 -Version v0.4.2 -SkipInstaller

# Self-contained ZIP + .exe with ffmpeg.exe + ffprobe.exe bundled inside tools\ffmpeg\bin
powershell -ExecutionPolicy Bypass -File scripts\build_release.ps1 -Version v0.4.2 -IncludeFfmpeg
```

### Public Download Website (`docs/`)
The static download landing page lives in `docs/index.html` and is served via **GitHub Pages** (`main` branch → `/docs`). It automatically fetches the latest GitHub Release tag, file sizes, and `.exe`/`.zip` download links.

---

## Updating `yt-dlp`

YouTube updates its player frequently. If video inspection or downloads ever stop working, click **Start Menu → TubeForge Studio → Update yt-dlp**, or double-click:

```bat
update_ytdlp.bat
```

## Running Tests

```bat
backend\.venv\Scripts\python.exe -m pytest backend\tests -v
```

---

## License

Licensed under the **GNU General Public License v3.0 (GPL-3.0)** — see [LICENSE](LICENSE) for details.
