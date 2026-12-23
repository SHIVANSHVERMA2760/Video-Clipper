import os
import subprocess
import numpy as np
from PIL import Image
from typing import Any, Dict, List, Tuple, Optional
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision
from config import FFMPEG_BIN

MODELS_DIR = os.path.join(os.path.dirname(__file__), "models")
LANDMARKER_MODEL_PATH = os.path.join(MODELS_DIR, "face_landmarker.task")

_landmarker_instance = None

def get_face_landmarker():
    global _landmarker_instance
    if _landmarker_instance is None:
        if not os.path.exists(LANDMARKER_MODEL_PATH):
            raise FileNotFoundError(f"Model file not found: {LANDMARKER_MODEL_PATH}")
        base_options = python.BaseOptions(model_asset_path=LANDMARKER_MODEL_PATH)
        options = vision.FaceLandmarkerOptions(base_options=base_options, num_faces=4)
        _landmarker_instance = vision.FaceLandmarker.create_from_options(options)
    return _landmarker_instance


class SpeakerDetector:
    """
    Detects the active speaker across frames using MediaPipe mouth opening ratio
    combined with audio RMS energy and 3-second speaker hold smoothing.
    """

    @classmethod
    def detect_speakers_timeline(
        cls,
        video_path: str,
        start_time: float,
        duration: float,
        fps_sample: float = 1.0,
        hold_seconds: int = 3
    ) -> List[int]:
        """
        Returns a list of speaker indices (0 for speaker A, 1 for speaker B, etc.) for each second.
        """
        import cv2

        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            return [0] * int(duration)

        total_secs = max(1, int(duration))
        frames_pil: List[Image.Image] = []
        for s in range(total_secs):
            t = start_time + float(s)
            cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000.0)
            ret, frame = cap.read()
            if not ret:
                continue
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            frames_pil.append(Image.fromarray(rgb))
        cap.release()

        if not frames_pil:
            return [0] * total_secs

        mouth_results = cls._detect_mouth_movement(frames_pil)
        audio_results = cls._detect_audio_energy(video_path, start_time, duration, len(frames_pil))

        raw_speakers = []
        for i in range(len(frames_pil)):
            mouth_speaker, mouth_conf = mouth_results[i] if i < len(mouth_results) else (-1, 0.0)
            audio_speaker, _ = audio_results[i] if i < len(audio_results) else (0, 0.0)

            if mouth_conf > 0.60 and mouth_speaker != -1:
                raw_speakers.append(mouth_speaker)
            else:
                raw_speakers.append(audio_speaker)

        return cls._apply_speaker_hold(raw_speakers, hold_seconds=hold_seconds)

    @classmethod
    def _detect_mouth_movement(cls, frames: List[Image.Image]) -> List[Tuple[int, float]]:
        landmarker = get_face_landmarker()
        results = []

        for frame in frames:
            rgb = np.array(frame.convert("RGB"))
            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            mesh_result = landmarker.detect(mp_image)

            if not mesh_result.face_landmarks or len(mesh_result.face_landmarks) < 2:
                results.append((-1, 0.0))
                continue

            mouth_ratios = []
            for landmarks in mesh_result.face_landmarks[:2]:
                upper = landmarks[13]
                lower = landmarks[14]
                dist = abs(upper.y - lower.y)
                mouth_ratios.append(dist)

            if len(mouth_ratios) < 2:
                results.append((-1, 0.0))
                continue

            ratio_diff = abs(mouth_ratios[0] - mouth_ratios[1])
            speaker = 0 if mouth_ratios[0] > mouth_ratios[1] else 1
            confidence = min(ratio_diff * 20.0, 1.0)
            results.append((speaker, float(confidence)))

        return results

    @classmethod
    def _detect_audio_energy(
        cls,
        video_path: str,
        start_time: float,
        duration: float,
        target_len: int
    ) -> List[Tuple[int, float]]:
        cmd = [
            FFMPEG_BIN, "-ss", str(start_time), "-t", str(duration),
            "-i", video_path,
            "-af", "astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.RMS_level",
            "-f", "null", "-"
        ]
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        lines = result.stderr.split("\n")

        rms_values = []
        for line in lines:
            if "RMS_level" in line:
                try:
                    val = float(line.split("=")[-1])
                    rms_values.append(val)
                except ValueError:
                    rms_values.append(-91.0)

        if not rms_values:
            return [(0, 0.0)] * target_len

        min_rms = min(rms_values)
        max_rms = max(rms_values)
        rms_range = max_rms - min_rms or 1.0

        speaker_results = []
        current_speaker = 0
        last_switch = 0

        for i, rms in enumerate(rms_values[:target_len]):
            energy = (rms - min_rms) / rms_range
            if energy > 0.35 and (i - last_switch) > 3:
                current_speaker = 1 - current_speaker
                last_switch = i
            speaker_results.append((int(current_speaker), float(energy)))

        while len(speaker_results) < target_len:
            speaker_results.append((int(current_speaker), 0.5))

        return speaker_results

    @staticmethod
    def _apply_speaker_hold(raw_speakers: List[int], hold_seconds: int = 3) -> List[int]:
        if not raw_speakers:
            return []

        smoothed = []
        current = raw_speakers[0]
        hold_counter = 0

        for s in raw_speakers:
            if s != current and s != -1:
                hold_counter += 1
                if hold_counter >= hold_seconds:
                    current = s
                    hold_counter = 0
            else:
                hold_counter = 0
            smoothed.append(current)

        return smoothed
