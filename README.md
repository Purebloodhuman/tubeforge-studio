# TubeForge Studio

Unified local Windows web application combining **YouTube video, audio, and subtitle downloading** with **GPU-accelerated `faster-whisper` transcription**, **OpenCC Chinese script normalization**, and an **interactive SRT/VTT subtitle editor**.

---

## Features

- **Instant YouTube Inspection & Metadata Cache:** Paste any YouTube link (instant 0 ms inspect on Paste/Ctrl+V with 5-minute cached metadata lookup) to load video resolutions/sizes, FPS, channel/views/upload date, and all manual/auto caption tracks with Chinese Pinyin detection.
- **Video Download:** Dynamic resolution picker (up to 4K / 60fps or Best Available) with **MP4** and **WebM** containers, estimated output sizes, 24-segment LED progress meter (cyan download → amber FFmpeg merge → emerald ready), transfer speed/ETA, mid-download Abort, and immediate temp cleanup.
- **Audio Extraction:** **MP3** and **M4A (AAC)** extraction (zero-reencode native `.m4a` copy + fast LAME MP3 encoding) with selectable bitrates (`Best`, `320`, `192`, `128 kbps`) and estimated output size.
- **GPU & CPU Whisper Subtitle Generation:** Local `faster-whisper` (`small`, `medium`, `large-v3-turbo`, `large-v3` tuned for 6 GB VRAM with `int8_float16`, language-safe batched GPU inference, single-pass language detection, and silent background warm-up when cached locally) from YouTube URLs or **zero-copy native local file picker** (plus drag-and-drop fallback up to 2 GB). Includes an in-app **Compute Device selector (`Auto` / `GPU CUDA` / `CPU int8`)**, smart default model (`large-v3-turbo` on GPU, `small` on CPU-only PCs), Silero VAD, OpenCC Simplified/Traditional Chinese conversion, and `jieba` word-aware cue splitting.
- **Merged Existing YouTube Captions:** Searchable Manual & Auto track picker with Pinyin-only detection, OpenCC conversion, and side-by-side **Open in Editor** and **Quick Download (`.srt` / `.vtt`)**.
- **Live-Streaming Interactive SRT/VTT Editor:** Cues stream live into the editor as Whisper finishes each segment, with cue-by-cue editing, Raw `.srt` view, Find & Replace, UTF-8 BOM toggle, Copy to Clipboard, and `.srt` + `.vtt` export.
- **Independent Concurrency:** Download up to 3 media files simultaneously while a GPU Whisper transcription runs in its dedicated queue.

---

## Quick Start for Users (Windows — No Node.js Required)

**Download Page:** https://purebloodhuman.github.io/tubeforge-studio/

- **Option A — Windows Installer (Recommended):** Download **`TubeForge-Studio-Setup-v0.5-Windows.exe`** from [GitHub Releases](https://github.com/Purebloodhuman/tubeforge-studio/releases/latest) and run it (creates Desktop & Start Menu shortcuts, installs per-user with no Admin prompt, and auto-detects NVIDIA GPU vs CPU on first launch).
- **Option B — Portable ZIP:** Download **`TubeForge-Studio-v0.5-Windows.zip`**, unzip it anywhere (e.g. `C:\Apps\TubeForge-Studio`), and double-click **`start.bat`**.
   - On first run, `setup.ps1` automatically:
     - Checks Python 3.11+ and FFmpeg (installing via `winget` if missing, or using bundled `tools\ffmpeg\bin` if present).
     - Creates `backend\.venv` and installs core Python packages.
     - **Auto-detects NVIDIA GPU (`nvidia-smi`):** installs CUDA 12 libraries (~1.2 GB) only if an NVIDIA GPU is present; otherwise skips CUDA for a fast CPU-only setup.
   - Opens **TubeForge Studio** in a standalone desktop window (Edge/Chrome app mode) on the first available local port.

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

### Building a Portable GitHub Release ZIP
Run this on your machine to build `frontend/dist` and package a clean ZIP ready for GitHub Releases:

```powershell
# Standard portable ZIP + Inno Setup .exe installer
powershell -ExecutionPolicy Bypass -File scripts\build_release.ps1 -Version v0.5

# Self-contained ZIP + .exe with ffmpeg.exe + ffprobe.exe bundled inside tools\ffmpeg\bin
powershell -ExecutionPolicy Bypass -File scripts\build_release.ps1 -Version v0.5 -IncludeFfmpeg
```

---

## Updating `yt-dlp`

YouTube updates its player frequently. If video inspection or downloads ever stop working, double-click:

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
