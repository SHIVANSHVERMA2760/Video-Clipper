import os
import cv2
import json
import math
import subprocess
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
from config import (
    FFMPEG_BIN, FFPROBE_BIN, HARDWARE_PROFILE, GPU_HW_AVAILABLE,
    NVENC_ENCODING_ARGS, CPU_FALLBACK_ARGS,
    AUDIO_LOUDNORM_FILTER, RESOLUTION_PRESETS
)
from pipeline.layout_detector import LayoutDetector, get_face_detector
from pipeline.reframer import DynamicReframer
import mediapipe as mp


class FaceTracker:
    """Detects speaker faces and computes optimal framing boxes for single, streamer, and podcast layouts."""

    @staticmethod
    def calculate_crop_box(
        video_path: str,
        start_time: float,
        end_time: float,
        source_width: int,
        source_height: int,
        sample_fps: float = 2.0
    ) -> Tuple[int, int, int, int]:
        """
        Samples frames across the clip window to find speaker face coordinates.
        Returns (crop_x, crop_y, crop_w, crop_h) for 9:16 aspect ratio.
        """
        if source_width <= 0 or source_height <= 0:
            return 0, 0, max(2, source_width), max(2, source_height)

        target_aspect = 9.0 / 16.0
        crop_h = source_height
        crop_w = int(source_height * target_aspect)
        if crop_w > source_width:
            crop_w = source_width
            crop_h = int(source_width / target_aspect)
        if crop_w % 2 != 0:
            crop_w -= 1
        if crop_h % 2 != 0:
            crop_h -= 1

        default_x = max(0, (source_width - crop_w) // 2)
        default_y = max(0, (source_height - crop_h) // 2)

        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            return default_x, default_y, crop_w, crop_h

        detected_centers_x = []
        clip_dur = max(0.5, end_time - start_time)
        sample_count = min(18, max(6, int(clip_dur * sample_fps)))
        sample_pts = [start_time + i * (clip_dur / sample_count) for i in range(sample_count)]

        detector = None
        try:
            detector = get_face_detector()
        except Exception:
            detector = None

        cascade_path = cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
        face_cascade = cv2.CascadeClassifier(cascade_path) if os.path.isfile(cascade_path) else None

        for pt in sample_pts:
            cap.set(cv2.CAP_PROP_POS_MSEC, pt * 1000.0)
            ret, frame = cap.read()
            if not ret or frame is None:
                continue

            found = False
            if detector is not None:
                try:
                    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                    res = detector.detect(mp_image)
                    if res.detections:
                        best_det = max(res.detections, key=lambda d: d.bounding_box.width * d.bounding_box.height)
                        bb = best_det.bounding_box
                        detected_centers_x.append(bb.origin_x + bb.width / 2.0)
                        found = True
                except Exception:
                    pass

            if not found and face_cascade is not None:
                small_h = max(2, int(640 * source_height / max(1, source_width)))
                small = cv2.resize(frame, (640, small_h))
                scale_factor = source_width / 640.0
                gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
                faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=4, minSize=(24, 24))
                if len(faces) > 0:
                    largest_face = max(faces, key=lambda f: f[2] * f[3])
                    fx, fy, fw, fh = largest_face
                    detected_centers_x.append((fx + fw / 2.0) * scale_factor)

        cap.release()

        if not detected_centers_x:
            return default_x, default_y, crop_w, crop_h

        sorted_x = sorted(detected_centers_x)
        median_x = sorted_x[len(sorted_x) // 2]
        ideal_crop_x = int(median_x - crop_w / 2.0)
        clamped_x = max(0, min(source_width - crop_w, ideal_crop_x))
        if clamped_x % 2 != 0:
            clamped_x -= 1

        return clamped_x, default_y, crop_w, crop_h

    @staticmethod
    def calculate_streamer_split_boxes(
        video_path: str,
        start_time: float,
        end_time: float,
        source_width: int,
        source_height: int,
        aspect_ratio: str = "vertical",
        sample_fps: float = 2.0
    ) -> Tuple[Tuple[int, int, int, int], Tuple[int, int, int, int], bool]:
        """
        Calculates framing coordinates for Streamer Split:
        - In 9:16 Vertical: Top: Reaction Cam (9:8 tight face focus), Bottom: Whole video with webcam blurred.
        - In 16:9 Horizontal: Side-by-Side Split (Reaction Cam 8:9, Gameplay 8:9 without webcam).
        """
        is_horizontal = (aspect_ratio.lower() == "horizontal")
        target_aspect = (8.0 / 9.0) if is_horizontal else (9.0 / 8.0)

        detected_faces = []
        cap = cv2.VideoCapture(video_path)
        if cap.isOpened():
            clip_dur = max(1.0, end_time - start_time)
            sample_count = min(14, max(6, int(clip_dur * sample_fps)))
            sample_pts = [start_time + i * (clip_dur / sample_count) for i in range(sample_count)]

            # Primary: MediaPipe BlazeFace (handles headphones, RGB lighting, 3/4 angles, small webcams)
            detector = None
            try:
                detector = get_face_detector()
            except Exception:
                detector = None

            cascade_path = cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
            face_cascade = cv2.CascadeClassifier(cascade_path) if os.path.isfile(cascade_path) else None

            for pt in sample_pts:
                cap.set(cv2.CAP_PROP_POS_MSEC, pt * 1000.0)
                ret, frame = cap.read()
                if not ret:
                    continue

                frame_candidates = []
                if detector is not None:
                    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                    res = detector.detect(mp_image)
                    if res.detections:
                        for det in res.detections:
                            bb = det.bounding_box
                            if (bb.height / float(source_height)) >= 0.025:
                                frame_candidates.append((float(bb.origin_x), float(bb.origin_y), float(bb.width), float(bb.height)))

                # Fallback to Haar Cascade if MediaPipe found nothing on this frame
                if not frame_candidates and face_cascade is not None:
                    small = cv2.resize(frame, (960, int(960 * source_height / source_width)))
                    scale_factor = source_width / 960.0
                    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
                    faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=4, minSize=(20, 20))
                    for (fx, fy, fw, fh) in faces:
                        frame_candidates.append((
                            fx * scale_factor,
                            fy * scale_factor,
                            fw * scale_factor,
                            fh * scale_factor
                        ))

                if frame_candidates:
                    # Prefer face located in typical webcam edge/corner region if multiple faces exist
                    def _webcam_priority(box):
                        bx, by, bw, bh = box
                        cx_norm = (bx + bw / 2.0) / float(source_width)
                        cy_norm = (by + bh / 2.0) / float(source_height)
                        is_edge = (cx_norm < 0.28 or cx_norm > 0.72 or cy_norm < 0.28 or cy_norm > 0.72)
                        return (1 if is_edge else 0, bw * bh)

                    best_face = max(frame_candidates, key=_webcam_priority)
                    detected_faces.append(best_face)
            cap.release()

        if detected_faces:
            median_cx = sorted([f[0] + f[2] / 2.0 for f in detected_faces])[len(detected_faces) // 2]
            median_cy = sorted([f[1] + f[3] / 2.0 for f in detected_faces])[len(detected_faces) // 2]
            avg_fh = sum(f[3] for f in detected_faces) / len(detected_faces)

            cam_h = int(avg_fh * 1.95)
            min_h = max(int(avg_fh * 1.5), int(source_height * 0.16))
            max_h = max(min_h + 10, int(source_height * 0.50))
            cam_h = int(max(min_h, min(max_h, cam_h)))
            cam_w = int(cam_h * target_aspect)
            max_allowed_w = (source_width // 2) if is_horizontal else source_width
            if cam_w > max_allowed_w:
                cam_w = max_allowed_w
                cam_h = int(cam_w / target_aspect)

            cam_x = int(median_cx - cam_w / 2.0)
            cam_y = int(median_cy - cam_h / 2.0)
            cam_x = max(0, min(source_width - cam_w, cam_x))
            cam_y = max(0, min(source_height - cam_h, cam_y))
            face_on_right = (median_cx >= source_width * 0.5)

            blur_w = int(max(cam_w * 1.4, avg_fh * 3.5))
            blur_h = int(max(cam_h * 1.3, avg_fh * 2.5))
            blur_x = int(median_cx - blur_w / 2.0)
            blur_y = int(median_cy - blur_h / 2.0)
            blur_x = max(0, min(source_width - blur_w, blur_x))
            blur_y = max(0, min(source_height - blur_h, blur_y))
        else:
            cam_h = int(source_height * 0.35)
            cam_w = int(cam_h * target_aspect)
            cam_x = source_width - cam_w
            cam_y = 0
            face_on_right = True
            blur_x, blur_y, blur_w, blur_h = cam_x, cam_y, cam_w, cam_h

        if is_horizontal:
            margin = int(source_width * 0.015)
            if face_on_right:
                limit_x = max(2, cam_x - margin)
                if limit_x >= source_height * target_aspect:
                    game_h = source_height
                    game_w = int(game_h * target_aspect)
                    game_x = max(0, limit_x - game_w)
                    game_y = (source_height - game_h) // 2
                else:
                    game_w = limit_x
                    game_h = int(game_w / target_aspect)
                    game_x = 0
                    game_y = (source_height - game_h) // 2
            else:
                start_x = min(source_width - 2, cam_x + cam_w + margin)
                avail_w = source_width - start_x
                if avail_w >= source_height * target_aspect:
                    game_h = source_height
                    game_w = int(game_h * target_aspect)
                    game_x = start_x
                    game_y = (source_height - game_h) // 2
                else:
                    game_w = avail_w
                    game_h = int(game_w / target_aspect)
                    game_x = start_x
                    game_y = (source_height - game_h) // 2
        else:
            game_x, game_y, game_w, game_h = blur_x, blur_y, blur_w, blur_h

        cam_w = min(source_width, max(2, (int(cam_w) // 2) * 2))
        cam_h = min(source_height, max(2, (int(cam_h) // 2) * 2))
        cam_x = max(0, min(source_width - cam_w, (int(cam_x) // 2) * 2))
        cam_y = max(0, min(source_height - cam_h, (int(cam_y) // 2) * 2))

        game_w = min(source_width, max(2, (int(game_w) // 2) * 2))
        game_h = min(source_height, max(2, (int(game_h) // 2) * 2))
        game_x = max(0, min(source_width - game_w, (int(game_x) // 2) * 2))
        game_y = max(0, min(source_height - game_h, (int(game_y) // 2) * 2))

        return (cam_x, cam_y, cam_w, cam_h), (game_x, game_y, game_w, game_h), face_on_right

    @staticmethod
    def calculate_podcast_split_boxes(
        video_path: str,
        start_time: float,
        end_time: float,
        source_width: int,
        source_height: int,
        aspect_ratio: str = "vertical"
    ) -> Tuple[Tuple[int, int, int, int], Tuple[int, int, int, int]]:
        """
        Calculates framing coordinates for 2 speakers (podcast layout):
        Left speaker and Right speaker.
        """
        is_horizontal = (aspect_ratio.lower() == "horizontal")
        target_aspect = (8.0 / 9.0) if is_horizontal else (9.0 / 8.0)

        box_h = int(source_height * 0.85)
        box_w = int(box_h * target_aspect)
        if box_w > (source_width // 2):
            box_w = source_width // 2
            box_h = int(box_w / target_aspect)

        box_y = max(0, (source_height - box_h) // 2)
        s1_x = max(0, (source_width // 4) - (box_w // 2))
        s2_x = min(source_width - box_w, (3 * source_width // 4) - (box_w // 2))

        b1 = ((s1_x // 2) * 2, (box_y // 2) * 2, (box_w // 2) * 2, (box_h // 2) * 2)
        b2 = ((s2_x // 2) * 2, (box_y // 2) * 2, (box_w // 2) * 2, (box_h // 2) * 2)
        return b1, b2


class SubtitleGenerator:
    """Generates styled Advanced SubStation Alpha (.ass) subtitles with rich presets and word animations."""

    @staticmethod
    def format_timestamp(seconds: float) -> str:
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = seconds % 60
        return f"{hours}:{minutes:02d}:{secs:05.2f}"

    @staticmethod
    def hex_to_ass_color(hex_color: Optional[str]) -> Optional[str]:
        """Converts '#RRGGBB' (or 'RRGGBB') hex string into ASS '&H00BBGGRR&' format."""
        if not hex_color:
            return None
        clean = hex_color.strip().lstrip("#")
        if len(clean) == 3:
            clean = "".join(ch * 2 for ch in clean)
        if len(clean) != 6:
            return None
        try:
            r = int(clean[0:2], 16)
            g = int(clean[2:4], 16)
            b = int(clean[4:6], 16)
            return f"&H00{b:02X}{g:02X}{r:02X}&"
        except ValueError:
            return None

    @staticmethod
    def escape_ass_text(text: str) -> str:
        """Escapes characters that break ASS override tags."""
        return text.replace("\\", r"\\").replace("{", "(").replace("}", ")")

    @staticmethod
    def escape_ffmpeg_filter_path(path: str) -> str:
        """Escapes a Windows/POSIX file path for FFmpeg filter options like subtitles='...' or sendcmd=f='...'."""
        p = path.replace("\\", "/")
        p = p.replace(":", r"\:")
        p = p.replace("'", r"\'")
        p = p.replace("[", r"\[")
        p = p.replace("]", r"\]")
        return p

    @staticmethod
    def generate_ass(
        words_data: List[Dict[str, Any]],
        output_ass_path: str,
        clip_start: float,
        clip_end: float,
        style_preset: str = "dynamic_zoom_bold",
        target_width: int = 2160,
        target_height: int = 3840,
        aspect_ratio: str = "vertical",
        layout: str = "single",
        caption_size: int = 18,
        caption_position: str = "middle",
        caption_color: Optional[str] = None,
        caption_highlight_color: Optional[str] = None
    ) -> Tuple[str, int]:
        """
        Creates an .ass subtitle file with karaoke active-word color pop and top/middle/bottom placement.
        Supports custom primary text color and active highlight color via hex (#RRGGBB).
        Returns (ass_path, event_count).
        """
        is_horizontal = (aspect_ratio.lower() == "horizontal") or (target_width > target_height)
        scale_mult = (target_width / 1920.0) if is_horizontal else (target_width / 1080.0)

        # Style preset attributes
        border_style = 1  # 1 = outline + shadow, 3 = opaque/semi-opaque box background
        back_color = "&H80000000&"
        primary_color = "&H00FFFFFF&"
        outline_color = "&H00000000&"
        chunk_size = 3
        is_uppercase = False

        preset_clean = (style_preset or "dynamic_zoom_bold").lower()

        if preset_clean == "tiktok_style":
            active_color = "&H0000FFFF&"  # Yellow pop
            font_name = "Arial Black"
            outline_val = round(max(3.5, 5.5 * scale_mult), 1)
            shadow_val = 0.0
            is_uppercase = True
            chunk_size = 3
        elif preset_clean == "highlight_yellow":
            active_color = "&H0000FFFF&"  # Yellow highlight
            font_name = "Arial Black"
            border_style = 3  # background box
            back_color = "&H99000000&"  # semi-transparent dark box
            outline_val = 0.0
            shadow_val = 0.0
            chunk_size = 3
        elif preset_clean == "viral_word":
            active_color = "&H0000FFFF&"  # Punchy 1-word pop
            font_name = "Arial Black"
            chunk_size = 1  # Exactly ONE word at a time on screen!
            is_uppercase = True
            outline_val = round(max(4.0, 6.0 * scale_mult), 1)
            shadow_val = round(max(2.0, 3.0 * scale_mult), 1)
        elif preset_clean == "neon_green":
            active_color = "&H0000FF66&"  # Vibrant Neon Green
            font_name = "Impact"
            outline_color = "&H00003300&"
            outline_val = round(max(3.0, 4.5 * scale_mult), 1)
            shadow_val = round(max(1.5, 2.5 * scale_mult), 1)
            chunk_size = 3
        elif preset_clean == "purple_glow":
            active_color = "&H00FF66FF&"  # Cyberpunk Pink/Purple
            font_name = "Arial Black"
            outline_color = "&H00330033&"
            outline_val = round(max(3.0, 4.5 * scale_mult), 1)
            shadow_val = round(max(2.0, 3.0 * scale_mult), 1)
            chunk_size = 3
        elif preset_clean == "white_box":
            primary_color = "&H00000000&"  # Black text
            active_color = "&H000000FF&"  # Red pop accent
            font_name = "Arial Black"
            border_style = 3
            back_color = "&H00FFFFFF&"  # Solid white background box
            outline_val = 0.0
            shadow_val = 0.0
            chunk_size = 3
        elif preset_clean == "classic_white":
            active_color = "&H00CCCCCC&"
            font_name = "Arial"
            outline_val = round(max(2.0, 3.0 * scale_mult), 1)
            shadow_val = round(max(1.0, 1.5 * scale_mult), 1)
            chunk_size = 4
        elif preset_clean == "gaming_action_focus":
            active_color = "&H0000FF00&"  # Action Neon
            font_name = "Impact"
            outline_val = round(max(3.0, 4.0 * scale_mult), 1)
            shadow_val = round(max(1.5, 2.0 * scale_mult), 1)
            chunk_size = 3
        elif preset_clean == "clean_podcast_split":
            active_color = "&H00FFFF00&"  # Sleek Cyan
            font_name = "Arial"
            outline_val = round(max(2.0, 3.0 * scale_mult), 1)
            shadow_val = round(max(1.0, 1.5 * scale_mult), 1)
            chunk_size = 4
        elif preset_clean == "cinema_letterbox":
            active_color = "&H004FD7FF&"  # Warm cinema gold
            font_name = "Georgia"
            outline_val = round(max(2.2, 3.2 * scale_mult), 1)
            shadow_val = round(max(1.2, 2.0 * scale_mult), 1)
            chunk_size = 5
        elif preset_clean == "dramatic_gold":
            active_color = "&H0000D4FF&"  # Bold trailer gold/amber
            font_name = "Arial Black"
            outline_val = round(max(3.2, 4.8 * scale_mult), 1)
            shadow_val = round(max(1.8, 2.6 * scale_mult), 1)
            is_uppercase = True
            chunk_size = 3
        elif preset_clean == "anime_subs":
            active_color = "&H00FFFF00&"  # Electric cyan anime pop
            font_name = "Trebuchet MS"
            outline_val = round(max(3.0, 4.5 * scale_mult), 1)
            shadow_val = round(max(1.5, 2.2 * scale_mult), 1)
            chunk_size = 4
        elif preset_clean == "netflix_bold":
            active_color = "&H0000FFFF&"  # Crisp streaming yellow pop
            font_name = "Arial"
            border_style = 3
            back_color = "&H99000000&"
            outline_val = 0.0
            shadow_val = 0.0
            chunk_size = 4
        else:  # dynamic_zoom_bold
            active_color = "&H0000FFFF&"  # High-energy Yellow
            font_name = "Arial Black"
            outline_val = round(max(2.5, 3.5 * scale_mult), 1)
            shadow_val = round(max(1.0, 1.8 * scale_mult), 1)
            chunk_size = 3

        # Allow user custom primary & active/highlight colors to override preset defaults
        custom_primary = SubtitleGenerator.hex_to_ass_color(caption_color)
        custom_active = SubtitleGenerator.hex_to_ass_color(caption_highlight_color)
        if custom_primary:
            primary_color = custom_primary
        if custom_active:
            active_color = custom_active

        requested_size = caption_size if (caption_size and caption_size > 0) else 18
        # UI caption sizes (14-40) represent readable CSS-like sizes; scale for ASS PlayRes (1080x1920 / 1920x1080)
        ass_readability_mult = 2.6 if is_horizontal else 3.2
        font_size = max(24, int(round(requested_size * ass_readability_mult * scale_mult)))
        outline_val = round(max(outline_val, font_size * 0.075), 1) if border_style == 1 else 0.0
        shadow_val = round(max(shadow_val, font_size * 0.03), 1) if border_style == 1 else 0.0

        pos_clean = (caption_position or "middle").lower()
        if pos_clean == "top":
            alignment = 8  # Top Center
            margin_lr = int((120 if is_horizontal else 70) * scale_mult)
            margin_v = int((55 if is_horizontal else 180) * scale_mult)
        elif pos_clean == "middle":
            alignment = 5  # Center Middle of the generated video
            margin_lr = int(40 * scale_mult)
            margin_v = 0
        else:
            alignment = 2  # Bottom Center
            if is_horizontal:
                margin_lr = int(120 * scale_mult)
                margin_v = int(65 * scale_mult)
            elif layout == "streamer_split":
                margin_lr = int(70 * scale_mult)
                margin_v = int(140 * scale_mult)
            else:
                margin_lr = int(70 * scale_mult)
                margin_v = int(200 * scale_mult)

        header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {target_width}
PlayResY: {target_height}
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font_name},{font_size},{primary_color},{active_color},{outline_color},{back_color},-1,0,0,0,100,100,0,0,{border_style},{outline_val},{shadow_val},{alignment},{margin_lr},{margin_lr},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

        clip_dur = max(0.5, float(clip_end) - float(clip_start))
        clip_words = []
        for w in words_data:
            if w["end"] > clip_start and w["start"] < clip_end:
                rel_start = max(0.0, w["start"] - clip_start)
                rel_end = min(clip_dur, max(rel_start + 0.1, w["end"] - clip_start))
                raw_text = str(w["word"]).strip()
                if not raw_text:
                    continue
                if is_uppercase:
                    raw_text = raw_text.upper()
                clip_words.append({
                    "word": raw_text,
                    "start": rel_start,
                    "end": rel_end
                })

        events = []
        for i in range(0, len(clip_words), chunk_size):
            chunk = clip_words[i : i + chunk_size]
            if not chunk:
                continue

            for target_idx, active_word_item in enumerate(chunk):
                w_start = active_word_item["start"]
                w_end = active_word_item["end"]
                line_parts = []
                for idx, w_item in enumerate(chunk):
                    safe_word = SubtitleGenerator.escape_ass_text(w_item["word"])
                    if idx == target_idx:
                        line_parts.append(r"{\c" + active_color + r"\fscx110\fscy110}" + safe_word + r"{\r}")
                    else:
                        line_parts.append(r"{\c" + primary_color + r"}" + safe_word)

                text_line = " ".join(line_parts)
                start_str = SubtitleGenerator.format_timestamp(w_start)
                end_str = SubtitleGenerator.format_timestamp(w_end)
                events.append(f"Dialogue: 0,{start_str},{end_str},Default,,0,0,0,,{text_line}")

        os.makedirs(os.path.dirname(output_ass_path), exist_ok=True)
        with open(output_ass_path, "w", encoding="utf-8") as f:
            f.write(header + "\n".join(events))

        return output_ass_path, len(events)


class VideoRenderEngine:
    """Stage 4: Automated Video Rendering with GPU NVENC, Dynamic Pan/Zoom, Smart Layouts, Effects & Burned-in Subtitles."""

    EFFECT_PRESETS = {
        "none": "",
        "cinematic": "eq=contrast=1.08:brightness=-0.02:saturation=1.10,colorbalance=rs=0.03:bs=-0.02,vignette=PI/5",
        "vivid": "eq=contrast=1.06:saturation=1.28,unsharp=5:5:0.7:5:5:0.0",
        "anime_pop": "eq=contrast=1.08:saturation=1.25,unsharp=3:3:1.0:3:3:0.0",
        "moody": "eq=contrast=1.16:brightness=-0.05:saturation=0.82,vignette=PI/4.2",
        "bw_drama": "hue=s=0,eq=contrast=1.22:brightness=-0.02,vignette=PI/4.5",
        "warm_film": "eq=contrast=1.05:saturation=1.12,colorbalance=rs=0.07:gs=0.02:bs=-0.06,vignette=PI/5.5",
        "crisp": "eq=contrast=1.12:saturation=1.15,unsharp=5:5:0.45:5:5:0.0,vignette=PI/6",
    }

    @classmethod
    def build_effect_filter(cls, effect_preset: Optional[str], duration: float = 0.0, fade_edges: bool = False) -> str:
        parts = []
        key = (effect_preset or "none").lower().strip()
        fx = cls.EFFECT_PRESETS.get(key, "")
        if fx:
            parts.append(fx)
        if fade_edges and duration >= 1.5:
            fade_d = 0.35
            fade_out_st = max(0.1, round(duration - fade_d, 2))
            parts.append(f"fade=t=in:st=0:d={fade_d},fade=t=out:st={fade_out_st}:d={fade_d}")
        return ",".join(parts)

    @staticmethod
    def build_audio_fade_filter(duration: float = 0.0, fade_edges: bool = False) -> str:
        if not fade_edges or duration < 1.5:
            return ""
        fade_d = 0.35
        fade_out_st = max(0.1, round(duration - fade_d, 2))
        return f",afade=t=in:st=0:d={fade_d},afade=t=out:st={fade_out_st}:d={fade_d}"

    @staticmethod
    def render_short_clip(
        source_video_path: str,
        start_time: float,
        end_time: float,
        output_mp4_path: str,
        words_data: List[Dict[str, Any]],
        style_preset: str = "dynamic_zoom_bold",
        source_width: int = 1920,
        source_height: int = 1080,
        use_blurred_background: bool = False,
        resolution: str = "4k",
        aspect_ratio: str = "vertical",
        layout: str = "auto",
        caption_size: int = 18,
        caption_position: str = "middle",
        content_type: str = "gaming",
        caption_color: Optional[str] = None,
        caption_highlight_color: Optional[str] = None,
        audio_track_idx: int = 0,
        effect_preset: str = "none",
        fade_edges: bool = False,
        source_fps: float = 0.0
    ) -> str:
        """
        Renders an optimized vertical (9:16) or horizontal (16:9) clip using NVIDIA NVENC hardware acceleration.
        Features:
        - Layout Auto-Detection ('auto', 'streamer_split', 'podcast', 'cinematic_blur', 'single')
        - Smooth Dynamic Face Reframe via FFmpeg sendcmd
        - Streamer Split (Webcam on top with tight framing, full gameplay on bottom with webcam masked/blurred)
        - Podcast Split (Top/Bottom or Left/Right dual-speaker split)
        - Cinematic Blur Fill (Full widescreen movie/series/anime frame over darkened blurred ambient background)
        - Expanded caption styling with customizable font size (default 18) and middle alignment (Alignment: 5).
        """
        os.makedirs(os.path.dirname(output_mp4_path), exist_ok=True)
        clip_dir = Path(output_mp4_path).parent

        aspect_clean = (aspect_ratio or "vertical").lower()
        if aspect_clean not in ["vertical", "horizontal"]:
            aspect_clean = "vertical"

        res_clean = (resolution or "4k").lower()
        if res_clean not in ["4k", "1080p"]:
            res_clean = "4k"

        preset_clean = (style_preset or "dynamic_zoom_bold").lower()

        c_type = (content_type or "gaming").lower()
        layout_clean = (layout or "auto").lower()
        if layout_clean == "auto":
            if c_type in ["movie", "web_series", "anime"]:
                layout_clean = "cinematic_blur"
            else:
                detection = LayoutDetector.detect_video_layout(
                    video_path=source_video_path,
                    start_time=start_time,
                    duration=max(1.0, end_time - start_time),
                    num_samples=8
                )
                detected_mode = detection.get("mode", "single")
                if detected_mode in ["streamer_split", "tutorial"]:
                    layout_clean = "streamer_split"
                elif detected_mode == "podcast":
                    layout_clean = "podcast"
                else:
                    layout_clean = "single"

        if layout_clean not in ["single", "streamer_split", "podcast", "cinematic_blur"]:
            layout_clean = "single"

        # Dimensions
        if aspect_clean == "horizontal":
            target_w = 3840 if res_clean == "4k" else 1920
            target_h = 2160 if res_clean == "4k" else 1080
        else:
            target_w = 2160 if res_clean == "4k" else 1080
            target_h = 3840 if res_clean == "4k" else 1920

        # Generate optional styled .ass captions when preset is enabled and dialogue words exist
        clip_dur = max(0.5, float(end_time) - float(start_time))
        fx_chain = VideoRenderEngine.build_effect_filter(effect_preset, clip_dur, fade_edges)
        dar_expr = "16/9" if aspect_clean == "horizontal" else "9/16"
        fx_suffix = f",{fx_chain}" if fx_chain else ""

        temp_ass_path = None
        sub_filter_part = ""
        enable_subs = preset_clean not in ("none", "off", "disabled", "") and bool(words_data)
        if enable_subs:
            import uuid as _uuid
            # Short temp filename avoids Windows MAX_PATH & FFmpeg libass path issues
            short_ass_name = f"_sub_{_uuid.uuid4().hex[:8]}.ass"
            candidate_ass = str(clip_dir / short_ass_name)
            try:
                ass_path, evt_count = SubtitleGenerator.generate_ass(
                    words_data=words_data,
                    output_ass_path=candidate_ass,
                    clip_start=float(start_time),
                    clip_end=float(end_time),
                    target_width=target_w,
                    target_height=target_h,
                    style_preset=preset_clean,
                    aspect_ratio=aspect_clean,
                    layout=layout_clean,
                    caption_size=int(caption_size or 18),
                    caption_position=(caption_position or "middle").lower(),
                    caption_color=caption_color,
                    caption_highlight_color=caption_highlight_color
                )
                if evt_count > 0 and os.path.isfile(ass_path):
                    temp_ass_path = ass_path
                    esc_ass = SubtitleGenerator.escape_ffmpeg_filter_path(ass_path)
                    sub_filter_part = f",subtitles=filename='{esc_ass}'"
            except Exception as sub_err:
                print(f"[VideoRenderEngine] Subtitle generation skipped ({sub_err})")

        # Enforce strict pixel aspect ratio (1:1) and display aspect ratio (9:16 or 16:9) everywhere
        sub_suffix = f"{fx_suffix}{sub_filter_part},setsar=1,setdar={dar_expr}"
        temp_sendcmd_path = None

        if layout_clean == "streamer_split":
            if aspect_clean == "horizontal":
                w_half = target_w // 2
                (cam_x, cam_y, cam_w, cam_h), (game_x, game_y, game_w, game_h), face_on_right = FaceTracker.calculate_streamer_split_boxes(
                    video_path=source_video_path,
                    start_time=start_time,
                    end_time=end_time,
                    source_width=source_width,
                    source_height=source_height,
                    aspect_ratio="horizontal"
                )
                split_x = w_half - 2
                if face_on_right:
                    video_filter = (
                        f"[0:v]format=yuv420p,crop={game_w}:{game_h}:{game_x}:{game_y},scale={w_half}:{target_h}:force_original_aspect_ratio=increase,crop={w_half}:{target_h},setsar=1[left]; "
                        f"[0:v]format=yuv420p,crop={cam_w}:{cam_h}:{cam_x}:{cam_y},scale={w_half}:{target_h}:force_original_aspect_ratio=increase,crop={w_half}:{target_h},setsar=1[right]; "
                        f"[left][right]hstack=inputs=2[stk]; "
                        f"[stk]drawbox=x={split_x}:w=4:color=0x2e343e:t=fill{sub_suffix}"
                    )
                else:
                    video_filter = (
                        f"[0:v]format=yuv420p,crop={cam_w}:{cam_h}:{cam_x}:{cam_y},scale={w_half}:{target_h}:force_original_aspect_ratio=increase,crop={w_half}:{target_h},setsar=1[left]; "
                        f"[0:v]format=yuv420p,crop={game_w}:{game_h}:{game_x}:{game_y},scale={w_half}:{target_h}:force_original_aspect_ratio=increase,crop={w_half}:{target_h},setsar=1[right]; "
                        f"[left][right]hstack=inputs=2[stk]; "
                        f"[stk]drawbox=x={split_x}:w=4:color=0x2e343e:t=fill{sub_suffix}"
                    )
            else:
                # 9:16 Vertical Streamer Split (exact 1080x1920 / 2160x3840, zero stretch)
                h_half = target_h // 2
                (cam_x, cam_y, cam_w, cam_h), (blur_x, blur_y, blur_w, blur_h), _ = FaceTracker.calculate_streamer_split_boxes(
                    video_path=source_video_path,
                    start_time=start_time,
                    end_time=end_time,
                    source_width=source_width,
                    source_height=source_height,
                    aspect_ratio="vertical"
                )
                split_y = h_half - 2
                blur_r = min(20, max(2, min(blur_w, blur_h) // 4))
                # Downscaled blur is visually identical and ~20-60x faster than full-res boxblur=35:10
                bg_bw = 270 if target_w < target_h else 480
                bg_bh = 480 if target_w < target_h else 270
                video_filter = (
                    f"[0:v]format=yuv420p,crop={cam_w}:{cam_h}:{cam_x}:{cam_y},scale={target_w}:{h_half}:force_original_aspect_ratio=increase,crop={target_w}:{h_half},setsar=1[top]; "
                    f"[0:v]format=yuv420p,crop={blur_w}:{blur_h}:{blur_x}:{blur_y},boxblur={blur_r}:2[wblur]; "
                    f"[0:v]format=yuv420p[src_g]; "
                    f"[src_g][wblur]overlay={blur_x}:{blur_y}[clean_game]; "
                    f"[clean_game]scale={bg_bw}:{bg_bh}:force_original_aspect_ratio=increase,crop={bg_bw}:{bg_bh},boxblur=10:2,scale={target_w}:{h_half}:flags=bilinear,setsar=1[bot_bg]; "
                    f"[clean_game]scale={target_w}:{h_half}:force_original_aspect_ratio=decrease,setsar=1[bot_fg]; "
                    f"[bot_bg][bot_fg]overlay=(W-w)/2:(H-h)/2,setsar=1[bot]; "
                    f"[top][bot]vstack=inputs=2[stk]; "
                    f"[stk]drawbox=y={split_y}:h=4:color=0x2e343e:t=fill{sub_suffix}"
                )
        elif layout_clean == "podcast":
            b1, b2 = FaceTracker.calculate_podcast_split_boxes(
                video_path=source_video_path,
                start_time=start_time,
                end_time=end_time,
                source_width=source_width,
                source_height=source_height,
                aspect_ratio=aspect_clean
            )
            if aspect_clean == "horizontal":
                w_half = target_w // 2
                split_x = w_half - 2
                video_filter = (
                    f"[0:v]format=yuv420p,crop={b1[2]}:{b1[3]}:{b1[0]}:{b1[1]},scale={w_half}:{target_h}:force_original_aspect_ratio=increase,crop={w_half}:{target_h},setsar=1[left]; "
                    f"[0:v]format=yuv420p,crop={b2[2]}:{b2[3]}:{b2[0]}:{b2[1]},scale={w_half}:{target_h}:force_original_aspect_ratio=increase,crop={w_half}:{target_h},setsar=1[right]; "
                    f"[left][right]hstack=inputs=2[stk]; "
                    f"[stk]drawbox=x={split_x}:w=4:color=0x2e343e:t=fill{sub_suffix}"
                )
            else:
                h_half = target_h // 2
                split_y = h_half - 2
                video_filter = (
                    f"[0:v]format=yuv420p,crop={b1[2]}:{b1[3]}:{b1[0]}:{b1[1]},scale={target_w}:{h_half}:force_original_aspect_ratio=increase,crop={target_w}:{h_half},setsar=1[top]; "
                    f"[0:v]format=yuv420p,crop={b2[2]}:{b2[3]}:{b2[0]}:{b2[1]},scale={target_w}:{h_half}:force_original_aspect_ratio=increase,crop={target_w}:{h_half},setsar=1[bot]; "
                    f"[top][bot]vstack=inputs=2[stk]; "
                    f"[stk]drawbox=y={split_y}:h=4:color=0x2e343e:t=fill{sub_suffix}"
                )
        elif layout_clean == "cinematic_blur":
            # Full widescreen movie/series/anime frame preserved cleanly inside exact 9:16 or 16:9 canvas
            # Downscale background before blurring for ~20-60x speedup with identical ambient look
            bg_bw = 270 if aspect_clean == "vertical" else 480
            bg_bh = 480 if aspect_clean == "vertical" else 270
            video_filter = (
                f"[0:v]format=yuv420p,scale={bg_bw}:{bg_bh}:force_original_aspect_ratio=increase,crop={bg_bw}:{bg_bh},boxblur=10:2,scale={target_w}:{target_h}:flags=bilinear,eq=brightness=-0.12:saturation=1.12,setsar=1[bg]; "
                f"[0:v]format=yuv420p,scale={target_w}:{target_h}:force_original_aspect_ratio=decrease,setsar=1[fg]; "
                f"[bg][fg]overlay=(W-w)/2:(H-h)/2{sub_suffix}"
            )
        elif aspect_clean == "horizontal":
            # Exact 16:9 Horizontal Single
            if use_blurred_background and (source_width / max(1, source_height) != 16.0 / 9.0):
                video_filter = (
                    f"[0:v]format=yuv420p,scale=480:270:force_original_aspect_ratio=increase,crop=480:270,boxblur=10:2,scale={target_w}:{target_h}:flags=bilinear,setsar=1[bg]; "
                    f"[0:v]format=yuv420p,scale={target_w}:{target_h}:force_original_aspect_ratio=decrease,setsar=1[fg]; "
                    f"[bg][fg]overlay=(W-w)/2:(H-h)/2{sub_suffix}"
                )
            else:
                video_filter = (
                    f"format=yuv420p,scale={target_w}:{target_h}:force_original_aspect_ratio=decrease,pad={target_w}:{target_h}:(ow-iw)/2:(oh-ih)/2{sub_suffix}"
                )
        else:
            # 9:16 Vertical Single (strict exact 9:16 canvas with zero stretching)
            if use_blurred_background:
                video_filter = (
                    f"[0:v]format=yuv420p,scale=270:480:force_original_aspect_ratio=increase,crop=270:480,boxblur=10:2,scale={target_w}:{target_h}:flags=bilinear,setsar=1[bg]; "
                    f"[0:v]format=yuv420p,scale={target_w}:{target_h}:force_original_aspect_ratio=decrease,setsar=1[fg]; "
                    f"[bg][fg]overlay=(W-w)/2:(H-h)/2{sub_suffix}"
                )
            else:
                # Dynamic Pan Face Tracking via sendcmd (fixed 9:16 crop w/h, pan x/y only!)
                actual_fps = float(source_fps) if (source_fps and source_fps > 1.0) else 30.0
                sendcmd_file = str(clip_dir / f"reframe_{Path(output_mp4_path).stem}.sendcmd")
                success, face_count, _ = DynamicReframer.generate_sendcmd_script(
                    video_path=source_video_path,
                    start_time=start_time,
                    end_time=end_time,
                    source_width=source_width,
                    source_height=source_height,
                    output_sendcmd_path=sendcmd_file,
                    fps=actual_fps
                )
                if success and face_count > 0 and os.path.exists(sendcmd_file):
                    temp_sendcmd_path = sendcmd_file
                    escaped_cmd = SubtitleGenerator.escape_ffmpeg_filter_path(sendcmd_file)
                    init_crop_h = source_height
                    init_crop_w = int(init_crop_h * 9.0 / 16.0)
                    if init_crop_w > source_width:
                        init_crop_w = source_width
                        init_crop_h = int(init_crop_w * 16.0 / 9.0)
                    init_crop_w = max(2, (init_crop_w // 2) * 2)
                    init_crop_h = max(2, (init_crop_h // 2) * 2)
                    init_x = max(0, ((source_width - init_crop_w) // 2) // 2 * 2)
                    init_y = max(0, ((source_height - init_crop_h) // 2) // 2 * 2)
                    video_filter = (
                        f"format=yuv420p,"
                        f"setpts=PTS-STARTPTS,"
                        f"sendcmd=f='{escaped_cmd}',"
                        f"crop={init_crop_w}:{init_crop_h}:{init_x}:{init_y},"
                        f"scale={target_w}:{target_h}:force_original_aspect_ratio=increase,"
                        f"crop={target_w}:{target_h}"
                        f"{sub_suffix}"
                    )
                else:
                    # Fallback to MediaPipe/Haar smoothed center/face crop (strictly distortion-free!)
                    cx, cy, cw, ch = FaceTracker.calculate_crop_box(
                        video_path=source_video_path,
                        start_time=start_time,
                        end_time=end_time,
                        source_width=source_width,
                        source_height=source_height
                    )
                    video_filter = (
                        f"format=yuv420p,crop={cw}:{ch}:{cx}:{cy},"
                        f"scale={target_w}:{target_h}:force_original_aspect_ratio=increase,"
                        f"crop={target_w}:{target_h}"
                        f"{sub_suffix}"
                    )

        fade_audio = VideoRenderEngine.build_audio_fade_filter(clip_dur, fade_edges)
        safe_audio_filter = f"aresample=async=1:first_pts=0,alimiter=limit=0.95,{AUDIO_LOUDNORM_FILTER}{fade_audio}"
        use_complex = ("[" in video_filter and "]" in video_filter)
        if use_complex and not video_filter.rstrip().endswith("[vout]"):
            video_filter = f"{video_filter.rstrip()}[vout]"
        a_map = f"0:a:{max(0, int(audio_track_idx or 0))}?"

        # Build FFmpeg command using auto-detected GPU/iGPU/CPU hardware profile at max utilization
        # -sn -dn cleanly ignores MKV font attachments & bitmap PGS/VobSub tracks
        # IMPORTANT: When using -filter_complex, map [vout] instead of 0:v:0 to avoid dual video streams!
        def _build_render_cmd(use_hw_decode: bool, enc_args: List[str]):
            c = [FFMPEG_BIN, "-y", "-fflags", "+genpts+discardcorrupt"]
            if use_hw_decode and HARDWARE_PROFILE.get("hw_decode_args"):
                c.extend(HARDWARE_PROFILE["hw_decode_args"])
            else:
                c.extend(["-threads", "0"])
            c.extend([
                "-ss", str(start_time),
                "-to", str(end_time),
                "-i", source_video_path,
            ])
            if use_complex:
                c.extend(["-filter_complex", video_filter, "-map", "[vout]"])
            else:
                c.extend(["-map", "0:v:0", "-vf", video_filter])
            c.extend(["-map", a_map, "-sn", "-dn", "-af", safe_audio_filter])
            c.extend(enc_args)
            c.extend(["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", output_mp4_path])
            return c

        try:
            # Attempt 1: Full HW decode + HW encode (fastest when supported)
            # Attempt 2: CPU decode + HW encode (fixes 10-bit HEVC/MKV where -hwaccel cuda fails without falling back to slow CPU encode!)
            attempts = []
            if GPU_HW_AVAILABLE and HARDWARE_PROFILE.get("hw_decode_args"):
                attempts.append((True, NVENC_ENCODING_ARGS, f"HW-decode + {HARDWARE_PROFILE.get('selected_encoder')}"))
            attempts.append((False, NVENC_ENCODING_ARGS, f"CPU-decode + {HARDWARE_PROFILE.get('selected_encoder')}"))

            last_err = ""
            rendered_ok = False
            for use_hwd, enc, label in attempts:
                cmd = _build_render_cmd(use_hwd, enc)
                try:
                    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="ignore", timeout=600)
                    if res.returncode == 0 and os.path.isfile(output_mp4_path) and os.path.getsize(output_mp4_path) > 0:
                        rendered_ok = True
                        break
                    last_err = res.stderr[-400:]
                except subprocess.TimeoutExpired:
                    last_err = f"{label} timed out after 600s"
                print(f"[VideoRenderEngine] Attempt '{label}' failed: {last_err}")

            if not rendered_ok:
                print(f"[VideoRenderEngine] All HW render attempts failed ({last_err}). Falling back to all-core CPU libx264.")
                return VideoRenderEngine._render_fallback(
                    source_video_path, start_time, end_time, output_mp4_path, video_filter, audio_track_idx, fade_edges
                )
        finally:
            if temp_sendcmd_path and os.path.exists(temp_sendcmd_path):
                try:
                    os.remove(temp_sendcmd_path)
                except Exception:
                    pass
            if temp_ass_path and os.path.exists(temp_ass_path):
                try:
                    os.remove(temp_ass_path)
                except Exception:
                    pass

        if not os.path.isfile(output_mp4_path) or os.path.getsize(output_mp4_path) == 0:
            raise RuntimeError(f"Rendered video file is missing or 0 bytes: {output_mp4_path}")

        return output_mp4_path

    @staticmethod
    def fast_cut_copy(
        source_video_path: str,
        start_time: float,
        end_time: float,
        output_mp4_path: str,
        audio_track_idx: int = 0
    ) -> str:
        """Ultra-fast lossless stream-copy cut (no re-encode). Falls back to NVENC/x264 if copy fails."""
        os.makedirs(os.path.dirname(output_mp4_path), exist_ok=True)
        a_map = f"0:a:{max(0, int(audio_track_idx or 0))}?"
        cmd = [
            FFMPEG_BIN, "-y",
            "-ss", str(start_time),
            "-to", str(end_time),
            "-i", source_video_path,
            "-map", "0:v:0",
            "-map", a_map,
            "-sn", "-dn",
            "-c", "copy",
            "-movflags", "+faststart",
            output_mp4_path
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="ignore")
        if res.returncode == 0 and os.path.isfile(output_mp4_path) and os.path.getsize(output_mp4_path) > 0:
            return output_mp4_path
        # Fallback re-encode if container/codec does not allow stream copy to MP4
        enc_cmd = [
            FFMPEG_BIN, "-y", "-fflags", "+genpts+discardcorrupt",
            "-threads", "0",
            "-ss", str(start_time), "-to", str(end_time),
            "-i", source_video_path,
            "-map", "0:v:0", "-map", a_map, "-sn", "-dn",
            *(NVENC_ENCODING_ARGS if GPU_HW_AVAILABLE else CPU_FALLBACK_ARGS),
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart",
            output_mp4_path
        ]
        res2 = subprocess.run(enc_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="ignore")
        if res2.returncode != 0 or not os.path.isfile(output_mp4_path):
            raise RuntimeError(f"Fast cut failed: {res2.stderr[-500:]}")
        return output_mp4_path

    @staticmethod
    def _render_fallback(
        source_path: str,
        start_time: float,
        end_time: float,
        output_path: str,
        video_filter: str,
        audio_track_idx: int = 0,
        fade_edges: bool = False
    ) -> str:
        """Fallback all-core CPU encoding using libx264 -threads 0 (retries without loudnorm if source audio has NaN/Inf)."""
        use_complex = ("[" in video_filter and "]" in video_filter)
        if use_complex and not video_filter.rstrip().endswith("[vout]"):
            video_filter = f"{video_filter.rstrip()}[vout]"
        a_map = f"0:a:{max(0, int(audio_track_idx or 0))}?"
        clip_dur = max(0.5, float(end_time) - float(start_time))
        fade_audio = VideoRenderEngine.build_audio_fade_filter(clip_dur, fade_edges)
        audio_filters = [
            f"aresample=async=1:first_pts=0,alimiter=limit=0.95,{AUDIO_LOUDNORM_FILTER}{fade_audio}",
            f"aresample=async=1:first_pts=0{fade_audio}"
        ]
        last_err = ""
        for af in audio_filters:
            cmd = [
                FFMPEG_BIN, "-y",
                "-fflags", "+genpts+discardcorrupt",
                "-threads", "0",
                "-ss", str(start_time),
                "-to", str(end_time),
                "-i", source_path,
            ]
            if use_complex:
                cmd.extend(["-filter_complex", video_filter, "-map", "[vout]"])
            else:
                cmd.extend(["-map", "0:v:0", "-vf", video_filter])
            cmd.extend(["-map", a_map, "-sn", "-dn"])

            cmd.extend(["-af", af])
            cmd.extend(CPU_FALLBACK_ARGS)
            cmd.extend([
                "-c:a", "aac",
                "-b:a", "192k",
                "-ar", "48000",
                "-movflags", "+faststart",
                output_path
            ])
            try:
                res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="ignore", timeout=600)
                if res.returncode == 0 and os.path.isfile(output_path) and os.path.getsize(output_path) > 0:
                    return output_path
                last_err = res.stderr[-500:]
            except subprocess.TimeoutExpired:
                last_err = "CPU fallback FFmpeg render timed out after 600s"
        raise RuntimeError(f"Render fallback also failed: {last_err}")
