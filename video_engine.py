"""Optional 3D presenter and strict media checks for the existing reel pipeline."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile



def flag(name):
    return os.getenv(name, "").strip().lower() in {"1", "true", "yes", "on"}


def validate_video(path, *, min_duration=1.0):
    p = Path(path)
    if not p.is_file() or p.stat().st_size < 1024:
        raise RuntimeError(f"Missing or empty media: {p}")
    response = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(p)],
        check=True, capture_output=True, text=True,
    )
    data = json.loads(response.stdout)
    video = next((s for s in data["streams"] if s["codec_type"] == "video"), None)
    if video is None:
        raise RuntimeError(f"No video stream: {p}")
    duration = float(data["format"].get("duration") or video.get("duration") or 0)
    if duration < min_duration:
        raise RuntimeError(f"Video too short: {p} ({duration:.2f}s)")
    if video["codec_name"] not in {"h264", "hevc", "av1", "vp9", "mpeg4"}:
        raise RuntimeError(f"Unsupported video codec: {video['codec_name']}")
    return {"path": str(p), "duration": duration, "width": int(video["width"]),
            "height": int(video["height"]), "codec": video["codec_name"],
            "has_audio": any(s["codec_type"] == "audio" for s in data["streams"])}


def presenter_mode():
    mode = os.getenv("REEL_3D_PRESENTER", "off").strip().lower()
    if mode not in {"off", "blender", "clip"}:
        raise ValueError("REEL_3D_PRESENTER must be off, blender or clip")
    if (flag("REQUIRE_REAL_VIDEO") or flag("REQUIRE_LIPSYNC")) and mode == "off":
        raise RuntimeError("Strict video/lip-sync requested, but REEL_3D_PRESENTER is off")
    if flag("REQUIRE_LIPSYNC") and not os.getenv("LIPSYNC_API_URL", "").strip():
        raise RuntimeError("REQUIRE_LIPSYNC=true requires a configured LIPSYNC_API_URL")
    return mode


def phonetic_cues(audio_path, output):
    """Offline Rhubarb phonetic cues; language-independent, not Tamil-certified."""
    executable = shutil.which("rhubarb")
    if not executable:
        raise RuntimeError("Rhubarb requested but not installed")
    output = Path(output)
    wav = output.with_suffix(".wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(audio_path),
        "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav)], check=True)
    subprocess.run([executable, "-r", "phonetic", "-f", "json", "-o", str(output),
        str(wav)], check=True, timeout=180)
    data = json.loads(output.read_text(encoding="utf-8"))
    cues = data["mouthCues"]
    allowed = set("ABCDEFGHX")
    if len(cues) < 2 or not all(c["value"] in allowed and
           0 <= c["start"] < c["end"] for c in cues):
        raise RuntimeError("Malformed phonetic cues")
    if any(b["start"] < a["end"]-.015 for a,b in zip(cues,cues[1:])):
        raise RuntimeError("Overlapping phonetic cues")
    if not any(c["value"] not in {"A","X"} for c in cues):
        raise RuntimeError("No speech mouth shapes in phonetic cues")
    print("Rhubarb cues:", len(cues), "shapes:", sorted({c["value"] for c in cues}))
    return output


def run_blender(audio_path, out_path, cue_path=None):
    executable = shutil.which("blender")
    if not executable:
        raise RuntimeError("Blender is not installed. Install Blender or select clip mode.")
    script = Path(__file__).with_name("render_presenter.py")
    cmd = [executable, "-b", "-t", "4", "-P", str(script), "--",
           str(Path(audio_path).resolve()), str(Path(out_path).resolve())]
    if cue_path is not None:
        cmd.append(str(Path(cue_path).resolve()))
    if os.name == "posix" and not os.getenv("DISPLAY") and shutil.which("xvfb-run"):
        cmd = ["xvfb-run", "-a"] + cmd
    env = dict(os.environ)
    if os.name == "posix":
        env.setdefault("LIBGL_ALWAYS_SOFTWARE", "1")
    subprocess.run(cmd, check=True, timeout=1500, env=env)
    validate_video(out_path, min_duration=.5)


def external_lipsync(video, audio, out):
    import requests
    endpoint = os.getenv("LIPSYNC_API_URL", "").strip()
    if not endpoint:
        raise RuntimeError("Missing LIPSYNC_API_URL")
    token = os.getenv("LIPSYNC_API_TOKEN", "").strip()
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    with open(video, "rb") as vf, open(audio, "rb") as af:
        response = requests.post(endpoint, headers=headers,
            files={"video": ("presenter.mp4", vf, "video/mp4"),
                   "audio": ("narration.wav", af, "audio/wav")},
            data={"speaker": "presenter"}, timeout=(30, 900))
    if not response.ok:
        raise RuntimeError(f"Lip-sync API returned HTTP {response.status_code}")
    if len(response.content) < 1024 or response.content[4:8] != b"ftyp":
        raise RuntimeError("Lip-sync API must return an MP4 body")
    Path(out).write_bytes(response.content)
    validate_video(out, min_duration=.5)
    return out


def add_presenter(base_video, narration, mode=None):
    """Preserve the existing graphics and soundtrack. Place a live 3D inset in top-left."""
    mode = presenter_mode() if mode is None else mode
    if mode == "off":
        return {"presenter": "off", "lip_sync": "none"}
    base = Path(base_video).resolve()
    audio = Path(narration).resolve()
    info = validate_video(base)
    duration = info["duration"]
    with tempfile.TemporaryDirectory(prefix="presenter-", dir=base.parent) as temp:
        tmp = Path(temp)
        motion = tmp / "motion.mp4"
        if mode == "blender":
            local = os.getenv("REEL_LOCAL_VISEMES", "energy").strip().lower()
            if local == "rhubarb":
                cues = phonetic_cues(audio, tmp / "mouth_cues.json")
                run_blender(audio, motion, cues)
                sync = "Rhubarb phonetic mouth cues (Tamil accuracy unverified)"
            elif local == "energy":
                run_blender(audio, motion)
                sync = "audio-energy approximation"
            else:
                raise RuntimeError("REEL_LOCAL_VISEMES must be energy or rhubarb")
        elif mode == "clip":
            source = Path(os.getenv("PRESENTER_VIDEO", "assets/presenter.mp4"))
            validate_video(source, min_duration=.5)
            sync = "none"
            # Normalize clip length for the optional lip-sync service.
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-stream_loop", "-1",
                "-i", str(source), "-t", str(duration), "-an", "-vf",
                "scale=320:320:force_original_aspect_ratio=increase,crop=320:320,setsar=1",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", str(motion)], check=True)
        else:
            raise ValueError(f"Unknown presenter mode: {mode}")
        if flag("REQUIRE_LIPSYNC"):
            motion = external_lipsync(motion, audio, tmp / "synced.mp4")
            synced_info = validate_video(motion, min_duration=max(.5, duration-.5))
            if abs(synced_info["duration"]-duration) > .8:
                raise RuntimeError("Lip-sync service returned mismatched duration")
            sync = "external audio-driven service (visual verification required)"
        result = tmp / "composited.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-filter_complex_threads", "2",
            "-i", str(base), "-stream_loop", "-1", "-i", str(motion),
            "-filter_complex",
            "[1:v]fps=30,scale=224:224:force_original_aspect_ratio=increase,"
            "crop=224:224,setsar=1[avatar];[0:v][avatar]overlay=52:44:shortest=1,"
            "format=yuv420p[v]",
            "-map", "[v]", "-map", "0:a", "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "20", "-c:a", "copy", "-t", str(duration), "-movflags", "+faststart",
            str(result)], check=True, timeout=300)
        final = validate_video(result, min_duration=max(.5, duration-.5))
        if not final["has_audio"] or (final["width"], final["height"]) != (info["width"], info["height"]):
            raise RuntimeError("Presenter composition lost audio or changed frame dimensions")
        if abs(final["duration"]-duration) > .3:
            raise RuntimeError("Presenter composition changed reel duration")
        os.replace(result, base)
    return {"presenter": mode, "lip_sync": sync}

