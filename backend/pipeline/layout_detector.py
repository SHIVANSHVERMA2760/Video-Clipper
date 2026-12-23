import os
import math
import cv2
import numpy as np
from PIL import Image
from typing import Any, Dict, List, Tuple, Optional
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

# Model paths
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


class LayoutDetector:
    """
    Analyzes video frames to automatically detect optimal Short layout:
    - 'streamer_split' (tutorial / facecam + screen/gameplay)
    - 'podcast' (two consistent speakers on opposite sides)
    - 'panel' (3+ speakers)
    - 'single' (solo talking head)
    - 'none' (pure gameplay or screen without face)
    """

    @classmethod
    def detect_video_layout(
        cls,
        video_path: str,
        start_time: float = 0.0,
        duration: float = 60.0,
        num_samples: int = 15
    ) -> Dict[str, Any]:
        """
        Samples frames from the video and detects the dominant layout.
        """
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            return {
                "mode": "single",
                "confidence": 0.5,
                "face_count": 1,
                "has_screen_region": False,
                "needs_user_confirm": False
            }

        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        total_video_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        vid_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 1920)
        vid_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 1080)

        # Determine sample timestamps
        max_duration = min(duration, (total_video_frames / fps) - start_time) if total_video_frames > 0 else duration
        max_duration = max(1.0, max_duration)
        step = max_duration / max(1, num_samples)
        sample_times = [start_time + i * step for i in range(num_samples)]

        frames_pil: List[Image.Image] = []
        raw_face_data: List[List[Dict[str, Any]]] = []

        detector = get_face_detector()

        for t in sample_times:
            cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000.0)
            ret, frame = cap.read()
            if not ret:
                continue

            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            pil_img = Image.fromarray(rgb)
            frames_pil.append(pil_img)

            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            detection_result = detector.detect(mp_image)

            frame_faces = []
            if detection_result.detections:
                for det in detection_result.detections:
                    bb = det.bounding_box
                    cx = bb.origin_x + bb.width / 2.0
                    cy = bb.origin_y + bb.height / 2.0
                    size = bb.height / float(vid_height)
                    if size >= 0.025:  # Allow small corner streamer webcams (e.g. 1440p/4K)
                        frame_faces.append({
                            "cx": cx,
                            "cy": cy,
                            "w": bb.width,
                            "h": bb.height,
                            "size": size
                        })
            raw_face_data.append(frame_faces)

        cap.release()

        if not frames_pil:
            return {
                "mode": "single",
                "confidence": 0.5,
                "face_count": 1,
                "has_screen_region": False,
                "needs_user_confirm": False
            }

        # Analyze layout from sampled data
        return cls._analyze_layout(frames_pil, raw_face_data, vid_width, vid_height)

    @classmethod
    def _analyze_layout(
        cls,
        frames: List[Image.Image],
        face_data: List[List[Dict[str, Any]]],
        vid_width: int,
        vid_height: int
    ) -> Dict[str, Any]:
        face_data = cls._deduplicate_faces(face_data)
        face_data = cls._filter_false_positives(face_data)
        majority_faces = cls._majority_face_count(face_data)

        has_screen = cls._detect_screen_region(frames, face_data, vid_width, vid_height)

        if majority_faces == 0:
            mode = "none"
            confidence = 0.95
        elif majority_faces == 1:
            # 1 face: check if screen/gameplay exists
            if has_screen:
                mode = "streamer_split"  # Tutorial / Streamer facecam + gameplay
                confidence = 0.90
            else:
                mode = "single"
                confidence = 0.95
        elif majority_faces == 2:
            consistent_sides = cls._check_consistent_face_sides(face_data)
            if consistent_sides:
                mode = "podcast"  # 2 speakers on opposite sides
                confidence = 0.90
            else:
                # Inconsistent sides -> likely 1 face with false duplicates
                mode = "streamer_split" if has_screen else "single"
                confidence = 0.75
        else:
            mode = "panel"
            confidence = 0.85

        return {
            "mode": mode,
            "confidence": confidence,
            "face_count": majority_faces,
            "has_screen_region": has_screen,
            "needs_user_confirm": confidence < 0.80
        }

    @staticmethod
    def _detect_screen_region(
        frames: List[Image.Image],
        face_data: List[List[Dict[str, Any]]],
        vid_width: int,
        vid_height: int
    ) -> bool:
        """
        Calculates pixel variance across a 4x4 grid in non-face areas.
        Gameplay / screen recording exhibits high variance (> 800) in 3+ grid cells.
        """
        step = max(1, len(frames) // 5)
        sample_frames = [frames[i] for i in range(0, len(frames), step)]
        sample_faces = [face_data[i] for i in range(0, len(face_data), step)]

        high_variance_frames = 0

        for frame, faces in zip(sample_frames, sample_faces):
            gray = np.array(frame.convert("L"), dtype=float)
            h, w = gray.shape
            cell_h = h // 4
            cell_w = w // 4

            # Mark cells covered by faces
            face_mask = np.zeros((4, 4), dtype=bool)
            for face in faces:
                col = int(face["cx"] / w * 4)
                row = int(face["cy"] / h * 4)
                col = max(0, min(col, 3))
                row = max(0, min(row, 3))
                face_mask[row][col] = True

            high_var_cells = 0
            for r in range(4):
                for c in range(4):
                    if face_mask[r][c]:
                        continue
                    cell = gray[r * cell_h : (r + 1) * cell_h, c * cell_w : (c + 1) * cell_w]
                    if float(np.var(cell)) > 800:
                        high_var_cells += 1

            if high_var_cells >= 3:
                high_variance_frames += 1

        return (high_variance_frames / max(1, len(sample_frames))) > 0.40

    @staticmethod
    def _majority_face_count(face_data: List[List[Dict[str, Any]]]) -> int:
        from collections import Counter
        counts = Counter([len(f) for f in face_data])
        total = len(face_data)
        if total == 0:
            return 0
        for count, freq in counts.most_common():
            if freq / total > 0.50:
                return int(count)
        all_counts = sorted([len(f) for f in face_data])
        return all_counts[len(all_counts) // 2]

    @staticmethod
    def _filter_false_positives(face_data: List[List[Dict[str, Any]]]) -> List[List[Dict[str, Any]]]:
        return [[f for f in frame_faces if f.get("size", 0.0) >= 0.025] for frame_faces in face_data]

    @staticmethod
    def _deduplicate_faces(face_data: List[List[Dict[str, Any]]]) -> List[List[Dict[str, Any]]]:
        cleaned = []
        for frame_faces in face_data:
            unique: List[Dict[str, Any]] = []
            for face in frame_faces:
                is_dup = False
                for ex in unique:
                    dist = math.hypot(face["cx"] - ex["cx"], face["cy"] - ex["cy"])
                    if dist < 50:
                        is_dup = True
                        break
                if not is_dup:
                    unique.append(face)
            cleaned.append(unique)
        return cleaned

    @staticmethod
    def _check_consistent_face_sides(face_data: List[List[Dict[str, Any]]]) -> bool:
        two_face_frames = [f for f in face_data if len(f) >= 2]
        if len(two_face_frames) < 2:
            return False

        opposite_count = 0
        for frame in two_face_frames:
            sorted_f = sorted(frame[:2], key=lambda f: f["cx"])
            left_cx = sorted_f[0]["cx"]
            right_cx = sorted_f[1]["cx"]
            # Check if there is a significant horizontal gap between speakers
            if (right_cx - left_cx) > 100:
                opposite_count += 1

        return (opposite_count / len(two_face_frames)) > 0.60
