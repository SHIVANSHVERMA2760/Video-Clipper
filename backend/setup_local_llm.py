"""
Hardware-aware local LLM selector & downloader for AutoShorts.

GitHub rejects files >100 MB, so multi-GB GGUF models are NOT committed to Git.
Instead, run this script on Windows, macOS (Apple Silicon Metal), or Linux to
detect your GPU/VRAM/RAM and automatically download the best-fit quantized
Qwen2.5-Instruct GGUF model directly from Hugging Face into backend/pipeline/models/.

Usage:
    python backend/setup_local_llm.py          # Detect hardware & download best-fit model
    python backend/setup_local_llm.py --check  # Detect hardware & print recommendation only
"""

import argparse
import os
import platform
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import Any, Dict, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
MODELS_DIR = SCRIPT_DIR / "pipeline" / "models"

MODEL_TIERS = [
    {
        "tier": "high",
        "label": "High VRAM / Workstation",
        "repo": "Qwen/Qwen2.5-7B-Instruct-GGUF",
        "filename": "qwen2.5-7b-instruct-q4_k_m.gguf",
        "approx_gb": 4.7,
        "min_vram_gb": 10.0,
        "min_apple_ram_gb": 24.0,
    },
    {
        "tier": "mid",
        "label": "Mainstream GPU / Laptop (4–9 GB VRAM or 16 GB Apple Silicon)",
        "repo": "Qwen/Qwen2.5-3B-Instruct-GGUF",
        "filename": "qwen2.5-3b-instruct-q4_k_m.gguf",
        "approx_gb": 2.0,
        "min_vram_gb": 4.0,
        "min_apple_ram_gb": 14.0,
    },
    {
        "tier": "low",
        "label": "Entry GPU / Integrated Graphics / CPU (8+ GB RAM)",
        "repo": "Qwen/Qwen2.5-1.5B-Instruct-GGUF",
        "filename": "qwen2.5-1.5b-instruct-q4_k_m.gguf",
        "approx_gb": 1.0,
        "min_vram_gb": 0.0,
        "min_apple_ram_gb": 8.0,
    },
    {
        "tier": "ultra_low",
        "label": "Low-RAM System (<8 GB RAM)",
        "repo": "Qwen/Qwen2.5-0.5B-Instruct-GGUF",
        "filename": "qwen2.5-0.5b-instruct-q4_k_m.gguf",
        "approx_gb": 0.4,
        "min_vram_gb": 0.0,
        "min_apple_ram_gb": 0.0,
    },
]


def _get_total_ram_gb() -> float:
    sys_name = platform.system().lower()
    try:
        if sys_name == "windows":
            import ctypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
            return round(stat.ullTotalPhys / (1024 ** 3), 1)
        elif sys_name == "darwin":
            out = subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True, timeout=5).strip()
            return round(int(out) / (1024 ** 3), 1)
        else:
            with open("/proc/meminfo", "r", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("MemTotal:"):
                        kb = int(line.split()[1])
                        return round(kb / (1024 ** 2), 1)
    except Exception:
        pass
    return 8.0


def _detect_nvidia_gpu() -> Tuple[str, float]:
    nvsmi = shutil.which("nvidia-smi")
    if not nvsmi:
        return "", 0.0
    try:
        out = subprocess.check_output(
            [nvsmi, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            text=True,
            timeout=6,
            stderr=subprocess.DEVNULL,
        ).strip()
        if not out:
            return "", 0.0
        best_name, best_mb = "", 0.0
        for line in out.splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) >= 2:
                try:
                    mb = float(parts[1])
                except ValueError:
                    mb = 0.0
                if mb > best_mb:
                    best_name, best_mb = parts[0], mb
        return best_name, round(best_mb / 1024.0, 2)
    except Exception:
        return "", 0.0


def _detect_amd_or_intel_gpu() -> Tuple[str, str, float]:
    """Best-effort detection for non-NVIDIA dedicated GPUs on Windows/Linux."""
    sys_name = platform.system().lower()
    if sys_name == "windows":
        try:
            ps_cmd = (
                "Get-CimInstance Win32_VideoController | "
                "ForEach-Object { \"$($_.Name)|$($_.AdapterRAM)\" }"
            )
            out = subprocess.check_output(
                ["powershell", "-NoProfile", "-Command", ps_cmd],
                text=True,
                timeout=8,
                stderr=subprocess.DEVNULL,
            ).strip()
            for line in out.splitlines():
                if "|" not in line:
                    continue
                name, raw_ram = line.split("|", 1)
                low = name.lower()
                try:
                    vram_gb = round(int(raw_ram.strip() or "0") / (1024 ** 3), 2)
                except ValueError:
                    vram_gb = 0.0
                if any(k in low for k in ("radeon rx", "radeon pro", "arc a", "arc b")):
                    vendor = "amd" if "radeon" in low else "intel"
                    return vendor, name.strip(), vram_gb
        except Exception:
            pass
    elif sys_name == "linux" and shutil.which("lspci"):
        try:
            out = subprocess.check_output(["lspci"], text=True, timeout=5, stderr=subprocess.DEVNULL)
            for line in out.splitlines():
                low = line.lower()
                if ("vga" in low or "3d controller" in low) and any(k in low for k in ("radeon rx", "amd/ati", "intel arc")):
                    vendor = "amd" if ("amd" in low or "radeon" in low) else "intel"
                    return vendor, line.split(":", 2)[-1].strip(), 0.0
        except Exception:
            pass
    return "", "", 0.0


def detect_hardware_and_recommend() -> Dict[str, Any]:
    sys_name = platform.system()
    arch = platform.machine().lower()
    ram_gb = _get_total_ram_gb()

    backend = "cpu"
    gpu_name = "CPU / Integrated Graphics"
    vram_gb = 0.0

    # 1. Apple Silicon (M1/M2/M3/M4 unified memory via Metal)
    if sys_name == "Darwin" and arch in ("arm64", "aarch64"):
        backend = "metal"
        gpu_name = f"Apple Silicon ({platform.processor() or 'Metal'})"
        vram_gb = ram_gb
        if ram_gb >= 24.0:
            rec = MODEL_TIERS[0]
        elif ram_gb >= 14.0:
            rec = MODEL_TIERS[1]
        elif ram_gb >= 8.0:
            rec = MODEL_TIERS[2]
        else:
            rec = MODEL_TIERS[3]
    else:
        # 2. Dedicated NVIDIA CUDA GPU
        nv_name, nv_vram = _detect_nvidia_gpu()
        if nv_name and nv_vram > 0:
            backend = "cuda"
            gpu_name = nv_name
            vram_gb = nv_vram
            if nv_vram >= 10.0:
                rec = MODEL_TIERS[0]
            elif nv_vram >= 4.0:
                rec = MODEL_TIERS[1]
            else:
                rec = MODEL_TIERS[2]
        else:
            # 3. AMD / Intel dedicated GPU (Vulkan/ROCm capable)
            vendor, other_name, other_vram = _detect_amd_or_intel_gpu()
            if vendor:
                backend = f"{vendor}_vulkan"
                gpu_name = other_name
                vram_gb = other_vram
                if other_vram >= 10.0:
                    rec = MODEL_TIERS[0]
                elif other_vram >= 4.0:
                    rec = MODEL_TIERS[1]
                else:
                    rec = MODEL_TIERS[2]
            else:
                # 4. Integrated Graphics / CPU-only fallback
                rec = MODEL_TIERS[2] if ram_gb >= 8.0 else MODEL_TIERS[3]

    return {
        "os": f"{sys_name} ({arch})",
        "ram_gb": ram_gb,
        "backend": backend,
        "gpu_name": gpu_name,
        "vram_gb": vram_gb,
        "recommended": rec,
        "download_url": f"https://huggingface.co/{rec['repo']}/resolve/main/{rec['filename']}",
        "target_path": str(MODELS_DIR / rec["filename"]),
        "already_installed": (MODELS_DIR / rec["filename"]).is_file(),
    }


def _download_file(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    curl_bin = shutil.which("curl.exe") or shutil.which("curl")
    if curl_bin:
        print(f"Downloading with {curl_bin} (resume enabled)...")
        cmd = [curl_bin, "-L", "-C", "-", "--retry", "3", "--progress-bar", "-o", str(dest), url]
        res = subprocess.run(cmd)
        if res.returncode != 0:
            raise RuntimeError(f"curl failed with exit code {res.returncode}")
        return

    print("Downloading via Python urllib...")
    with urllib.request.urlopen(url, timeout=60) as resp, open(dest, "wb") as out:
        total = int(resp.headers.get("Content-Length") or 0)
        done = 0
        last_pct = -1
        while True:
            chunk = resp.read(1024 * 1024)
            if not chunk:
                break
            out.write(chunk)
            done += len(chunk)
            if total > 0:
                pct = int(done * 100 / total)
                if pct >= last_pct + 5:
                    last_pct = pct
                    print(f"  {pct}% ({done / (1024**2):.1f} / {total / (1024**2):.1f} MB)")


def main() -> int:
    parser = argparse.ArgumentParser(description="Auto-detect hardware and download best-fit local Qwen2.5 GGUF model.")
    parser.add_argument("--check", action="store_true", help="Print hardware & recommendation without downloading.")
    parser.add_argument("--yes", action="store_true", help="Download without interactive confirmation.")
    args = parser.parse_args()

    info = detect_hardware_and_recommend()
    rec = info["recommended"]

    print("================================================================")
    print("       AutoShorts Hardware-Aware Local LLM Selector")
    print("================================================================")
    print(f"OS / Arch     : {info['os']}")
    print(f"System RAM    : {info['ram_gb']} GB")
    print(f"Detected GPU  : {info['gpu_name']} (backend={info['backend']}, VRAM={info['vram_gb']} GB)")
    print(f"Best-Fit Tier : {rec['label']}")
    print(f"Model File    : {rec['filename']} (~{rec['approx_gb']} GB)")
    print(f"Source        : {info['download_url']}")
    print(f"Target Path   : {info['target_path']}")
    print(f"Installed?    : {'YES' if info['already_installed'] else 'NO'}")
    print("================================================================")

    if args.check or info["already_installed"]:
        return 0

    if not args.yes:
        ans = input(f"Download {rec['filename']} (~{rec['approx_gb']} GB) now? [y/N]: ").strip().lower()
        if ans not in ("y", "yes"):
            print("Cancelled.")
            return 0

    dest = Path(info["target_path"])
    _download_file(info["download_url"], dest)
    size_mb = round(dest.stat().st_size / (1024 ** 2), 1)
    print(f"Done! Saved {dest.name} ({size_mb} MB).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
