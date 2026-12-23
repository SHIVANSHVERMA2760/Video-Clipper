import json
import os
import subprocess
from pathlib import Path
from typing import Dict, Any, Tuple
from config import FFMPEG_BIN, FFPROBE_BIN, NVENC_AVAILABLE


class MediaInspector:
    """Uses ffprobe to inspect video metadata without reading file into RAM."""

    @staticmethod
    def inspect(video_path: str) -> Dict[str, Any]:
        if not os.path.isfile(video_path):
            raise FileNotFoundError(f"Video file not found: {video_path}")

        file_size_bytes = os.path.getsize(video_path)
        file_size_gb = round(file_size_bytes / (1024 ** 3), 2)

        cmd = [
            FFPROBE_BIN,
            "-v", "quiet",
            "-print_format", "json",
            "-show_format",
            "-show_streams",
            video_path
        ]

        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if result.returncode != 0:
            raise RuntimeError(f"ffprobe failed: {result.stderr}")

        data = json.loads(result.stdout)
        format_info = data.get("format", {})
        duration = float(format_info.get("duration", 0.0))

        video_stream = None
        audio_stream = None
        audio_tracks = []
        a_idx = 0

        for stream in data.get("streams", []):
            if stream.get("codec_type") == "video" and not video_stream:
                video_stream = stream
            elif stream.get("codec_type") == "audio":
                if not audio_stream:
                    audio_stream = stream
                tags = stream.get("tags") or {}
                audio_tracks.append({
                    "track_index": a_idx,
                    "stream_index": stream.get("index"),
                    "codec": stream.get("codec_name", ""),
                    "language": (tags.get("language") or "und").lower(),
                    "title": tags.get("title") or tags.get("handler_name") or f"Track {a_idx + 1}",
                    "channels": stream.get("channels", 2)
                })
                a_idx += 1

        width = int(video_stream.get("width", 0)) if video_stream else 0
        height = int(video_stream.get("height", 0)) if video_stream else 0
        # Account for rotation metadata on phone/vertical videos (90 / -90 / 270 swaps display w/h)
        rotation = 0
        if video_stream:
            tags = video_stream.get("tags") or {}
            try:
                rotation = int(float(tags.get("rotate", 0) or 0))
            except Exception:
                rotation = 0
            for sd in video_stream.get("side_data_list") or []:
                if sd.get("rotation") is not None:
                    try:
                        rotation = int(float(sd.get("rotation", 0)))
                    except Exception:
                        pass
            if abs(rotation) % 180 == 90 and width > 0 and height > 0:
                width, height = height, width

        fps_str = video_stream.get("r_frame_rate", "30/1") if video_stream else "30/1"
        try:
            num, den = map(int, fps_str.split("/"))
            fps = round(num / den, 2) if den != 0 else 30.0
        except Exception:
            fps = 30.0

        return {
            "file_path": video_path,
            "file_name": Path(video_path).name,
            "file_size_gb": file_size_gb,
            "duration": duration,
            "width": width,
            "height": height,
            "rotation": rotation,
            "resolution": f"{width}x{height}",
            "fps": fps,
            "has_audio": audio_stream is not None,
            "audio_codec": audio_stream.get("codec_name", "") if audio_stream else None,
            "video_codec": video_stream.get("codec_name", "") if video_stream else None,
            "audio_tracks": audio_tracks
        }


class AudioProxyExtractor:
    """Stage 1: Extract lightweight 16kHz mono audio & optional 480p proxy via FFmpeg."""

    @staticmethod
    def extract_audio(video_path: str, output_wav_path: str) -> str:
        """Extract lightweight 16kHz mono PCM WAV for Whisper transcription & energy analysis."""
        os.makedirs(os.path.dirname(output_wav_path), exist_ok=True)

        cmd = [
            FFMPEG_BIN,
            "-y",
            "-fflags", "+genpts+discardcorrupt",
            "-i", video_path,
            "-map", "0:a:0?",
            "-vn", "-sn", "-dn",
            "-acodec", "pcm_s16le",
            "-ar", "16000",
            "-ac", "1",
            output_wav_path
        ]

        # Disk streaming: ffmpeg demuxes audio directly to output without loading full video into RAM
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="ignore")
        if res.returncode != 0 or not os.path.isfile(output_wav_path) or os.path.getsize(output_wav_path) == 0:
            # Handle video files with no audio stream cleanly by generating silent wav matching duration
            info = MediaInspector.inspect(video_path)
            if not info.get("has_audio"):
                dur = max(1.0, float(info.get("duration") or 1.0))
                silent_cmd = [
                    FFMPEG_BIN, "-y",
                    "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono",
                    "-t", str(dur),
                    "-acodec", "pcm_s16le",
                    output_wav_path
                ]
                sres = subprocess.run(silent_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="ignore")
                if sres.returncode != 0:
                    raise RuntimeError(f"FFmpeg silent audio fallback failed: {sres.stderr[-500:]}")
            else:
                raise RuntimeError(f"FFmpeg audio extraction failed: {res.stderr[-800:]}")

        return output_wav_path

    @staticmethod
    def generate_proxy(video_path: str, output_proxy_path: str, max_duration: float = 0) -> str:
        """Generate a fast 480p proxy mp4 for rapid visual scene/face scanning using NVENC."""
        os.makedirs(os.path.dirname(output_proxy_path), exist_ok=True)

        # Build FFmpeg command with NVENC or libx264 fallback
        cmd = [FFMPEG_BIN, "-y"]
        if max_duration > 0:
            cmd.extend(["-t", str(max_duration)])

        cmd.extend(["-i", video_path])

        if NVENC_AVAILABLE:
            cmd.extend([
                "-vf", "scale=-2:480",
                "-c:v", "h264_nvenc",
                "-preset", "p4",
                "-rc", "vbr",
                "-cq", "28",
                "-b:v", "0",
                "-an",
                output_proxy_path
            ])
        else:
            cmd.extend([
                "-vf", "scale=-2:480",
                "-c:v", "libx264",
                "-preset", "veryfast",
                "-crf", "28",
                "-an",
                output_proxy_path
            ])

        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"FFmpeg proxy generation failed: {res.stderr}")

        return output_proxy_path
