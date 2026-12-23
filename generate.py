import glob
import json
import os
import subprocess
import time
import requests

# ====== CUSTOMIZE HERE ======
# Male Tamil voice: "ta-IN-ValluvarNeural" | Female Tamil voice: "ta-IN-PallaviNeural"
VOICE = "ta-IN-ValluvarNeural"
TARGET_MIN_SEC = 55.0
TARGET_MAX_SEC = 60.0
# ============================

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
PIXABAY_API_KEY = os.environ["PIXABAY_API_KEY"]
STATE_FILE = "history.json"

# Ordered Full Stack Journey starting from JavaScript
ROADMAP = [
    "JavaScript Intro - Why JS is the heart of Full Stack",
    "JavaScript Variables - var vs let vs const explained simply",
    "JavaScript Data Types - Primitive vs Reference types",
    "JavaScript Operators & == vs === difference",
    "JavaScript Conditionals - if, else, switch and ternary",
    "JavaScript Loops - for, while and when to use each",
    "JavaScript Functions & Arrow Functions",
    "JavaScript Arrays & must-know methods (map, filter, reduce)",
    "JavaScript Objects & Destructuring",
    "JavaScript Scope, Hoisting & Closures",
    "JavaScript DOM Manipulation - Controlling HTML with JS",
    "JavaScript Events & Event Delegation",
    "JavaScript Asynchronous Basics - Callbacks & Event Loop",
    "JavaScript Promises explained with a real-life example",
    "JavaScript Async/Await & Fetch API",
    "JavaScript LocalStorage & SessionStorage",
    "JavaScript Error Handling with try/catch",
    "JavaScript ES6 Modules (import/export) & Clean Code",
    "Git & GitHub Basics every Full Stack developer needs",
    "React.js Intro - Why we need React after JavaScript",
    "React Components, JSX & Props",
    "React useState & useEffect Hooks",
    "Tailwind CSS + React for fast responsive UI",
    "Node.js Intro - Running JavaScript on the Backend",
    "Express.js - Building your first REST API",
    "REST API Methods - GET, POST, PUT, DELETE explained",
    "SQL (MySQL) vs NoSQL (MongoDB) - Which to choose?",
    "Connecting Frontend (React) with Backend API & CORS",
    "Authentication Basics - JWT, Cookies & Password Hashing",
    "Deploying a Full Stack App for free (Vercel & Render)",
]


def load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict) and "day" in data:
                return data
    return {"day": 1, "completed": []}


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def get_candidate_models():
    preferred = [
        "gemini-2.5-flash-lite",
        "gemini-2.5-flash",
        "gemini-flash-latest",
        "gemini-3-flash-preview",
        "gemini-3.0-flash",
    ]
    discovered = []
    skip_words = (
        "image", "audio", "tts", "live", "embedding",
        "robotics", "computer-use", "customtools", "thinking", "2.0", "1.5"
    )
    try:
        res = requests.get(
            f"https://generativelanguage.googleapis.com/v1beta/models?key={GEMINI_API_KEY}",
            timeout=20,
        )
        if res.status_code == 200:
            for m in res.json().get("models", []):
                name = m.get("name", "").replace("models/", "")
                methods = m.get("supportedGenerationMethods", [])
                if (
                    "generateContent" in methods
                    and "flash" in name.lower()
                    and not any(w in name.lower() for w in skip_words)
                ):
                    discovered.append(name)
    except Exception as e:
        print("Model discovery warning:", e)

    if discovered:
        ordered = [m for m in preferred if m in discovered]
        ordered += [m for m in discovered if m not in ordered and "lite" in m.lower()]
        ordered += [m for m in discovered if m not in ordered and "preview" not in m.lower()]
        ordered += [m for m in discovered if m not in ordered]
    else:
        ordered = preferred

    print("Candidate Gemini models:", ordered)
    return ordered


def parse_json_response(raw_text):
    text = raw_text.strip().replace("```json", "").replace("```", "").strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1:
            return json.loads(text[start : end + 1])
        raise


def generate_script(day_num, topic, completed):
    prompt = f"""
You are creating Day {day_num} of a viral Tamil Instagram Reels series called "Full Stack Developer Journey".
Today's exact topic: {topic}.
Previously covered topics: {completed[-10:]}.

Write a natural, energetic spoken Tamil script (Tamil script with common English coding terms like JavaScript, let, const, Array, React, API, Node.js kept in English so developers easily understand).

STRICT RULES for voiceover_script:
- Start with a strong hook mentioning "Day {day_num} Full Stack Journey" in Tamil.
- Explain the concept clearly with 1 relatable real-life or coding example.
- End with a quick teaser for tomorrow's Day {day_num + 1} + call to action to follow and save.
- Word count MUST be between 105 and 125 words so it speaks for 55 to 60 seconds in Tamil.
- Plain spoken sentences ONLY. NO emojis, NO bullet points, NO hashtags, NO stage directions, NO code symbols like {{ }} ; < >.

Return ONLY valid JSON with these exact keys:
- "title": short clean English title (3-5 words, no special characters)
- "voiceover_script": the 105-125 word spoken Tamil script
- "search_keywords": list of 3 simple 1-2 word English keywords for dark coding/tech background videos (e.g. ["coding laptop", "software developer", "neon technology"])
- "caption": engaging Tamil + English Instagram caption mentioning Day {day_num}, summary bullet points, CTA, and 10 Tamil/coding hashtags
"""
    errors = []
    for model in get_candidate_models():
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI_API_KEY}"
        gen_config = {"responseMimeType": "application/json"}
        # Disable slow thinking on 2.5-flash so it replies in ~3 seconds
        if "2.5-flash" in model and "lite" not in model:
            gen_config["thinkingConfig"] = {"thinkingBudget": 0}

        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": gen_config,
        }
        try:
            print(f"Trying Gemini model: {model} ...")
            res = requests.post(url, json=payload, timeout=45)
            # Retry once without thinkingConfig if model rejects it
            if res.status_code == 400 and "thinkingConfig" in gen_config:
                payload["generationConfig"] = {"responseMimeType": "application/json"}
                res = requests.post(url, json=payload, timeout=45)

            if res.status_code == 200:
                print("Successfully used Gemini model:", model)
                raw = res.json()["candidates"][0]["content"]["parts"][0]["text"]
                return parse_json_response(raw)

            err_msg = f"{model}: HTTP {res.status_code} {res.text[:180]}"
        except Exception as e:
            err_msg = f"{model}: {type(e).__name__}: {e}"

        print("Model skipped ->", err_msg)
        errors.append(err_msg)

    raise RuntimeError("Gemini API failed for all models: " + " | ".join(errors))


def download_bg_clips(keywords):
    if isinstance(keywords, str):
        keywords = [keywords]
    queries = list(keywords[:3]) + ["coding", "computer screen", "technology dark"]
    clip_paths = []
    used_ids = set()

    for query in queries:
        if len(clip_paths) >= 3:
            break
        res = requests.get(
            "https://pixabay.com/api/videos/",
            params={"key": PIXABAY_API_KEY, "q": query, "per_page": 10},
            timeout=30,
        )
        res.raise_for_status()
        hits = res.json().get("hits", [])
        for hit in hits:
            if hit["id"] in used_ids:
                continue
            videos = hit.get("videos", {})
            v = videos.get("medium") or videos.get("large") or videos.get("small")
            if not v or not v.get("url"):
                continue
            out_path = f"bg_{len(clip_paths)}.mp4"
            with requests.get(v["url"], stream=True, timeout=60) as r:
                r.raise_for_status()
                with open(out_path, "wb") as f:
                    for chunk in r.iter_content(chunk_size=8192):
                        f.write(chunk)
            used_ids.add(hit["id"])
            clip_paths.append(out_path)
            break

    if not clip_paths:
        raise RuntimeError("No Pixabay videos found.")
    while len(clip_paths) < 3:
        clip_paths.append(clip_paths[0])
    return clip_paths


def get_audio_duration(audio_path):
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        audio_path,
    ]
    out = subprocess.check_output(cmd, text=True).strip()
    return float(out)


def run_edge_tts(script_text, audio_path, sub_path, rate_pct=0):
    rate_str = f"{rate_pct:+d}%"
    cmd = [
        "edge-tts",
        "--voice", VOICE,
        f"--rate={rate_str}",
        "--text", script_text,
        "--write-media", audio_path,
        "--write-subtitles", sub_path,
    ]
    subprocess.run(cmd, check=True)


def generate_timed_voice(script_text, audio_path="voice.mp3", sub_path="subs.srt"):
    run_edge_tts(script_text, audio_path, sub_path, rate_pct=0)
    dur = get_audio_duration(audio_path)
    print(f"Initial Tamil voice duration: {dur:.2f}s")

    # Auto-lock voiceover into 55-60s range while keeping subtitles 100% synced
    if dur < TARGET_MIN_SEC or dur > TARGET_MAX_SEC:
        target = 57.5
        rate_pct = int(round(((dur / target) - 1.0) * 100))
        rate_pct = max(-20, min(25, rate_pct))
        print(f"Adjusting speech rate to {rate_pct:+d}% to hit 55-60s...")
        run_edge_tts(script_text, audio_path, sub_path, rate_pct=rate_pct)
        dur = get_audio_duration(audio_path)
        print(f"Final Tamil voice duration: {dur:.2f}s")

    return dur


def render_reel(clip_paths, audio_path, sub_path, day_num, title, output_path):
    safe_title = "".join(c for c in title if c.isalnum() or c in " -").strip()[:34]
    header_top = f"DAY {day_num:02d}  -  FULL STACK JOURNEY"

    font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    filter_parts = []
    for i in range(3):
        filter_parts.append(
            f"[{i}:v]scale=1080:1920:force_original_aspect_ratio=increase,"
            f"crop=1080:1920,setsar=1,fps=30[v{i}]"
        )

    chain = (
        "[v0][v1][v2]concat=n=3:v=1:a=0,"
        "eq=brightness=-0.18:contrast=1.12,"
        f"drawtext=fontfile={font_path}:text='{header_top}':"
        "fontcolor=yellow:fontsize=46:box=1:boxcolor=black@0.65:boxborderw=18:"
        "x=(w-text_w)/2:y=180,"
        f"drawtext=fontfile={font_path}:text='{safe_title}':"
        "fontcolor=white:fontsize=38:box=1:boxcolor=black@0.55:boxborderw=14:"
        "x=(w-text_w)/2:y=265"
    )

    if os.path.exists(sub_path) and os.path.getsize(sub_path) > 10:
        style = (
            "FontName=Noto Sans Tamil,FontSize=13,Bold=1,"
            "PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,"
            "BorderStyle=1,Outline=2,Shadow=1,Alignment=10,MarginL=24,MarginR=24"
        )
        chain += f",subtitles={sub_path}:force_style='{style}'"

    chain += "[vout]"
    filter_parts.append(chain)
    filter_complex = ";".join(filter_parts)

    cmd = [
        "ffmpeg", "-y",
        "-stream_loop", "-1", "-t", "22", "-i", clip_paths[0],
        "-stream_loop", "-1", "-t", "22", "-i", clip_paths[1],
        "-stream_loop", "-1", "-t", "22", "-i", clip_paths[2],
        "-i", audio_path,
        "-filter_complex", filter_complex,
        "-map", "[vout]",
        "-map", "3:a",
        "-c:v", "libx264",
        "-preset", "medium",
        "-pix_fmt", "yuv420p",
        "-r", "30",
        "-c:a", "aac",
        "-b:a", "128k",
        "-ar", "44100",
        "-shortest",
        "-t", "60",
        "-movflags", "+faststart",
        output_path,
    ]
    subprocess.run(cmd, check=True)


def main():
    for old_file in glob.glob("reel_*.mp4"):
        os.remove(old_file)

    state = load_state()
    day_num = state["day"]
    completed = state.get("completed", [])

    if day_num <= len(ROADMAP):
        topic = ROADMAP[day_num - 1]
    else:
        topic = f"Advanced Full Stack Web Development concept for Day {day_num} (not in previous list)"

    print(f"Building Day {day_num}: {topic}")
    data = generate_script(day_num, topic, completed)
    print("Title:", data["title"])

    clips = download_bg_clips(data.get("search_keywords", ["coding laptop", "developer", "technology"]))
    generate_timed_voice(data["voiceover_script"])

    filename = f"reel_day{day_num}_{int(time.time())}.mp4"
    render_reel(clips, "voice.mp3", "subs.srt", day_num, data["title"], filename)

    completed.append(f"Day {day_num}: {data['title']}")
    save_state({"day": day_num + 1, "completed": completed[-60:]})

    meta = {"filename": filename, "caption": data["caption"], "title": data["title"], "day": day_num}
    with open("latest_meta.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    print("Saved reel:", filename)


if __name__ == "__main__":
    main()
