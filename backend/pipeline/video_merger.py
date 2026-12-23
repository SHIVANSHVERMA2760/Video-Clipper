import os
import subprocess
from pathlib import Path
from typing import Dict, Any, Optional

from config import FFMPEG_BIN, GPU_HW_AVAILABLE, NVENC_ENCODING_ARGS, CPU_FALLBACK_ARGS
from pipeline.audio_extractor import MediaInspector
from pipeline.video_editor import VideoRenderEngine


class VideoMerger:
    """
    Merges any two local videos vertically (TOP + BOTTOM) into a single 9:16 video
    with full control over placement, split ratio, fit mode, audio source, trim offsets,
    and divider styling. Works safely with .mkv/.mp4 anime, movie, series & gaming files.
    """

    @staticmethod
    def _even(val: int, minimum: int = 2) -> int:
        return max(minimum, (int(val) // 2) * 2)

    @staticmethod
    def _hex_to_ffmpeg_color(hex_color: Optional[str]) -> str:
        clean = (hex_color or "#6366f1").strip().lstrip("#")
        if len(clean) == 3:
            clean = "".join(ch * 2 for ch in clean)
        if len(clean) != 6:
            return "0x6366f1"
        try:
            int(clean, 16)
            return f"0x{clean.lower()}"
        except ValueError:
            return "0x6366f1"

    @staticmethod
    def _build_slot_filter(input_idx: int, slot_w: int, slot_h: int, fit_mode: str, out_label: str) -> str:
        fit = (fit_mode or "fill").lower()
        if fit == "fit":
            bw = 270 if slot_w <= slot_h else 480
            bh = 480 if slot_w <= slot_h else 270
            return (
                f"[{input_idx}:v]format=yuv420p,fps=30,scale={bw}:{bh}:force_original_aspect_ratio=increase,"
                f"crop={bw}:{bh},boxblur=10:2,scale={slot_w}:{slot_h}:flags=bilinear,eq=brightness=-0.12:saturation=1.1,setsar=1[{out_label}_bg]; "
                f"[{input_idx}:v]format=yuv420p,fps=30,scale={slot_w}:{slot_h}:force_original_aspect_ratio=decrease,setsar=1[{out_label}_fg]; "
                f"[{out_label}_bg][{out_label}_fg]overlay=(W-w)/2:(H-h)/2,setsar=1[{out_label}]"
            )
        return (
            f"[{input_idx}:v]format=yuv420p,fps=30,scale={slot_w}:{slot_h}:force_original_aspect_ratio=increase,"
            f"crop={slot_w}:{slot_h},setsar=1[{out_label}]"
        )

    @classmethod
    def merge_vertical(
        cls,
        top_video_path: str,
        bottom_video_path: str,
        output_mp4_path: str,
        split_ratio: float = 0.5,
        resolution: str = "1080p",
        top_fit: str = "fill",
        bottom_fit: str = "fill",
        audio_source: str = "top",
        duration_mode: str = "shortest",
        top_start: float = 0.0,
        bottom_start: float = 0.0,
        duration_limit: float = 0.0,
        divider_height: int = 4,
        divider_color: str = "#6366f1",
        top_audio_track: int = 0,
        bottom_audio_track: int = 0,
        effect_preset: str = "none",
        fade_edges: bool = False
    ) -> Dict[str, Any]:
        top_path = (top_video_path or "").strip().strip('"').strip("'")
        bot_path = (bottom_video_path or "").strip().strip('"').strip("'")

        if not os.path.isfile(top_path):
            raise FileNotFoundError(f"Top video file not found: {top_path}")
        if not os.path.isfile(bot_path):
            raise FileNotFoundError(f"Bottom video file not found: {bot_path}")

        top_meta = MediaInspector.inspect(top_path)
        bot_meta = MediaInspector.inspect(bot_path)

        res_clean = (resolution or "1080p").lower()
        target_w = 2160 if res_clean == "4k" else 1080
        target_h = 3840 if res_clean == "4k" else 1920

        ratio = max(0.25, min(0.75, float(split_ratio or 0.5)))
        top_h = cls._even(int(target_h * ratio), 64)
        bot_h = cls._even(target_h - top_h, 64)
        # Keep exact target height if rounding shifted by 2px
        if top_h + bot_h != target_h:
            bot_h = target_h - top_h

        t_start = max(0.0, float(top_start or 0.0))
        b_start = max(0.0, float(bottom_start or 0.0))
        top_avail = max(0.5, float(top_meta.get("duration") or 0.0) - t_start)
        bot_avail = max(0.5, float(bot_meta.get("duration") or 0.0) - b_start)

        dur_mode = (duration_mode or "shortest").lower()
        target_dur = min(top_avail, bot_avail) if dur_mode == "shortest" else max(top_avail, bot_avail)
        if duration_limit and float(duration_limit) > 0:
            target_dur = min(target_dur, float(duration_limit))
        target_dur = max(0.5, round(target_dur, 2))

        top_filter = cls._build_slot_filter(0, target_w, top_h, top_fit, "top")
        bot_filter = cls._build_slot_filter(1, target_w, bot_h, bottom_fit, "bot")

        div_h = max(0, min(16, int(divider_height or 0)))
        div_col = cls._hex_to_ffmpeg_color(divider_color)
        fx_chain = VideoRenderEngine.build_effect_filter(effect_preset, target_dur, fade_edges)
        fx_suffix = f",{fx_chain}" if fx_chain else ""
        if div_h > 0:
            div_y = max(0, top_h - (div_h // 2))
            stack_filter = f"[top][bot]vstack=inputs=2,drawbox=x=0:y={div_y}:w={target_w}:h={div_h}:color={div_col}:t=fill{fx_suffix},setsar=1,setdar=9/16[vout]"
        else:
            stack_filter = f"[top][bot]vstack=inputs=2{fx_suffix},setsar=1,setdar=9/16[vout]"

        aud_fade = VideoRenderEngine.build_audio_fade_filter(target_dur, fade_edges)

        # Resolve audio mapping safely with user-chosen audio track indices
        top_tracks = top_meta.get("audio_tracks") or []
        bot_tracks = bot_meta.get("audio_tracks") or []
        top_has_audio = bool(top_meta.get("has_audio"))
        bot_has_audio = bool(bot_meta.get("has_audio"))
        t_aidx = max(0, min(int(top_audio_track or 0), max(0, len(top_tracks) - 1)))
        b_aidx = max(0, min(int(bottom_audio_track or 0), max(0, len(bot_tracks) - 1)))
        aud = (audio_source or "top").lower()
        if aud == "both" and top_has_audio and bot_has_audio:
            audio_filter = (
                f"; [0:a:{t_aidx}]aresample=async=1:first_pts=0,alimiter=limit=0.95[a0]; "
                f"[1:a:{b_aidx}]aresample=async=1:first_pts=0,alimiter=limit=0.95[a1]; "
                f"[a0][a1]amix=inputs=2:duration=longest:dropout_transition=0:normalize=1{aud_fade}[aout]"
            )
            audio_maps = ["-map", "[aout]"]
        elif aud == "bottom" and bot_has_audio:
            audio_filter = f"; [1:a:{b_aidx}]aresample=async=1:first_pts=0,alimiter=limit=0.95{aud_fade}[aout]"
            audio_maps = ["-map", "[aout]"]
        elif aud == "top" and top_has_audio:
            audio_filter = f"; [0:a:{t_aidx}]aresample=async=1:first_pts=0,alimiter=limit=0.95{aud_fade}[aout]"
            audio_maps = ["-map", "[aout]"]
        elif aud == "both" and (top_has_audio or bot_has_audio):
            a_ref = f"0:a:{t_aidx}" if top_has_audio else f"1:a:{b_aidx}"
            audio_filter = f"; [{a_ref}]aresample=async=1:first_pts=0,alimiter=limit=0.95{aud_fade}[aout]"
            audio_maps = ["-map", "[aout]"]
        elif aud in ("top", "bottom") and (top_has_audio or bot_has_audio):
            # Fallback if requested track has no audio
            a_ref = f"0:a:{t_aidx}" if top_has_audio else f"1:a:{b_aidx}"
            audio_filter = f"; [{a_ref}]aresample=async=1:first_pts=0,alimiter=limit=0.95{aud_fade}[aout]"
            audio_maps = ["-map", "[aout]"]
        else:
            audio_filter = ""
            audio_maps = ["-an"]

        filter_complex = f"{top_filter}; {bot_filter}; {stack_filter}{audio_filter}"

        os.makedirs(os.path.dirname(output_mp4_path), exist_ok=True)

        def _build_cmd(use_hw: bool):
            cmd = [FFMPEG_BIN, "-y", "-fflags", "+genpts+discardcorrupt"]
            if dur_mode == "longest":
                # Loop whichever input finishes early when matching the longer video
                if top_avail < target_dur:
                    cmd.extend(["-stream_loop", "-1"])
            if t_start > 0:
                cmd.extend(["-ss", str(t_start)])
            cmd.extend(["-i", top_path])

            if dur_mode == "longest" and bot_avail < target_dur:
                cmd.extend(["-stream_loop", "-1"])
            if b_start > 0:
                cmd.extend(["-ss", str(b_start)])
            cmd.extend(["-i", bot_path])

            cmd.extend([
                "-filter_complex", filter_complex,
                "-map", "[vout]",
                *audio_maps,
                "-sn", "-dn",
                "-t", str(target_dur)
            ])
            cmd.extend(["-threads", "0"])
            if use_hw:
                cmd.extend(NVENC_ENCODING_ARGS)
            else:
                cmd.extend(CPU_FALLBACK_ARGS)
            if audio_maps != ["-an"]:
                cmd.extend(["-c:a", "aac", "-b:a", "192k", "-ar", "48000"])
            cmd.extend(["-movflags", "+faststart", output_mp4_path])
            return cmd

        res = subprocess.run(
            _build_cmd(GPU_HW_AVAILABLE),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="ignore"
        )
        if res.returncode != 0 or not os.path.isfile(output_mp4_path) or os.path.getsize(output_mp4_path) == 0:
            # Automatic CPU fallback
            res2 = subprocess.run(
                _build_cmd(False),
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, encoding="utf-8", errors="ignore"
            )
            if res2.returncode != 0 or not os.path.isfile(output_mp4_path) or os.path.getsize(output_mp4_path) == 0:
                raise RuntimeError(f"Vertical video merge failed: {res2.stderr[-600:]}")

        return {
            "output_path": output_mp4_path,
            "duration": target_dur,
            "resolution": res_clean,
            "width": target_w,
            "height": target_h,
            "top_height": top_h,
            "bottom_height": bot_h,
            "file_size_mb": round(os.path.getsize(output_mp4_path) / (1024 * 1024), 2)
        }
