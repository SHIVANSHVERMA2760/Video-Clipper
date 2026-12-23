# AutoShorts — Local-First Video Clipper Studio

A local-first full-stack web app for turning long `.mkv` / `.mp4` videos (gaming, movies, web series, and anime) into **9:16 vertical** or **16:9 horizontal** clips (`1080p` / `4K`) with automatic layout detection, styled animated captions, 50-language transcription & English translation, manual timestamp cutting, and vertical video merging.

All processing runs locally on your machine — no video uploads, no accounts, no cloud storage required.

---

## Key Features

- **3 Workflows:**
  - **AI Shots** — Full-timeline clip curation (15 to 200 clips) combining audio dynamics, optical flow, camera cuts, and 52-blendshape MediaPipe emotion/behavior scoring. Uses **Gemini 2.5 Flash** when `GEMINI_API_KEY` is set, or a 100% offline local engine otherwise.
  - **Manual Cut** — Cut exact timestamp ranges (`MM:SS` / `HH:MM:SS`) with a configurable max clip cap (`15–200`), audio track selector, layout/effect options, and optional captions.
  - **Merge Studio** — Stack any two videos vertically (`top` + `bottom`) in 9:16 with custom split ratio, `fill` / `fit` blurred background, divider color/height, audio mix choice, effects, captions, and `15–200` clip cap.
- **Universal Hardware Auto-Detection:** Automatically selects Dedicated GPU → Integrated GPU → All-Core CPU (`h264_nvenc`, AMF, QSV, VideoToolbox, VAAPI, or `libx264`), with CPU-decode + GPU-encode retry before CPU fallback.
- **Fast Ambient Blur:** Downscaled background blur pipeline keeps `cinematic_blur` and `fit` renders fast at both `1080p` and `4K`.
- **Smart Layouts & Dynamic Reframing:** `auto`, `cinematic_blur`, `streamer_split`, `podcast` (2-speaker split), and `single` smooth face-tracking pan/zoom via MediaPipe + FFmpeg `sendcmd`.
- **Captions, Colors & Translation:**
  - 14 animated `.ass` caption presets (plus `Off`), custom text & active-word highlight hex colors, position (`top` / `middle` / `bottom`), and font size (`12–30px`).
  - **50 world languages** (including Hindi, English, Japanese, Korean, Spanish, French, Arabic, Bengali, Marathi, Telugu, Tamil, Urdu, Gujarati, Kannada, Malayalam, Punjabi, and more) for embedded subtitle matching and `faster-whisper` transcription.
  - **Offline English translation** via local Whisper (`task="translate"`), plus optional Gemini translation for non-English target languages.
- **Live Backend Logic Monitor (`/monitor.html`):** Standalone auto-refreshing monitor tab showing the 4-stage pipeline flow, hardware/encoder profile, active job & clip counts, and filterable backend logs.
- **Projects & Trash Bin:** Organize outputs into custom folders per project, with soft-delete Trash/Restore and direct MP4 download.

---

## Security & Privacy Defaults

- **Local-only binding:** Server binds to `127.0.0.1:8000` (never exposed publicly by default).
- **Hardened HTTP layer:** `TrustedHostMiddleware` (DNS rebinding defense), strict `Content-Security-Policy` (`script-src 'self'`), `X-Frame-Options: DENY`, `Cross-Origin-Opener-Policy: same-origin`, `Cross-Origin-Resource-Policy: same-origin`, `Cache-Control: no-store` on `/api/`, and a **2 MB** request body limit.
- **Safe input handling:** Strict allowlist/regex validation on styles, effects, hex colors, language codes, and clip counts; UUID-verified job directory cleanup; `.mp4`-only media streaming; `yt-dlp` HTTPS hostname allowlist + `--` argument separator.
- **No API docs exposed by default:** Set `ENABLE_API_DOCS=1` only if you want local `/api/docs`.
- **Zero secrets in git:** `.env`, `*.db`, `outputs/`, `test_media/`, media files, `.venv/`, `node_modules/`, `frontend/dist/`, and `tools/` binaries are all ignored in [.gitignore](.gitignore).

---

## Requirements

- **Python 3.11+**
- **Node.js 18+** (for building the frontend UI)
- **FFmpeg & FFprobe** (in system `PATH`, placed in `tools/ffmpeg/`, or set via `FFMPEG_PATH` / `FFPROBE_PATH` in `.env`)
- *(Optional)* NVIDIA GPU with recent drivers for NVENC + CUDA acceleration

---

## Quick Start

### 1. Clone & Configure Environment

```bash
git clone <your-repo-url>
cd <repo-folder>
cp .env.example .env
```

Edit `.env` only if you want to customize options (everything has safe defaults; leave `GEMINI_API_KEY` empty for 100% offline mode and leave `OUTPUT_DIR` empty to save into `./outputs`).

### 2. Install Backend Dependencies

**Windows (PowerShell):**
```powershell
python -m venv backend\.venv
.\backend\.venv\Scripts\pip install -r backend\requirements.txt
```

**macOS / Linux:**
```bash
python3.11 -m venv backend/.venv
source backend/.venv/bin/activate
pip install -r backend/requirements.txt
```

### 3. Build Frontend

```bash
cd frontend
npm install
npm run build
cd ..
```

### 4. Run the App

**Windows:** Double-click `start.bat` — it runs environment diagnostics, starts the server on `http://localhost:8000`, and opens both the Studio tab and the Backend Logic Monitor (`/monitor.html`).

**macOS / Linux / Manual:**
```bash
cd backend
uvicorn main:app --host 127.0.0.1 --port 8000
```

Then open:
- **Studio:** `http://localhost:8000/`
- **Backend Logic Monitor:** `http://localhost:8000/monitor.html`

---

## Project Layout

```text
├── backend/
│   ├── main.py                    # FastAPI app, security middleware, static mounts
│   ├── config.py                  # Portable env config, hardware & resolution presets
│   ├── database.py                # SQLite state (projects, jobs, clips, logs, settings)
│   ├── check_env.py               # Hardware & binary diagnostics
│   ├── requirements.txt           # Python dependencies
│   ├── routes/api.py              # REST API & SSE endpoints with strict validation
│   └── pipeline/
│       ├── audio_extractor.py     # ffprobe metadata & 16kHz WAV streaming
│       ├── transcriber.py         # Embedded subs, 50-language Whisper & translation
│       ├── scene_analyzer.py      # Optical flow + 52-blendshape emotion AI
│       ├── ai_curator.py          # Gemini 2.5 Flash + offline local clip ranking
│       ├── layout_detector.py     # Auto layout detection (MediaPipe)
│       ├── speaker_detector.py    # Active speaker mouth/RMS tracking
│       ├── reframer.py            # Smooth face-tracking FFmpeg sendcmd generator
│       ├── video_editor.py        # Fast blur, .ass captions & GPU/CPU FFmpeg render
│       ├── video_merger.py        # Top/bottom 9:16 video merger
│       ├── hardware.py            # Cross-platform GPU/iGPU/CPU auto-detection
│       ├── orchestrator.py        # 4-stage sequential/parallel pipeline coordinator
│       └── models/                # Local MediaPipe models (~4 MB)
├── frontend/
│   ├── public/monitor.html        # Standalone Backend Logic Monitor page
│   ├── public/monitor.js          # CSP-safe live monitor polling script
│   ├── src/
│   │   ├── App.jsx                # Main dashboard & toast notifications
│   │   ├── api.js                 # Backend API client
│   │   ├── constants/captionOptions.js
│   │   └── components/            # Modals, ErrorBoundary, CaptionSettingsSection
│   ├── vite.config.js             # Dev server proxy (/api & /outputs -> :8000)
│   └── package.json
├── start.bat                      # Windows 1-click launcher (opens Studio + Monitor)
├── .env.example                   # Portable configuration template
└── .gitignore                     # Excludes secrets, DBs, media, venvs & build outputs
```

---

## Contributing / Local Development

For frontend hot-reload during development, run the backend on port `8000` and Vite on port `5173` (already proxied to `127.0.0.1:8000` in `frontend/vite.config.js`):

```bash
cd frontend
npm run dev
```

Before committing, verify `.env`, `outputs/`, and `*.db` remain untracked (`git status`).
