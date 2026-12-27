"""Strict validation for social-ready reels."""
import json
import math
import subprocess
from pathlib import Path

def validate_video(path, min_duration=18.0, max_duration=58.0):
    p = Path(path)
    if not p.is_file() or p.stat().st_size < 1024:
        raise ValueError("Missing or empty video")
    info = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(p)
    ], text=True))
    video = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    audio = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    duration = float(info["format"]["duration"])
    if not video or not audio or not math.isfinite(duration) or not min_duration <= duration <= max_duration:
        raise ValueError("Invalid duration or missing A/V stream")
    if (video["width"], video["height"], video["codec_name"], video.get("pix_fmt")) != (1080, 1920, "h264", "yuv420p"):
        raise ValueError("Expected 1080x1920 H.264/yuv420p")
    if audio["codec_name"] != "aac":
        raise ValueError("Expected AAC audio")
    subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(p), "-f", "null", "-"], check=True)
    return {"path": str(p), "duration": duration, "width": video["width"], "height": video["height"], "has_audio": True}
