import asyncio
import os
import uuid
import traceback
from pathlib import Path
from typing import Dict, Any, List, Optional, Callable

from config import settings, MAX_PARALLEL_RENDERS
from database import (
    update_job_status, update_job_metadata, add_job_log,
    save_candidate_clips, update_clip_render,
    update_clip_caption_prefs, get_job, get_clip, get_job_output_dir
)
from pipeline.audio_extractor import MediaInspector, AudioProxyExtractor
from pipeline.transcriber import WhisperTranscriber
from pipeline.ai_curator import ViralClipCurator
from pipeline.video_editor import VideoRenderEngine
from pipeline.layout_detector import LayoutDetector
from pipeline.scene_analyzer import SceneBehaviorAnalyzer

# In-memory subscriber queues for SSE live updates
JOB_EVENT_QUEUES: Dict[str, List[asyncio.Queue]] = {}


def broadcast_event(job_id: str, event_type: str, data: Dict[str, Any]):
    """Broadcast real-time SSE event to all connected frontend clients."""
    queues = JOB_EVENT_QUEUES.get(job_id, [])
    payload = {"event": event_type, "data": data}
    for q in queues:
        try:
            q.put_nowait(payload)
        except Exception:
            pass


class PipelineOrchestrator:
    """Orchestrates all 5 stages sequentially with explicit VRAM protection."""

    @staticmethod
    async def run_pipeline(job_id: str):
        job = get_job(job_id)
        if not job:
            return

        video_path = job["video_path"]
        content_type = (job.get("content_type") or "gaming").lower()
        content_title = (job.get("content_title") or "").strip()
        audio_language = (job.get("audio_language") or "auto").lower()
        use_embedded_subs = bool(job.get("use_embedded_subs", 1))
        output_dir = get_job_output_dir(job)
        output_dir.mkdir(parents=True, exist_ok=True)

        try:
            # -------------------------------------------------------------
            # STAGE 1: Fast Proxy & Audio Extraction (FFmpeg)
            # -------------------------------------------------------------
            update_job_status(job_id, "stage1_extracting", 5, "Inspecting video with ffprobe...")
            add_job_log(job_id, f"Stage 1: Inspecting source video file ({job['file_size_gb']} GB)...")
            broadcast_event(job_id, "progress", {"status": "stage1_extracting", "progress": 5, "step": "Inspecting video"})

            meta = await asyncio.to_thread(MediaInspector.inspect, video_path)
            update_job_metadata(job_id, meta["duration"], meta["resolution"])
            add_job_log(job_id, f"Video metadata: {meta['resolution']} @ {meta['fps']} FPS, Duration: {meta['duration']:.1f}s")

            wav_path = str(output_dir / "audio_16k.wav")
            update_job_status(job_id, "stage1_extracting", 10, "Extracting 16kHz mono audio via disk streaming...")
            add_job_log(job_id, "Stage 1: Extracting 16kHz mono WAV for Whisper & audio spike analysis...")
            broadcast_event(job_id, "progress", {"status": "stage1_extracting", "progress": 10, "step": "Extracting audio"})

            await asyncio.to_thread(AudioProxyExtractor.extract_audio, video_path, wav_path)
            add_job_log(job_id, "Audio extraction complete. No RAM overhead from massive source.")

            # -------------------------------------------------------------
            # STAGE 2: Word-Level Transcription & Audio Energy Analysis
            # -------------------------------------------------------------
            update_job_status(job_id, "stage2_transcribing", 20, "Transcribing audio (fast INT8 GPU)...")
            add_job_log(job_id, f"Stage 2: Transcribing audio with faster-whisper (model={settings.WHISPER_MODEL}, compute_type={settings.WHISPER_COMPUTE_TYPE})...")
            broadcast_event(job_id, "progress", {"status": "stage2_transcribing", "progress": 20, "step": "Starting transcription"})

            transcript_json_path = str(output_dir / "transcript.json")
            if content_type in ["movie", "web_series", "anime"] and use_embedded_subs:
                add_job_log(job_id, f"Stage 2: Checking embedded MKV/MP4 subtitles first (mode={content_type}, lang={audio_language})...")
            def _tx_progress(pct: int, cur_s: float, tot_s: float):
                mapped = 20 + int((pct / 100.0) * 24)
                step_txt = f"Transcribing audio... {int(cur_s)}s / {int(tot_s)}s"
                update_job_status(job_id, "stage2_transcribing", mapped, step_txt)
                broadcast_event(job_id, "progress", {"status": "stage2_transcribing", "progress": mapped, "step": step_txt})

            translate_to = (job.get("caption_translate_lang") or "").strip().lower() or None
            transcript_data = await asyncio.to_thread(
                WhisperTranscriber.transcribe,
                wav_path,
                transcript_json_path,
                settings.WHISPER_MODEL,
                settings.WHISPER_COMPUTE_TYPE,
                settings.WHISPER_DEVICE,
                job.get("youtube_url"),
                video_path,
                audio_language,
                use_embedded_subs,
                _tx_progress,
                translate_to
            )

            word_count = len(transcript_data.get("words", []))
            spikes_count = len(transcript_data.get("energy_spikes", []))
            tx_source = transcript_data.get("source", "audio_analysis")
            tx_lang_label = f", translated->{translate_to}" if translate_to and translate_to not in ("none", "same", "off") else ""
            add_job_log(job_id, f"Stage 2: Dialogue/audio scan ready via {tx_source}{tx_lang_label} — {word_count} words and {spikes_count} high-energy audio spikes.")
            add_job_log(job_id, "VRAM Protection: Analysis model unloaded and memory freed.")
            update_job_status(job_id, "stage2_transcribing", 45, "Transcription and audio energy analysis complete.")
            broadcast_event(job_id, "progress", {"status": "stage2_transcribing", "progress": 45, "step": "Transcription complete"})

            # -------------------------------------------------------------
            # STAGE 3: Full-Timeline AI Viral Clip Detection & Auto-Ranking
            # -------------------------------------------------------------
            # Run local multimodal Human Behavior + Visual Motion + Camera Cut + Audio Tension analysis
            update_job_status(job_id, "stage3_curating", 48, "Analyzing human behavior, action motion, intense & thrill scenes...")
            add_job_log(job_id, "Stage 3: Running local Scene & Human Behavior AI (motion, camera cuts, 52-blendshape facial expressions, speech-band & tension)...")
            broadcast_event(job_id, "progress", {"status": "stage3_curating", "progress": 48, "step": "Detecting action, talking, intense & thrill scenes"})
            scene_data = await asyncio.to_thread(
                SceneBehaviorAnalyzer.analyze,
                video_path,
                wav_path,
                meta["duration"]
            )
            s_summary = (scene_data or {}).get("summary", {})
            dom_counts = s_summary.get("dominant_counts", {})
            add_job_log(
                job_id,
                f"Behavior Scan Complete ({s_summary.get('samples', 0)} frames): "
                f"Action={dom_counts.get('action', 0)}, Thrill={dom_counts.get('thrill', 0)}, "
                f"Sad={dom_counts.get('sad', 0)}, Intense={dom_counts.get('intense', 0)}, "
                f"Talking={dom_counts.get('nice_talking', 0)}."
            )

            target_count = job.get("target_clip_count", 30) or 30
            mode_label = {"movie": "Movie", "web_series": "Web Series", "anime": "Anime"}.get(content_type, "Gaming/Video")
            title_suffix = f" ({content_title})" if content_title else ""
            update_job_status(job_id, "stage3_curating", 54, f"Selecting top {target_count} {mode_label} clips across full timeline...")
            add_job_log(job_id, f"Stage 3: [{mode_label}{title_suffix}] Selecting top {target_count} clips (action, nice talking, intense, thrill)...")
            broadcast_event(job_id, "progress", {"status": "stage3_curating", "progress": 54, "step": f"Curating {target_count} {mode_label} clips"})

            clip_duration_mode = (job.get("clip_duration_mode") or "auto_mix").lower()
            candidate_clips = await asyncio.to_thread(
                ViralClipCurator.detect_viral_clips,
                transcript_data,
                meta["duration"],
                settings.GEMINI_API_KEY,
                target_count,
                content_type,
                content_title,
                clip_duration_mode,
                scene_data,
                lambda msg, level="INFO": add_job_log(job_id, msg, level=level)
            )

            save_candidate_clips(job_id, candidate_clips, content_type=content_type)
            add_job_log(job_id, f"Stage 3: Generated {len(candidate_clips)} viral candidate clips.")

            # Identify #1 best pick
            best_pick = next((c for c in candidate_clips if c.get("is_best_pick")), None)
            if best_pick:
                add_job_log(job_id, f"AI #1 Best Pick Selected: '{best_pick['youtube_title']}' ({best_pick['duration_category']}, Score: {best_pick['virality_score']}/100)")

            update_job_status(job_id, "stage3_curating", 65, f"Identified {len(candidate_clips)} candidate clips.")
            broadcast_event(job_id, "progress", {"status": "stage3_curating", "progress": 65, "step": "Clips identified", "clips": candidate_clips})

            # -------------------------------------------------------------
            # STAGE 4: Parallel GPU NVENC Rendering
            # -------------------------------------------------------------
            job_resolution = (job.get("resolution") or "1080p").lower()
            job_aspect = (job.get("aspect_ratio") or "vertical").lower()
            job_layout = (job.get("layout") or "auto").lower()
            if job_resolution not in ["4k", "1080p"]:
                job_resolution = "1080p"
            if job_aspect not in ["vertical", "horizontal"]:
                job_aspect = "vertical"
            if job_layout not in ["auto", "single", "streamer_split", "podcast", "cinematic_blur"]:
                job_layout = "auto"

            # Detect layout ONCE per job instead of re-scanning per clip
            if job_layout == "auto":
                if content_type in ["movie", "web_series", "anime"]:
                    job_layout = "cinematic_blur"
                    add_job_log(job_id, f"Auto-Layout Selected: 'cinematic_blur' (preserves full widescreen {content_type} frame & composition).")
                else:
                    sample_t = min(max(0.0, meta["duration"] * 0.15), max(0.0, meta["duration"] - 10.0))
                    det = await asyncio.to_thread(
                        LayoutDetector.detect_video_layout,
                        video_path,
                        sample_t,
                        min(30.0, meta["duration"]),
                        8
                    )
                    detected_mode = det.get("mode", "single")
                    if detected_mode in ["streamer_split", "tutorial"]:
                        job_layout = "streamer_split"
                    elif detected_mode == "podcast":
                        job_layout = "podcast"
                    else:
                        job_layout = "single"
                    add_job_log(job_id, f"Auto-Layout Detected: '{job_layout}' (faces={det.get('face_count', 0)}, screen={det.get('has_screen_region', False)}).")

            cap_size = job.get("caption_size") or 18
            cap_pos = (job.get("caption_position") or "middle").lower()
            cap_color = (job.get("caption_color") or "").strip() or None
            cap_highlight = (job.get("caption_highlight_color") or "").strip() or None
            job_sub_style = (job.get("subtitle_style") or "").strip() or None
            job_effect = (job.get("effect_preset") or "none").lower()
            job_fade = bool(job.get("fade_edges", 0))
            src_fps = float(meta.get("fps") or 30.0)

            clips_to_render = candidate_clips[:target_count]
            total_to_render = len(clips_to_render)
            layout_labels = {
                "streamer_split": "Streamer Split 9:16",
                "podcast": "Podcast 2-Speaker Split",
                "cinematic_blur": "Cinematic Blur Fill 9:16",
                "single": "Dynamic Face Zoom 9:16"
            }
            aspect_label = "16:9 Horizontal" if job_aspect == "horizontal" else layout_labels.get(job_layout, "9:16 Vertical")
            add_job_log(job_id, f"Stage 4: Parallel rendering {total_to_render} clips in {job_resolution.upper()} ({aspect_label}) using {MAX_PARALLEL_RENDERS} worker(s) at max utilization...")

            render_sem = asyncio.Semaphore(MAX_PARALLEL_RENDERS)
            completed_count = 0

            async def _render_one(idx: int, clip: Dict[str, Any]):
                nonlocal completed_count
                clip_id = clip["id"]
                async with render_sem:
                    update_clip_render(clip_id, "", "rendering", resolution=job_resolution, aspect_ratio=job_aspect, layout=job_layout)
                    out_clip_path = str(output_dir / f"short_{clip_id}_{job_layout}_{job_aspect}_{job_resolution}.mp4")
                    chosen_style = job_sub_style if job_sub_style is not None else clip.get("recommended_edit_style", "dynamic_zoom_bold")
                    rendered_path = await asyncio.to_thread(
                        VideoRenderEngine.render_short_clip,
                        video_path,
                        clip["start_time"],
                        clip["end_time"],
                        out_clip_path,
                        transcript_data.get("words", []),
                        chosen_style,
                        meta["width"],
                        meta["height"],
                        False,
                        job_resolution,
                        job_aspect,
                        job_layout,
                        cap_size,
                        cap_pos,
                        content_type,
                        cap_color,
                        cap_highlight,
                        0,
                        job_effect,
                        job_fade,
                        src_fps
                    )
                    update_clip_render(clip_id, rendered_path, "ready", resolution=job_resolution, aspect_ratio=job_aspect, layout=job_layout)
                    completed_count += 1
                    progress_val = 70 + int((completed_count / max(1, total_to_render)) * 20)
                    update_job_status(job_id, "stage4_rendering", progress_val, f"Rendered {completed_count}/{total_to_render} ({job_resolution.upper()} {aspect_label})")
                    add_job_log(job_id, f"Clip {completed_count}/{total_to_render} ready: {Path(rendered_path).name}")
                    broadcast_event(job_id, "clip_ready", {
                        "clip_id": clip_id,
                        "rendered_path": rendered_path,
                        "resolution": job_resolution,
                        "aspect_ratio": job_aspect,
                        "layout": job_layout
                    })
                    broadcast_event(job_id, "progress", {
                        "status": "stage4_rendering",
                        "progress": progress_val,
                        "step": f"Rendered {completed_count} of {total_to_render}"
                    })

            await asyncio.gather(*[_render_one(i, c) for i, c in enumerate(clips_to_render)])

            # Mark completed
            update_job_status(job_id, "completed", 100, "All pipeline stages finished successfully.")
            add_job_log(job_id, "Pipeline finished successfully.")
            broadcast_event(job_id, "job_completed", {"job_id": job_id})

        except Exception as e:
            err_msg = f"{str(e)}\n{traceback.format_exc()}"
            print(f"[Orchestrator Error]: {err_msg}")
            update_job_status(job_id, "failed", 0, "Pipeline failed", error_message=str(e))
            add_job_log(job_id, f"Fatal error: {str(e)}", level="ERROR")
            broadcast_event(job_id, "job_failed", {"job_id": job_id, "error": str(e)})

    @staticmethod
    def render_single_clip(
        job_id: str,
        clip_id: str,
        style_preset: Optional[str] = None,
        resolution: Optional[str] = None,
        aspect_ratio: Optional[str] = None,
        layout: Optional[str] = None,
        caption_size: Optional[int] = 18,
        caption_position: Optional[str] = "middle",
        caption_color: Optional[str] = None,
        caption_highlight_color: Optional[str] = None,
        effect_preset: Optional[str] = None,
        fade_edges: Optional[bool] = None
    ):
        """Renders an individual clip on-demand in either 1080p or 4K resolution, 9:16 vertical or 16:9 horizontal, single or streamer split."""
        job = get_job(job_id)
        clip = get_clip(clip_id)
        if not job or not clip:
            raise ValueError("Job or Clip not found")

        chosen_res = (resolution or clip.get("resolution") or job.get("resolution") or "4k").lower()
        if chosen_res not in ["4k", "1080p"]:
            chosen_res = "4k"

        chosen_aspect = (aspect_ratio or clip.get("aspect_ratio") or job.get("aspect_ratio") or "vertical").lower()
        if chosen_aspect not in ["vertical", "horizontal"]:
            chosen_aspect = "vertical"

        chosen_layout = (layout or clip.get("layout") or job.get("layout") or "auto").lower()
        if chosen_layout not in ["auto", "single", "streamer_split", "podcast", "cinematic_blur"]:
            chosen_layout = "auto"

        content_type = (clip.get("content_type") or job.get("content_type") or "gaming").lower()
        if chosen_layout == "auto" and content_type in ["movie", "web_series", "anime"]:
            chosen_layout = "cinematic_blur"

        cap_size = caption_size if (caption_size and caption_size > 0) else (clip.get("caption_size") or job.get("caption_size") or 18)
        cap_pos = (caption_position or clip.get("caption_position") or job.get("caption_position") or "middle").lower()
        cap_color = (caption_color if caption_color is not None else (clip.get("caption_color") or job.get("caption_color") or "")).strip() or None
        cap_highlight = (caption_highlight_color if caption_highlight_color is not None else (clip.get("caption_highlight_color") or job.get("caption_highlight_color") or "")).strip() or None
        chosen_effect = (effect_preset if effect_preset is not None else (clip.get("effect_preset") or job.get("effect_preset") or "none")).lower()
        chosen_fade = bool(fade_edges if fade_edges is not None else (clip.get("fade_edges") or job.get("fade_edges") or 0))

        output_dir = get_job_output_dir(job)
        output_dir.mkdir(parents=True, exist_ok=True)
        transcript_json_path = output_dir / "transcript.json"
        words_data = []
        if transcript_json_path.is_file():
            import json
            with open(transcript_json_path, "r", encoding="utf-8") as f:
                t_data = json.load(f)
                words_data = t_data.get("words", [])

        meta = MediaInspector.inspect(job["video_path"])
        chosen_style = style_preset or clip["recommended_edit_style"]
        out_clip_path = str(output_dir / f"short_{clip_id}_{chosen_style}_{chosen_layout}_{chosen_aspect}_{chosen_res}.mp4")

        aspect_label = "16:9 Horizontal (Original Area)" if chosen_aspect == "horizontal" else ("Streamer Split 9:16" if chosen_layout == "streamer_split" else ("Cinematic Blur 9:16" if chosen_layout == "cinematic_blur" else "9:16 Vertical"))
        update_clip_caption_prefs(clip_id, style_preset=chosen_style, caption_size=cap_size, caption_position=cap_pos, caption_color=cap_color or "", caption_highlight_color=cap_highlight or "", effect_preset=chosen_effect, fade_edges=chosen_fade)
        update_clip_render(clip_id, "", "rendering", resolution=chosen_res, aspect_ratio=chosen_aspect, layout=chosen_layout)
        add_job_log(job_id, f"Rendering {chosen_res.upper()} ({aspect_label}) for clip {clip_id} with style '{chosen_style}', fx='{chosen_effect}', fade={chosen_fade}...")

        try:
            rendered_path = VideoRenderEngine.render_short_clip(
                source_video_path=job["video_path"],
                start_time=clip["start_time"],
                end_time=clip["end_time"],
                output_mp4_path=out_clip_path,
                words_data=words_data,
                style_preset=chosen_style,
                source_width=meta["width"],
                source_height=meta["height"],
                resolution=chosen_res,
                aspect_ratio=chosen_aspect,
                layout=chosen_layout,
                caption_size=cap_size,
                caption_position=cap_pos,
                content_type=content_type,
                caption_color=cap_color,
                caption_highlight_color=cap_highlight,
                audio_track_idx=0,
                effect_preset=chosen_effect,
                fade_edges=chosen_fade,
                source_fps=float(meta.get("fps") or 30.0)
            )
            update_clip_render(clip_id, rendered_path, "ready", resolution=chosen_res, aspect_ratio=chosen_aspect, layout=chosen_layout)
            add_job_log(job_id, f"Clip {clip_id} ({chosen_res.upper()} {aspect_label}) rendered ready: {Path(rendered_path).name}")
            broadcast_event(job_id, "clip_ready", {
                "clip_id": clip_id,
                "rendered_path": rendered_path,
                "resolution": chosen_res,
                "aspect_ratio": chosen_aspect,
                "layout": chosen_layout
            })
            return rendered_path
        except Exception as e:
            update_clip_render(clip_id, "", "failed", resolution=chosen_res, aspect_ratio=chosen_aspect, layout=chosen_layout)
            add_job_log(job_id, f"Rendering failed for clip {clip_id}: {e}", level="ERROR")
            raise e

    @staticmethod
    def render_all_clips_batch(
        job_id: str,
        resolution: Optional[str] = None,
        aspect_ratio: Optional[str] = None,
        layout: Optional[str] = None,
        caption_size: Optional[int] = 18,
        caption_position: Optional[str] = "middle",
        style_preset: Optional[str] = None,
        caption_color: Optional[str] = None,
        caption_highlight_color: Optional[str] = None,
        effect_preset: Optional[str] = None,
        fade_edges: Optional[bool] = None
    ):
        """Renders all unrendered or pending clips for a job in a batch sequence using GPU NVENC."""
        job = get_job(job_id)
        if not job:
            return

        clips = job.get("clips", [])
        chosen_res = (resolution or job.get("resolution") or "4k").lower()
        chosen_aspect = (aspect_ratio or job.get("aspect_ratio") or "vertical").lower()
        chosen_layout = (layout or job.get("layout") or "auto").lower()
        if chosen_layout not in ["auto", "single", "streamer_split", "podcast", "cinematic_blur"]:
            chosen_layout = "auto"
        cap_size = caption_size if (caption_size and caption_size > 0) else (job.get("caption_size") or 18)
        cap_pos = (caption_position or job.get("caption_position") or "middle").lower()
        cap_color = caption_color if caption_color is not None else (job.get("caption_color") or "")
        cap_highlight = caption_highlight_color if caption_highlight_color is not None else (job.get("caption_highlight_color") or "")
        layout_labels = {
            "auto": "Auto-Detected Smart Framing",
            "streamer_split": "Streamer Split 9:16",
            "podcast": "Podcast 2-Speaker Split",
            "cinematic_blur": "Cinematic Blur Fill 9:16",
            "single": "Dynamic Face Zoom 9:16"
        }
        aspect_label = "16:9 Horizontal" if chosen_aspect == "horizontal" else layout_labels.get(chosen_layout, "9:16 Vertical")

        total = len(clips)
        add_job_log(job_id, f"Batch rendering triggered for all {total} clips in {chosen_res.upper()} ({aspect_label}) using NVIDIA GPU NVENC (caption size {cap_size}, pos: {cap_pos})...")
        broadcast_event(job_id, "progress", {"status": "stage4_rendering", "progress": 70, "step": f"Batch rendering {total} clips in {chosen_res.upper()} ({aspect_label})"})

        for idx, clip in enumerate(clips):
            try:
                PipelineOrchestrator.render_single_clip(
                    job_id,
                    clip["id"],
                    style_preset or job.get("subtitle_style") or clip.get("recommended_edit_style"),
                    resolution=chosen_res,
                    aspect_ratio=chosen_aspect,
                    layout=chosen_layout,
                    caption_size=cap_size,
                    caption_position=cap_pos,
                    caption_color=cap_color,
                    caption_highlight_color=cap_highlight,
                    effect_preset=effect_preset or job.get("effect_preset") or "none",
                    fade_edges=fade_edges if fade_edges is not None else bool(job.get("fade_edges", 0))
                )
            except Exception as e:
                print(f"[Batch Render Error] Clip {clip['id']}: {e}")

        add_job_log(job_id, f"Batch rendering complete for all {total} clips in {chosen_res.upper()} ({aspect_label}).")
        broadcast_event(job_id, "job_completed", {"job_id": job_id})
