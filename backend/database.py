import os
import sqlite3
import json
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional
from config import DB_PATH, settings


def get_db_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False, timeout=30.0)
    conn.row_factory = sqlite3.Row
    # Enable Write-Ahead Logging for high concurrency and performance
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA busy_timeout = 30000;")
    return conn


def init_db():
    """Initialize database tables and run incremental migrations."""
    conn = get_db_connection()
    with conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS jobs (
            id TEXT PRIMARY KEY,
            video_path TEXT NOT NULL,
            file_name TEXT NOT NULL,
            file_size_gb REAL NOT NULL,
            duration REAL DEFAULT 0,
            resolution TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'queued',
            progress INTEGER NOT NULL DEFAULT 0,
            current_step TEXT DEFAULT '',
            auto_publish INTEGER NOT NULL DEFAULT 0,
            error_message TEXT DEFAULT '',
            is_trashed INTEGER NOT NULL DEFAULT 0,
            trashed_at TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS clips (
            id TEXT PRIMARY KEY,
            job_id TEXT NOT NULL,
            start_time REAL NOT NULL,
            end_time REAL NOT NULL,
            duration REAL NOT NULL,
            duration_category TEXT NOT NULL,
            virality_score INTEGER NOT NULL,
            is_best_pick INTEGER NOT NULL DEFAULT 0,
            hook_reason TEXT NOT NULL,
            recommended_edit_style TEXT NOT NULL,
            youtube_title TEXT NOT NULL,
            youtube_description TEXT NOT NULL,
            hashtags TEXT NOT NULL,
            resolution TEXT DEFAULT '4k',
            rendered_video_path TEXT DEFAULT '',
            rendered_1080p_path TEXT DEFAULT '',
            rendered_4k_path TEXT DEFAULT '',
            render_status TEXT NOT NULL DEFAULT 'pending',
            youtube_video_id TEXT DEFAULT '',
            youtube_url TEXT DEFAULT '',
            upload_status TEXT NOT NULL DEFAULT 'not_uploaded',
            upload_privacy TEXT DEFAULT 'private',
            upload_error TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            FOREIGN KEY (job_id) REFERENCES jobs (id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS job_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            level TEXT NOT NULL DEFAULT 'INFO',
            message TEXT NOT NULL,
            FOREIGN KEY (job_id) REFERENCES jobs (id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_clips_job ON clips (job_id);
        CREATE INDEX IF NOT EXISTS idx_logs_job ON job_logs (job_id);
        """)

        # Incremental migrations for existing databases
        # 1. Check jobs table columns
        cur = conn.execute("PRAGMA table_info(jobs)")
        job_cols = [r["name"] for r in cur.fetchall()]
        if "is_trashed" not in job_cols:
            conn.execute("ALTER TABLE jobs ADD COLUMN is_trashed INTEGER NOT NULL DEFAULT 0")
        if "trashed_at" not in job_cols:
            conn.execute("ALTER TABLE jobs ADD COLUMN trashed_at TEXT DEFAULT ''")
        if "target_clip_count" not in job_cols:
            conn.execute("ALTER TABLE jobs ADD COLUMN target_clip_count INTEGER DEFAULT 30")
        if "aspect_ratio" not in job_cols:
            conn.execute("ALTER TABLE jobs ADD COLUMN aspect_ratio TEXT DEFAULT 'vertical'")
        if "layout" not in job_cols:
            conn.execute("ALTER TABLE jobs ADD COLUMN layout TEXT DEFAULT 'single'")
        if "youtube_url" not in job_cols:
            conn.execute("ALTER TABLE jobs ADD COLUMN youtube_url TEXT DEFAULT ''")
        if "caption_size" not in job_cols:
            conn.execute("ALTER TABLE jobs ADD COLUMN caption_size INTEGER DEFAULT 18")
        if "caption_position" not in job_cols:
            conn.execute("ALTER TABLE jobs ADD COLUMN caption_position TEXT DEFAULT 'middle'")
        if "content_type" not in job_cols:
            conn.execute("ALTER TABLE jobs ADD COLUMN content_type TEXT DEFAULT 'gaming'")
        if "content_title" not in job_cols:
            conn.execute("ALTER TABLE jobs ADD COLUMN content_title TEXT DEFAULT ''")
        if "audio_language" not in job_cols:
            conn.execute("ALTER TABLE jobs ADD COLUMN audio_language TEXT DEFAULT 'auto'")
        if "use_embedded_subs" not in job_cols:
            conn.execute("ALTER TABLE jobs ADD COLUMN use_embedded_subs INTEGER DEFAULT 1")
        if "caption_color" not in job_cols:
            conn.execute("ALTER TABLE jobs ADD COLUMN caption_color TEXT DEFAULT ''")
        if "caption_highlight_color" not in job_cols:
            conn.execute("ALTER TABLE jobs ADD COLUMN caption_highlight_color TEXT DEFAULT ''")
        if "subtitle_style" not in job_cols:
            conn.execute("ALTER TABLE jobs ADD COLUMN subtitle_style TEXT DEFAULT ''")
        if "clip_duration_mode" not in job_cols:
            conn.execute("ALTER TABLE jobs ADD COLUMN clip_duration_mode TEXT DEFAULT 'auto_mix'")
        if "effect_preset" not in job_cols:
            conn.execute("ALTER TABLE jobs ADD COLUMN effect_preset TEXT DEFAULT 'none'")
        if "fade_edges" not in job_cols:
            conn.execute("ALTER TABLE jobs ADD COLUMN fade_edges INTEGER DEFAULT 0")
        if "project_id" not in job_cols:
            conn.execute("ALTER TABLE jobs ADD COLUMN project_id TEXT DEFAULT ''")
        if "output_dir" not in job_cols:
            conn.execute("ALTER TABLE jobs ADD COLUMN output_dir TEXT DEFAULT ''")
        if "caption_translate_lang" not in job_cols:
            conn.execute("ALTER TABLE jobs ADD COLUMN caption_translate_lang TEXT DEFAULT ''")

        # 2. Check clips table columns
        cur = conn.execute("PRAGMA table_info(clips)")
        clip_cols = [r["name"] for r in cur.fetchall()]
        if "resolution" not in clip_cols:
            conn.execute("ALTER TABLE clips ADD COLUMN resolution TEXT DEFAULT '4k'")
        if "aspect_ratio" not in clip_cols:
            conn.execute("ALTER TABLE clips ADD COLUMN aspect_ratio TEXT DEFAULT 'vertical'")
        if "layout" not in clip_cols:
            conn.execute("ALTER TABLE clips ADD COLUMN layout TEXT DEFAULT 'single'")
        if "rendered_1080p_path" not in clip_cols:
            conn.execute("ALTER TABLE clips ADD COLUMN rendered_1080p_path TEXT DEFAULT ''")
        if "rendered_4k_path" not in clip_cols:
            conn.execute("ALTER TABLE clips ADD COLUMN rendered_4k_path TEXT DEFAULT ''")
        if "rendered_vertical_1080p_path" not in clip_cols:
            conn.execute("ALTER TABLE clips ADD COLUMN rendered_vertical_1080p_path TEXT DEFAULT ''")
        if "rendered_vertical_4k_path" not in clip_cols:
            conn.execute("ALTER TABLE clips ADD COLUMN rendered_vertical_4k_path TEXT DEFAULT ''")
        if "rendered_horizontal_1080p_path" not in clip_cols:
            conn.execute("ALTER TABLE clips ADD COLUMN rendered_horizontal_1080p_path TEXT DEFAULT ''")
        if "rendered_horizontal_4k_path" not in clip_cols:
            conn.execute("ALTER TABLE clips ADD COLUMN rendered_horizontal_4k_path TEXT DEFAULT ''")
        if "rendered_split_1080p_path" not in clip_cols:
            conn.execute("ALTER TABLE clips ADD COLUMN rendered_split_1080p_path TEXT DEFAULT ''")
        if "rendered_split_4k_path" not in clip_cols:
            conn.execute("ALTER TABLE clips ADD COLUMN rendered_split_4k_path TEXT DEFAULT ''")
        if "rendered_split_horizontal_1080p_path" not in clip_cols:
            conn.execute("ALTER TABLE clips ADD COLUMN rendered_split_horizontal_1080p_path TEXT DEFAULT ''")
        if "rendered_split_horizontal_4k_path" not in clip_cols:
            conn.execute("ALTER TABLE clips ADD COLUMN rendered_split_horizontal_4k_path TEXT DEFAULT ''")
        if "rendered_cinematic_1080p_path" not in clip_cols:
            conn.execute("ALTER TABLE clips ADD COLUMN rendered_cinematic_1080p_path TEXT DEFAULT ''")
        if "rendered_cinematic_4k_path" not in clip_cols:
            conn.execute("ALTER TABLE clips ADD COLUMN rendered_cinematic_4k_path TEXT DEFAULT ''")
        if "rendered_cinematic_horizontal_1080p_path" not in clip_cols:
            conn.execute("ALTER TABLE clips ADD COLUMN rendered_cinematic_horizontal_1080p_path TEXT DEFAULT ''")
        if "rendered_cinematic_horizontal_4k_path" not in clip_cols:
            conn.execute("ALTER TABLE clips ADD COLUMN rendered_cinematic_horizontal_4k_path TEXT DEFAULT ''")
        if "rendered_podcast_1080p_path" not in clip_cols:
            conn.execute("ALTER TABLE clips ADD COLUMN rendered_podcast_1080p_path TEXT DEFAULT ''")
        if "rendered_podcast_4k_path" not in clip_cols:
            conn.execute("ALTER TABLE clips ADD COLUMN rendered_podcast_4k_path TEXT DEFAULT ''")
        if "rendered_podcast_horizontal_1080p_path" not in clip_cols:
            conn.execute("ALTER TABLE clips ADD COLUMN rendered_podcast_horizontal_1080p_path TEXT DEFAULT ''")
        if "rendered_podcast_horizontal_4k_path" not in clip_cols:
            conn.execute("ALTER TABLE clips ADD COLUMN rendered_podcast_horizontal_4k_path TEXT DEFAULT ''")
        if "moment_type" not in clip_cols:
            conn.execute("ALTER TABLE clips ADD COLUMN moment_type TEXT DEFAULT 'combat_action'")
        if "content_type" not in clip_cols:
            conn.execute("ALTER TABLE clips ADD COLUMN content_type TEXT DEFAULT 'gaming'")
        if "caption_size" not in clip_cols:
            conn.execute("ALTER TABLE clips ADD COLUMN caption_size INTEGER DEFAULT 18")
        if "caption_position" not in clip_cols:
            conn.execute("ALTER TABLE clips ADD COLUMN caption_position TEXT DEFAULT 'middle'")
        if "caption_color" not in clip_cols:
            conn.execute("ALTER TABLE clips ADD COLUMN caption_color TEXT DEFAULT ''")
        if "caption_highlight_color" not in clip_cols:
            conn.execute("ALTER TABLE clips ADD COLUMN caption_highlight_color TEXT DEFAULT ''")
        if "effect_preset" not in clip_cols:
            conn.execute("ALTER TABLE clips ADD COLUMN effect_preset TEXT DEFAULT 'none'")
        if "fade_edges" not in clip_cols:
            conn.execute("ALTER TABLE clips ADD COLUMN fade_edges INTEGER DEFAULT 0")

        # 3. Merged Top/Bottom Videos table
        conn.execute("""
        CREATE TABLE IF NOT EXISTS merged_videos (
            id TEXT PRIMARY KEY,
            top_video_path TEXT NOT NULL,
            top_file_name TEXT NOT NULL,
            bottom_video_path TEXT NOT NULL,
            bottom_file_name TEXT NOT NULL,
            output_path TEXT NOT NULL,
            split_ratio REAL NOT NULL DEFAULT 0.5,
            resolution TEXT NOT NULL DEFAULT '1080p',
            top_fit TEXT NOT NULL DEFAULT 'fill',
            bottom_fit TEXT NOT NULL DEFAULT 'fill',
            audio_source TEXT NOT NULL DEFAULT 'top',
            duration_mode TEXT NOT NULL DEFAULT 'shortest',
            duration REAL NOT NULL DEFAULT 0,
            file_size_mb REAL NOT NULL DEFAULT 0,
            divider_height INTEGER NOT NULL DEFAULT 4,
            divider_color TEXT NOT NULL DEFAULT '#6366f1',
            project_id TEXT DEFAULT '',
            created_at TEXT NOT NULL
        );
        """)
        cur = conn.execute("PRAGMA table_info(merged_videos)")
        mv_cols = [r["name"] for r in cur.fetchall()]
        if "project_id" not in mv_cols:
            conn.execute("ALTER TABLE merged_videos ADD COLUMN project_id TEXT DEFAULT ''")

        # 4. Projects table (custom folder per content type / project)
        conn.execute("""
        CREATE TABLE IF NOT EXISTS projects (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            content_type TEXT NOT NULL DEFAULT 'mixed',
            output_dir TEXT NOT NULL,
            description TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        """)

        # 5. App Settings / First-Run Onboarding Profile table
        conn.execute("""
        CREATE TABLE IF NOT EXISTS app_settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        """)

    conn.close()


def create_job(
    job_id: str,
    video_path: str,
    file_name: str,
    file_size_gb: float,
    auto_publish: bool,
    resolution: str = "4k",
    aspect_ratio: str = "vertical",
    target_clip_count: int = 30,
    layout: str = "auto",
    caption_size: int = 18,
    caption_position: str = "middle",
    youtube_url: str = "",
    content_type: str = "gaming",
    content_title: str = "",
    audio_language: str = "auto",
    use_embedded_subs: bool = True,
    caption_color: str = "",
    caption_highlight_color: str = "",
    subtitle_style: str = "",
    clip_duration_mode: str = "auto_mix",
    effect_preset: str = "none",
    fade_edges: bool = False,
    project_id: str = "",
    output_dir: str = "",
    caption_translate_lang: str = ""
) -> Dict[str, Any]:
    now = datetime.utcnow().isoformat()
    conn = get_db_connection()
    with conn:
        conn.execute("""
            INSERT INTO jobs (
                id, video_path, file_name, file_size_gb, auto_publish, resolution, aspect_ratio,
                target_clip_count, layout, caption_size, caption_position, youtube_url,
                content_type, content_title, audio_language, use_embedded_subs,
                caption_color, caption_highlight_color, subtitle_style, clip_duration_mode,
                effect_preset, fade_edges, project_id, output_dir, caption_translate_lang,
                created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            job_id, video_path, file_name, file_size_gb, 1 if auto_publish else 0,
            resolution, aspect_ratio, target_clip_count, layout, caption_size, caption_position,
            youtube_url, content_type, content_title, audio_language, 1 if use_embedded_subs else 0,
            caption_color, caption_highlight_color, subtitle_style, clip_duration_mode,
            effect_preset or "none", 1 if fade_edges else 0,
            project_id or "", output_dir or "", (caption_translate_lang or "").strip().lower(),
            now, now
        ))
    conn.close()
    return get_job(job_id)


def update_job_status(job_id: str, status: str, progress: int, current_step: str, error_message: str = ""):
    now = datetime.utcnow().isoformat()
    conn = get_db_connection()
    with conn:
        conn.execute("""
            UPDATE jobs
            SET status = ?, progress = ?, current_step = ?, error_message = ?, updated_at = ?
            WHERE id = ?
        """, (status, progress, current_step, error_message, now, job_id))
    conn.close()


def update_job_metadata(job_id: str, duration: float, resolution: str):
    now = datetime.utcnow().isoformat()
    conn = get_db_connection()
    with conn:
        conn.execute("""
            UPDATE jobs
            SET duration = ?, resolution = ?, updated_at = ?
            WHERE id = ?
        """, (duration, resolution, now, job_id))
    conn.close()


def add_job_log(job_id: str, message: str, level: str = "INFO"):
    now = datetime.utcnow().isoformat()
    conn = get_db_connection()
    with conn:
        conn.execute("""
            INSERT INTO job_logs (job_id, timestamp, level, message)
            VALUES (?, ?, ?, ?)
        """, (job_id, now, level, message))
    conn.close()


def save_candidate_clips(job_id: str, clips_data: List[Dict[str, Any]], content_type: str = "gaming"):
    now = datetime.utcnow().isoformat()
    conn = get_db_connection()
    with conn:
        for c in clips_data:
            conn.execute("""
                INSERT OR REPLACE INTO clips (
                    id, job_id, start_time, end_time, duration, duration_category,
                    virality_score, is_best_pick, hook_reason, recommended_edit_style,
                    youtube_title, youtube_description, hashtags, render_status,
                    moment_type, content_type, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                c["id"], job_id, c["start_time"], c["end_time"], c["duration"],
                c["duration_category"], c["virality_score"], 1 if c.get("is_best_pick") else 0,
                c.get("hook_reason", ""), c.get("recommended_edit_style", "dynamic_zoom_bold"),
                c.get("youtube_title", ""), c.get("youtube_description", ""),
                c.get("hashtags", ""), c.get("render_status", "pending"),
                c.get("moment_type", "combat_action"), c.get("content_type", content_type), now
            ))
    conn.close()


def _get_format_path_column(res_clean: str, aspect_clean: str, layout_clean: str) -> str:
    """Resolve the DB column name storing the rendered video path for a format combo."""
    if layout_clean == "streamer_split":
        if aspect_clean == "horizontal":
            return "rendered_split_horizontal_1080p_path" if res_clean == "1080p" else "rendered_split_horizontal_4k_path"
        return "rendered_split_1080p_path" if res_clean == "1080p" else "rendered_split_4k_path"
    if layout_clean == "cinematic_blur":
        if aspect_clean == "horizontal":
            return "rendered_cinematic_horizontal_1080p_path" if res_clean == "1080p" else "rendered_cinematic_horizontal_4k_path"
        return "rendered_cinematic_1080p_path" if res_clean == "1080p" else "rendered_cinematic_4k_path"
    if layout_clean == "podcast":
        if aspect_clean == "horizontal":
            return "rendered_podcast_horizontal_1080p_path" if res_clean == "1080p" else "rendered_podcast_horizontal_4k_path"
        return "rendered_podcast_1080p_path" if res_clean == "1080p" else "rendered_podcast_4k_path"
    if aspect_clean == "horizontal":
        return "rendered_horizontal_1080p_path" if res_clean == "1080p" else "rendered_horizontal_4k_path"
    return "rendered_1080p_path" if res_clean == "1080p" else "rendered_4k_path"


def _normalize_format(resolution: str, aspect_ratio: str, layout: str):
    res_clean = (resolution or "4k").lower()
    aspect_clean = (aspect_ratio or "vertical").lower()
    layout_clean = (layout or "single").lower()
    if aspect_clean not in ["vertical", "horizontal"]:
        aspect_clean = "vertical"
    if res_clean not in ["4k", "1080p"]:
        res_clean = "4k"
    if layout_clean not in ["single", "streamer_split", "podcast", "cinematic_blur"]:
        layout_clean = "single"
    return res_clean, aspect_clean, layout_clean


def update_clip_render(
    clip_id: str,
    rendered_path: str,
    render_status: str,
    resolution: str = "4k",
    aspect_ratio: str = "vertical",
    layout: str = "single"
):
    conn = get_db_connection()
    res_clean, aspect_clean, layout_clean = _normalize_format(resolution, aspect_ratio, layout)
    col_key = _get_format_path_column(res_clean, aspect_clean, layout_clean)
    path_val = rendered_path if rendered_path else ""

    with conn:
        if layout_clean == "single" and aspect_clean == "vertical":
            vert_col = "rendered_vertical_1080p_path" if res_clean == "1080p" else "rendered_vertical_4k_path"
            conn.execute(f"""
                UPDATE clips
                SET rendered_video_path = ?, render_status = ?, resolution = ?, aspect_ratio = ?,
                    layout = ?, {col_key} = ?, {vert_col} = ?
                WHERE id = ?
            """, (path_val, render_status, res_clean, aspect_clean, layout_clean, path_val, path_val, clip_id))
        else:
            conn.execute(f"""
                UPDATE clips
                SET rendered_video_path = ?, render_status = ?, resolution = ?, aspect_ratio = ?,
                    layout = ?, {col_key} = ?
                WHERE id = ?
            """, (path_val, render_status, res_clean, aspect_clean, layout_clean, path_val, clip_id))
    conn.close()


def switch_clip_format(
    clip_id: str,
    target_resolution: str = "4k",
    target_aspect: str = "vertical",
    target_layout: str = "single"
) -> Optional[Dict[str, Any]]:
    """Switches active format (aspect ratio, resolution & layout) for a clip instantly if already rendered."""
    conn = get_db_connection()
    cur = conn.execute("SELECT * FROM clips WHERE id = ?", (clip_id,))
    clip = cur.fetchone()
    if not clip:
        conn.close()
        return None

    clip_dict = dict(clip)
    res_clean, aspect_clean, layout_clean = _normalize_format(target_resolution, target_aspect, target_layout)
    path_key = _get_format_path_column(res_clean, aspect_clean, layout_clean)
    cached_path = clip_dict.get(path_key, "")

    if cached_path and os.path.isfile(cached_path):
        with conn:
            conn.execute("""
                UPDATE clips
                SET resolution = ?, aspect_ratio = ?, layout = ?, rendered_video_path = ?, render_status = 'ready'
                WHERE id = ?
            """, (res_clean, aspect_clean, layout_clean, cached_path, clip_id))
        conn.close()
        return get_clip(clip_id)

    conn.close()
    return None


def clear_clip_rendered_format(
    clip_id: str,
    target_resolution: str = "4k",
    target_aspect: str = "vertical",
    target_layout: str = "single"
) -> None:
    """Wipes the cached rendered video on disk and in DB to force fresh recreation/retry."""
    conn = get_db_connection()
    cur = conn.execute("SELECT * FROM clips WHERE id = ?", (clip_id,))
    clip = cur.fetchone()
    if not clip:
        conn.close()
        return

    clip_dict = dict(clip)
    res_clean, aspect_clean, layout_clean = _normalize_format(target_resolution, target_aspect, target_layout)
    path_key = _get_format_path_column(res_clean, aspect_clean, layout_clean)

    old_path = clip_dict.get(path_key, "")
    if old_path and os.path.isfile(old_path):
        try:
            os.remove(old_path)
        except Exception:
            pass

    with conn:
        conn.execute(f"""
            UPDATE clips
            SET {path_key} = NULL, rendered_video_path = NULL, render_status = 'idle'
            WHERE id = ?
        """, (clip_id,))
    conn.close()


def switch_clip_resolution(clip_id: str, target_resolution: str) -> Optional[Dict[str, Any]]:
    """Backward-compatible alias for switch_clip_format defaulting to vertical."""
    return switch_clip_format(clip_id, target_resolution=target_resolution, target_aspect="vertical")


def update_clip_upload(clip_id: str, youtube_video_id: str, youtube_url: str, upload_status: str, privacy: str, error: str = ""):
    conn = get_db_connection()
    with conn:
        conn.execute("""
            UPDATE clips
            SET youtube_video_id = ?, youtube_url = ?, upload_status = ?, upload_privacy = ?, upload_error = ?
            WHERE id = ?
        """, (youtube_video_id, youtube_url, upload_status, privacy, error, clip_id))
    conn.close()


def get_job(job_id: str) -> Optional[Dict[str, Any]]:
    conn = get_db_connection()
    cur = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,))
    row = cur.fetchone()
    if not row:
        conn.close()
        return None
    job = dict(row)

    # Fetch clips
    cur = conn.execute("SELECT * FROM clips WHERE job_id = ? ORDER BY is_best_pick DESC, virality_score DESC", (job_id,))
    job["clips"] = [dict(c) for c in cur.fetchall()]

    # Fetch recent logs (last 50)
    cur = conn.execute("SELECT * FROM job_logs WHERE job_id = ? ORDER BY id DESC LIMIT 50", (job_id,))
    logs = [dict(l) for l in cur.fetchall()]
    logs.reverse()
    job["logs"] = logs

    conn.close()
    return job


def get_all_jobs(include_trashed: bool = False, project_id: Optional[str] = None) -> List[Dict[str, Any]]:
    conn = get_db_connection()
    if project_id:
        if include_trashed:
            cur = conn.execute("SELECT * FROM jobs WHERE project_id = ? ORDER BY created_at DESC", (project_id,))
        else:
            cur = conn.execute("SELECT * FROM jobs WHERE project_id = ? AND is_trashed = 0 ORDER BY created_at DESC", (project_id,))
    else:
        if include_trashed:
            cur = conn.execute("SELECT * FROM jobs ORDER BY created_at DESC")
        else:
            cur = conn.execute("SELECT * FROM jobs WHERE is_trashed = 0 ORDER BY created_at DESC")
    rows = cur.fetchall()
    jobs = []
    for r in rows:
        j = dict(r)
        # Count clips
        c_cur = conn.execute("SELECT COUNT(*) as count FROM clips WHERE job_id = ?", (j["id"],))
        j["clip_count"] = c_cur.fetchone()["count"]
        jobs.append(j)
    conn.close()
    return jobs


def get_trashed_jobs() -> List[Dict[str, Any]]:
    conn = get_db_connection()
    cur = conn.execute("SELECT * FROM jobs WHERE is_trashed = 1 ORDER BY trashed_at DESC")
    rows = cur.fetchall()
    jobs = []
    for r in rows:
        j = dict(r)
        c_cur = conn.execute("SELECT COUNT(*) as count FROM clips WHERE job_id = ?", (j["id"],))
        j["clip_count"] = c_cur.fetchone()["count"]

        # Calculate disk usage of the processed output files
        job_dir = get_job_output_dir(j)
        total_bytes = 0
        if job_dir.is_dir():
            for f in job_dir.glob("**/*"):
                if f.is_file():
                    total_bytes += f.stat().st_size
        j["processed_size_mb"] = round(total_bytes / (1024 * 1024), 2)
        jobs.append(j)
    conn.close()
    return jobs


def trash_job(job_id: str) -> Optional[Dict[str, Any]]:
    """Marks a session as over / moved to junk."""
    now = datetime.utcnow().isoformat()
    conn = get_db_connection()
    with conn:
        conn.execute("""
            UPDATE jobs
            SET is_trashed = 1, trashed_at = ?, updated_at = ?
            WHERE id = ?
        """, (now, now, job_id))
    conn.close()
    return get_job(job_id)


def restore_job(job_id: str) -> Optional[Dict[str, Any]]:
    """Restores a trashed session back to active."""
    now = datetime.utcnow().isoformat()
    conn = get_db_connection()
    with conn:
        conn.execute("""
            UPDATE jobs
            SET is_trashed = 0, trashed_at = '', updated_at = ?
            WHERE id = ?
        """, (now, job_id))
    conn.close()
    return get_job(job_id)


def permanently_delete_job(job_id: str) -> bool:
    """Completely removes a session record from SQLite database."""
    conn = get_db_connection()
    with conn:
        conn.execute("DELETE FROM job_logs WHERE job_id = ?", (job_id,))
        conn.execute("DELETE FROM clips WHERE job_id = ?", (job_id,))
        conn.execute("DELETE FROM jobs WHERE id = ?", (job_id,))
    conn.close()
    return True


def get_clip(clip_id: str) -> Optional[Dict[str, Any]]:
    conn = get_db_connection()
    cur = conn.execute("SELECT * FROM clips WHERE id = ?", (clip_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def update_clip_caption_prefs(
    clip_id: str,
    style_preset: Optional[str] = None,
    caption_size: Optional[int] = None,
    caption_position: Optional[str] = None,
    caption_color: Optional[str] = None,
    caption_highlight_color: Optional[str] = None,
    effect_preset: Optional[str] = None,
    fade_edges: Optional[bool] = None
):
    conn = get_db_connection()
    updates = []
    params = []
    if style_preset:
        updates.append("recommended_edit_style = ?")
        params.append(style_preset)
    if caption_size is not None and caption_size > 0:
        updates.append("caption_size = ?")
        params.append(int(caption_size))
    if caption_position:
        updates.append("caption_position = ?")
        params.append(caption_position.lower())
    if caption_color is not None:
        updates.append("caption_color = ?")
        params.append(caption_color)
    if caption_highlight_color is not None:
        updates.append("caption_highlight_color = ?")
        params.append(caption_highlight_color)
    if effect_preset is not None:
        updates.append("effect_preset = ?")
        params.append(effect_preset.lower() or "none")
    if fade_edges is not None:
        updates.append("fade_edges = ?")
        params.append(1 if fade_edges else 0)
    if not updates:
        conn.close()
        return
    params.append(clip_id)
    with conn:
        conn.execute(f"UPDATE clips SET {', '.join(updates)} WHERE id = ?", params)
    conn.close()


def save_merged_video(record: Dict[str, Any]) -> Dict[str, Any]:
    now = datetime.utcnow().isoformat()
    conn = get_db_connection()
    with conn:
        conn.execute("""
            INSERT INTO merged_videos (
                id, top_video_path, top_file_name, bottom_video_path, bottom_file_name,
                output_path, split_ratio, resolution, top_fit, bottom_fit,
                audio_source, duration_mode, duration, file_size_mb,
                divider_height, divider_color, project_id, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            record["id"], record["top_video_path"], record["top_file_name"],
            record["bottom_video_path"], record["bottom_file_name"], record["output_path"],
            record["split_ratio"], record["resolution"], record["top_fit"], record["bottom_fit"],
            record["audio_source"], record["duration_mode"], record["duration"],
            record["file_size_mb"], record["divider_height"], record["divider_color"],
            record.get("project_id", ""), now
        ))
    conn.close()
    return get_merged_video(record["id"])


def get_merged_video(merge_id: str) -> Optional[Dict[str, Any]]:
    conn = get_db_connection()
    cur = conn.execute("SELECT * FROM merged_videos WHERE id = ?", (merge_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def list_merged_videos(project_id: Optional[str] = None) -> List[Dict[str, Any]]:
    conn = get_db_connection()
    if project_id:
        cur = conn.execute("SELECT * FROM merged_videos WHERE project_id = ? ORDER BY created_at DESC", (project_id,))
    else:
        cur = conn.execute("SELECT * FROM merged_videos ORDER BY created_at DESC")
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def delete_merged_video(merge_id: str) -> bool:
    conn = get_db_connection()
    with conn:
        conn.execute("DELETE FROM merged_videos WHERE id = ?", (merge_id,))
    conn.close()
    return True


# --- App Profile / First-Run Onboarding Settings ---

def get_app_setting(key: str, default: str = "") -> str:
    conn = get_db_connection()
    cur = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,))
    row = cur.fetchone()
    conn.close()
    return str(row["value"]) if row else default


def set_app_setting(key: str, value: str):
    conn = get_db_connection()
    with conn:
        conn.execute(
            "INSERT INTO app_settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, str(value))
        )
    conn.close()


# --- Projects (per-content custom output destination folders) ---

def get_job_output_dir(job: Dict[str, Any]) -> Path:
    custom = (job.get("output_dir") or "").strip()
    if custom:
        return Path(custom) / job["id"]
    pid = (job.get("project_id") or "").strip()
    if pid:
        proj = get_project(pid)
        if proj and proj.get("output_dir"):
            return Path(proj["output_dir"]) / job["id"]
    return Path(settings.OUTPUT_DIR) / job["id"]


def create_project(
    project_id: str,
    name: str,
    content_type: str,
    output_dir: str,
    description: str = ""
) -> Dict[str, Any]:
    now = datetime.utcnow().isoformat()
    conn = get_db_connection()
    with conn:
        conn.execute("""
            INSERT INTO projects (id, name, content_type, output_dir, description, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (project_id, name, content_type, output_dir, description, now, now))
    conn.close()
    return get_project(project_id)


def get_project(project_id: str) -> Optional[Dict[str, Any]]:
    conn = get_db_connection()
    cur = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def list_projects() -> List[Dict[str, Any]]:
    conn = get_db_connection()
    cur = conn.execute("""
        SELECT p.*,
               (SELECT COUNT(*) FROM jobs j WHERE j.project_id = p.id AND j.is_trashed = 0) AS job_count,
               (SELECT COUNT(*) FROM merged_videos m WHERE m.project_id = p.id) AS merge_count
        FROM projects p
        ORDER BY p.updated_at DESC, p.created_at DESC
    """)
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def update_project(
    project_id: str,
    name: Optional[str] = None,
    content_type: Optional[str] = None,
    output_dir: Optional[str] = None,
    description: Optional[str] = None
) -> Optional[Dict[str, Any]]:
    now = datetime.utcnow().isoformat()
    updates = []
    params = []
    if name is not None and name.strip():
        updates.append("name = ?")
        params.append(name.strip())
    if content_type is not None:
        updates.append("content_type = ?")
        params.append(content_type.strip().lower())
    if output_dir is not None and output_dir.strip():
        updates.append("output_dir = ?")
        params.append(output_dir.strip())
    if description is not None:
        updates.append("description = ?")
        params.append(description.strip())
    if not updates:
        return get_project(project_id)
    updates.append("updated_at = ?")
    params.append(now)
    params.append(project_id)
    conn = get_db_connection()
    with conn:
        conn.execute(f"UPDATE projects SET {', '.join(updates)} WHERE id = ?", params)
    conn.close()
    return get_project(project_id)


def delete_project(project_id: str) -> bool:
    conn = get_db_connection()
    with conn:
        conn.execute("UPDATE jobs SET project_id = '' WHERE project_id = ?", (project_id,))
        conn.execute("UPDATE merged_videos SET project_id = '' WHERE project_id = ?", (project_id,))
        conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
    conn.close()
    return True


# Initialize schema on module load
init_db()
