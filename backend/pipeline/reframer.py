import os
import math
import cv2
import numpy as np
from PIL import Image
from typing import Any, Dict, List, Tuple, Optional
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

MODELS_DIR = os.path.join(os.path.dirname(__file__), "models")
BLAZE_MODEL_PATH = os.path.join(MODELS_DIR, "blaze_face_short_range.tflite")

_detector_instance = None

def get_face_detector():
    global _detector_instance
    if _detector_instance is None:
        if not os.path.exists(BLAZE_MODEL_PATH):
            raise FileNotFoundError(f"Model file not found: {BLAZE_MODEL_PATH}")
        base_options = python.BaseOptions(model_asset_path=BLAZE_MODEL_PATH)
        options = vision.FaceDetectorOptions(base_options=base_options)
        _detector_instance = vision.FaceDetector.create_from_options(options)
    return _detector_instance


def _ease_in_out(t: float) -> float:
    """Cubic / quadratic smooth ease-in-out curve."""
    return 2.0 * t * t if t < 0.5 else 1.0 - math.pow(-2.0 * t + 2.0, 2) / 2.0


class DynamicReframer:
    """
    Computes dynamic per-frame crop boxes and generates an FFmpeg sendcmd script
    so that 9:16 vertical video smoothly follows the speaker's face with cinematic zoom.
    """

    @classmethod
    def generate_sendcmd_script(
        cls,
        video_path: str,
        start_time: float,
        end_time: float,
        source_width: int,
        source_height: int,
        output_sendcmd_path: str,
        target_aspect_w: int = 9,
        target_aspect_h: int = 16,
        fps: float = 30.0
    ) -> Tuple[bool, int, str]:
        """
        Samples the video clip, tracks face movement, calculates smooth ease-in-out
        transitions for zoom and center coordinates, and outputs an FFmpeg sendcmd file.
        Returns: (success, detected_face_count, output_sendcmd_path)
        """
        duration = max(0.5, end_time - start_time)
        total_secs = math.ceil(duration)
        total_frames = int(duration * fps)

        # 1. Sample frames at 1 fps for face detection
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            return False, 0, ""

        detector = get_face_detector()
        face_data_per_sec: List[List[Dict[str, Any]]] = []

        for s in range(total_secs):
            t_sec = start_time + float(s)
            cap.set(cv2.CAP_PROP_POS_MSEC, t_sec * 1000.0)
            ret, frame = cap.read()
            if not ret:
                face_data_per_sec.append([])
                continue

            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            res = detector.detect(mp_image)

            sec_faces = []
            if res.detections:
                for det in res.detections:
                    bb = det.bounding_box
                    cx = bb.origin_x + bb.width / 2.0
                    cy = bb.origin_y + bb.height / 2.0
                    size = bb.height / float(source_height)
                    if size >= 0.05:
                        sec_faces.append({
                            "cx": cx,
                            "cy": cy,
                            "w": bb.width,
                            "h": bb.height,
                            "size": size
                        })

            # Deduplicate detections close to each other
            unique_faces = []
            for f in sec_faces:
                is_dup = False
                for uf in unique_faces:
                    if math.hypot(f["cx"] - uf["cx"], f["cy"] - uf["cy"]) < 50:
                        is_dup = True
                        break
                if not is_dup:
                    unique_faces.append(f)

            face_data_per_sec.append(unique_faces)

        cap.release()

        # Face counts
        face_counts = [len(f) for f in face_data_per_sec]
        overall_face_count = max(set(face_counts), key=face_counts.count) if face_counts else 0

        # Build per-second targets
        sec_targets = []
        for s_idx in range(total_secs):
            sec_faces = face_data_per_sec[s_idx] if s_idx < len(face_data_per_sec) else []
            if sec_faces:
                # Pick largest face
                f = max(sec_faces, key=lambda x: x["size"])
                sz = f["size"]
                if sz < 0.10:
                    zoom_target = 2.8
                elif sz < 0.20:
                    zoom_target = 2.2
                elif sz < 0.35:
                    zoom_target = 1.7
                else:
                    zoom_target = 1.3
                sec_targets.append({
                    "has_face": True,
                    "zoom": zoom_target,
                    "cx": f["cx"],
                    "cy": f["cy"]
                })
            else:
                sec_targets.append({
                    "has_face": False,
                    "zoom": 1.0,
                    "cx": source_width / 2.0,
                    "cy": source_height / 2.0
                })

        # Ensure targets cover full duration
        while len(sec_targets) < total_secs:
            sec_targets.append(sec_targets[-1] if sec_targets else {
                "has_face": False, "zoom": 1.0, "cx": source_width / 2.0, "cy": source_height / 2.0
            })

        frame_crops = []
        last_face_zoom = 1.0
        last_face_cx = source_width / 2.0
        last_face_cy = source_height / 2.0

        frames_since_face_lost = 0
        ZOOM_OUT_HOLD = int(2.0 * fps)
        ZOOM_OUT_DUR = int(1.0 * fps)
        NO_FACE_ZOOM_RETAIN = 0.75
        REACQUIRE_DUR = int(0.7 * fps)

        rendered_zoom = 1.0
        rendered_cx = source_width / 2.0
        rendered_cy = source_height / 2.0
        prev_has_face = False

        reacquire_frames = REACQUIRE_DUR
        reacquire_start_zoom = rendered_zoom
        reacquire_start_cx = rendered_cx
        reacquire_start_cy = rendered_cy
        reacquire_end_zoom = rendered_zoom
        reacquire_end_cx = rendered_cx
        reacquire_end_cy = rendered_cy

        target_ratio = float(target_aspect_w) / float(target_aspect_h)

        for f_idx in range(total_frames):
            sec = min(int(f_idx / fps), total_secs - 1)
            target = sec_targets[sec]

            if target["has_face"]:
                frames_since_face_lost = 0
                face_zoom = target["zoom"]
                face_cx = target["cx"]
                face_cy = target["cy"]

                if not prev_has_face:
                    reacquire_frames = 0
                    reacquire_start_zoom = rendered_zoom
                    reacquire_start_cx = rendered_cx
                    reacquire_start_cy = rendered_cy
                    reacquire_end_zoom = face_zoom
                    reacquire_end_cx = face_cx
                    reacquire_end_cy = face_cy

                if reacquire_frames < REACQUIRE_DUR:
                    t = min(1.0, (reacquire_frames + 1) / float(REACQUIRE_DUR))
                    eased = _ease_in_out(t)
                    current_zoom = reacquire_start_zoom + (reacquire_end_zoom - reacquire_start_zoom) * eased
                    current_cx = reacquire_start_cx + (reacquire_end_cx - reacquire_start_cx) * eased
                    current_cy = reacquire_start_cy + (reacquire_end_cy - reacquire_start_cy) * eased
                    reacquire_frames += 1
                else:
                    current_zoom = face_zoom
                    current_cx = face_cx
                    current_cy = face_cy

                last_face_zoom = face_zoom
                last_face_cx = face_cx
                last_face_cy = face_cy
            else:
                frames_since_face_lost += 1
                reacquire_frames = REACQUIRE_DUR
                if frames_since_face_lost > ZOOM_OUT_HOLD:
                    progress = min(1.0, (frames_since_face_lost - ZOOM_OUT_HOLD) / float(ZOOM_OUT_DUR))
                    eased = _ease_in_out(progress)
                    target_zoom = 1.0 + (last_face_zoom - 1.0) * NO_FACE_ZOOM_RETAIN
                    current_zoom = last_face_zoom + (target_zoom - last_face_zoom) * eased
                    current_cx = last_face_cx + (source_width / 2.0 - last_face_cx) * eased
                    current_cy = last_face_cy + (source_height / 2.0 - last_face_cy) * eased
                else:
                    current_zoom = last_face_zoom
                    current_cx = last_face_cx
                    current_cy = last_face_cy

            prev_has_face = target["has_face"]
            rendered_zoom = current_zoom
            rendered_cx = current_cx
            rendered_cy = current_cy

            # Keep a FIXED exact 9:16 crop box size (pan x/y only) so FFmpeg crop + HW encoders
            # (NVENC / AMF / QSV / VideoToolbox / x264) NEVER distort or fail on dynamic w/h changes!
            crop_h = float(source_height)
            crop_w = crop_h * target_ratio
            if crop_w > source_width:
                crop_w = float(source_width)
                crop_h = crop_w / target_ratio
                if crop_h > source_height:
                    crop_h = float(source_height)
                    crop_w = crop_h * target_ratio

            crop_x = current_cx - crop_w / 2.0
            crop_y = current_cy - crop_h / 2.0

            crop_x = max(0.0, min(crop_x, float(source_width) - crop_w))
            crop_y = max(0.0, min(crop_y, float(source_height) - crop_h))

            # Make dimensions even integers
            int_w = max(2, (int(crop_w) // 2) * 2)
            int_h = max(2, (int(crop_h) // 2) * 2)
            int_x = max(0, min(source_width - int_w, (int(crop_x) // 2) * 2))
            int_y = max(0, min(source_height - int_h, (int(crop_y) // 2) * 2))

            frame_crops.append({
                "ts": f_idx / float(fps),
                "w": int_w,
                "h": int_h,
                "x": int_x,
                "y": int_y
            })

        # Write FFmpeg sendcmd script (pan x/y only; fixed 9:16 w/h set on crop filter!)
        os.makedirs(os.path.dirname(output_sendcmd_path), exist_ok=True)
        lines = []
        last_xy = None
        for c in frame_crops:
            xy = (c["x"], c["y"])
            if xy == last_xy and c["ts"] > 0:
                continue
            last_xy = xy
            ts_str = f"{c['ts']:.3f}"
            lines.append(f"{ts_str} crop x {c['x']}, crop y {c['y']};")

        with open(output_sendcmd_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

        return True, overall_face_count, output_sendcmd_path
