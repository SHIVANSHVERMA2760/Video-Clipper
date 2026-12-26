<div align="center">

# 🎬 AutoShorts — Local-First AI Video Clipper Studio

**Turn long-form `.mkv` / `.mp4` videos into ready-to-post 9:16 vertical or 16:9 horizontal clips — 100% locally on your own hardware.**

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/Frontend-React%2018%20%2B%20Vite-61DAFB?logo=react&logoColor=black)
![FFmpeg](https://img.shields.io/badge/Media-FFmpeg%20%2B%20NVENC-007808?logo=ffmpeg&logoColor=white)
![Local LLM](https://img.shields.io/badge/Offline%20LLM-Qwen2.5--3B%20GGUF-6E56CF)
![Languages](https://img.shields.io/badge/Languages-50%20%2B%20Hinglish-4B7EC2)
![Privacy](https://img.shields.io/badge/Mode-Local--First%20%26%20Offline-4D9A73)

<br />

*No cloud uploads · No login required · No external tracking · GPU/CPU auto-detected*

</div>

---

## ✨ Visual System Architecture

```mermaid
flowchart TD
    A["Local Video Files (.mkv / .mp4)"] --> B["Disk-Streaming Input (No Full-RAM Upload)"]

    subgraph UI["Standalone Desktop App (desktop_app.py / React + Vite)"]
        U1["AI Shots (15-200 clips)"]
        U2["Manual Cut (Exact Timestamps)"]
        U3["Merge Studio (Top + Bottom 9:16)"]
        U4["Video Downloader (.mp4 / .mkv / .mp3)"]
        UM["Live Backend Monitor (/monitor.html)"]
    end

    B --> UI
    UI -->|"Validated REST + SSE (127.0.0.1:8000)"| API["FastAPI Security Layer (CSP + TrustedHost + SSRF Guard)"]

    subgraph PIPE["4-Stage Local Processing Pipeline"]
        S1["Stage 1: Audio & Probe (ffprobe + 16kHz Mono WAV)"]
        S2["Stage 2: Dialogue & Translate (50 Langs + Offline Hinglish)"]
        S3["Stage 3: Scene AI + Local Qwen2.5-3B GGUF Curator"]
        S4["Stage 4: Parallel Render (Fast Blur + .ass Captions + -14 LUFS)"]
        S1 --> S2 --> S3 --> S4
    end

    API --> S1
    S4 --> OUT["Project Output Folders + Direct MP4 Download"]
    S4 -.->|"Live status & logs (2s refresh)"| UM
```

---

## ⚡ Rendering Speed & Hardware Fallback Logic

Every clip automatically picks the fastest available hardware encoder — falling back gracefully without losing GPU encoding when a source codec resists hardware decoding:

```mermaid
flowchart LR
    H0["Auto-Detect Hardware"] --> H1["Dedicated GPU (NVENC / AMF / QSV)"]
    H1 -->|"1. Fastest"| R1["HW-Decode + GPU Encode"]
    R1 -->|"If codec fails"| R2["CPU-Decode + GPU Encode"]
    R2 -->|"If unavailable"| R3["All-Core CPU (libx264)"]
    H0 -->|"No dedicated GPU"| H2["Integrated GPU / All-Core CPU"]
    H2 --> R3
```

> **Ambient Blur Optimization (Measured on RTX 3050 6GB, 3s `1080×1920` `cinematic_blur` clip with `.ass` captions & `-14 LUFS` audio):**
>
> | Pipeline | Blur Strategy | Render Time | Speedup |
> |---|---|---:|---:|
> | Before | Full-res `boxblur=40:10` (CPU) | **14.34 s** | 1× |
> | **After** | Downscaled `270×480` → `boxblur=10:2` → bilinear upscale | **0.82 s** | **~17.5× faster** |

---

## 🛠️ The 4 Workflows

| Workflow | Best For | Key Controls |
|---|---|---|
| **AI Shots** | Movies, web series, anime, gaming VODs | Content mode (`gaming` / `movie` / `web_series` / `anime`), clip count (`15–200`), duration mix (`15s` / `30–45s` / `60–120s` / `Mix`), **offline Qwen2.5-3B-Instruct GGUF** local curator or optional Gemini 2.5 Flash |
| **Manual Cut** | Exact highlight timestamps | `MM:SS` / `HH:MM:SS` ranges, max clip cap (`15–200`), audio track selector, framing/effects, optional burned-in captions |
| **Merge Studio** | Top + bottom 9:16 split edits | Custom height split ratio, `Fill` / `Fit` blurred bg, divider height & hex color, audio source (`Top` / `Bottom` / `Both` / `Mute`), effects, captions, clip cap (`15–200`) |
| **Video Downloader** | Saving online videos or audio locally | Paste `https://` link → download as **`.mp4`**, **`.mkv`** (`best` / `1080p` / `720p` / `480p`), or **`.mp3`** (`192 kbps` audio) into `<project>/downloads/` with one-click send to AI Clips (for video) |

---

## 🤖 Optional Offline Local AI Model (Auto-Matched to Any Hardware)

AutoShorts works 100% offline with zero API keys. GitHub rejects files over 100 MB, so multi-GB `.gguf` weights are **not** stored in the repo — instead, run the built-in hardware detector to automatically download the best-fit quantized **Qwen2.5-Instruct** model for your **Windows PC (NVIDIA / AMD / Intel)**, **Mac (Apple Silicon Metal)**, or **Linux**:

```bash
python backend/setup_local_llm.py --check   # Preview recommended model for your hardware
python backend/setup_local_llm.py           # Download best-fit model into backend/pipeline/models/
```

```mermaid
flowchart LR
    D["setup_local_llm.py"] --> C{"Detect Hardware"}
    C -->|"NVIDIA >= 10 GB / Mac >= 24 GB"| M7["Qwen2.5-7B Q4_K_M (~4.7 GB)"]
    C -->|"GPU 4-9 GB / Mac 16 GB"| M3["Qwen2.5-3B Q4_K_M (~2.0 GB)"]
    C -->|"iGPU / CPU >= 8 GB RAM"| M1["Qwen2.5-1.5B Q4_K_M (~1.0 GB)"]
    C -->|"Low RAM (< 8 GB)"| M0["Qwen2.5-0.5B Q4_K_M (~0.4 GB)"]
```

| Hardware Tier | Auto-Selected Model | Size |
|---|---|---:|
| **≥ 10 GB VRAM** (or Apple Silicon **≥ 24 GB RAM**) | `qwen2.5-7b-instruct-q4_k_m.gguf` | ~4.7 GB |
| **4–9 GB VRAM** (or Apple Silicon **16 GB RAM**) | `qwen2.5-3b-instruct-q4_k_m.gguf` | ~2.0 GB |
| **< 4 GB VRAM / iGPU / CPU (≥ 8 GB RAM)** | `qwen2.5-1.5b-instruct-q4_k_m.gguf` | ~1.0 GB |
| **Low-RAM (< 8 GB RAM)** | `qwen2.5-0.5b-instruct-q4_k_m.gguf` | ~0.4 GB |

- Supports **NVIDIA CUDA** (`main_gpu=0`), **Apple Metal**, **AMD/Intel Vulkan/ROCm**, and automatic **CPU fallback**.
- Uses `llama-cpp-python` with **GBNF JSON-schema decoding**, thread locking (`_LLM_LOCK`), live `job_logs` reporting, and immediate VRAM cleanup after Stage 3.
- Automatically detected at startup and reported in `GET /api/system/status` (`integrations.local_llm_ready`).

---

## 🎨 Layouts, Captions, Effects & 50 Languages (+ Hinglish)

| Category | Options Built In |
|---|---|
| **Framing & Resolution** | `9:16` Vertical & `16:9` Horizontal at **`1080p`** or **`4K`** |
| **Smart Layouts** | `auto`, `cinematic_blur`, `streamer_split`, `podcast` (2-speaker), `single` (smooth MediaPipe + FFmpeg `sendcmd` face tracking) |
| **14 Caption Presets (+ Off)** | `tiktok_style`, `viral_word`, `highlight_yellow`, `dynamic_zoom_bold`, `netflix_bold`, `cinema_letterbox`, `dramatic_gold`, `anime_subs`, `classic_white`, `white_box`, `neon_green`, `purple_glow`, `gaming_action_focus`, `clean_podcast_split` |
| **Caption Customization** | Text color picker + hex + swatches, active-word highlight color, position (`top` / `middle` / `bottom`), font size (`12–30px`), live mini preview |
| **8 Visual Effects** | `none`, `cinematic`, `vivid`, `anime_pop`, `moody`, `bw_drama`, `warm_film`, `crisp` + optional `0.35s` audio/video fade edges |
| **50 World Languages** | English, Hindi, Chinese (Mandarin), Spanish, French, Arabic, Bengali, Portuguese, Russian, Urdu, Indonesian, German, Japanese, Marathi, Telugu, Turkish, Tamil, Vietnamese, Korean, Persian, Italian, Thai, Gujarati, Kannada, Polish, Malayalam, Punjabi, Ukrainian, Dutch, Tagalog/Filipino, Romanian, Greek, Czech, Swedish, Hungarian, Hebrew, Malay, Burmese, Nepali, Sinhala, Assamese, Swahili, Hausa, Yoruba, Amharic, Finnish, Danish, Norwegian, Bulgarian, Slovak |
| **Caption Translation** | **Offline Hinglish** (converts Devanagari Hindi → Romanized Hinglish locally with zero internet), **Offline local Whisper** (`task="translate"`) for **any language → English**, plus optional **Gemini 2.5 Flash** for other target languages when `GEMINI_API_KEY` is configured |

---

## 📡 Live Backend Logic Monitor (`/monitor.html`)

Opening the app via `start.bat` (or clicking **`Backend`** in the Studio header) opens a second standalone tab showing what the backend is doing in real time without cluttering the Studio UI:

- **4-Stage Execution Visualizer** — highlights the active stage (`Audio` → `Dialogue & Translate` → `Behavior & AI Curator` → `Parallel GPU Render`)
- **Hardware & Encoder Profile** — live GPU/CPU, RAM, parallel workers, Whisper model, and free disk space
- **Active Jobs & Clip Counts** — per-job progress bars with `ready` / `rendering` / `pending` / `failed` counts
- **Filterable Backend Logs** — auto-refreshing every `2s` with `ALL` / `INFO` / `WARN` / `ERROR` filters and Pause/Resume

---

## 🛡️ Security & Privacy Hardening

| Layer | Protection |
|---|---|
| **Network Binding** | Strictly bound to `127.0.0.1:8000` (local-only by default) |
| **DNS Rebinding Defense** | `TrustedHostMiddleware` allows only `localhost`, `127.0.0.1`, `[::1]` |
| **HTTP Security Headers** | Strict `Content-Security-Policy` (`script-src 'self'`), `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `COOP`/`CORP: same-origin`, `Cache-Control: no-store` on `/api/` |
| **Payload & Error Safety** | `2 MB` request body cap (`413`), global exception handler (no stack trace leaks), `/api/docs` disabled unless `ENABLE_API_DOCS=1` |
| **Input & Path Safety** | Strict allowlist/regex validation for styles, effects, hex colors, languages, and clip counts (`1–200`); UUID-verified `shutil.rmtree`; `.mp4`-only media streaming |
| **Subprocess & SSRF Defense** | Link downloader (`yt-dlp`) enforces `https://` only, rejects leading `-`, blocks private/loopback/link-local/reserved IPs & DNS rebinding; `process_guard.py` tracks & terminates child FFmpeg/FFprobe trees on app close; FFmpeg `600s` safety timeouts |
| **UI Resilience** | React `ErrorBoundary` recovery screen, non-blocking toast alerts, valid-hex color picker guard, `rel="noopener noreferrer"` external links |

---

## 🚀 Quick Start

### Prerequisites
- **Python 3.11+**
- **Node.js 18+**
- **FFmpeg & FFprobe** (in `PATH`, inside `tools/ffmpeg/`, or configured in `.env`)
- *(Optional)* NVIDIA GPU drivers for NVENC + CUDA acceleration

### 1. Clone & Configure

```bash
git clone https://github.com/SHIVANSHVERMA2760/Video-Clipper.git
cd Video-Clipper
cp .env.example .env
```

All settings in `.env.example` are safe local defaults — leave `GEMINI_API_KEY` blank to run 100% offline, and leave `OUTPUT_DIR` blank to save outputs inside `./outputs`.

### 2. Install Backend Dependencies (& Optional Local AI Model)

```powershell
# Windows (PowerShell)
python -m venv backend\.venv
.\backend\.venv\Scripts\pip install -r backend\requirements.txt
# Optional: auto-detect GPU/RAM and download matching Qwen2.5 GGUF model
.\backend\.venv\Scripts\python.exe backend\setup_local_llm.py
```

```bash
# macOS / Linux
python3.11 -m venv backend/.venv
source backend/.venv/bin/activate
pip install -r backend/requirements.txt
# Optional: auto-detect Apple Metal / GPU / RAM and download matching Qwen2.5 GGUF model
python backend/setup_local_llm.py
```

### 3. Build Frontend

```bash
cd frontend
npm install
npm run build
cd ..
```

### 4. Launch

- **Windows (1-click standalone desktop app):** Double-click **`start.bat`** — runs diagnostics, builds frontend if missing, and opens AutoShorts inside an isolated standalone window (`desktop_app.py` via `pywebview` if installed, or an isolated Edge/Chrome `--app` window). Closing the window cleanly shuts down the backend and all child FFmpeg workers. Click **`Backend`** in the app header anytime to open the live Backend Logic Monitor (`/monitor.html`).
  - Need manual cleanup? Double-click **`stop.bat`**.
- **Windows (PowerShell manual):**
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
  ```
- **macOS / Linux (Manual):**
  ```bash
  cd backend
  uvicorn main:app --host 127.0.0.1 --port 8000
  ```

---

## 📁 Project Structure

```text
Video-Clipper/
├── backend/
│   ├── main.py                    # FastAPI app, security middleware, static mounts
│   ├── config.py                  # Portable env config & resolution presets
│   ├── database.py                # SQLite state (projects, jobs, clips, logs, settings)
│   ├── check_env.py               # Hardware & binary diagnostics
│   ├── setup_local_llm.py         # Cross-platform GPU/RAM detector & Qwen2.5 GGUF downloader
│   ├── requirements.txt           # Python dependencies
│   ├── routes/api.py              # REST API, SSE streams & strict validation
│   └── pipeline/
│       ├── audio_extractor.py     # ffprobe metadata & 16kHz WAV streaming
│       ├── transcriber.py         # Embedded subs, 50-lang Whisper & translation
│       ├── hinglish.py            # Offline Devanagari Hindi -> Hinglish transliterator
│       ├── scene_analyzer.py      # Optical flow + 52-blendshape emotion AI
│       ├── ai_curator.py          # Gemini 2.5 Flash + offline local clip ranking
│       ├── local_llm.py           # Auto-selected Qwen2.5 (7B/3B/1.5B/0.5B) GGUF curator
│       ├── process_guard.py       # Child FFmpeg/FFprobe PID tracking & tree cleanup
│       ├── layout_detector.py     # MediaPipe auto layout detection
│       ├── speaker_detector.py    # Active speaker mouth/RMS tracking
│       ├── reframer.py            # Smooth FFmpeg sendcmd face-tracking crop
│       ├── video_editor.py        # Fast blur, .ass captions & GPU/CPU FFmpeg render
│       ├── video_merger.py        # Top/bottom 9:16 video merger
│       ├── hardware.py            # Cross-platform GPU/iGPU/CPU auto-detection
│       ├── orchestrator.py        # 4-stage sequential/parallel pipeline coordinator
│       └── models/                # Local MediaPipe models (~4 MB; *.gguf gitignored)
├── frontend/
│   ├── public/
│   │   ├── monitor.html           # Standalone Backend Logic Monitor tab
│   │   └── monitor.js             # CSP-safe live monitor polling script
│   ├── src/
│   │   ├── App.jsx                # Dashboard (4 cards), projects & toast alerts
│   │   ├── api.js                 # Backend API client
│   │   ├── constants/captionOptions.js
│   │   └── components/            # Modals (incl. DownloaderModal), ErrorBoundary & Captions
│   ├── vite.config.js             # Dev server proxy (/api & /outputs -> :8000)
│   └── package.json
├── desktop_app.py                 # Standalone desktop window launcher + clean shutdown
├── start.bat                      # Windows 1-click desktop app launcher
├── stop.bat                       # Windows manual background-process cleanup script
├── .env.example                   # Portable environment template
└── .gitignore                     # Excludes secrets, DBs, *.gguf, media, venvs & builds
```

---

## 💻 Local Development

For frontend hot-reload alongside the running backend:

```bash
cd frontend
npm run dev
```

Always check `git status` before committing so `.env`, `outputs/`, and `*.db` stay untracked.
