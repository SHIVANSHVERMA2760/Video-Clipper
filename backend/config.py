import os
import sys
import shutil
from pathlib import Path
from typing import Optional, List
from pydantic_settings import BaseSettings

# Register NVIDIA wheel DLL directories on Windows for CTranslate2
if os.name == "nt":
    for _p in sys.path:
        if "site-packages" in _p:
            _nv = Path(_p) / "nvidia"
            if _nv.is_dir():
                for _b in _nv.glob("*/bin"):
                    if _b.is_dir():
                        try:
                            os.add_dll_directory(str(_b))
                            os.environ["PATH"] = str(_b) + os.pathsep + os.environ.get("PATH", "")
                        except Exception:
                            pass
            break

# Base directories
BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "outputs"


class Settings(BaseSettings):
    GEMINI_API_KEY: str = ""
    OUTPUT_DIR: str = ""

    # Hardware & optional Whisper (kept internal for dialogue context when available)
    WHISPER_MODEL: str = "small"
    WHISPER_COMPUTE_TYPE: str = "int8"
    WHISPER_DEVICE: str = "auto"
    DEFAULT_RESOLUTION: str = "1080p"

    # FFmpeg paths
    FFMPEG_PATH: Optional[str] = None
    FFPROBE_PATH: Optional[str] = None

    # Local-only server binding & CORS allowlist
    HOST: str = "127.0.0.1"
    PORT: int = 8000
    ALLOWED_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000,http://127.0.0.1:8000"

    class Config:
        env_file = [
            PROJECT_ROOT / ".env",
            BACKEND_DIR / ".env"
        ]
        env_file_encoding = "utf-8"
        extra = "ignore"


settings = Settings()

# Resolve default OUTPUT_DIR safely inside project folder if unset or unavailable
if not settings.OUTPUT_DIR or not settings.OUTPUT_DIR.strip():
    settings.OUTPUT_DIR = str(DEFAULT_OUTPUT_DIR)

try:
    os.makedirs(settings.OUTPUT_DIR, exist_ok=True)
except OSError as _out_err:
    print(f"[Config] Warning: OUTPUT_DIR '{settings.OUTPUT_DIR}' unavailable ({_out_err}). Falling back to '{DEFAULT_OUTPUT_DIR}'.")
    settings.OUTPUT_DIR = str(DEFAULT_OUTPUT_DIR)
    os.makedirs(settings.OUTPUT_DIR, exist_ok=True)

DB_PATH = Path(settings.OUTPUT_DIR) / "pipeline.db"


def get_allowed_origins() -> List[str]:
    origins = [o.strip() for o in (settings.ALLOWED_ORIGINS or "").split(",") if o.strip()]
    return origins or ["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:8000", "http://127.0.0.1:8000"]


def find_binary(binary_name: str, explicit_path: Optional[str] = None) -> str:
    """Find binary executable from explicit setting, local tools dir, or PATH."""
    if explicit_path and os.path.isfile(explicit_path):
        return str(Path(explicit_path).resolve())

    # Check project tools dir (Windows .exe or POSIX binary)
    for candidate in (f"{binary_name}.exe", binary_name):
        tools_bin = PROJECT_ROOT / "tools" / "ffmpeg" / candidate
        if tools_bin.is_file():
            return str(tools_bin.resolve())

    # Check system PATH
    found = shutil.which(binary_name)
    if found:
        return found

    return binary_name


FFMPEG_BIN = find_binary("ffmpeg", settings.FFMPEG_PATH)
FFPROBE_BIN = find_binary("ffprobe", settings.FFPROBE_PATH)

# Universal Desktop/Laptop Hardware Auto-Detection (Dedicated GPU -> Integrated GPU -> All-Core CPU)
from pipeline.hardware import detect_hardware_profile, get_encode_args

HARDWARE_PROFILE = detect_hardware_profile(FFMPEG_BIN)
NVENC_AVAILABLE = bool(HARDWARE_PROFILE.get("nvenc_available"))
GPU_HW_AVAILABLE = bool(HARDWARE_PROFILE.get("gpu_hw_available"))
MAX_PARALLEL_RENDERS = int(HARDWARE_PROFILE.get("max_parallel_renders") or 2)

# Tuned encoding args for detected hardware (NVENC / AMF / QSV / VideoToolbox / VAAPI / all-core libx264)
NVENC_ENCODING_ARGS = get_encode_args(HARDWARE_PROFILE, force_cpu=False)
CPU_FALLBACK_ARGS = get_encode_args(HARDWARE_PROFILE, force_cpu=True)

# Resolution & Aspect Ratio Presets (9:16 Vertical & 16:9 Horizontal Original Area)
RESOLUTION_PRESETS = {
    "vertical_4k": {"width": 2160, "height": 3840, "aspect": "vertical", "label": "4K Ultra HD Vertical (2160x3840, 9:16)"},
    "vertical_1080p": {"width": 1080, "height": 1920, "aspect": "vertical", "label": "1080p Full HD Vertical (1080x1920, 9:16)"},
    "horizontal_4k": {"width": 3840, "height": 2160, "aspect": "horizontal", "label": "4K Ultra HD Horizontal (3840x2160, 16:9)"},
    "horizontal_1080p": {"width": 1920, "height": 1080, "aspect": "horizontal", "label": "1080p Full HD Horizontal (1920x1080, 16:9)"},
    "4k": {"width": 2160, "height": 3840, "aspect": "vertical", "label": "4K Ultra HD (2160x3840, 9:16)"},
    "1080p": {"width": 1080, "height": 1920, "aspect": "vertical", "label": "1080p Full HD (1080x1920, 9:16)"}
}

# Audio normalization standard for YouTube Shorts (-14 LUFS)
AUDIO_LOUDNORM_FILTER = "loudnorm=I=-14:LRA=11:TP=-1.5"
