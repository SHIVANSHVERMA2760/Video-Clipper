import asyncio
import os
import uuid
import subprocess
from pathlib import Path
from config import FFMPEG_BIN, settings
from pipeline.orchestrator import PipelineOrchestrator
from database import create_job, get_job

TEST_DIR = Path(__file__).resolve().parent.parent / "test_media"
TEST_DIR.mkdir(parents=True, exist_ok=True)
SAMPLE_VIDEO = TEST_DIR / "sample_recording.mp4"


def generate_sample_video():
    """Generates a test 1080p 16:9 video with test tone speech/audio for pipeline verification."""
    if SAMPLE_VIDEO.is_file():
        return str(SAMPLE_VIDEO)

    print("Generating synthetic 1080p sample video for pipeline verification...")
    # Generate 35s test video with synthetic audio test tone & color bars / moving box
    cmd = [
        FFMPEG_BIN, "-y",
        "-f", "lavfi", "-i", "testsrc=size=1920x1080:rate=30",
        "-f", "lavfi", "-i", "sine=frequency=1000:duration=35",
        "-t", "35",
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-c:a", "aac",
        "-b:a", "128k",
        "-pix_fmt", "yuv420p",
        str(SAMPLE_VIDEO)
    ]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg sample creation failed: {res.stderr}")
    print(f"Generated sample video at: {SAMPLE_VIDEO} ({os.path.getsize(SAMPLE_VIDEO)} bytes)")
    return str(SAMPLE_VIDEO)


async def main():
    sample_path = generate_sample_video()
    job_id = f"test-job-{uuid.uuid4().hex[:8]}"
    file_size_gb = round(os.path.getsize(sample_path) / (1024**3), 3)

    print(f"\n--- Starting Pipeline Test for {job_id} ---")
    create_job(job_id, sample_path, "sample_recording.mp4", file_size_gb, auto_publish=False)

    await PipelineOrchestrator.run_pipeline(job_id)

    final_job = get_job(job_id)
    print("\n--- Pipeline Execution Result ---")
    print("Status:", final_job["status"])
    print("Progress:", final_job["progress"])
    print("Step:", final_job["current_step"])
    print("Clips extracted:", len(final_job.get("clips", [])))

    for c in final_job.get("clips", []):
        print(f" - [{c['duration_category']}] Best:{c['is_best_pick']} Score:{c['virality_score']} Title: {c['youtube_title']}")
        if c.get("rendered_video_path"):
            print(f"   Rendered: {c['rendered_video_path']} (Exists: {os.path.exists(c['rendered_video_path'])})")

    assert final_job["status"] == "completed", f"Job failed: {final_job.get('error_message')}"
    print("\nALL PIPELINE STAGES PASSED FULL INTEGRATION TEST SUCCESSFULLY!\n")


if __name__ == "__main__":
    asyncio.run(main())
