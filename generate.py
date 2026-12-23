import glob
import json
import os
import subprocess
import time
import requests

# ====== CUSTOMIZE HERE ======
NICHE = "deep life lessons, mindset, and self-improvement quotes"
LANGUAGE = "English"              # Tamil venumna "Tamil" nu maathunga
VOICE = "en-IN-PrabhatNeural"     # Tamil-ku "ta-IN-ValluvarNeural" or "ta-IN-PallaviNeural"
# ============================

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
PIXABAY_API_KEY = os.environ["PIXABAY_API_KEY"]
HISTORY_FILE = "history.json"


def load_history():
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return []


def save_history(history):
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history[-50:], f, ensure_ascii=False, indent=2)


def generate_script(past_titles):
    prompt = f"""
Create 1 original, viral 20-second Instagram Reel script about: {NICHE}.
Language for voiceover_script: {LANGUAGE}.
Avoid repeating any of these past topics: {past_titles[-15:]}.

Return ONLY valid JSON with these exact keys:
- "title": short unique topic title (3-6 words)
- "voiceover_script": punchy spoken script (45-60 words, no emojis, no stage directions, plain sentences)
- "search_keyword": 1-2 simple English words for aesthetic background stock video (e.g. "night city", "ocean sunset", "rain window", "coding dark")
- "caption": engaging Instagram caption with 1 call-to-action and 8 relevant hashtags
"""
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json"},
    }

    last_err = None
    for model in ["gemini-2.5-flash", "gemini-2.0-flash"]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI_API_KEY}"
        res = requests.post(url, json=payload, timeout=60)
        if res.status_code == 200:
            raw = res.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
            raw = raw.replace("```json", "").replace("```", "").strip()
            return json.loads(raw)
        last_err = f"{model}: {res.status_code} {res.text}"

    raise RuntimeError(f"Gemini API failed: {last_err}")


def download_bg_video(keyword, out_path="bg.mp4"):
    for query in [keyword, "dark aesthetic", "nature sunset"]:
        url = "https://pixabay.com/api/videos/"
        params = {"key": PIXABAY_API_KEY, "q": query, "per_page": 10}
        res = requests.get(url, params=params, timeout=30)
        res.raise_for_status()
        hits = res.json().get("hits", [])
        if hits:
            # Prefer vertical or high-res video
            chosen = hits[int(time.time()) % len(hits)]
            videos = chosen["videos"]
            video_url = (videos.get("medium") or videos.get("large") or videos.get("small"))["url"]
            with requests.get(video_url, stream=True, timeout=60) as r:
                r.raise_for_status()
                with open(out_path, "wb") as f:
                    for chunk in r.iter_content(chunk_size=8192):
                        f.write(chunk)
            return out_path
    raise RuntimeError("No Pixabay videos found.")


def generate_voice_and_subs(script_text, audio_path="voice.mp3", sub_path="subs.srt"):
    cmd = [
        "edge-tts",
        "--voice", VOICE,
        "--text", script_text,
        "--write-media", audio_path,
        "--write-subtitles", sub_path,
    ]
    subprocess.run(cmd, check=True)


def render_reel(bg_path, audio_path, sub_path, output_path):
    vf = (
        "scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,"
        "eq=brightness=-0.12:contrast=1.08"
    )
    if os.path.exists(sub_path) and os.path.getsize(sub_path) > 10:
        font = "Noto Sans Tamil" if LANGUAGE.lower() == "tamil" else "DejaVu Sans"
        style = (
            f"FontName={font},FontSize=14,Bold=1,"
            "PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,"
            "BorderStyle=1,Outline=2,Shadow=1,Alignment=10,MarginL=24,MarginR=24"
        )
        vf += f",subtitles={sub_path}:force_style='{style}'"

    cmd = [
        "ffmpeg", "-y",
        "-stream_loop", "-1",
        "-i", bg_path,
        "-i", audio_path,
        "-vf", vf,
        "-c:v", "libx264",
        "-preset", "medium",
        "-pix_fmt", "yuv420p",
        "-r", "30",
        "-c:a", "aac",
        "-b:a", "128k",
        "-ar", "44100",
        "-shortest",
        "-movflags", "+faststart",
        output_path,
    ]
    subprocess.run(cmd, check=True)


def main():
    # Clean old generated reels so repo stays small
    for old_file in glob.glob("reel_*.mp4"):
        os.remove(old_file)

    history = load_history()
    data = generate_script(history)
    print("Generated topic:", data["title"])

    download_bg_video(data.get("search_keyword", "night city"))
    generate_voice_and_subs(data["voiceover_script"])

    filename = f"reel_{int(time.time())}.mp4"
    render_reel("bg.mp4", "voice.mp3", "subs.srt", filename)

    history.append(data["title"])
    save_history(history)

    meta = {"filename": filename, "caption": data["caption"], "title": data["title"]}
    with open("latest_meta.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    print("Saved reel:", filename)


if __name__ == "__main__":
    main()
