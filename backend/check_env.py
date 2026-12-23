import sys
import os
import shutil
import subprocess
from pathlib import Path

# Add backend directory to sys.path
backend_dir = Path(__file__).resolve().parent
sys.path.insert(0, str(backend_dir))

from config import settings, FFMPEG_BIN, FFPROBE_BIN, NVENC_AVAILABLE


def print_header(title: str):
    print("\n" + "=" * 60)
    print(f"  {title}")
    print("=" * 60)


def print_check(name: str, passed: bool, detail: str = "", remedy: str = ""):
    status = "[PASS]" if passed else "[WARN]" if remedy else "[FAIL]"
    color_prefix = "\033[92m" if passed else "\033[93m" if remedy else "\033[91m"
    reset = "\033[0m"
    print(f"{color_prefix}{status}{reset} {name}: {detail}")
    if not passed and remedy:
        print(f"       -> Tip: {remedy}")


def run_diagnostics():
    print_header("SYSTEM DIAGNOSTIC & HARDWARE CHECK")

    # 1. Python Version
    py_ver = sys.version_info
    py_pass = py_ver.major == 3 and py_ver.minor >= 11
    print_check(
        "Python Runtime",
        py_pass,
        f"Python {py_ver.major}.{py_ver.minor}.{py_ver.micro}",
        remedy="Python 3.11+ is recommended for optimal compatibility."
    )

    # 2. FFmpeg & FFprobe
    ffmpeg_exists = os.path.isfile(FFMPEG_BIN) or shutil.which(FFMPEG_BIN) is not None
    print_check(
        "FFmpeg Binary",
        ffmpeg_exists,
        str(FFMPEG_BIN),
        remedy="Ensure FFmpeg is installed and added to PATH or FFMPEG_PATH in .env"
    )

    ffprobe_exists = os.path.isfile(FFPROBE_BIN) or shutil.which(FFPROBE_BIN) is not None
    print_check(
        "FFprobe Binary",
        ffprobe_exists,
        str(FFPROBE_BIN),
        remedy="Ensure FFprobe is installed alongside FFmpeg."
    )

    # 3. NVENC Hardware Acceleration
    print_check(
        "NVIDIA NVENC (h264_nvenc)",
        NVENC_AVAILABLE,
        "Enabled (RTX 3050 6GB preset p1 + CUDA HW Decode)" if NVENC_AVAILABLE else "Disabled (Falling back to libx264 CPU)",
        remedy="Install NVIDIA GPU drivers with NVENC support for fast GPU-accelerated video rendering." if not NVENC_AVAILABLE else ""
    )

    # 4. CUDA & CTranslate2 (RTX 3050 6GB INT8)
    cuda_found = False
    cuda_devices = 0
    try:
        import ctranslate2
        cuda_devices = ctranslate2.get_cuda_device_count()
        cuda_found = cuda_devices > 0
    except Exception as e:
        pass

    print_check(
        "CTranslate2 CUDA Acceleration",
        cuda_found,
        f"{cuda_devices} CUDA device(s) detected. Compute: INT8 (VRAM < 2.5 GB)",
        remedy="If CUDA device count is 0, Whisper will run in INT8 CPU mode."
    )

    # 5. MediaPipe & OpenCV
    cv_pass = False
    try:
        import cv2
        import mediapipe
        cv_pass = True
    except Exception:
        pass
    print_check(
        "OpenCV & MediaPipe",
        cv_pass,
        "Installed and ready for smart face tracking",
        remedy="Run: pip install opencv-python-headless mediapipe"
    )

    # 6. Environment Keys
    print_header("API & INTEGRATION CREDENTIALS")

    gemini_key = settings.GEMINI_API_KEY
    has_gemini = bool(gemini_key and len(gemini_key.strip()) > 8)
    print_check(
        "Gemini API Key (GEMINI_API_KEY)",
        has_gemini,
        "Configured (gemini-2.5-flash)" if has_gemini else "Missing in .env",
        remedy="Add GEMINI_API_KEY to your .env file. The pipeline includes an automatic heuristic fallback, but Gemini provides top viral clip curation."
    )

    # 7. Output Directory & Storage
    out_dir = Path(settings.OUTPUT_DIR)
    out_exists = out_dir.is_dir()
    free_gb = 0
    try:
        usage = shutil.disk_usage(str(out_dir))
        free_gb = round(usage.free / (1024**3), 1)
    except Exception:
        pass

    print_header("STORAGE & DISK CAPACITY")
    print_check(
        "Output Directory",
        out_exists,
        f"{settings.OUTPUT_DIR} ({free_gb} GB free disk space)",
        remedy=f"Create directory: {settings.OUTPUT_DIR}"
    )

    print("\n" + "=" * 60)
    print("  DIAGNOSTICS SUMMARY COMPLETE")
    print("=" * 60 + "\n")


if __name__ == "__main__":
    run_diagnostics()
