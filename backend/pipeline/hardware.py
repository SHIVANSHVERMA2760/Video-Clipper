import os
import re
import sys
import json
import ctypes
import platform
import subprocess
from typing import Dict, Any, List, Optional, Tuple


_CACHED_PROFILE: Optional[Dict[str, Any]] = None


def _run_quiet(cmd: List[str], timeout: int = 6) -> Tuple[int, str, str]:
    try:
        res = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=timeout,
        )
        return res.returncode, res.stdout or "", res.stderr or ""
    except Exception as e:
        return -1, "", str(e)


def _detect_cpu_info() -> Dict[str, Any]:
    logical = os.cpu_count() or 4
    name = platform.processor() or platform.machine() or "Unknown CPU"

    if os.name == "nt":
        rc, out, _ = _run_quiet([
            "powershell", "-NoProfile", "-Command",
            "(Get-CimInstance Win32_Processor | Select-Object -First 1 Name, NumberOfCores, NumberOfLogicalProcessors) | ConvertTo-Json -Compress"
        ], timeout=8)
        if rc == 0 and out.strip():
            try:
                data = json.loads(out.strip())
                if isinstance(data, list):
                    data = data[0]
                if data.get("Name"):
                    name = str(data["Name"]).strip()
                cores = int(data.get("NumberOfCores") or max(1, logical // 2))
                logical = int(data.get("NumberOfLogicalProcessors") or logical)
                return {"name": name, "cores": cores, "threads": logical}
            except Exception:
                pass
    elif sys.platform.startswith("linux"):
        try:
            with open("/proc/cpuinfo", "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    if "model name" in line.lower():
                        name = line.split(":", 1)[1].strip()
                        break
        except Exception:
            pass
    elif sys.platform == "darwin":
        rc, out, _ = _run_quiet(["sysctl", "-n", "machdep.cpu.brand_string"], timeout=4)
        if rc == 0 and out.strip():
            name = out.strip()

    return {"name": name, "cores": max(1, logical // 2), "threads": logical}


def _detect_ram_gb() -> Dict[str, float]:
    if os.name == "nt":
        try:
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
            return {
                "total_gb": round(stat.ullTotalPhys / (1024 ** 3), 1),
                "available_gb": round(stat.ullAvailPhys / (1024 ** 3), 1),
            }
        except Exception:
            pass
    elif sys.platform.startswith("linux"):
        try:
            total_kb = 0
            avail_kb = 0
            with open("/proc/meminfo", "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    if line.startswith("MemTotal:"):
                        total_kb = int(re.findall(r"\d+", line)[0])
                    elif line.startswith("MemAvailable:"):
                        avail_kb = int(re.findall(r"\d+", line)[0])
            if total_kb:
                return {
                    "total_gb": round(total_kb / (1024 ** 2), 1),
                    "available_gb": round(avail_kb / (1024 ** 2), 1),
                }
        except Exception:
            pass
    return {"total_gb": 0.0, "available_gb": 0.0}


def _classify_gpu(name: str) -> Tuple[str, str]:
    """Returns (vendor, gpu_type) where gpu_type is 'dedicated' | 'integrated' | 'unknown'."""
    low = (name or "").lower()
    if any(k in low for k in ("nvidia", "geforce", "rtx", "gtx", "quadro", "tesla", "titan")):
        return "nvidia", "dedicated"
    if "intel" in low:
        if any(k in low for k in ("arc ", "arc(tm)", "a770", "a750", "a580", "a380", "b580", "b570")):
            return "intel", "dedicated"
        return "intel", "integrated"
    if any(k in low for k in ("amd", "radeon", "ati")):
        # Integrated AMD APUs usually carry 'Radeon(TM) Graphics', 'Radeon Vega', or '780M'/'680M'
        if any(k in low for k in ("rx ", "pro w", "pro wx", "firepro", "xt", "xtx", "vii")):
            return "amd", "dedicated"
        if re.search(r"\b(680m|780m|760m|740m|890m|880m|vega\s*\d+|radeon\(tm\)\s*graphics|radeon\s+graphics)\b", low):
            return "amd", "integrated"
        return "amd", "integrated"
    if any(k in low for k in ("apple m1", "apple m2", "apple m3", "apple m4", "apple m")):
        return "apple", "integrated"
    return "unknown", "unknown"


def _detect_gpus() -> List[Dict[str, Any]]:
    gpus: List[Dict[str, Any]] = []
    seen = set()

    # Check NVIDIA first for accurate VRAM readout
    rc, out, _ = _run_quiet([
        "nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"
    ], timeout=5)
    if rc == 0 and out.strip():
        for line in out.strip().splitlines():
            parts = [p.strip() for p in line.split(",")]
            g_name = parts[0] if parts else ""
            if g_name and g_name.lower() not in seen:
                vram_mb = int(float(parts[1])) if len(parts) > 1 and parts[1].replace(".", "").isdigit() else 0
                seen.add(g_name.lower())
                gpus.append({
                    "name": g_name,
                    "vendor": "nvidia",
                    "type": "dedicated",
                    "vram_gb": round(vram_mb / 1024.0, 1) if vram_mb else 0.0,
                })

    if os.name == "nt":
        rc, out, _ = _run_quiet([
            "powershell", "-NoProfile", "-Command",
            "Get-CimInstance Win32_VideoController | Select-Object Name, AdapterRAM | ConvertTo-Json -Compress"
        ], timeout=8)
        if rc == 0 and out.strip():
            try:
                data = json.loads(out.strip())
                if isinstance(data, dict):
                    data = [data]
                for item in data:
                    g_name = str(item.get("Name") or "").strip()
                    if not g_name or g_name.lower() in seen:
                        continue
                    # Skip virtual/remote display drivers
                    if any(v in g_name.lower() for v in ("microsoft basic", "parsec", "virtual", "citrix", "vmware", "rdp")):
                        continue
                    vendor, gtype = _classify_gpu(g_name)
                    ram_bytes = int(item.get("AdapterRAM") or 0)
                    seen.add(g_name.lower())
                    gpus.append({
                        "name": g_name,
                        "vendor": vendor,
                        "type": gtype,
                        "vram_gb": round(ram_bytes / (1024 ** 3), 1) if ram_bytes > 0 else 0.0,
                    })
            except Exception:
                pass
    elif sys.platform.startswith("linux"):
        rc, out, _ = _run_quiet(["lspci"], timeout=5)
        if rc == 0 and out:
            for line in out.splitlines():
                if re.search(r"(vga|3d|display)", line, re.I):
                    g_name = line.split(":", 2)[-1].strip()
                    if g_name and g_name.lower() not in seen:
                        vendor, gtype = _classify_gpu(g_name)
                        seen.add(g_name.lower())
                        gpus.append({"name": g_name, "vendor": vendor, "type": gtype, "vram_gb": 0.0})
    elif sys.platform == "darwin":
        rc, out, _ = _run_quiet(["system_profiler", "SPDisplaysDataType", "-json"], timeout=6)
        if rc == 0 and out.strip():
            try:
                data = json.loads(out)
                for item in data.get("SPDisplaysDataType", []):
                    g_name = str(item.get("sppci_model") or "").strip()
                    if g_name and g_name.lower() not in seen:
                        vendor, gtype = _classify_gpu(g_name)
                        seen.add(g_name.lower())
                        gpus.append({"name": g_name, "vendor": vendor, "type": gtype, "vram_gb": 0.0})
            except Exception:
                pass

    return gpus


def _probe_ffmpeg_encoder(ffmpeg_bin: str, encoder: str, extra_input_args: Optional[List[str]] = None, extra_enc_args: Optional[List[str]] = None) -> bool:
    """Runs a real tiny 1-frame lavfi encode so we never pick a broken encoder."""
    cmd = [ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error"]
    if extra_input_args:
        cmd.extend(extra_input_args)
    cmd.extend([
        "-f", "lavfi", "-i", "testsrc=duration=0.2:size=256x256:rate=10",
        "-frames:v", "2",
        "-pix_fmt", "yuv420p" if encoder != "h264_vaapi" else "nv12",
        "-c:v", encoder,
    ])
    if extra_enc_args:
        cmd.extend(extra_enc_args)
    cmd.extend(["-f", "null", "-"])
    rc, _, _ = _run_quiet(cmd, timeout=8)
    return rc == 0


def detect_hardware_profile(ffmpeg_bin: str = "ffmpeg", force_refresh: bool = False) -> Dict[str, Any]:
    """
    Universal desktop/laptop hardware auto-detector.
    Picks dedicated GPU first (NVENC / AMF / QSV), then integrated GPU (QSV / AMF / VideoToolbox / VAAPI),
    then maximum-throughput multi-threaded CPU libx264 (-threads 0) if no usable GPU encoder exists.
    """
    global _CACHED_PROFILE
    if _CACHED_PROFILE is not None and not force_refresh:
        return _CACHED_PROFILE

    cpu = _detect_cpu_info()
    ram = _detect_ram_gb()
    gpus = _detect_gpus()

    dedicated_gpus = [g for g in gpus if g["type"] == "dedicated"]
    integrated_gpus = [g for g in gpus if g["type"] == "integrated"]

    # Probe real working FFmpeg encoders
    working_encoders: List[str] = []
    probe_plan = [
        ("h264_nvenc", None, ["-gpu", "0", "-preset", "p1"]),
        ("h264_amf", None, ["-quality", "speed"]),
        ("h264_qsv", None, ["-preset", "veryfast"]),
        ("h264_videotoolbox", None, []),
    ]
    for enc, in_args, e_args in probe_plan:
        if _probe_ffmpeg_encoder(ffmpeg_bin, enc, in_args, e_args):
            working_encoders.append(enc)

    # Linux VAAPI check
    if sys.platform.startswith("linux") and os.path.exists("/dev/dri/renderD128"):
        if _probe_ffmpeg_encoder(
            ffmpeg_bin, "h264_vaapi",
            ["-vaapi_device", "/dev/dri/renderD128"],
            []
        ):
            working_encoders.append("h264_vaapi")

    # Select best encoder + active GPU
    selected_encoder = "libx264"
    active_gpu: Optional[Dict[str, Any]] = None
    encoder_label = f"CPU Multi-Thread (libx264, {cpu['threads']} threads)"
    accel_mode = "cpu"
    hw_decode_args: List[str] = ["-threads", "0"]

    # Priority 1: Dedicated GPU encoder matching detected dGPU
    if "h264_nvenc" in working_encoders:
        selected_encoder = "h264_nvenc"
        active_gpu = next((g for g in dedicated_gpus if g["vendor"] == "nvidia"), None) or (dedicated_gpus[0] if dedicated_gpus else None)
        encoder_label = f"NVIDIA NVENC ({active_gpu['name'] if active_gpu else 'GPU 0'})"
        accel_mode = "dedicated_gpu"
        hw_decode_args = ["-hwaccel", "cuda", "-threads", "0"]
    elif "h264_amf" in working_encoders and any(g["vendor"] == "amd" and g["type"] == "dedicated" for g in gpus):
        selected_encoder = "h264_amf"
        active_gpu = next(g for g in dedicated_gpus if g["vendor"] == "amd")
        encoder_label = f"AMD AMF ({active_gpu['name']})"
        accel_mode = "dedicated_gpu"
        hw_decode_args = ["-hwaccel", "d3d11va", "-threads", "0"] if os.name == "nt" else ["-threads", "0"]
    elif "h264_qsv" in working_encoders and any(g["vendor"] == "intel" and g["type"] == "dedicated" for g in gpus):
        selected_encoder = "h264_qsv"
        active_gpu = next(g for g in dedicated_gpus if g["vendor"] == "intel")
        encoder_label = f"Intel Arc QSV ({active_gpu['name']})"
        accel_mode = "dedicated_gpu"
        hw_decode_args = ["-hwaccel", "qsv", "-threads", "0"]
    # Priority 2: Integrated GPU (laptops / desktops without dedicated GPU)
    elif "h264_amf" in working_encoders:
        selected_encoder = "h264_amf"
        active_gpu = next((g for g in gpus if g["vendor"] == "amd"), None)
        encoder_label = f"AMD Integrated AMF ({active_gpu['name'] if active_gpu else 'Radeon iGPU'})"
        accel_mode = "integrated_gpu"
        hw_decode_args = ["-hwaccel", "d3d11va", "-threads", "0"] if os.name == "nt" else ["-threads", "0"]
    elif "h264_qsv" in working_encoders:
        selected_encoder = "h264_qsv"
        active_gpu = next((g for g in gpus if g["vendor"] == "intel"), None)
        encoder_label = f"Intel Integrated QSV ({active_gpu['name'] if active_gpu else 'Intel iGPU'})"
        accel_mode = "integrated_gpu"
        hw_decode_args = ["-hwaccel", "qsv", "-threads", "0"]
    elif "h264_videotoolbox" in working_encoders:
        selected_encoder = "h264_videotoolbox"
        active_gpu = integrated_gpus[0] if integrated_gpus else (gpus[0] if gpus else None)
        encoder_label = f"Apple VideoToolbox ({active_gpu['name'] if active_gpu else 'Apple Silicon'})"
        accel_mode = "integrated_gpu"
        hw_decode_args = ["-hwaccel", "videotoolbox", "-threads", "0"]
    elif "h264_vaapi" in working_encoders:
        selected_encoder = "h264_vaapi"
        active_gpu = gpus[0] if gpus else None
        encoder_label = f"VAAPI Hardware ({active_gpu['name'] if active_gpu else 'iGPU'})"
        accel_mode = "integrated_gpu"
        hw_decode_args = ["-vaapi_device", "/dev/dri/renderD128", "-threads", "0"]

    # Determine optimal parallel render concurrency for maximum utilization without OOM
    threads = max(1, cpu["threads"])
    if accel_mode == "dedicated_gpu":
        vram = float(active_gpu.get("vram_gb", 0.0)) if active_gpu else 0.0
        if vram >= 8.0 and threads >= 8:
            max_parallel = 4
        elif vram >= 5.5 and threads >= 6:
            max_parallel = 3
        else:
            max_parallel = 2
    elif accel_mode == "integrated_gpu":
        max_parallel = 2 if threads >= 4 else 1
    else:
        # CPU-only: each ffmpeg uses -threads 0, run 1–2 jobs so CPU stays saturated at ~100% without RAM thrash
        max_parallel = 2 if (threads >= 8 and ram.get("total_gb", 0) >= 12.0) else 1

    # CTranslate2 / CUDA check for optional background tasks
    cuda_devices = 0
    try:
        import ctranslate2
        cuda_devices = ctranslate2.get_cuda_device_count()
    except Exception:
        pass

    profile = {
        "os": platform.system(),
        "cpu": cpu,
        "ram": ram,
        "gpus": gpus,
        "dedicated_gpus": dedicated_gpus,
        "integrated_gpus": integrated_gpus,
        "active_gpu": active_gpu,
        "accel_mode": accel_mode,
        "selected_encoder": selected_encoder,
        "encoder_label": encoder_label,
        "working_encoders": working_encoders + ["libx264"],
        "hw_decode_args": hw_decode_args,
        "max_parallel_renders": max_parallel,
        "cuda_available": cuda_devices > 0,
        "cuda_device_count": cuda_devices,
        "nvenc_available": selected_encoder == "h264_nvenc",
        "gpu_hw_available": selected_encoder != "libx264",
    }
    _CACHED_PROFILE = profile
    return profile


def get_encode_args(profile: Dict[str, Any], force_cpu: bool = False) -> List[str]:
    """Returns tuned FFmpeg H.264 encoding flags for maximum speed & quality on the detected hardware."""
    enc = "libx264" if force_cpu else profile.get("selected_encoder", "libx264")
    if enc == "h264_nvenc":
        return [
            "-c:v", "h264_nvenc",
            "-gpu", "0",
            "-preset", "p1",
            "-tune", "hq",
            "-rc", "vbr",
            "-cq", "23",
            "-b:v", "0",
            "-pix_fmt", "yuv420p",
        ]
    if enc == "h264_amf":
        return [
            "-c:v", "h264_amf",
            "-usage", "transcoding",
            "-quality", "speed",
            "-rc", "cqp",
            "-qp_i", "22",
            "-qp_p", "22",
            "-pix_fmt", "yuv420p",
        ]
    if enc == "h264_qsv":
        return [
            "-c:v", "h264_qsv",
            "-preset", "veryfast",
            "-global_quality", "23",
            "-pix_fmt", "yuv420p",
        ]
    if enc == "h264_videotoolbox":
        return [
            "-c:v", "h264_videotoolbox",
            "-q:v", "65",
            "-realtime", "1",
            "-pix_fmt", "yuv420p",
        ]
    if enc == "h264_vaapi":
        return [
            "-c:v", "h264_vaapi",
            "-qp", "23",
        ]
    # Max-utilization multi-threaded CPU fallback (uses 100% of logical CPU threads)
    return [
        "-c:v", "libx264",
        "-preset", "superfast",
        "-crf", "22",
        "-threads", "0",
        "-pix_fmt", "yuv420p",
    ]
