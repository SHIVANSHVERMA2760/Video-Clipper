import asyncio
import json
import os
import re
import shutil
import string
import uuid
from pathlib import Path
from typing import Dict, Any, List, Optional

from fastapi import APIRouter, HTTPException, BackgroundTasks, Request, Query
from fastapi.responses import StreamingResponse, JSONResponse, FileResponse
from pydantic import BaseModel

from config import settings, FFMPEG_BIN, FFPROBE_BIN, HARDWARE_PROFILE, NVENC_AVAILABLE, GPU_HW_AVAILABLE
from database import (
    create_job, get_job, get_all_jobs, get_clip,
    update_job_status, update_job_metadata, update_clip_render,
    save_candidate_clips, add_job_log, get_trashed_jobs,
    trash_job, restore_job, permanently_delete_job,
    switch_clip_resolution, switch_clip_format, clear_clip_rendered_format,
    save_merged_video, get_merged_video, list_merged_videos, delete_merged_video,
    get_app_setting, set_app_setting,
    create_project, get_project, list_projects, update_project, delete_project,
    get_job_output_dir
)
from pipeline.audio_extractor import MediaInspector
from pipeline.layout_detector import LayoutDetector
from pipeline.orchestrator import PipelineOrchestrator, JOB_EVENT_QUEUES, broadcast_event
from pipeline.video_editor import VideoRenderEngine
from pipeline.video_merger import VideoMerger

router = APIRouter(prefix="/api")

VIDEO_EXTENSIONS = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".ts", ".flv", ".m4v", ".wmv", ".mpg", ".mpeg", ".m2ts"}
_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_SAFE_LANG_RE = re.compile(r"^[a-z]{2,3}$")
_ALLOWED_STYLES = {
    "none", "off", "disabled", "",
    "tiktok_style", "viral_word", "highlight_yellow", "dynamic_zoom_bold",
    "netflix_bold", "cinema_letterbox", "dramatic_gold", "anime_subs",
    "classic_white", "white_box", "neon_green", "purple_glow",
    "gaming_action_focus", "clean_podcast_split",
}
_ALLOWED_EFFECTS = {"none", "cinematic", "vivid", "anime_pop", "moody", "bw_drama", "warm_film", "crisp"}


def _is_valid_uuid(val: str) -> bool:
    try:
        uuid.UUID(str(val))
        return True
    except (ValueError, TypeError):
        return False


def _sanitize_hex(val: Optional[str], default: str = "") -> str:
    s = (val or "").strip()
    return s.lower() if _HEX_COLOR_RE.match(s) else default


def _sanitize_lang(val: Optional[str], default: str = "") -> str:
    s = (val or "").strip().lower()
    if s in ("", "auto", "none", "same", "off"):
        return default
    if s == "hinglish":
        return "hinglish"
    return s if _SAFE_LANG_RE.match(s) else default


def _sanitize_style(val: Optional[str], default: str = "none") -> str:
    s = (val or "").strip().lower()
    return s if s in _ALLOWED_STYLES else default


def _sanitize_effect(val: Optional[str]) -> str:
    s = (val or "none").strip().lower()
    return s if s in _ALLOWED_EFFECTS else "none"


def _safe_rmtree_job_dir(job_dir: Path, job_id: str) -> None:
    """Safely deletes only a verified UUID job directory (never a drive root or parent dir)."""
    if not _is_valid_uuid(job_id):
        return
    resolved = job_dir.resolve()
    if resolved == resolved.parent or resolved.name != job_id:
        return
    if resolved.is_dir():
        shutil.rmtree(resolved, ignore_errors=True)


def _validate_video_path(raw_path: str) -> str:
    clean = (raw_path or "").strip().strip('"').strip("'")
    if not clean or "\x00" in clean:
        raise HTTPException(status_code=400, detail="Invalid video file path.")
    p = Path(clean).resolve()
    if not p.is_file():
        raise HTTPException(status_code=400, detail=f"Video file not found: {p.name}")
    if p.suffix.lower() not in VIDEO_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported video format: {p.suffix or 'unknown'}")
    return str(p)


def _validate_output_dir(raw_dir: str) -> str:
    clean = (raw_dir or "").strip().strip('"').strip("'")
    if not clean or "\x00" in clean:
        raise HTTPException(status_code=400, detail="Invalid output directory path.")
    p = Path(clean).resolve()
    low = str(p).lower().rstrip("\\/")
    # Block writing into critical OS system directories
    forbidden_prefixes = (
        "c:\\windows", "c:\\program files", "c:\\program files (x86)", "c:\\system volume information",
        "/etc", "/usr", "/bin", "/sbin", "/proc", "/sys", "/boot", "/dev"
    )
    for pref in forbidden_prefixes:
        if low == pref or low.startswith(pref + "\\") or low.startswith(pref + "/"):
            raise HTTPException(status_code=400, detail="Cannot use a system directory as an output folder.")
    try:
        p.mkdir(parents=True, exist_ok=True)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Cannot create output directory: {e}")
    return str(p)


def _resolve_output_dir(project_id: Optional[str] = None, custom_dir: Optional[str] = None) -> tuple:
    pid = (project_id or "").strip()
    if custom_dir and custom_dir.strip():
        return pid, _validate_output_dir(custom_dir)
    if pid:
        proj = get_project(pid)
        if proj and proj.get("output_dir"):
            return pid, _validate_output_dir(proj["output_dir"])
    return pid, str(Path(settings.OUTPUT_DIR).resolve())


# --- Pydantic Schemas ---

class CreateJobRequest(BaseModel):
    video_path: str
    auto_publish: bool = False
    resolution: Optional[str] = "4k"
    aspect_ratio: Optional[str] = "vertical"
    target_clip_count: Optional[int] = 30
    layout: Optional[str] = "auto"
    caption_size: Optional[int] = 18
    caption_position: Optional[str] = "middle"
    caption_color: Optional[str] = ""
    caption_highlight_color: Optional[str] = ""
    subtitle_style: Optional[str] = ""
    youtube_url: Optional[str] = None
    content_type: Optional[str] = "gaming"
    content_title: Optional[str] = ""
    audio_language: Optional[str] = "auto"
    use_embedded_subs: Optional[bool] = True
    clip_duration_mode: Optional[str] = "auto_mix"
    effect_preset: Optional[str] = "none"
    fade_edges: Optional[bool] = False
    project_id: Optional[str] = ""
    output_dir: Optional[str] = ""
    caption_translate_lang: Optional[str] = ""


class RenderClipRequest(BaseModel):
    style_preset: Optional[str] = None
    resolution: Optional[str] = "4k"
    aspect_ratio: Optional[str] = "vertical"
    layout: Optional[str] = None
    force_rerender: Optional[bool] = False
    caption_size: Optional[int] = 18
    caption_position: Optional[str] = "middle"
    caption_color: Optional[str] = None
    caption_highlight_color: Optional[str] = None
    effect_preset: Optional[str] = None
    fade_edges: Optional[bool] = None


class RenderAllRequest(BaseModel):
    resolution: Optional[str] = "4k"
    aspect_ratio: Optional[str] = "vertical"
    layout: Optional[str] = None
    style_preset: Optional[str] = None
    caption_size: Optional[int] = 18
    caption_position: Optional[str] = "middle"
    caption_color: Optional[str] = None
    caption_highlight_color: Optional[str] = None
    effect_preset: Optional[str] = None
    fade_edges: Optional[bool] = None


class MergeVideosRequest(BaseModel):
    top_video_path: str
    bottom_video_path: str
    split_ratio: Optional[float] = 0.5
    resolution: Optional[str] = "1080p"
    top_fit: Optional[str] = "fill"
    bottom_fit: Optional[str] = "fill"
    audio_source: Optional[str] = "top"
    duration_mode: Optional[str] = "shortest"
    top_start: Optional[float] = 0.0
    bottom_start: Optional[float] = 0.0
    duration_limit: Optional[float] = 0.0
    divider_height: Optional[int] = 4
    divider_color: Optional[str] = "#6366f1"
    top_audio_track: Optional[int] = 0
    bottom_audio_track: Optional[int] = 0
    effect_preset: Optional[str] = "none"
    fade_edges: Optional[bool] = False
    project_id: Optional[str] = ""
    output_dir: Optional[str] = ""
    subtitle_style: Optional[str] = "none"
    caption_size: Optional[int] = 18
    caption_position: Optional[str] = "bottom"
    caption_color: Optional[str] = ""
    caption_highlight_color: Optional[str] = ""
    audio_language: Optional[str] = "auto"
    caption_translate_lang: Optional[str] = ""
    max_clips: Optional[int] = 30


class ManualClipRange(BaseModel):
    start_time: Any
    end_time: Any
    title: Optional[str] = ""


class ManualCutRequest(BaseModel):
    video_path: str
    clips: List[ManualClipRange]
    max_clips: Optional[int] = 30
    resolution: Optional[str] = "1080p"
    aspect_ratio: Optional[str] = "vertical"
    layout: Optional[str] = "cinematic_blur"
    audio_track_idx: Optional[int] = 0
    fast_copy: Optional[bool] = False
    style_preset: Optional[str] = "none"
    caption_size: Optional[int] = 18
    caption_position: Optional[str] = "bottom"
    caption_color: Optional[str] = ""
    caption_highlight_color: Optional[str] = ""
    use_embedded_subs: Optional[bool] = True
    subtitle_path: Optional[str] = ""
    audio_language: Optional[str] = "auto"
    caption_translate_lang: Optional[str] = ""
    content_type: Optional[str] = "movie"
    effect_preset: Optional[str] = "none"
    fade_edges: Optional[bool] = False
    project_id: Optional[str] = ""
    output_dir: Optional[str] = ""


class ProfileSaveRequest(BaseModel):
    user_name: str


class CreateProjectRequest(BaseModel):
    name: str
    content_type: Optional[str] = "mixed"
    output_dir: str
    description: Optional[str] = ""


class UpdateProjectRequest(BaseModel):
    name: Optional[str] = None
    content_type: Optional[str] = None
    output_dir: Optional[str] = None
    description: Optional[str] = None


class SettingsUpdateRequest(BaseModel):
    gemini_api_key: Optional[str] = None


# --- System & Diagnostics Endpoints ---

@router.get("/system/status")
def get_system_status():
    """Returns real auto-detected CPU, GPU (dedicated/integrated), RAM, encoder & security status."""
    hw = HARDWARE_PROFILE
    total_gb, free_gb = 0, 0
    try:
        usage = shutil.disk_usage(settings.OUTPUT_DIR)
        total_gb = round(usage.total / (1024**3), 1)
        free_gb = round(usage.free / (1024**3), 1)
    except Exception:
        pass

    has_gemini = bool(settings.GEMINI_API_KEY and len(settings.GEMINI_API_KEY.strip()) > 5)
    try:
        from pipeline.local_llm import is_local_llm_available, get_local_model_path
        local_llm_ready = is_local_llm_available()
        local_llm_model = get_local_model_path().name if get_local_model_path() else ""
    except Exception:
        local_llm_ready = False
        local_llm_model = ""
    active_gpu = hw.get("active_gpu")

    return {
        "status": "online",
        "hardware": {
            "os": hw.get("os"),
            "cpu": hw.get("cpu"),
            "ram": hw.get("ram"),
            "gpus": hw.get("gpus"),
            "active_gpu": active_gpu,
            "accel_mode": hw.get("accel_mode"),
            "selected_encoder": hw.get("selected_encoder"),
            "encoder_label": hw.get("encoder_label"),
            "working_encoders": hw.get("working_encoders"),
            "max_parallel_renders": hw.get("max_parallel_renders"),
        },
        "gpu": {
            "cuda_available": hw.get("cuda_available", False),
            "cuda_device_count": hw.get("cuda_device_count", 0),
            "target_architecture": active_gpu["name"] if active_gpu else f"{hw['cpu']['name']} ({hw['cpu']['threads']} threads)",
            "whisper_compute_type": settings.WHISPER_COMPUTE_TYPE,
            "whisper_model": settings.WHISPER_MODEL
        },
        "ffmpeg": {
            "ffmpeg_bin": Path(FFMPEG_BIN).name,
            "ffprobe_bin": Path(FFPROBE_BIN).name,
            "nvenc_available": NVENC_AVAILABLE,
            "gpu_hw_available": GPU_HW_AVAILABLE,
            "encoder": hw.get("encoder_label"),
            "encoder_type": hw.get("accel_mode"),
            "output_resolution": "1080p / 4K (9:16 & 16:9)"
        },
        "integrations": {
            "gemini_configured": has_gemini,
            "local_llm_ready": local_llm_ready,
            "local_llm_model": local_llm_model
        },
        "storage": {
            "output_dir": settings.OUTPUT_DIR,
            "free_space_gb": free_gb,
            "total_space_gb": total_gb
        }
    }


# --- First-Run Welcome Profile (shown ONLY ONCE!) ---

@router.get("/profile")
def get_user_profile():
    name = get_app_setting("user_name", "")
    done = get_app_setting("onboarding_completed", "0") == "1" and bool(name.strip())
    return {"user_name": name, "onboarding_completed": done}


@router.post("/profile")
def save_user_profile(payload: ProfileSaveRequest):
    clean = re.sub(r"[\x00-\x1f\x7f<>]", "", (payload.user_name or "")).strip()[:60]
    if not clean:
        raise HTTPException(status_code=400, detail="Please enter your name.")
    # Lock first-time onboarding once completed unless explicitly changed later
    set_app_setting("user_name", clean)
    set_app_setting("onboarding_completed", "1")
    return {"user_name": clean, "onboarding_completed": True}


# --- Projects & Custom Output Folders ---

@router.get("/projects")
def get_projects_list():
    return list_projects()


@router.post("/projects")
def create_new_project(payload: CreateProjectRequest):
    name = re.sub(r"[\x00-\x1f\x7f]", "", (payload.name or "")).strip()[:80]
    if not name:
        raise HTTPException(status_code=400, detail="Project name is required.")
    ctype = (payload.content_type or "mixed").lower().strip()
    if ctype not in ("gaming", "movie", "web_series", "anime", "mixed"):
        ctype = "mixed"
    out_dir = _validate_output_dir(payload.output_dir)
    pid = str(uuid.uuid4())
    return create_project(pid, name, ctype, out_dir, (payload.description or "").strip()[:240])


@router.patch("/projects/{project_id}")
def edit_existing_project(project_id: str, payload: UpdateProjectRequest):
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")
    out_dir = _validate_output_dir(payload.output_dir) if payload.output_dir is not None and payload.output_dir.strip() else None
    clean_name = re.sub(r"[\x00-\x1f\x7f]", "", payload.name).strip()[:80] if payload.name is not None else None
    ctype = payload.content_type.lower().strip() if payload.content_type is not None else None
    if ctype is not None and ctype not in ("gaming", "movie", "web_series", "anime", "mixed"):
        ctype = "mixed"
    return update_project(project_id, name=clean_name, content_type=ctype, output_dir=out_dir, description=payload.description)


@router.delete("/projects/{project_id}")
def remove_project(project_id: str):
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")
    delete_project(project_id)
    return {"status": "deleted", "id": project_id}


# --- Safe Media Streaming (supports ANY custom project output folder!) ---

@router.get("/media/clip/{clip_id}")
def stream_clip_media(clip_id: str):
    clip = get_clip(clip_id)
    if not clip or not clip.get("rendered_video_path"):
        raise HTTPException(status_code=404, detail="Rendered clip not found")
    p = Path(clip["rendered_video_path"]).resolve()
    if not p.is_file() or p.suffix.lower() != ".mp4":
        raise HTTPException(status_code=404, detail="Clip file missing on disk")
    return FileResponse(str(p), media_type="video/mp4", filename=p.name)


@router.get("/media/merged/{merge_id}")
def stream_merged_media(merge_id: str):
    rec = get_merged_video(merge_id)
    if not rec or not rec.get("output_path"):
        raise HTTPException(status_code=404, detail="Merged video not found")
    p = Path(rec["output_path"]).resolve()
    if not p.is_file() or p.suffix.lower() != ".mp4":
        raise HTTPException(status_code=404, detail="Merged file missing on disk")
    return FileResponse(str(p), media_type="video/mp4", filename=p.name)


# --- Folder Browser (for picking custom project output destinations) ---

@router.get("/browse-folders")
def browse_folders(directory: Optional[str] = None):
    if not directory:
        if os.name == "nt":
            drives = []
            for letter in string.ascii_uppercase:
                drive_str = f"{letter}:\\"
                if os.path.exists(drive_str):
                    drives.append({"name": drive_str, "path": drive_str, "is_dir": True, "is_drive": True})
            return {"current_path": "", "parent_path": None, "items": drives}
        directory = "/"

    if "\x00" in directory:
        raise HTTPException(status_code=400, detail="Invalid path")
    target_dir = Path(directory).resolve()
    if not target_dir.exists() or not target_dir.is_dir():
        raise HTTPException(status_code=404, detail="Directory not found")
    parent_path = str(target_dir.parent) if target_dir != target_dir.parent else None
    items = []
    for entry in os.scandir(target_dir):
        try:
            if entry.name.startswith((".", "$")):
                continue
            if entry.is_dir():
                items.append({"name": entry.name, "path": entry.path, "is_dir": True})
        except PermissionError:
            continue
    items.sort(key=lambda x: x["name"].lower())
    return {"current_path": str(target_dir), "parent_path": parent_path, "items": items}


# --- Native Local File Browser (Crucial for 100 GB Files) ---

@router.get("/browse-files")
def browse_files(directory: Optional[str] = None):
    """
    Lists directories and video files locally on the machine.
    Allows user to select 100 GB files without uploading them over HTTP.
    """
    # If no directory requested, return root drive letters on Windows or root / on Unix
    if not directory:
        if os.name == "nt":
            drives = []
            for letter in string.ascii_uppercase:
                drive_str = f"{letter}:\\"
                if os.path.exists(drive_str):
                    drives.append({
                        "name": drive_str,
                        "path": drive_str,
                        "is_dir": True,
                        "is_drive": True
                    })
            return {"current_path": "", "parent_path": None, "items": drives}
        else:
            directory = "/"

    if "\x00" in directory:
        raise HTTPException(status_code=400, detail="Invalid directory path")
    target_dir = Path(directory).resolve()
    if not target_dir.exists() or not target_dir.is_dir():
        raise HTTPException(status_code=404, detail="Directory not found")

    video_extensions = VIDEO_EXTENSIONS
    items = []

    try:
        parent_path = str(target_dir.parent) if target_dir != target_dir.parent else None

        for entry in os.scandir(target_dir):
            try:
                if entry.name.startswith((".", "$")):
                    continue
                if entry.is_dir():
                    items.append({
                        "name": entry.name,
                        "path": entry.path,
                        "is_dir": True,
                        "size_gb": 0
                    })
                elif entry.is_file():
                    ext = Path(entry.name).suffix.lower()
                    if ext in video_extensions:
                        size_gb = round(entry.stat().st_size / (1024**3), 2)
                        items.append({
                            "name": entry.name,
                            "path": entry.path,
                            "is_dir": False,
                            "size_gb": size_gb,
                            "extension": ext
                        })
            except PermissionError:
                continue

        # Sort: directories first, then files
        items.sort(key=lambda x: (not x["is_dir"], x["name"].lower()))

        return {
            "current_path": str(target_dir),
            "parent_path": parent_path,
            "items": items
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/inspect-video")
def inspect_video_endpoint(path: str):
    """Inspects a local video file's duration, resolution, FPS, rotation, and audio tracks."""
    clean_path = _validate_video_path(path)
    try:
        return MediaInspector.inspect(clean_path)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


def _parse_timestamp_to_seconds(val: Any) -> float:
    """Accepts numeric seconds (e.g. 90.5) or 'MM:SS' / 'HH:MM:SS' strings."""
    if isinstance(val, (int, float)):
        return max(0.0, float(val))
    s = str(val or "").strip()
    if not s:
        return 0.0
    if ":" in s:
        parts = s.split(":")
        try:
            nums = [float(p) for p in parts]
            if len(nums) == 2:
                return max(0.0, nums[0] * 60.0 + nums[1])
            if len(nums) == 3:
                return max(0.0, nums[0] * 3600.0 + nums[1] * 60.0 + nums[2])
        except ValueError:
            pass
    try:
        return max(0.0, float(s))
    except ValueError:
        raise ValueError(f"Invalid timestamp: '{s}'. Use seconds or MM:SS / HH:MM:SS.")


# --- Job Management ---

@router.post("/jobs")
async def create_new_job(payload: CreateJobRequest, background_tasks: BackgroundTasks):
    video_path = _validate_video_path(payload.video_path)

    # Inspect file size
    file_size_bytes = os.path.getsize(video_path)
    file_size_gb = round(file_size_bytes / (1024**3), 2)
    file_name = Path(video_path).name

    content_type = (payload.content_type or "gaming").lower()
    if content_type not in ["gaming", "movie", "web_series", "anime"]:
        content_type = "gaming"

    project_id, resolved_out = _resolve_output_dir(payload.project_id, payload.output_dir)

    job_id = str(uuid.uuid4())
    safe_target_count = max(1, min(200, int(payload.target_clip_count or 30)))
    safe_cap_size = max(10, min(36, int(payload.caption_size or 18)))
    safe_cap_pos = (payload.caption_position or "middle").lower()
    if safe_cap_pos not in ("top", "middle", "bottom"):
        safe_cap_pos = "middle"

    job = create_job(
        job_id=job_id,
        video_path=video_path,
        file_name=file_name,
        file_size_gb=file_size_gb,
        auto_publish=False,
        resolution=payload.resolution if payload.resolution in ("1080p", "4k") else "1080p",
        aspect_ratio=payload.aspect_ratio if payload.aspect_ratio in ("vertical", "horizontal") else "vertical",
        target_clip_count=safe_target_count,
        layout=payload.layout if payload.layout in ("auto", "single", "streamer_split", "podcast", "cinematic_blur") else "auto",
        caption_size=safe_cap_size,
        caption_position=safe_cap_pos,
        youtube_url="",
        content_type=content_type,
        content_title=re.sub(r"[\x00-\x1f\x7f<>]", "", (payload.content_title or "")).strip()[:120],
        audio_language=_sanitize_lang(payload.audio_language, "auto"),
        use_embedded_subs=True,
        caption_color=_sanitize_hex(payload.caption_color, ""),
        caption_highlight_color=_sanitize_hex(payload.caption_highlight_color, ""),
        subtitle_style=_sanitize_style(payload.subtitle_style, "tiktok_style"),
        clip_duration_mode=payload.clip_duration_mode if payload.clip_duration_mode in ("auto_mix", "15s", "30-45s", "60-120s") else "auto_mix",
        effect_preset=_sanitize_effect(payload.effect_preset),
        fade_edges=bool(payload.fade_edges),
        project_id=project_id,
        output_dir=resolved_out,
        caption_translate_lang=_sanitize_lang(payload.caption_translate_lang, "")
    )

    # Launch pipeline sequentially in background
    background_tasks.add_task(PipelineOrchestrator.run_pipeline, job_id)

    return job


@router.get("/jobs")
def list_jobs(include_trashed: bool = False, project_id: Optional[str] = None):
    return get_all_jobs(include_trashed=include_trashed, project_id=project_id)


@router.get("/jobs/trashed")
def list_trashed_jobs():
    """Returns all ended/trashed video sessions."""
    return get_trashed_jobs()


@router.post("/jobs/empty-trash")
def empty_all_trash():
    """Permanently deletes all junk sessions and completely purges their files from disk."""
    trashed = get_trashed_jobs()
    deleted_ids = []
    for j in trashed:
        jid = j["id"]
        _safe_rmtree_job_dir(get_job_output_dir(j), jid)
        permanently_delete_job(jid)
        deleted_ids.append(jid)
    return {"status": "trash_emptied", "deleted_count": len(deleted_ids), "deleted_ids": deleted_ids}


@router.post("/jobs/{job_id}/trash")
def move_job_to_trash(job_id: str):
    """Ends a video session and moves its processed video outputs to the junk bin."""
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    trashed = trash_job(job_id)
    return {"status": "trashed", "job": trashed}


@router.post("/jobs/{job_id}/retry")
def retry_job(job_id: str, background_tasks: BackgroundTasks):
    """Retries or restarts the pipeline for a failed or interrupted job."""
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    update_job_status(job_id, "queued", 0, "Restarting pipeline...")
    add_job_log(job_id, "Job extraction restarted by user.")
    background_tasks.add_task(PipelineOrchestrator.run_pipeline, job_id)
    return {"status": "restarted", "job_id": job_id}


@router.post("/jobs/{job_id}/restore")
def restore_job_from_trash(job_id: str):
    """Restores an ended session back to active status."""
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    restored = restore_job(job_id)
    return {"status": "restored", "job": restored}


@router.delete("/jobs/{job_id}")
def delete_job_permanently(job_id: str):
    """Completely and permanently deletes the video session and removes all its processed files from disk."""
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    # 1. Permanently wipe output folder on disk (verified UUID subfolder only)
    _safe_rmtree_job_dir(get_job_output_dir(job), job_id)

    # 2. Wipe database records
    permanently_delete_job(job_id)
    return {"status": "permanently_deleted", "job_id": job_id}


@router.get("/jobs/{job_id}")
def get_job_details(job_id: str):
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.get("/jobs/{job_id}/events")
async def job_events(job_id: str):
    """Server-Sent Events endpoint streaming real-time pipeline status and logs."""
    async def event_generator():
        q = asyncio.Queue()
        if job_id not in JOB_EVENT_QUEUES:
            JOB_EVENT_QUEUES[job_id] = []
        JOB_EVENT_QUEUES[job_id].append(q)

        try:
            # Yield initial state
            job = get_job(job_id)
            if job:
                yield f"data: {json.dumps({'event': 'init', 'data': job})}\n\n"

            while True:
                # Wait for next event or heartbeat
                try:
                    msg = await asyncio.wait_for(q.get(), timeout=15.0)
                    yield f"data: {json.dumps(msg)}\n\n"
                except asyncio.TimeoutError:
                    # Keep-alive heartbeat comment
                    yield ": ping\n\n"
        finally:
            if job_id in JOB_EVENT_QUEUES and q in JOB_EVENT_QUEUES[job_id]:
                JOB_EVENT_QUEUES[job_id].remove(q)

    import json
    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )


# --- Clip Actions ---

@router.post("/jobs/{job_id}/render-all")
async def render_all_clips(
    job_id: str,
    background_tasks: BackgroundTasks,
    payload: Optional[RenderAllRequest] = None
):
    """Triggers batch rendering for all clips of this job in sequence using GPU NVENC."""
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    res = payload.resolution if payload else None
    aspect = payload.aspect_ratio if payload else None
    layout = payload.layout if payload else None
    cap_size = (payload.caption_size or 18) if payload else 18
    cap_pos = (payload.caption_position or "middle") if payload else "middle"
    style_preset = payload.style_preset if payload else None
    cap_color = payload.caption_color if payload else None
    cap_highlight = payload.caption_highlight_color if payload else None
    background_tasks.add_task(
        PipelineOrchestrator.render_all_clips_batch,
        job_id,
        resolution=res,
        aspect_ratio=aspect,
        layout=layout,
        caption_size=cap_size,
        caption_position=cap_pos,
        style_preset=style_preset,
        caption_color=cap_color,
        caption_highlight_color=cap_highlight,
        effect_preset=payload.effect_preset if payload else None,
        fade_edges=payload.fade_edges if payload else None
    )
    return {"status": "batch_rendering_started", "job_id": job_id, "resolution": res, "aspect_ratio": aspect, "layout": layout}


@router.post("/jobs/{job_id}/render-clip/{clip_id}")
async def render_clip(job_id: str, clip_id: str, payload: RenderClipRequest, background_tasks: BackgroundTasks):
    job = get_job(job_id)
    clip = get_clip(clip_id)
    if not job or not clip:
        raise HTTPException(status_code=404, detail="Job or Clip not found")

    target_res = (payload.resolution or clip.get("resolution") or "4k").lower()
    target_aspect = (payload.aspect_ratio or clip.get("aspect_ratio") or "vertical").lower()
    target_layout = (payload.layout or clip.get("layout") or "single").lower()
    cap_size = payload.caption_size or 18
    cap_pos = payload.caption_position or "middle"
    if target_res not in ["4k", "1080p"]:
        target_res = "4k"
    if target_aspect not in ["vertical", "horizontal"]:
        target_aspect = "vertical"
    if target_layout not in ["single", "streamer_split", "podcast", "cinematic_blur", "auto"]:
        target_layout = "auto"

    force_rerender = bool(payload.force_rerender)
    if force_rerender:
        # Wipe existing cut to force full recreation/retry from scratch
        if target_layout != "auto":
            clear_clip_rendered_format(clip_id, target_res, target_aspect, target_layout)
    else:
        # Instant format transition if target format was already cut/rendered!
        switched = switch_clip_format(clip_id, target_res, target_aspect, target_layout) if target_layout != "auto" else None
        if switched:
            broadcast_event(job_id, "clip_ready", {
                "clip_id": clip_id,
                "rendered_path": switched["rendered_video_path"],
                "resolution": target_res,
                "aspect_ratio": target_aspect,
                "layout": target_layout
            })
            return {
                "status": "switched_ready",
                "clip": switched,
                "instant": True,
                "resolution": target_res,
                "aspect_ratio": target_aspect,
                "layout": target_layout
            }

    # Otherwise render with NVIDIA GPU NVENC
    background_tasks.add_task(
        PipelineOrchestrator.render_single_clip,
        job_id,
        clip_id,
        payload.style_preset,
        target_res,
        target_aspect,
        target_layout,
        cap_size,
        cap_pos,
        payload.caption_color,
        payload.caption_highlight_color,
        payload.effect_preset,
        payload.fade_edges
    )
    return {
        "status": "rendering_started",
        "clip_id": clip_id,
        "resolution": target_res,
        "aspect_ratio": target_aspect,
        "layout": target_layout,
        "recreated": force_rerender
    }


@router.post("/jobs/{job_id}/recreate-clip/{clip_id}")
async def recreate_clip(job_id: str, clip_id: str, payload: RenderClipRequest, background_tasks: BackgroundTasks):
    """Explicitly retry/recreate and completely re-render a clip with updated face tracking and layout."""
    job = get_job(job_id)
    clip = get_clip(clip_id)
    if not job or not clip:
        raise HTTPException(status_code=404, detail="Job or Clip not found")

    target_res = (payload.resolution or clip.get("resolution") or "4k").lower()
    target_aspect = (payload.aspect_ratio or clip.get("aspect_ratio") or "vertical").lower()
    target_layout = (payload.layout or clip.get("layout") or "streamer_split").lower()
    cap_size = payload.caption_size or 18
    cap_pos = payload.caption_position or "middle"
    if target_res not in ["4k", "1080p"]:
        target_res = "4k"
    if target_aspect not in ["vertical", "horizontal"]:
        target_aspect = "vertical"
    if target_layout not in ["single", "streamer_split", "podcast", "cinematic_blur", "auto"]:
        target_layout = "auto"

    # Invalidate and delete existing rendered clip
    if target_layout != "auto":
        clear_clip_rendered_format(clip_id, target_res, target_aspect, target_layout)
    add_job_log(job_id, f"Recreating clip {clip_id} ({target_res.upper()} {target_aspect} {target_layout}) with font size {cap_size} in {cap_pos}...")

    background_tasks.add_task(
        PipelineOrchestrator.render_single_clip,
        job_id,
        clip_id,
        payload.style_preset or clip.get("recommended_edit_style"),
        target_res,
        target_aspect,
        target_layout,
        cap_size,
        cap_pos,
        payload.caption_color,
        payload.caption_highlight_color,
        payload.effect_preset,
        payload.fade_edges
    )
    return {
        "status": "recreating",
        "clip_id": clip_id,
        "resolution": target_res,
        "aspect_ratio": target_aspect,
        "layout": target_layout
    }


# --- Top-Bottom Vertical Video Merger ---

@router.post("/merge-videos")
async def merge_two_videos(payload: MergeVideosRequest):
    """Merges any two local videos stacked vertically (TOP + BOTTOM) with full user freedom."""
    top_path = _validate_video_path(payload.top_video_path)
    bot_path = _validate_video_path(payload.bottom_video_path)

    project_id, base_out = _resolve_output_dir(payload.project_id, payload.output_dir)
    merge_id = str(uuid.uuid4())
    merged_dir = Path(base_out) / "merged"
    merged_dir.mkdir(parents=True, exist_ok=True)
    out_file = merged_dir / f"merged_{merge_id}.mp4"

    safe_split = max(0.2, min(0.8, float(payload.split_ratio if payload.split_ratio is not None else 0.5)))
    safe_divider_h = max(0, min(16, int(payload.divider_height if payload.divider_height is not None else 4)))
    safe_divider_c = _sanitize_hex(payload.divider_color, "#6366f1")
    safe_dur_lim = max(0.0, min(3600.0, float(payload.duration_limit or 0.0)))
    safe_eff = _sanitize_effect(payload.effect_preset)
    merge_style = _sanitize_style(payload.subtitle_style, "none")

    try:
        res = await asyncio.to_thread(
            VideoMerger.merge_vertical,
            top_path,
            bot_path,
            str(out_file),
            safe_split,
            payload.resolution if payload.resolution in ("1080p", "4k") else "1080p",
            payload.top_fit if payload.top_fit in ("fill", "fit") else "fill",
            payload.bottom_fit if payload.bottom_fit in ("fill", "fit") else "fill",
            payload.audio_source if payload.audio_source in ("top", "bottom", "both", "mute") else "top",
            payload.duration_mode if payload.duration_mode in ("shortest", "longest") else "shortest",
            max(0.0, float(payload.top_start or 0.0)),
            max(0.0, float(payload.bottom_start or 0.0)),
            safe_dur_lim,
            safe_divider_h,
            safe_divider_c,
            max(0, min(16, int(payload.top_audio_track or 0))),
            max(0, min(16, int(payload.bottom_audio_track or 0))),
            safe_eff,
            bool(payload.fade_edges)
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    if merge_style not in ("", "none", "off", "disabled"):
        try:
            import subprocess as _sp
            from pipeline.audio_extractor import AudioProxyExtractor
            from pipeline.transcriber import WhisperTranscriber
            from pipeline.video_editor import SubtitleGenerator
            wav_tmp = str(merged_dir / f"_m_aud_{merge_id[:8]}.wav")
            tx_json_tmp = str(merged_dir / f"_m_tx_{merge_id[:8]}.json")
            ass_tmp = str(merged_dir / f"_m_sub_{merge_id[:8]}.ass")
            captioned_file = merged_dir / f"merged_{merge_id}_sub.mp4"
            await asyncio.to_thread(AudioProxyExtractor.extract_audio, str(out_file), wav_tmp)
            tx_data = await asyncio.to_thread(
                WhisperTranscriber.transcribe,
                wav_tmp,
                tx_json_tmp,
                settings.WHISPER_MODEL,
                settings.WHISPER_COMPUTE_TYPE,
                settings.WHISPER_DEVICE,
                None,
                None,
                (payload.audio_language or "auto").lower().strip(),
                False,
                None,
                (payload.caption_translate_lang or "").lower().strip() or None
            )
            words = (tx_data or {}).get("words") or []
            if words:
                ass_path, evt_count = SubtitleGenerator.generate_ass(
                    words_data=words,
                    output_ass_path=ass_tmp,
                    clip_start=0.0,
                    clip_end=float(res["duration"]),
                    target_width=int(res["width"]),
                    target_height=int(res["height"]),
                    style_preset=merge_style,
                    aspect_ratio="vertical",
                    layout="single",
                    caption_size=int(payload.caption_size or 18),
                    caption_position=(payload.caption_position or "bottom").lower(),
                    caption_color=(payload.caption_color or "").strip() or None,
                    caption_highlight_color=(payload.caption_highlight_color or "").strip() or None
                )
                if evt_count > 0 and os.path.isfile(ass_path):
                    esc_ass = SubtitleGenerator.escape_ffmpeg_filter_path(ass_path)
                    burn_cmd = [
                        FFMPEG_BIN, "-y", "-i", str(out_file),
                        "-vf", f"subtitles=filename='{esc_ass}'",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
                        "-c:a", "copy", "-movflags", "+faststart", str(captioned_file)
                    ]
                    bres = await asyncio.to_thread(
                        _sp.run, burn_cmd, stdout=_sp.PIPE, stderr=_sp.PIPE, text=True, encoding="utf-8", errors="ignore", timeout=300
                    )
                    if bres.returncode == 0 and captioned_file.is_file() and captioned_file.stat().st_size > 0:
                        os.replace(str(captioned_file), str(out_file))
                        res["file_size_mb"] = round(os.path.getsize(str(out_file)) / (1024 * 1024), 2)
            for tmpf in (wav_tmp, tx_json_tmp, ass_tmp, str(captioned_file)):
                if os.path.isfile(tmpf):
                    try:
                        os.remove(tmpf)
                    except Exception:
                        pass
        except Exception as msub_err:
            print(f"[Merge] Caption burn skipped ({msub_err})")

    record = save_merged_video({
        "id": merge_id,
        "top_video_path": top_path,
        "top_file_name": Path(top_path).name,
        "bottom_video_path": bot_path,
        "bottom_file_name": Path(bot_path).name,
        "output_path": str(out_file),
        "split_ratio": float(payload.split_ratio if payload.split_ratio is not None else 0.5),
        "resolution": res["resolution"],
        "top_fit": payload.top_fit or "fill",
        "bottom_fit": payload.bottom_fit or "fill",
        "audio_source": payload.audio_source or "top",
        "duration_mode": payload.duration_mode or "shortest",
        "duration": res["duration"],
        "file_size_mb": res["file_size_mb"],
        "divider_height": int(payload.divider_height if payload.divider_height is not None else 4),
        "divider_color": payload.divider_color or "#2e343e",
        "project_id": project_id
    })
    record["media_url"] = f"/api/media/merged/{merge_id}"
    return record


@router.get("/merged-videos")
def get_all_merged_videos(project_id: Optional[str] = None):
    items = list_merged_videos(project_id=project_id)
    for it in items:
        it["media_url"] = f"/api/media/merged/{it['id']}"
    return items


@router.delete("/merged-videos/{merge_id}")
def remove_merged_video(merge_id: str):
    rec = get_merged_video(merge_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Merged video not found")
    out_path = rec.get("output_path", "")
    if out_path and os.path.isfile(out_path):
        try:
            os.remove(out_path)
        except Exception:
            pass
    delete_merged_video(merge_id)
    return {"status": "deleted", "id": merge_id}


# --- Manual Multi-Clip Timestamp Cutter ---

@router.post("/manual-cut")
async def manual_cut_clips(payload: ManualCutRequest):
    """Cuts multiple user-specified timestamp ranges (no captions) into exact 9:16 or 16:9 clips."""
    video_path = _validate_video_path(payload.video_path)
    if not payload.clips:
        raise HTTPException(status_code=400, detail="Please add at least one timestamp range to cut.")
    safe_max_manual = max(1, min(200, int(payload.max_clips or 30)))
    if len(payload.clips) > safe_max_manual:
        raise HTTPException(status_code=400, detail=f"Too many clips requested ({len(payload.clips)}). Maximum allowed is {safe_max_manual}.")

    try:
        meta = await asyncio.to_thread(MediaInspector.inspect, video_path)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Could not inspect video: {e}")

    vid_dur = float(meta.get("duration") or 0.0)
    parsed_ranges = []
    for idx, item in enumerate(payload.clips):
        try:
            st = _parse_timestamp_to_seconds(item.start_time)
            et = _parse_timestamp_to_seconds(item.end_time)
        except ValueError as ve:
            raise HTTPException(status_code=400, detail=f"Clip #{idx+1}: {ve}")
        if vid_dur > 0:
            et = min(et, vid_dur)
        if et <= st + 0.5:
            raise HTTPException(status_code=400, detail=f"Clip #{idx+1}: End time ({et:.1f}s) must be greater than start time ({st:.1f}s).")
        parsed_ranges.append({
            "start_time": round(st, 2),
            "end_time": round(et, 2),
            "duration": round(et - st, 2),
            "title": (item.title or "").strip() or f"Manual Cut #{idx+1} ({int(st//60)}:{int(st%60):02d}–{int(et//60)}:{int(et%60):02d})"
        })

    project_id, resolved_out = _resolve_output_dir(payload.project_id, payload.output_dir)
    job_id = str(uuid.uuid4())
    output_dir = Path(resolved_out) / job_id
    output_dir.mkdir(parents=True, exist_ok=True)
    file_size_gb = meta.get("file_size_gb", 0.0)
    c_type = (payload.content_type or "movie").lower()
    if c_type not in ("gaming", "movie", "web_series", "anime"):
        c_type = "movie"
    res_clean = (payload.resolution or "1080p").lower()
    if res_clean not in ("1080p", "4k"):
        res_clean = "1080p"
    aspect_clean = (payload.aspect_ratio or "vertical").lower()
    if aspect_clean not in ("vertical", "horizontal"):
        aspect_clean = "vertical"
    layout_clean = (payload.layout or "auto").lower()
    if layout_clean not in ("auto", "single", "streamer_split", "podcast", "cinematic_blur"):
        layout_clean = "auto"
    if layout_clean == "auto" and aspect_clean == "vertical":
        # Actually run LayoutDetector on the first cut range for real 9:16 detection!
        try:
            first_r = parsed_ranges[0]
            det = await asyncio.to_thread(
                LayoutDetector.detect_video_layout,
                video_path,
                first_r["start_time"],
                min(30.0, max(2.0, first_r["duration"])),
                10
            )
            det_mode = det.get("mode", "single")
            if det_mode in ("streamer_split", "tutorial"):
                layout_clean = "streamer_split"
            elif det_mode == "podcast":
                layout_clean = "podcast"
            elif det_mode == "single":
                layout_clean = "single"
            else:
                layout_clean = "cinematic_blur"
        except Exception:
            layout_clean = "cinematic_blur" if c_type in ("movie", "web_series", "anime") else "single"
    elif layout_clean == "auto":
        layout_clean = "single"

    eff_clean = _sanitize_effect(payload.effect_preset)
    fade_val = bool(payload.fade_edges)
    src_fps = float(meta.get("fps") or 30.0)
    manual_style = _sanitize_style(payload.style_preset, "none")
    safe_cap_size = max(10, min(36, int(payload.caption_size or 18)))
    safe_cap_pos = (payload.caption_position or "bottom").lower()
    if safe_cap_pos not in ("top", "middle", "bottom"):
        safe_cap_pos = "bottom"
    safe_cap_color = _sanitize_hex(payload.caption_color, "")
    safe_cap_hi = _sanitize_hex(payload.caption_highlight_color, "")
    safe_aud_lang = _sanitize_lang(payload.audio_language, "auto")
    safe_tx_lang = _sanitize_lang(payload.caption_translate_lang, "")

    create_job(
        job_id=job_id,
        video_path=video_path,
        file_name=Path(video_path).name,
        file_size_gb=file_size_gb,
        auto_publish=False,
        resolution=res_clean,
        aspect_ratio=aspect_clean,
        target_clip_count=len(parsed_ranges),
        layout=layout_clean,
        caption_size=safe_cap_size,
        caption_position=safe_cap_pos,
        content_type=c_type,
        content_title="Manual Cuts",
        audio_language=safe_aud_lang,
        use_embedded_subs=bool(payload.use_embedded_subs),
        caption_color=safe_cap_color,
        caption_highlight_color=safe_cap_hi,
        subtitle_style=manual_style,
        effect_preset=eff_clean,
        fade_edges=fade_val,
        project_id=project_id,
        output_dir=resolved_out,
        caption_translate_lang=safe_tx_lang
    )
    update_job_metadata(job_id, vid_dur, meta.get("resolution", ""))
    update_job_status(job_id, "stage4_rendering", 15, f"Cutting {len(parsed_ranges)} manual clip(s)...")

    words_data = []
    if not payload.fast_copy and manual_style not in ("", "none", "off", "disabled"):
        try:
            from pipeline.audio_extractor import AudioProxyExtractor
            from pipeline.transcriber import WhisperTranscriber
            wav_tmp = str(output_dir / "manual_audio_16k.wav")
            tx_json_tmp = str(output_dir / "manual_transcript.json")
            update_job_status(job_id, "stage2_transcribing", 12, "Extracting dialogue for manual cut captions...")
            await asyncio.to_thread(AudioProxyExtractor.extract_audio, video_path, wav_tmp)
            tx_data = await asyncio.to_thread(
                WhisperTranscriber.transcribe,
                wav_tmp,
                tx_json_tmp,
                settings.WHISPER_MODEL,
                settings.WHISPER_COMPUTE_TYPE,
                settings.WHISPER_DEVICE,
                None,
                video_path,
                (payload.audio_language or "auto").lower().strip(),
                bool(payload.use_embedded_subs),
                None,
                (payload.caption_translate_lang or "").lower().strip() or None
            )
            words_data = (tx_data or {}).get("words") or []
        except Exception as m_tx_err:
            add_job_log(job_id, f"Manual caption extraction skipped ({m_tx_err})", level="WARN")

    clips_to_save = []
    for r in parsed_ranges:
        d = r["duration"]
        cat = "15s" if d <= 20.0 else ("30-45s" if d <= 55.0 else ("60-120s" if d <= 125.0 else "120s+"))
        cid = str(uuid.uuid4())
        t = r["title"]
        if "#Shorts" not in t and "#shorts" not in t:
            t_yt = f"{t} #Shorts"
        else:
            t_yt = t
        clips_to_save.append({
            "id": cid,
            "start_time": r["start_time"],
            "end_time": r["end_time"],
            "duration": d,
            "duration_category": cat,
            "moment_type": "iconic_scene" if c_type != "gaming" else "combat_action",
            "content_type": c_type,
            "virality_score": 100,
            "is_best_pick": False,
            "hook_reason": f"Manual timestamp cut ({r['start_time']:.1f}s – {r['end_time']:.1f}s)",
            "recommended_edit_style": payload.style_preset or "cinema_letterbox",
            "youtube_title": t_yt,
            "youtube_description": f"Manual cut from {Path(video_path).name}. #Shorts",
            "hashtags": "#Shorts, #ManualCut",
            "render_status": "rendering"
        })
    save_candidate_clips(job_id, clips_to_save, content_type=c_type)

    cut_results = []
    audio_idx = max(0, int(payload.audio_track_idx or 0))
    for i, c in enumerate(clips_to_save):
        out_path = str(output_dir / f"manual_{c['id']}_{layout_clean}_{aspect_clean}_{res_clean}.mp4")
        try:
            if payload.fast_copy:
                rendered_path = await asyncio.to_thread(
                    VideoRenderEngine.fast_cut_copy,
                    video_path, c["start_time"], c["end_time"], out_path, audio_idx
                )
            else:
                rendered_path = await asyncio.to_thread(
                    VideoRenderEngine.render_short_clip,
                    video_path, c["start_time"], c["end_time"], out_path, words_data,
                    payload.style_preset or "none",
                    meta.get("width") or 1920, meta.get("height") or 1080,
                    False, res_clean, aspect_clean, layout_clean,
                    payload.caption_size or 18, payload.caption_position or "bottom",
                    c_type,
                    (payload.caption_color or "").strip() or None,
                    (payload.caption_highlight_color or "").strip() or None,
                    audio_idx,
                    eff_clean,
                    fade_val,
                    src_fps
                )
            update_clip_render(c["id"], rendered_path, "ready", resolution=res_clean, aspect_ratio=aspect_clean, layout=layout_clean)
            add_job_log(job_id, f"Manual cut {i+1}/{len(clips_to_save)} ready: {Path(rendered_path).name}")
            cut_results.append({
                **c,
                "rendered_video_path": rendered_path,
                "render_status": "ready",
                "media_url": f"/api/media/clip/{c['id']}"
            })
        except Exception as e:
            update_clip_render(c["id"], "", "failed", resolution=res_clean, aspect_ratio=aspect_clean, layout=layout_clean)
            add_job_log(job_id, f"Manual cut {i+1} failed: {e}", level="ERROR")
            raise HTTPException(status_code=500, detail=f"Clip #{i+1} failed: {e}")

    update_job_status(job_id, "completed", 100, f"All {len(cut_results)} manual clip(s) cut successfully.")
    return {
        "job_id": job_id,
        "clips": cut_results,
        "job": get_job(job_id)
    }


class DownloadVideoRequest(BaseModel):
    url: str
    container: Optional[str] = "mp4"
    quality: Optional[str] = "1080p"
    project_id: Optional[str] = ""
    output_dir: Optional[str] = ""


def _validate_download_url(raw_url: str) -> str:
    """Strictly validates external https:// video URLs and blocks loopback/private/metadata SSRF targets."""
    import ipaddress
    import socket
    from urllib.parse import urlparse

    clean = (raw_url or "").strip()
    if not clean or clean.startswith("-") or len(clean) > 1024 or any(ch in clean for ch in ("\x00", "\r", "\n")):
        raise HTTPException(status_code=400, detail="Invalid video URL.")
    parsed = urlparse(clean)
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        raise HTTPException(status_code=400, detail="Only https:// video URLs are allowed.")
    host = parsed.hostname.lower().strip("[]")
    if host in ("localhost", "ip6-localhost") or host.endswith(".local"):
        raise HTTPException(status_code=400, detail="Local/private URLs are blocked.")
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise HTTPException(status_code=400, detail="Private or loopback IP URLs are blocked.")
    except ValueError:
        # Resolve hostname to block DNS pointing at internal/metadata IPs
        try:
            for info in socket.getaddrinfo(host, None):
                resolved_ip = ipaddress.ip_address(info[4][0])
                if resolved_ip.is_private or resolved_ip.is_loopback or resolved_ip.is_link_local or resolved_ip.is_reserved:
                    raise HTTPException(status_code=400, detail="URL resolves to a blocked private address.")
        except HTTPException:
            raise
        except Exception:
            pass
    return clean


class DownloadSettingsRequest(BaseModel):
    download_dir: str = ""


class OpenFolderRequest(BaseModel):
    path: Optional[str] = ""


def _resolve_downloads_dir(project_id: Optional[str] = "", output_dir: Optional[str] = "") -> Path:
    """Returns a validated dedicated downloads directory (custom request > saved setting > project/default downloads)."""
    explicit = (output_dir or "").strip()
    if explicit:
        base = Path(_validate_output_dir(explicit))
        dl = base if base.name.lower() == "downloads" else (base / "downloads")
        dl.mkdir(parents=True, exist_ok=True)
        return dl
    saved = (get_app_setting("download_dir", "") or "").strip()
    if saved and not (project_id or "").strip():
        try:
            dl = Path(_validate_output_dir(saved))
            dl.mkdir(parents=True, exist_ok=True)
            return dl
        except Exception:
            pass
    _, base_out = _resolve_output_dir(project_id, "")
    dl = Path(base_out) / "downloads"
    dl.mkdir(parents=True, exist_ok=True)
    return dl


def _prepare_ytdlp_opts(container: str, quality: str, downloads_dir: Path):
    fmt_map = {
        "best": "bv*+ba/b",
        "1080p": "bv*[height<=1080]+ba/b[height<=1080]/bv*+ba/b",
        "720p": "bv*[height<=720]+ba/b[height<=720]/bv*+ba/b",
        "480p": "bv*[height<=480]+ba/b[height<=480]/bv*+ba/b",
    }
    fmt_selector = "bestaudio/best" if container == "mp3" else fmt_map.get(quality, fmt_map["1080p"])
    ffmpeg_dir = str(Path(FFMPEG_BIN).parent) if os.path.isfile(FFMPEG_BIN) else None
    ydl_opts = {
        "format": fmt_selector,
        "outtmpl": str(downloads_dir / "%(title).80B [%(id)s].%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "restrictfilenames": True,
        "socket_timeout": 30,
        "retries": 3,
    }
    if container == "mp3":
        ydl_opts["postprocessors"] = [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": "192",
        }]
    else:
        ydl_opts["merge_output_format"] = container
    if ffmpeg_dir:
        ydl_opts["ffmpeg_location"] = ffmpeg_dir
    return ydl_opts


def _build_download_result(ydl, info, container: str):
    final_path = ydl.prepare_filename(info)
    base_p = Path(final_path)
    target_p = base_p.with_suffix(f".{container}")
    chosen = target_p if target_p.is_file() else base_p
    if not chosen.is_file():
        req_dls = info.get("requested_downloads") or []
        if req_dls and req_dls[0].get("filepath") and os.path.isfile(req_dls[0]["filepath"]):
            chosen = Path(req_dls[0]["filepath"])
    return {
        "title": (info.get("title") or chosen.stem)[:120],
        "duration": float(info.get("duration") or 0.0),
        "file_name": chosen.name,
        "output_path": str(chosen.resolve()),
        "folder": str(chosen.parent.resolve()),
        "container": chosen.suffix.lstrip(".").lower() or container,
        "file_size_mb": round(chosen.stat().st_size / (1024 * 1024), 2) if chosen.is_file() else 0.0,
    }


# --- Dedicated Downloads Folder Settings ---

@router.get("/downloads/settings")
def get_download_settings():
    saved = (get_app_setting("download_dir", "") or "").strip()
    if saved:
        try:
            dl = Path(_validate_output_dir(saved))
            return {"download_dir": str(dl), "is_custom": True}
        except Exception:
            pass
    default_dl = Path(settings.OUTPUT_DIR).resolve() / "downloads"
    default_dl.mkdir(parents=True, exist_ok=True)
    return {"download_dir": str(default_dl), "is_custom": False}


@router.post("/downloads/settings")
def update_download_settings(payload: DownloadSettingsRequest):
    raw = (payload.download_dir or "").strip()
    if not raw:
        set_app_setting("download_dir", "")
        default_dl = Path(settings.OUTPUT_DIR).resolve() / "downloads"
        default_dl.mkdir(parents=True, exist_ok=True)
        return {"download_dir": str(default_dl), "is_custom": False}
    validated = _validate_output_dir(raw)
    set_app_setting("download_dir", validated)
    return {"download_dir": validated, "is_custom": True}


@router.post("/downloads/open")
def open_downloads_folder(payload: OpenFolderRequest):
    import subprocess as _sp
    import sys as _sys

    target = Path(_validate_output_dir(payload.path)) if (payload.path or "").strip() else _resolve_downloads_dir("", "")
    target.mkdir(parents=True, exist_ok=True)
    try:
        if _sys.platform.startswith("win"):
            os.startfile(str(target))
        elif _sys.platform == "darwin":
            _sp.Popen(["open", str(target)])
        else:
            _sp.Popen(["xdg-open", str(target)])
        return {"status": "opened", "path": str(target)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Could not open folder: {e}")


# --- Video / Audio Link Downloader (.mp4 / .mkv / .mp3 via yt-dlp) ---

@router.post("/download-video")
async def download_video_from_url(payload: DownloadVideoRequest):
    """Downloads media from an external https:// link into .mp4, .mkv, or .mp3 inside the dedicated downloads folder."""
    url = _validate_download_url(payload.url)
    container = (payload.container or "mp4").lower().strip()
    if container not in ("mp4", "mkv", "mp3"):
        container = "mp4"
    quality = (payload.quality or "1080p").lower().strip()
    downloads_dir = _resolve_downloads_dir(payload.project_id, payload.output_dir)
    ydl_opts = _prepare_ytdlp_opts(container, quality, downloads_dir)

    def _run_dl():
        import yt_dlp
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            return _build_download_result(ydl, info, container)

    try:
        return await asyncio.to_thread(_run_dl)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Download failed: {str(e)[:300]}")


@router.post("/download-video/stream")
async def download_video_stream(payload: DownloadVideoRequest):
    """Streams real-time download progress (%) via SSE while saving .mp4, .mkv, or .mp3 into the dedicated downloads folder."""
    url = _validate_download_url(payload.url)
    container = (payload.container or "mp4").lower().strip()
    if container not in ("mp4", "mkv", "mp3"):
        container = "mp4"
    quality = (payload.quality or "1080p").lower().strip()
    downloads_dir = _resolve_downloads_dir(payload.project_id, payload.output_dir)
    ydl_opts = _prepare_ytdlp_opts(container, quality, downloads_dir)

    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()

    def _emit(event: Dict[str, Any]) -> None:
        loop.call_soon_threadsafe(queue.put_nowait, event)

    last_sent = {"pct": -1.0}

    def _hook(d: Dict[str, Any]) -> None:
        status = d.get("status")
        if status == "downloading":
            total = float(d.get("total_bytes") or d.get("total_bytes_estimate") or 0.0)
            downloaded = float(d.get("downloaded_bytes") or 0.0)
            pct = round(min(99.0, (downloaded / total) * 100.0), 1) if total > 0 else 0.0
            if pct >= last_sent["pct"] + 0.5 or pct == 0.0:
                last_sent["pct"] = pct
                speed = float(d.get("speed") or 0.0)
                eta = d.get("eta")
                _emit({
                    "type": "progress",
                    "percent": pct,
                    "downloaded_mb": round(downloaded / (1024 * 1024), 2),
                    "total_mb": round(total / (1024 * 1024), 2) if total > 0 else 0.0,
                    "speed_mb_s": round(speed / (1024 * 1024), 2) if speed > 0 else 0.0,
                    "eta": int(eta) if isinstance(eta, (int, float)) else None,
                    "status": "Downloading...",
                })
        elif status == "finished":
            _emit({
                "type": "progress",
                "percent": 99.0,
                "status": "Converting to .MP3..." if container == "mp3" else f"Merging .{container.upper()}...",
            })

    ydl_opts["progress_hooks"] = [_hook]

    def _worker():
        try:
            import yt_dlp
            _emit({"type": "progress", "percent": 0.0, "status": "Connecting..."})
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                result = _build_download_result(ydl, info, container)
            _emit({"type": "done", "result": result})
        except Exception as e:
            _emit({"type": "error", "detail": f"Download failed: {str(e)[:300]}"})
        finally:
            _emit({"type": "_eof"})

    asyncio.create_task(asyncio.to_thread(_worker))

    async def _event_gen():
        while True:
            evt = await queue.get()
            if evt.get("type") == "_eof":
                break
            yield f"data: {json.dumps(evt)}\n\n"

    return StreamingResponse(
        _event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# --- Settings Endpoint ---

@router.post("/settings")
def update_settings(payload: SettingsUpdateRequest):
    if payload.gemini_api_key is not None:
        settings.GEMINI_API_KEY = payload.gemini_api_key.strip()
    return {
        "status": "updated",
        "gemini_configured": bool(settings.GEMINI_API_KEY)
    }
