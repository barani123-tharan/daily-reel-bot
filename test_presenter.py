"""Offline smoke test: real rendered 3D frames, compositing, audio, duration, no publishing."""
from pathlib import Path
import subprocess
import tempfile
import os

from video_engine import add_presenter, presenter_mode, validate_video

with tempfile.TemporaryDirectory() as raw:
    tmp = Path(raw)
    wav = tmp / "narration.wav"
    video = tmp / "base.mp4"
    subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i",
        "sine=frequency=220:duration=1.5","-af","volume='0.45*(1+sin(2*PI*3*t))':eval=frame",
        "-ar","24000","-ac","1","-c:a","pcm_s16le",str(wav)],check=True)
    subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i",
        "color=c=0x301522:s=1080x1920:r=30:d=1.5","-i",str(wav),
        "-threads","4","-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac","-shortest",str(video)],check=True)
    os.environ["REEL_3D_PRESENTER"] = "blender"
    result = add_presenter(video, wav, presenter_mode())
    info = validate_video(video)
    assert result["presenter"] == "blender" and info["has_audio"]
    assert (info["width"],info["height"]) == (1080,1920)
    assert abs(info["duration"]-1.5) < .15
    Path("presenter-smoke.mp4").write_bytes(video.read_bytes())
    print("Smoke test passed:", info, result)
