import base64
import html
import io
import json
import math
import os
import re
import struct
import subprocess
import time
import wave
from urllib.parse import quote

import requests
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

from video_engine import (
    apply_lipsync, require_lipsync, require_real_video, validate_video,
)

# ====== CUSTOMIZE HERE ======
WATERMARK_HANDLE = "@WORDSOF.BARANI"

# Lite model first for better free-tier availability; full model as second choice
GEMINI_TTS_MODELS = [
    "gemini-3.8-flash-lite-tts",
    "gemini-3.8-flash-tts",
]

# Your selected voices from AI Studio Playground:
TEACHER_GEMINI_VOICE = "Brio"  # Speaker 1 (Cat Sir / Teacher)
STUDENT_GEMINI_VOICE = "Rami"  # Speaker 2 (Student Boy)

# Natural Tamil Nadu tone direction (passed via speech_metadata.style, NOT spoken aloud)
TEACHER_STYLE = (
    "Native Tamil Nadu male software mentor speaking natural colloquial everyday Tamil "
    "with crisp English tech words. Clear, confident, audible volume, warm and friendly "
    "classroom tone, conversational rhythm, never formal newsreader or robotic."
)
STUDENT_STYLE = (
    "Native Tamil Nadu college guy speaking natural casual spoken Tamil with English tech words. "
    "Warm, curious, expressive, slightly surprised and energetic, friendly everyday cadence."
)

# 3D Video Generation AI (fal.ai Image-to-Video — optional, activated if FAL_KEY secret is set)
FAL_VIDEO_MODELS = [
    "bytedance/seedance-2.5/image-to-video",
    "fal-ai/bytedance/seedance/v1/pro/image-to-video",
]
FAL_CLIP_DURATION = "5"  # 5 seconds per animated angle (looped smoothly per turn)

# Last-resort fallback only if all Gemini TTS models fail after RPM wait and REQUIRE_GEMINI_TTS=false
EDGE_FALLBACK_VOICE = "ta-IN-ValluvarNeural"

TARGET_MIN_SEC = 55.0
TARGET_MAX_SEC = 60.0
TTS_TURN_GAP_SEC = 22.0  # ~2.5 calls/min keeps requests safer inside free-tier RPM limit
# ============================

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"].strip()
FAL_KEY = os.environ.get("FAL_KEY", "").strip()
IG_ACCESS_TOKEN = os.environ.get("IG_ACCESS_TOKEN", "").strip()
IG_USER_ID = os.environ.get("IG_USER_ID", "").strip()
IG_GRAPH_VERSION = "v26.0"
STATE_FILE = "history.json"
WORKING_TTS_CONFIG = {"mode": None}
DISABLED_TTS_MODELS = set()

# Character-FIRST prompts (used only if bg_wide.png / vid_wide.mp4 are missing)
SHOT_PROMPTS = {
    "wide": (
        "FOREGROUND SUBJECTS: two cute 3D Pixar animated characters in a bright sunlit classroom. "
        "On the left stands a bipedal cute orange-and-white tabby cat teacher wearing round black glasses "
        "and a black hoodie smiling while teaching. On the right sits a cute Indian schoolboy student "
        "wearing round black glasses and a yellow polo shirt at a wooden desk looking curious. "
        "Green chalkboard behind them, warm morning sunlight, Pixar 3D movie render, 9:16 portrait, NO text."
    ),
    "teacher": (
        "CLOSE-UP 3D PIXAR CHARACTER PORTRAIT of a cute bipedal orange-and-white tabby cat teacher "
        "wearing round black glasses and a black hoodie standing in a bright sunlit classroom, "
        "smiling warmly and pointing up while explaining code. Green chalkboard in soft background, "
        "cinematic warm daylight, Pixar 3D animation style, 9:16 vertical, NO text."
    ),
    "student": (
        "CLOSE-UP 3D PIXAR CHARACTER PORTRAIT of a cute animated Indian schoolboy student wearing "
        "round black glasses and a yellow polo shirt sitting at a wooden classroom desk with an open "
        "notebook, excited surprised expression asking a question. Bright sunlit classroom background "
        "with green chalkboard, warm morning sunlight, Pixar 3D movie render, 9:16 vertical, NO text."
    ),
}

VIDEO_MOTION_PROMPTS = {
    "wide": (
        "Smooth 3D Pixar animated classroom motion: the orange tabby cat teacher on the left talks warmly "
        "with natural mouth movement, blinking eyes, and expressive hand gestures while explaining; the boy "
        "student on the right listens attentively, nods slightly, and blinks naturally; gentle ceiling fan "
        "spinning above and soft sunlit dust motes drifting. Subtle cinematic camera hold, consistent characters."
    ),
    "teacher": (
        "Smooth 3D Pixar character animation: the orange tabby cat teacher in a black hoodie and round glasses "
        "speaks naturally with expressive facial expressions, blinking eyes, ear twitch, and friendly mentoring "
        "paw gestures explaining a coding concept. Warm sunlit classroom background, subtle camera motion."
    ),
    "student": (
        "Smooth 3D Pixar character animation: the Indian schoolboy student in a yellow polo shirt and round glasses "
        "reacts with curious raised eyebrows, natural blinking, talking and nodding excitedly at his wooden desk "
        "with open notebook. Warm morning sunlight through classroom window, subtle camera motion."
    ),
}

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


def require_gemini_tts() -> bool:
    return os.getenv("REQUIRE_GEMINI_TTS", "false").strip().lower() in {"1", "true", "yes", "on"}


def load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict) and "day" in data:
                return data
    return {"day": 1, "completed": [], "analytics_log": []}


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


# ================= INSTAGRAM REELS ANALYTICS FEEDBACK ENGINE =================

def _extract_insight_value(row):
    vals = row.get("values") or []
    if vals and vals[0].get("value") is not None:
        return vals[0]["value"]
    total_val = row.get("total_value")
    if isinstance(total_val, dict) and total_val.get("value") is not None:
        return total_val["value"]
    return None


def _detect_ig_media_list():
    if not IG_ACCESS_TOKEN or not IG_USER_ID:
        print("Analytics skipped: IG_ACCESS_TOKEN or IG_USER_ID missing in generate step.")
        return None, []

    for host in ("graph.facebook.com", "graph.instagram.com"):
        fields = (
            "id,caption,timestamp,media_type,media_product_type,permalink"
            if "facebook" in host
            else "id,caption,timestamp,media_type,permalink"
        )
        url = f"https://{host}/{IG_GRAPH_VERSION}/{IG_USER_ID}/media"
        try:
            res = requests.get(
                url,
                params={"fields": fields, "limit": 8, "access_token": IG_ACCESS_TOKEN},
                timeout=20,
            )
            if res.status_code == 200:
                items = res.json().get("data", [])
                reels = [
                    m for m in items
                    if m.get("media_product_type") == "REELS"
                    or "/reel/" in (m.get("permalink") or "")
                    or m.get("media_type") == "VIDEO"
                ]
                print(f"Analytics host connected: {host} ({len(reels)} recent Reels found)")
                return host, reels[:5]
        except Exception as e:
            print(f"Analytics host check warning ({host}):", e)

    print("Analytics skipped: could not read media list (check token/insights permission).")
    return None, []


def _fetch_media_insights(host, media_id):
    metrics_data = {}
    url = f"https://{host}/{IG_GRAPH_VERSION}/{media_id}/insights"
    core = "views,reach,likes,comments,saved,shares,total_interactions"
    try:
        res = requests.get(
            url, params={"metric": core, "access_token": IG_ACCESS_TOKEN}, timeout=20
        )
        if res.status_code == 200:
            for row in res.json().get("data", []):
                val = _extract_insight_value(row)
                if val is not None:
                    metrics_data[row["name"]] = val
        else:
            print(f"  Core insights HTTP {res.status_code} for {media_id}: {res.text[:160]}")
    except Exception as e:
        print(f"  Core insights warning for {media_id}:", e)

    for extra_m in ("ig_reels_avg_watch_time", "reels_skip_rate"):
        try:
            res = requests.get(
                url, params={"metric": extra_m, "access_token": IG_ACCESS_TOKEN}, timeout=15
            )
            if res.status_code == 200:
                for row in res.json().get("data", []):
                    val = _extract_insight_value(row)
                    if val is not None:
                        metrics_data[row["name"]] = val
        except Exception:
            pass
    return metrics_data


def fetch_recent_reels_analytics(state):
    host, reels = _detect_ig_media_list()
    if not host or not reels:
        return "No recent Reel analytics available yet. Focus on a strong 3-second problem hook and clear code demo.", state

    records = []
    for m in reels:
        ins = _fetch_media_insights(host, m["id"])
        if not ins:
            continue
        cap_lines = (m.get("caption") or "").strip().splitlines()
        cap_line = cap_lines[0][:70] if cap_lines else ""
        views = ins.get("views", 0)
        reach = ins.get("reach", 0)
        raw_watch = ins.get("ig_reels_avg_watch_time")
        avg_watch_s = (
            round(raw_watch / 1000.0, 1)
            if isinstance(raw_watch, (int, float)) and raw_watch > 180
            else raw_watch
        )
        records.append({
            "id": m["id"],
            "timestamp": m.get("timestamp", ""),
            "title_hint": cap_line,
            "views": views,
            "reach": reach,
            "replay_ratio": round(views / reach, 2) if reach else 0,
            "likes": ins.get("likes", 0),
            "comments": ins.get("comments", 0),
            "saved": ins.get("saved", 0),
            "shares": ins.get("shares", 0),
            "interactions": ins.get("total_interactions", 0),
            "avg_watch_sec": avg_watch_s,
            "skip_rate_3s": ins.get("reels_skip_rate"),
        })

    if not records:
        return "Analytics returned empty (data may still be settling). Keep a sharp 3s hook and punchy dialogue.", state

    records.sort(key=lambda r: r.get("timestamp", ""), reverse=True)
    latest = records[0]
    avg_views = sum(r["views"] for r in records) / len(records)
    save_rate = (latest["saved"] / latest["views"] * 100) if latest["views"] else 0
    share_rate = (latest["shares"] / latest["views"] * 100) if latest["views"] else 0

    advice = []
    skip_val = latest.get("skip_rate_3s")
    if isinstance(skip_val, (int, float)) and skip_val >= 45:
        advice.append("3s skip rate is HIGH -> open with an urgent relatable bug/mistake hook in under 2 seconds and zero preamble!")
    if isinstance(latest.get("avg_watch_sec"), (int, float)) and latest["avg_watch_sec"] < 9:
        advice.append("Avg watch time is LOW -> tighten each dialogue turn to 10-15 words with faster visual switches (ui/code/none).")
    if save_rate >= 2.0:
        advice.append("High SAVES -> viewers love bookmarkable cheat-sheets; include a crystal-clear code snippet + crisp summary card!")
    elif share_rate < 0.8 and latest["views"] >= 50:
        advice.append("Low SHARES -> include a relatable beginner mistake comparison and end with a quick 'share to your coding friend' line.")
    if latest["views"] < avg_views * 0.7 and avg_views > 0:
        advice.append("Yesterday underperformed your recent average -> use a bolder curiosity-gap banner title and stronger Day N+1 cliffhanger.")
    if not advice:
        advice.append("Performance is steady -> double down on relatable problem-first Tamil student doubts and fast teacher payoffs.")

    print(
        f"Latest Reel Analytics ({latest['id']}): views={latest['views']}, reach={latest['reach']}, "
        f"saved={latest['saved']}, shares={latest['shares']}, watch={latest['avg_watch_sec']}s, skip={skip_val}"
    )

    summary = (
        f"PREVIOUS REEL PERFORMANCE (use this to adapt today's hook, pacing, and overlay style):\n"
        f"- Yesterday/Latest Reel: \"{latest['title_hint']}\" | views={latest['views']}, reach={latest['reach']}, "
        f"replay_ratio={latest['replay_ratio']}x, likes={latest['likes']}, comments={latest['comments']}, "
        f"saved={latest['saved']} ({save_rate:.1f}%), shares={latest['shares']} ({share_rate:.1f}%), "
        f"avg_watch_sec={latest['avg_watch_sec']}, skip_rate_3s={skip_val}\n"
        f"- Recent {len(records)}-Reel Avg Views: {avg_views:.0f}\n"
        f"- Content Direction for Today: {' '.join(advice)}\n"
    )

    history_log = state.get("analytics_log", [])
    history_log.append({
        "checked_at": time.strftime("%Y-%m-%d %H:%M UTC"),
        "latest": latest,
        "avg_views": round(avg_views, 1),
    })
    state["analytics_log"] = history_log[-30:]
    return summary, state


def discover_gemini_models():
    text_preferred = [
        "gemini-3-flash-preview",
        "gemini-3.8-flash",
        "gemini-3.5-flash-lite",
        "gemini-3.6-flash",
        "gemini-flash-latest",
    ]
    image_preferred = [
        "gemini-3.1-flash-image",
        "gemini-3.1-flash-lite-image",
        "gemini-3-pro-image",
    ]
    text_found, image_found = [], []
    skip_text = (
        "image", "audio", "tts", "live", "embedding",
        "robotics", "computer-use", "customtools", "thinking", "2.0", "1.5", "2.5"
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
                low = name.lower()
                if "generateContent" in methods:
                    if "image" in low and "2.0" not in low:
                        image_found.append(name)
                    elif "flash" in low and not any(w in low for w in skip_text):
                        text_found.append(name)
    except Exception as e:
        print("Model discovery warning:", e)

    def sort_models(found, pref):
        if not found:
            return pref
        out = [m for m in pref if m in found]
        out += [m for m in found if m not in out and "preview" not in m.lower()]
        out += [m for m in found if m not in out]
        return out

    return sort_models(text_found, text_preferred), sort_models(image_found, image_preferred)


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


def call_gemini_json(prompt, text_models):
    errors = []
    for model in text_models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI_API_KEY}"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json"},
        }
        try:
            print(f"Trying Gemini text model: {model} ...")
            res = requests.post(url, json=payload, timeout=45)
            if res.status_code == 200:
                print("Used Gemini text model:", model)
                raw = res.json()["candidates"][0]["content"]["parts"][0]["text"]
                return parse_json_response(raw)
            err = f"{model}: HTTP {res.status_code} {res.text[:160]}"
        except Exception as e:
            err = f"{model}: {type(e).__name__}: {e}"
        print("Skipped ->", err)
        errors.append(err)
    raise RuntimeError("Gemini text failed: " + " | ".join(errors))


def generate_dialogue_script(
    day_num, topic, next_topic, completed, text_models, analytics_context="", length_hint=""
):
    extra_rule = f"\nIMPORTANT LENGTH ADJUSTMENT: {length_hint}\n" if length_hint else ""
    analytics_block = f"\n{analytics_context}\n" if analytics_context else ""
    prompt = f"""
You are writing a viral 55-60 second Tamil coding Reel in a crisp 8-turn 2-character classroom dialogue format:
- "student": A curious, funny college guy who calls the teacher "சார்" (Sir), gets confused by coding bugs, and reacts naturally ("சார், ஒரே கன்ஃப்யூஷனா இருக்கு!", "ஓ அப்படியா சார்?", "செம சார்!").
- "teacher": A cool, chill Cat Developer mentor ("Sir") who explains practically in super casual Chennai/Tamil Nadu spoken Tamil ("அட சிம்பிள் டா!", "ஃபர்ஸ்ட் இதப் பாரு", "வேல்யூ மாறிக்கிட்டே இருந்தா இதப் போடு", "அவ்வளவுதான் மேட்டர்!").

EXACT EPISODE INFO:
- TODAY IS STRICTLY: DAY {day_num:02d} — {topic}
- TOMORROW IS STRICTLY: DAY {day_num + 1:02d} — {next_topic}
- NEVER mention any other day number!
Already covered: {completed[-8:]}
{analytics_block}{extra_rule}
STRICT SPOKEN TAMIL RULES (CRITICAL FOR NATURAL VOICE):
- Write 100% REAL COLLOQUIAL SPOKEN TAMIL (பேச்சுத் தமிழ்) like Tamil tech YouTubers talk!
- STRICTLY FORBIDDEN bookish/textbook words: NEVER write "மதிப்பு", "மாறுகின்ற", "மாறவே கூடாத", "பயன்படுத்தவும்", "இதை ஞாபகம் வச்சுக்கோங்க".
- INSTEAD write natural everyday spoken words: "வேல்யூ", "சேஞ்ச் ஆகுற", "மாத்தவே கூடாதுன்னா", "யூஸ் பண்ணு", "இத மட்டும் மைண்ட்ல வச்சுக்கோ டா".
- Keep English tech terms in clean English script (JavaScript, let, const, Array, React, API, Bug, Error, UI, Code) so Gemini 3.8 TTS pronounces code-mixed Tanglish naturally!
- Start IMMEDIATELY on Turn 1 with the student's urgent hook ("சார், ...") — ZERO boring greeting!
- Write EXACTLY 8 alternating turns (4 student + 4 teacher, ~14-18 words per turn). Total words across ALL 8 turns MUST be 115 to 132 words.
- Plain spoken sentences ONLY inside "text" (NO emojis, NO hashtags, NO code symbols like {{ }} ; < >).

VISUAL OVERLAYS:
- "overlay_type": "code" (3-5 clean lines in "code_snippet"), "ui" (2-3 short lines in "ui_lines"), "summary" (ONLY on Turn 7 recap, 3 arrow bullets in "ui_lines"), or "none" on quick reaction turns.
- "banner_top" & "banner_sub": Use on Turn 1 (hook + "DAY {day_num:02d} — <TOPIC>"), 2 key takeaway turns, and Turn 8 ("DAY {day_num + 1:02d}: <NEXT TOPIC> 👀" + "FOLLOW FOR DAILY TAMIL CODING"). Leave "" on other turns.
- "ding": true on 4 key reveal/code/recap turns.

Return ONLY valid JSON:
{{
  "title": "Short English Topic Title (3-5 words)",
  "caption": "Engaging Tamil + English Instagram caption mentioning Day {day_num:02d}, 3 short bullet takeaways, CTA to follow for Day {day_num + 1:02d}, and 10 Tamil coding hashtags",
  "turns": [
    {{
      "speaker": "student | teacher",
      "shot": "wide | teacher | student",
      "text": "Natural spoken Tamil line (14-18 words, NO bookish Tamil, NO emojis/symbols)",
      "overlay_type": "none | code | ui | summary",
      "overlay_title": "Optional filename e.g. day_{day_num:02d}.js or Output",
      "code_snippet": "Only if overlay_type=='code': 3-5 clean lines of code",
      "ui_lines": ["Only if overlay_type is 'ui' or 'summary': 2-3 short lines"],
      "banner_top": "Optional short bold hook/takeaway bar",
      "banner_sub": "Optional second bar",
      "ding": true
    }}
  ]
}}
"""
    data = call_gemini_json(prompt, text_models)
    turns = data.get("turns", [])
    if len(turns) < 5:
        raise RuntimeError(f"Script returned too few dialogue turns: {len(turns)}")
    data["turns"] = turns[:8]

    short_topic = topic.split("-")[0].strip().upper()[:28]
    short_next = next_topic.split("-")[0].strip().upper()[:28]
    data["turns"][0]["banner_sub"] = f"DAY {day_num:02d} — {short_topic}"
    data["turns"][-1]["banner_top"] = f"DAY {day_num + 1:02d}: {short_next} 👀"
    if not data["turns"][-1].get("banner_sub"):
        data["turns"][-1]["banner_sub"] = "FOLLOW FOR DAILY TAMIL CODING"
    return data


# ================= 3D CLASSROOM VIDEO & IMAGE PIPELINE =================

def fit_vertical(img, w=1080, h=1920):
    img = img.convert("RGB")
    iw, ih = img.size
    scale = max(w / iw, h / ih)
    nw, nh = int(round(iw * scale)), int(round(ih * scale))
    img = img.resize((nw, nh), Image.LANCZOS)
    left = (nw - w) // 2
    top = (nh - h) // 2
    return img.crop((left, top, left + w, top + h))


def crop_focus_from_wide(wide_img, focus="teacher"):
    w, h = wide_img.size
    cw, ch = int(w * 0.62), int(h * 0.62)
    left = int(w * 0.02) if focus == "teacher" else int(w * 0.36)
    top = int(h * 0.25)
    cropped = wide_img.crop((left, top, left + cw, top + ch))
    return cropped.resize((w, h), Image.LANCZOS)


def find_repo_video_asset(key):
    """If user uploads vid_wide.mp4 / vid_teacher.mp4 / vid_student.mp4, use them directly!"""
    for ext in ("mp4", "mov", "webm"):
        for folder in ("", "assets/"):
            path = f"{folder}vid_{key}.{ext}"
            if os.path.exists(path) and os.path.getsize(path) > 50000:
                print(f"  Using your 3D animated classroom video clip: {path}")
                return path
    return None


def load_custom_repo_asset(key):
    for ext in ("png", "jpg", "jpeg", "webp"):
        for folder in ("", "assets/"):
            path = f"{folder}bg_{key}.{ext}"
            if os.path.exists(path):
                print(f"  Using your custom classroom image: {path}")
                return fit_vertical(Image.open(path))
    return None


def try_gemini_image(full_prompt, image_models):
    for model in image_models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI_API_KEY}"
        for cfg in [
            {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": "9:16"}},
            {"responseModalities": ["IMAGE", "TEXT"]},
        ]:
            try:
                res = requests.post(
                    url,
                    json={"contents": [{"parts": [{"text": full_prompt}]}], "generationConfig": cfg},
                    timeout=50,
                )
                if res.status_code == 200:
                    parts = res.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
                    for p in parts:
                        inline = p.get("inlineData") or p.get("inline_data")
                        if inline and inline.get("data"):
                            raw = base64.b64decode(inline["data"])
                            img = Image.open(io.BytesIO(raw))
                            if img.size[0] >= 256 and img.size[1] >= 256:
                                print(f"  Generated 3D classroom shot via Gemini ({model})")
                                return fit_vertical(img)
                elif res.status_code in (429, 403):
                    break
            except Exception as e:
                print(f"  Gemini image warning ({model}):", e)
                break
    return None


def try_pollinations_image(full_prompt, seed):
    encoded = quote(full_prompt, safe="")
    urls = [
        f"https://image.pollinations.ai/prompt/{encoded}?width=768&height=1440&model=flux&nologo=true&seed={seed}",
        f"https://image.pollinations.ai/prompt/{encoded}?width=768&height=1440&model=turbo&nologo=true&seed={seed + 19}",
    ]
    for url in urls:
        for attempt in range(2):
            try:
                res = requests.get(url, timeout=65, headers={"User-Agent": "Mozilla/5.0"})
                ctype = res.headers.get("Content-Type", "")
                if res.status_code == 200 and "image" in ctype and len(res.content) > 15000:
                    img = Image.open(io.BytesIO(res.content))
                    if img.size[0] >= 300:
                        iw, ih = img.size
                        img = img.crop((0, 0, iw, int(ih * 0.92)))
                        print("  Generated 3D classroom shot via Pollinations (watermark-free)")
                        return fit_vertical(img)
                print(f"  Pollinations status={res.status_code} (retrying...)")
            except Exception as e:
                print("  Pollinations warning:", e)
            time.sleep(8)
    return None


def make_warm_classroom_fallback():
    w, h = 1080, 1920
    img = Image.new("RGB", (w, h), (235, 224, 206))
    draw = ImageDraw.Draw(img, "RGBA")
    for y in range(0, h, 4):
        t = y / h
        r = int(238 * (1 - t) + 198 * t)
        g = int(226 * (1 - t) + 178 * t)
        b = int(206 * (1 - t) + 150 * t)
        draw.rectangle([0, y, w, y + 4], fill=(r, g, b, 255))
    draw.rounded_rectangle([70, 320, 1010, 960], radius=24, fill=(92, 62, 38, 255))
    draw.rounded_rectangle([94, 344, 986, 936], radius=14, fill=(32, 54, 44, 255))
    draw.polygon([(0, 1460), (1080, 1380), (1080, 1920), (0, 1920)], fill=(154, 114, 76, 255))
    return img


def animate_image_via_fal(image_path, motion_prompt, out_mp4):
    """Animates your exact classroom frame into real 3D moving video via fal.ai Image-to-Video."""
    if not FAL_KEY:
        return None
    with open(image_path, "rb") as f:
        b64_img = base64.b64encode(f.read()).decode("ascii")
    data_uri = f"data:image/png;base64,{b64_img}"

    headers = {
        "Authorization": f"Key {FAL_KEY}",
        "Content-Type": "application/json",
    }

    for model_id in FAL_VIDEO_MODELS:
        submit_url = f"https://queue.fal.run/{model_id}"
        payload = {
            "prompt": motion_prompt,
            "image_url": data_uri,
            "duration": FAL_CLIP_DURATION,
            "resolution": "720p",
            "aspect_ratio": "9:16",
            "generate_audio": False,
        }
        try:
            print(f"  Submitting 3D animation job to fal.ai ({model_id})...")
            sub_res = requests.post(submit_url, headers=headers, json=payload, timeout=45)
            if sub_res.status_code not in (200, 201, 202):
                err_low = sub_res.text.lower()
                print(f"  fal.ai submit HTTP {sub_res.status_code}: {sub_res.text[:220]}")
                if (
                    sub_res.status_code == 401
                    or (sub_res.status_code == 403 and ("exhausted balance" in err_low or "locked" in err_low))
                ):
                    print("  fal.ai auth/balance locked -> skipping remaining animation calls.")
                    return "LOCKED"
                continue

            sub_data = sub_res.json()
            status_url = sub_data.get("status_url")
            response_url = sub_data.get("response_url")
            if not status_url or not response_url:
                req_id = sub_data.get("request_id")
                if not req_id:
                    print(f"  fal.ai missing request_id/urls: {str(sub_data)[:200]}")
                    continue
                status_url = f"https://queue.fal.run/{model_id}/requests/{req_id}/status"
                response_url = f"https://queue.fal.run/{model_id}/requests/{req_id}"

            for _ in range(45):  # Poll up to ~3.5 minutes
                time.sleep(5)
                st_res = requests.get(status_url, headers=headers, timeout=25)
                if st_res.status_code == 200:
                    st = st_res.json().get("status", "")
                    if st == "COMPLETED":
                        fin_res = requests.get(response_url, headers=headers, timeout=30)
                        if fin_res.status_code != 200:
                            print(f"  fal.ai result HTTP {fin_res.status_code}: {fin_res.text[:200]}")
                            break
                        fin_data = fin_res.json()
                        vid_obj = fin_data.get("video") or fin_data.get("payload", {}).get("video") or {}
                        vid_url = vid_obj.get("url")
                        if vid_url:
                            v_res = requests.get(vid_url, timeout=60)
                            if v_res.status_code == 200 and len(v_res.content) > 50000:
                                with open(out_mp4, "wb") as vf:
                                    vf.write(v_res.content)
                                print(f"  3D animated video clip ready via fal.ai -> {out_mp4}")
                                return out_mp4
                        print("  fal.ai completed without usable video URL.")
                        break
                    elif st in ("FAILED", "CANCELLED"):
                        print(f"  fal.ai job status={st}: {st_res.text[:200]}")
                        break
        except Exception as e:
            print(f"  fal.ai exception ({model_id}):", e)
    return None


def generate_classroom_media(image_models):
    """Returns dict mapping 'wide'/'teacher'/'student' -> .mp4 video path (preferred) or .png image path."""
    media = {}

    # 1. Check pre-uploaded 3D animated video clips first (vid_wide.mp4, vid_teacher.mp4, vid_student.mp4)
    for key in ("wide", "teacher", "student"):
        vid_path = find_repo_video_asset(key)
        if vid_path:
            media[key] = vid_path
    if len(media) == 3:
        if require_real_video():
            for key in ("wide", "teacher", "student"):
                validate_video(media[key])
            print("Strict real-video validation passed for all three local classroom clips.")
        return media

    # 2. Prepare base classroom still frames (bg_wide.png -> focus crops)
    shots = {}
    for key in ("wide", "teacher", "student"):
        custom = load_custom_repo_asset(key)
        if custom is not None:
            shots[key] = custom

    if "wide" in shots and len(shots) < 3:
        if "teacher" not in shots:
            shots["teacher"] = crop_focus_from_wide(shots["wide"], focus="teacher")
        if "student" not in shots:
            shots["student"] = crop_focus_from_wide(shots["wide"], focus="student")

    use_gemini = bool(image_models)
    base_seed = int(time.time())
    for idx, key in enumerate(["wide", "teacher", "student"]):
        if key in shots or key in media:
            continue
        print(f"Generating 3D classroom angle '{key}' ({idx + 1}/3)...")
        img = None
        if use_gemini:
            img = try_gemini_image(SHOT_PROMPTS[key], image_models)
            if img is None:
                use_gemini = False
        if img is None:
            if idx > 0:
                time.sleep(8)
            img = try_pollinations_image(SHOT_PROMPTS[key], seed=base_seed + idx * 53)
        if img is not None:
            shots[key] = img

    base_wide = shots.get("wide") or (next(iter(shots.values())) if shots else make_warm_classroom_fallback())
    if "wide" not in shots and "wide" not in media:
        shots["wide"] = base_wide
    if "teacher" not in shots and "teacher" not in media:
        shots["teacher"] = crop_focus_from_wide(base_wide, focus="teacher")
    if "student" not in shots and "student" not in media:
        shots["student"] = crop_focus_from_wide(base_wide, focus="student")

    png_paths = {}
    for key, img in shots.items():
        p = f"classroom_{key}.png"
        img.save(p, "PNG")
        png_paths[key] = p

    # 3. If FAL_KEY is set, animate the base frames into real moving 3D video clips!
    if FAL_KEY:
        print("FAL_KEY detected -> generating real 3D animated classroom clips...")
        for key in ("wide", "teacher", "student"):
            if key in media:
                continue
            anim_mp4 = animate_image_via_fal(png_paths[key], VIDEO_MOTION_PROMPTS[key], f"classroom_{key}.mp4")
            if anim_mp4 == "LOCKED":
                break
            if anim_mp4:
                media[key] = anim_mp4

    for key in ("wide", "teacher", "student"):
        if key not in media:
            if require_real_video():
                raise RuntimeError(
                    f"Real video required, but no animated clip was produced for '{key}'. "
                    "Add vid_<angle>.mp4 or configure a working FAL_KEY. "
                    "Static-image fallback is disabled in strict mode."
                )
            media[key] = png_paths[key]

    if require_real_video():
        for key in ("wide", "teacher", "student"):
            validate_video(media[key])
        print("Strict real-video validation passed for all three classroom angles.")

    return media


# ================= GOOGLE AI STUDIO (GEMINI 3.8 TTS) NATURAL TAMIL VOICE =================

def get_duration(path):
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", path],
        text=True,
    ).strip()
    return float(out)


def parse_timestamp(ts):
    ts = ts.strip().replace(",", ".")
    parts = ts.split(":")
    if len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    if len(parts) == 2:
        return int(parts[0]) * 60 + float(parts[1])
    return float(parts[0])


def chunk_text_to_pills(text, start_t, end_t, max_words=5):
    words = [w for w in text.strip().split() if w]
    if not words:
        return []
    groups = [" ".join(words[k : k + max_words]) for k in range(0, len(words), max_words)]
    weights = [max(3, len(g)) for g in groups]
    total_w = sum(weights)
    span = max(0.2, end_t - start_t)
    pills = []
    cur = start_t
    for g, wt in zip(groups, weights):
        dur = span * (wt / total_w)
        pills.append((cur, min(end_t, cur + dur), g))
        cur += dur
    return pills


def parse_subtitles(sub_path, fallback_text, total_dur):
    pills = []
    if os.path.exists(sub_path) and os.path.getsize(sub_path) > 10:
        with open(sub_path, "r", encoding="utf-8", errors="ignore") as f:
            content = f.read()
        for blk in re.split(r"\n\s*\n", content.strip()):
            lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
            ts_idx = next((idx for idx, ln in enumerate(lines) if "-->" in ln), None)
            if ts_idx is None:
                continue
            m = re.match(r"([\d:,.]+)\s*-->\s*([\d:,.]+)", lines[ts_idx])
            if not m:
                continue
            s_t, e_t = parse_timestamp(m.group(1)), parse_timestamp(m.group(2))
            txt = re.sub(r"<[^>]+>", "", " ".join(lines[ts_idx + 1 :])).strip()
            if txt and e_t > s_t:
                pills.extend(chunk_text_to_pills(txt, s_t, e_t, max_words=5))
    if not pills:
        pills = chunk_text_to_pills(fallback_text, 0.04, max(0.3, total_dur - 0.04), max_words=5)
    return pills


def convert_audio_bytes_to_wav(raw_bytes, mime_type, out_wav):
    tmp_path = out_wav + ".raw"
    with open(tmp_path, "wb") as f:
        f.write(raw_bytes)
    if raw_bytes[:4] == b"RIFF":
        cmd = [
            "ffmpeg", "-y", "-i", tmp_path,
            "-af", "apad=pad_dur=0.14",
            "-ar", "44100", "-ac", "2", out_wav,
        ]
    else:
        rate_match = re.search(r"rate=(\d+)", mime_type or "")
        sr = rate_match.group(1) if rate_match else "24000"
        cmd = [
            "ffmpeg", "-y", "-f", "s16le", "-ar", sr, "-ac", "1", "-i", tmp_path,
            "-af", "apad=pad_dur=0.14",
            "-ar", "44100", "-ac", "2", out_wav,
        ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def build_tts_payload(text, style_desc, voice_name, part_mode, voice_mode):
    if part_mode == "snake":
        part_obj = {"text": text, "speech_metadata": {"style": style_desc}}
    elif part_mode == "camel":
        part_obj = {"text": text, "speechMetadata": {"style": style_desc}}
    else:
        part_obj = {"text": text}

    if voice_mode == "prebuilt":
        voice_cfg = {"prebuiltVoiceConfig": {"voiceName": voice_name}}
    else:
        voice_cfg = {"voice": voice_name}

    return {
        "contents": [{"role": "user", "parts": [part_obj]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": voice_cfg},
        },
    }


def _extract_retry_delay(err_text, default_wait):
    m = re.search(r'"retryDelay"\s*:\s*"(\d+(?:\.\d+)?)s?"', err_text)
    if not m:
        m = re.search(r"retry\s+in\s+(\d+(?:\.\d+)?)s", err_text, re.IGNORECASE)
    if m:
        return min(75, max(default_wait, int(float(m.group(1))) + 3))
    return default_wait


def synth_gemini_tts_turn(text, speaker_role, out_wav):
    is_student = speaker_role == "student"
    voice_name = STUDENT_GEMINI_VOICE if is_student else TEACHER_GEMINI_VOICE
    style_desc = STUDENT_STYLE if is_student else TEACHER_STYLE

    variants = [
        ("snake", "voice"),
        ("snake", "prebuilt"),
        ("camel", "prebuilt"),
        ("bare", "prebuilt"),
        ("bare", "voice"),
    ]
    if WORKING_TTS_CONFIG["mode"] is not None:
        variants = [WORKING_TTS_CONFIG["mode"]] + [
            v for v in variants if v != WORKING_TTS_CONFIG["mode"]
        ]

    waited_this_turn = False
    for model in GEMINI_TTS_MODELS:
        if model in DISABLED_TTS_MODELS:
            continue
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI_API_KEY}"
        # First model gets full RPM cooldown waits; fallback model runs right after without double waiting
        wait_schedule = [25, 45, 0] if not waited_this_turn else [0]
        for part_mode, voice_mode in variants:
            payload = build_tts_payload(text, style_desc, voice_name, part_mode, voice_mode)
            switch_model = False
            for wait_s in wait_schedule:
                try:
                    res = requests.post(url, json=payload, timeout=60)
                    if res.status_code == 200:
                        parts = res.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
                        for p in parts:
                            inline = p.get("inlineData") or p.get("inline_data")
                            if inline and inline.get("data"):
                                raw = base64.b64decode(inline["data"])
                                mime = inline.get("mimeType") or inline.get("mime_type") or "audio/wav"
                                convert_audio_bytes_to_wav(raw, mime, out_wav)
                                dur = get_duration(out_wav)
                                pills = chunk_text_to_pills(text, 0.04, max(0.3, dur - 0.14), max_words=5)
                                WORKING_TTS_CONFIG["mode"] = (part_mode, voice_mode)
                                print(f"  Gemini TTS {model} [{voice_name}] OK -> {dur:.2f}s")
                                return dur, pills
                        print(f"  Gemini TTS {model}: 200 OK but no audio bytes found")
                        break
                    elif res.status_code == 429:
                        actual_wait = _extract_retry_delay(res.text, wait_s) if wait_s > 0 else 0
                        print(f"  Gemini TTS {model} HTTP 429 (wait={actual_wait}s): {res.text[:180]}")
                        if actual_wait > 0:
                            waited_this_turn = True
                            time.sleep(actual_wait)
                            continue
                        switch_model = True
                        break
                    elif res.status_code == 404:
                        print(f"  Gemini TTS {model} HTTP 404 (not available, disabling for this run)")
                        DISABLED_TTS_MODELS.add(model)
                        switch_model = True
                        break
                    elif res.status_code == 400:
                        print(f"  Gemini TTS {model} HTTP 400 ({part_mode}/{voice_mode}): {res.text[:160]}")
                        break
                    else:
                        print(f"  Gemini TTS {model} HTTP {res.status_code}: {res.text[:160]}")
                        switch_model = True
                        break
                except Exception as e:
                    print(f"  Gemini TTS exception ({model}):", e)
                    break
            if switch_model:
                break
    return None, None


def synth_edge_turn(text, speaker_role, out_wav, sub_path):
    is_student = speaker_role == "student"
    rate = "+10%" if is_student else "+5%"
    pitch = "+14Hz" if is_student else "-3Hz"
    tmp_mp3 = out_wav + ".mp3"
    subprocess.run(
        [
            "edge-tts",
            "--voice", EDGE_FALLBACK_VOICE,
            f"--rate={rate}",
            f"--pitch={pitch}",
            "--text", text,
            "--write-media", tmp_mp3,
            "--write-subtitles", sub_path,
        ],
        check=True,
    )
    subprocess.run(
        ["ffmpeg", "-y", "-i", tmp_mp3, "-af", "apad=pad_dur=0.13", "-ar", "44100", "-ac", "2", out_wav],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    dur = get_duration(out_wav)
    pills = parse_subtitles(sub_path, text, max(0.3, dur - 0.13))
    return dur, pills


def generate_dialogue_voices(turns):
    items = []
    print(f"Using Google AI Studio Speech ({GEMINI_TTS_MODELS[0]}: {TEACHER_GEMINI_VOICE} & {STUDENT_GEMINI_VOICE})")

    for i, turn in enumerate(turns):
        if i > 0:
            time.sleep(TTS_TURN_GAP_SEC)
        role = "student" if turn.get("speaker") == "student" else "teacher"
        text = re.sub(r"\s+", " ", turn.get("text", "")).strip()
        out_wav = f"turn_audio_{i}.wav"
        sub_path = f"turn_sub_{i}.srt"

        dur, pills = synth_gemini_tts_turn(text, role, out_wav)
        if dur is None:
            if require_gemini_tts():
                raise RuntimeError(
                    f"REQUIRE_GEMINI_TTS=true, but all Gemini TTS models failed on turn {i + 1}. "
                    "Refusing robotic Edge-TTS fallback."
                )
            print(f"  WARNING: All Gemini TTS models exhausted on turn {i + 1}, using Edge-TTS fallback.")
            dur, pills = synth_edge_turn(text, role, out_wav, sub_path)
        items.append({"wav": out_wav, "dur": dur, "pills": pills, "speaker": role})
    return items


def gently_lock_duration(voice_items):
    total = sum(v["dur"] for v in voice_items)
    print(f"Raw dialogue duration: {total:.2f}s")
    if TARGET_MIN_SEC <= total <= TARGET_MAX_SEC:
        return voice_items

    tempo = max(0.88, min(1.14, total / 57.5))
    if abs(tempo - 1.0) < 0.015:
        return voice_items

    print(f"Applying gentle natural tempo lock ({tempo:.3f}x) to hit 55-60s...")
    for i, item in enumerate(voice_items):
        adj = f"turn_audio_adj_{i}.wav"
        subprocess.run(
            ["ffmpeg", "-y", "-i", item["wav"], "-af", f"atempo={tempo:.4f}", "-ar", "44100", "-ac", "2", adj],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        new_dur = get_duration(adj)
        item["wav"] = adj
        item["dur"] = new_dur
        item["pills"] = [(s / tempo, min(new_dur, e / tempo), txt) for (s, e, txt) in item["pills"]]
    print(f"Locked dialogue duration: {sum(v['dur'] for v in voice_items):.2f}s")
    return voice_items


# ================= CLEAN HOLOGRAMS, FIXED SYNTAX HIGHLIGHT & TAMIL SUBS =================

BASE_CSS = """
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@600;700&family=Noto+Sans+Tamil:wght@700;800&family=Outfit:wght@700;800;900&display=swap');
* { box-sizing: border-box; margin: 0; padding: 0; }
html, body {
  width: 1080px;
  height: 1920px;
  background: transparent;
  overflow: hidden;
  font-family: 'Noto Sans Tamil', 'Outfit', 'Lohit Tamil', sans-serif;
}
.wm {
  position: absolute;
  right: 44px;
  top: 72px;
  color: rgba(255, 255, 255, 0.78);
  font-family: 'Outfit', sans-serif;
  font-size: 24px;
  font-weight: 800;
  letter-spacing: 1px;
  text-shadow: 0 2px 10px rgba(0, 0, 0, 0.8);
}
.holo-wrap {
  position: absolute;
  left: 56px;
  right: 56px;
  top: 148px;
}
.vscode-holo {
  background: rgba(18, 22, 31, 0.92);
  border: 2px solid rgba(255, 255, 255, 0.22);
  border-radius: 26px;
  overflow: hidden;
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.55);
}
.vscode-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px 24px;
  background: rgba(30, 36, 48, 0.96);
  border-bottom: 1px solid rgba(255, 255, 255, 0.12);
}
.dots { display: flex; gap: 11px; }
.dot { width: 16px; height: 16px; border-radius: 50%; }
.dot.r { background: #ff5f56; }
.dot.y { background: #ffbd2e; }
.dot.g { background: #27c93f; }
.fname {
  color: #cbd5e1;
  font-family: 'JetBrains Mono', monospace;
  font-size: 24px;
  font-weight: 700;
}
.code-body {
  padding: 28px 32px;
  font-family: 'JetBrains Mono', monospace;
  font-size: 31px;
  font-weight: 600;
  line-height: 1.55;
  color: #f1f5f9;
  white-space: pre-wrap;
  word-break: break-word;
}
.kw { color: #c084fc; }
.str { color: #4ade80; }
.num { color: #fb923c; }
.fn { color: #38bdf8; }
.cmt { color: #94a3b8; font-style: italic; }
.ui-holo {
  background: rgba(255, 255, 255, 0.95);
  border: 2px solid rgba(255, 255, 255, 0.95);
  border-radius: 28px;
  padding: 28px 34px;
  box-shadow: 0 24px 55px rgba(0, 0, 0, 0.35);
  color: #0f172a;
}
.ui-head {
  font-family: 'Outfit', sans-serif;
  font-size: 28px;
  font-weight: 900;
  color: #16a34a;
  text-transform: uppercase;
  letter-spacing: 1px;
  margin-bottom: 14px;
  border-bottom: 2px solid #e2e8f0;
  padding-bottom: 12px;
}
.ui-line {
  font-size: 33px;
  font-weight: 800;
  color: #1e293b;
  line-height: 1.45;
  margin-top: 8px;
}
.summary-holo {
  background: rgba(12, 16, 24, 0.88);
  border: 2px solid rgba(255, 255, 255, 0.25);
  border-radius: 28px;
  padding: 30px 36px;
  box-shadow: 0 24px 55px rgba(0, 0, 0, 0.55);
  color: #ffffff;
}
.summary-head {
  font-family: 'Outfit', sans-serif;
  font-size: 40px;
  font-weight: 900;
  color: #fde047;
  margin-bottom: 16px;
}
.summary-line {
  font-size: 33px;
  font-weight: 700;
  color: #f8fafc;
  line-height: 1.5;
  margin-top: 8px;
}
.banner-area {
  position: absolute;
  left: 52px;
  right: 52px;
  bottom: 405px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 14px;
}
.bar-main {
  background: rgba(0, 0, 0, 0.88);
  color: #ffffff;
  font-family: 'Outfit', 'Noto Sans Tamil', sans-serif;
  font-size: 46px;
  font-weight: 900;
  padding: 14px 30px;
  border-radius: 14px;
  text-align: center;
  letter-spacing: 0.6px;
  box-shadow: 0 10px 28px rgba(0, 0, 0, 0.55);
}
.bar-sub {
  background: rgba(0, 0, 0, 0.82);
  color: #f8fafc;
  font-family: 'Outfit', 'Noto Sans Tamil', sans-serif;
  font-size: 34px;
  font-weight: 800;
  padding: 10px 26px;
  border-radius: 12px;
  text-align: center;
  box-shadow: 0 8px 22px rgba(0, 0, 0, 0.45);
}
.sub-wrap {
  position: absolute;
  left: 54px;
  right: 54px;
  bottom: 245px;
  display: flex;
  justify-content: center;
}
.sub-box {
  display: inline-flex;
  align-items: center;
  gap: 14px;
  background: rgba(10, 12, 18, 0.82);
  border-radius: 22px;
  padding: 16px 30px;
  color: #ffffff;
  font-size: 42px;
  font-weight: 800;
  line-height: 1.38;
  text-align: center;
  max-width: 960px;
  box-shadow: 0 12px 32px rgba(0, 0, 0, 0.55);
  text-shadow: 0 2px 6px rgba(0, 0, 0, 0.85);
}
.sp-tag {
  font-family: 'Outfit', sans-serif;
  font-size: 22px;
  font-weight: 900;
  padding: 6px 14px;
  border-radius: 10px;
  flex-shrink: 0;
  letter-spacing: 0.8px;
}
.sp-sir { background: #facc15; color: #0b1120; }
.sp-stu { background: #38bdf8; color: #0b1120; }
.hi { color: #fde047; }
.bottom-scrim {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  height: 520px;
  background: linear-gradient(
    to top,
    rgba(8, 10, 16, 0.88) 0%,
    rgba(8, 10, 16, 0.42) 55%,
    rgba(8, 10, 16, 0.0) 100%
  );
  pointer-events: none;
}
"""


def highlight_code_html(code_text):
    src = code_text.strip()
    token_re = re.compile(
        r'(//[^\n]*)'
        r'|("(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|`(?:\\.|[^`\\])*`)'
        r'|\b(const|let|var|function|return|async|await|if|else|for|while|import|export|from|try|catch|new|class|true|false|null|undefined)\b'
        r'|\b(console|log|fetch|map|filter|reduce|useState|useEffect|Promise|document|querySelector|JSON|parse|stringify)\b'
        r'|\b(\d+(?:\.\d+)?)\b'
    )
    out = []
    last = 0
    for m in token_re.finditer(src):
        out.append(html.escape(src[last : m.start()]))
        tok = html.escape(m.group(0))
        if m.group(1):
            out.append(f'<span class="cmt">{tok}</span>')
        elif m.group(2):
            out.append(f'<span class="str">{tok}</span>')
        elif m.group(3):
            out.append(f'<span class="kw">{tok}</span>')
        elif m.group(4):
            out.append(f'<span class="fn">{tok}</span>')
        else:
            out.append(f'<span class="num">{tok}</span>')
        last = m.end()
    out.append(html.escape(src[last:]))
    return "".join(out)


def build_turn_card_html(day_num, turn):
    otype = turn.get("overlay_type", "none")
    otitle = html.escape(turn.get("overlay_title") or f"day_{day_num:02d}.js")
    code = (turn.get("code_snippet") or "").strip()
    ui_lines = turn.get("ui_lines") or []
    b_top = html.escape((turn.get("banner_top") or "").strip())
    b_sub = html.escape((turn.get("banner_sub") or "").strip())

    holo_html = ""
    if otype == "code" and code:
        holo_html = f"""
        <div class="holo-wrap">
          <div class="vscode-holo">
            <div class="vscode-bar">
              <div class="dots"><span class="dot r"></span><span class="dot y"></span><span class="dot g"></span></div>
              <div class="fname">{otitle}</div>
            </div>
            <div class="code-body">{highlight_code_html(code)}</div>
          </div>
        </div>
        """
    elif otype == "ui" and ui_lines:
        lines_html = "".join(f'<div class="ui-line">{html.escape(str(ln))}</div>' for ln in ui_lines[:3])
        holo_html = f"""
        <div class="holo-wrap">
          <div class="ui-holo">
            <div class="ui-head">{otitle}</div>
            {lines_html}
          </div>
        </div>
        """
    elif otype == "summary" and ui_lines:
        lines_html = "".join(f'<div class="summary-line">{html.escape(str(ln))}</div>' for ln in ui_lines[:4])
        holo_html = f"""
        <div class="holo-wrap">
          <div class="summary-holo">
            <div class="summary-head">DAY {day_num:02d} COMPLETE! 🔥</div>
            {lines_html}
          </div>
        </div>
        """

    banner_html = ""
    if b_top or b_sub:
        top_div = f'<div class="bar-main">{b_top}</div>' if b_top else ""
        sub_div = f'<div class="bar-sub">{b_sub}</div>' if b_sub else ""
        banner_html = f'<div class="banner-area">{top_div}{sub_div}</div>'

    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>{BASE_CSS}</style></head>
    <body>
      <div class="bottom-scrim"></div>
      <div class="wm">{html.escape(WATERMARK_HANDLE)}</div>
      {holo_html}
      {banner_html}
    </body></html>"""


def build_subtitle_html(text, speaker_role):
    words = text.strip().split()
    styled = []
    for w in words:
        ew = html.escape(w)
        if re.match(r"^[A-Za-z0-9_.#+-]+$", w.strip(".,!?")):
            styled.append(f'<span class="hi">{ew}</span>')
        else:
            styled.append(ew)
    tag_cls = "sp-stu" if speaker_role == "student" else "sp-sir"
    tag_lbl = "STUDENT" if speaker_role == "student" else "SIR"
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>{BASE_CSS}</style></head>
    <body>
      <div class="sub-wrap">
        <div class="sub-box">
          <span class="sp-tag {tag_cls}">{tag_lbl}</span>
          <span>{' '.join(styled)}</span>
        </div>
      </div>
    </body></html>"""


def render_turn_overlays(day_num, turns, voice_items):
    print("Rendering classroom holograms, hook banners & clean Tamil subtitles...")
    card_paths = []
    sub_map = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1080, "height": 1920})

        def snap(html_str, out_path):
            try:
                page.set_content(html_str, wait_until="networkidle", timeout=8000)
            except Exception:
                page.set_content(html_str, wait_until="load", timeout=8000)
            page.evaluate("() => document.fonts ? document.fonts.ready : Promise.resolve()")
            page.screenshot(path=out_path, omit_background=True)

        for i, turn in enumerate(turns):
            cpath = f"turn_card_{i}.png"
            snap(build_turn_card_html(day_num, turn), cpath)
            card_paths.append(cpath)

            role = voice_items[i]["speaker"]
            t_subs = []
            for j, (s_t, e_t, txt) in enumerate(voice_items[i]["pills"]):
                spath = f"turn_sub_{i}_{j}.png"
                snap(build_subtitle_html(txt, role), spath)
                t_subs.append((s_t, e_t, spath))
            sub_map.append(t_subs)

        browser.close()
    return card_paths, sub_map


# ================= CRISP "DING" CHIME SFX =================

def generate_ding_track(total_dur, ding_times, sr=44100):
    n_samples = int(total_dur * sr) + sr
    buf = [0.0] * n_samples
    for dt in ding_times:
        start_i = int(dt * sr)
        dur_s = 0.42
        cnt = int(dur_s * sr)
        for k in range(cnt):
            pos = start_i + k
            if pos >= n_samples:
                break
            t = k / sr
            env = min(1.0, t / 0.006) * math.exp(-t * 9.5)
            sig = (
                0.65 * math.sin(2 * math.pi * 880.0 * t)
                + 0.35 * math.sin(2 * math.pi * 1760.0 * t)
                + 0.15 * math.sin(2 * math.pi * 2637.0 * t)
            ) * env * 0.42
            buf[pos] = max(-0.95, min(0.95, buf[pos] + sig))

    out_wav = "ding_sfx.wav"
    with wave.open(out_wav, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = bytearray()
        for val in buf:
            iv = max(-32767, min(32767, int(val * 32767)))
            frames.extend(struct.pack("<hh", iv, iv))
        wf.writeframes(frames)
    return out_wav


# ================= RENDER & FINAL ASSEMBLY =================

def render_turn_clip(idx, bg_media, card_png, sub_entries, voice_wav, dur, is_lipsynced=False):
    out_clip = f"turn_clip_{idx}.mp4"
    is_video = bg_media.lower().endswith((".mp4", ".mov", ".webm"))

    if is_video and is_lipsynced:
        # Hold final frame smoothly instead of restarting mouth motion from frame 0
        clip_dur = get_duration(bg_media)
        cmd = ["ffmpeg", "-y", "-i", bg_media, "-i", card_png]
        base_v = "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,fps=30"
        if clip_dur < dur:
            if clip_dur < dur - 0.5:
                print(
                    f"  WARNING: Lip-synced clip ({clip_dur:.2f}s) is shorter than speech ({dur:.2f}s); "
                    "holding last frame."
                )
            pad_sec = dur - clip_dur + 1.0
            bg_filter = f"{base_v},tpad=stop_mode=clone:stop_duration={pad_sec:.3f}[bg]"
        else:
            bg_filter = f"{base_v}[bg]"
    elif is_video:
        # Loop real 3D animated background clips smoothly without artificial 2D zoompan
        cmd = ["ffmpeg", "-y", "-stream_loop", "-1", "-i", bg_media, "-i", card_png]
        bg_filter = "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,fps=30[bg]"
    else:
        frames = max(15, int(round(dur * 30)))
        m = idx % 3
        if m == 0:
            zp = f"zoompan=z='min(zoom+0.0006,1.10)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=1080x1920:fps=30"
        elif m == 1:
            zp = f"zoompan=z='if(lte(on,1),1.10,max(1.0,zoom-0.0006))':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=1080x1920:fps=30"
        else:
            zp = f"zoompan=z='1.08':x='(iw-iw/zoom)*min(1,on/{frames})':y='(ih-ih/zoom)/2':d={frames}:s=1080x1920:fps=30"
        cmd = ["ffmpeg", "-y", "-i", bg_media, "-i", card_png]
        bg_filter = f"[0:v]scale=1180:2098:force_original_aspect_ratio=increase,crop=1180:2098,{zp}[bg]"

    for _, _, spath in sub_entries:
        cmd.extend(["-i", spath])
    audio_idx = 2 + len(sub_entries)
    cmd.extend(["-i", voice_wav])

    filters = [
        bg_filter,
        "[bg][1:v]overlay=x=0:y='max(0,26*(1-t/0.16))':eof_action=repeat[v0]",
    ]
    prev = "v0"
    for k, (s_t, e_t, _) in enumerate(sub_entries):
        in_i = 2 + k
        nxt = f"vs{k}"
        s_str = f"{max(0.0, s_t):.3f}"
        e_str = f"{min(dur, max(s_t + 0.08, e_t)):.3f}"
        filters.append(
            f"[{prev}][{in_i}:v]overlay=x=0:y=0:enable='between(t,{s_str},{e_str})':eof_action=repeat[{nxt}]"
        )
        prev = nxt

    cmd.extend([
        "-filter_complex", ";".join(filters),
        "-map", f"[{prev}]",
        "-map", f"{audio_idx}:a",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-r", "30",
        "-c:a", "aac",
        "-b:a", "192k",
        "-ar", "44100",
        "-ac", "2",
        "-t", f"{dur:.3f}",
        out_clip,
    ])
    subprocess.run(cmd, check=True)
    return out_clip


def assemble_final_reel(turn_clips, turn_durs, turns, output_path):
    total_dur = sum(turn_durs)
    ding_times = []
    cur = 0.0
    for d, tr in zip(turn_durs, turns):
        if tr.get("ding") or tr.get("banner_top"):
            ding_times.append(cur + 0.12)
        cur += d

    concat_list = "clips_concat.txt"
    with open(concat_list, "w", encoding="utf-8") as f:
        for cp in turn_clips:
            f.write(f"file '{os.path.abspath(cp)}'\n")

    raw_concat = "reel_raw.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_list, "-c", "copy", raw_concat],
        check=True,
    )

    ding_wav = generate_ding_track(total_dur, ding_times)
    has_custom_bgm = os.path.exists("bgm.mp3")

    if has_custom_bgm:
        filter_complex = (
            "[0:a]highpass=f=85,lowpass=f=13000,"
            "acompressor=threshold=-18dB:ratio=2.8:attack=5:release=60,"
            "loudnorm=I=-15:TP=-1.5:LRA=11[voice];"
            "[1:a]volume=0.36[sfx];"
            "[2:a]volume=0.06[bgm];"
            "[voice][sfx][bgm]amix=inputs=3:duration=first:dropout_transition=2:normalize=0[aout]"
        )
        cmd = ["ffmpeg", "-y", "-i", raw_concat, "-i", ding_wav, "-stream_loop", "-1", "-i", "bgm.mp3"]
    else:
        filter_complex = (
            "[0:a]highpass=f=85,lowpass=f=13000,"
            "acompressor=threshold=-18dB:ratio=2.8:attack=5:release=60,"
            "loudnorm=I=-15:TP=-1.5:LRA=11[voice];"
            "[1:a]volume=0.36[sfx];"
            "[voice][sfx]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]"
        )
        cmd = ["ffmpeg", "-y", "-i", raw_concat, "-i", ding_wav]

    cmd.extend([
        "-filter_complex", filter_complex,
        "-map", "0:v",
        "-map", "[aout]",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-r", "30",
        "-c:a", "aac",
        "-b:a", "128k",
        "-ar", "44100",
        "-t", "60",
        "-movflags", "+faststart",
        output_path,
    ])
    subprocess.run(cmd, check=True)


def main():
    # Preserve previously generated reels; each run writes a unique timestamped file.
    state = load_state()
    day_num = state["day"]
    completed = state.get("completed", [])

    topic = (
        ROADMAP[day_num - 1]
        if day_num <= len(ROADMAP)
        else f"Advanced Full Stack Web Development concept for Day {day_num}"
    )
    next_topic = (
        ROADMAP[day_num]
        if day_num < len(ROADMAP)
        else f"Next Full Stack Pro Concept (Day {day_num + 1})"
    )

    print(f"Building Classroom Dialogue Day {day_num}: {topic}")
    analytics_context, state = fetch_recent_reels_analytics(state)
    text_models, image_models = discover_gemini_models()

    data = generate_dialogue_script(
        day_num,
        topic,
        next_topic,
        completed,
        text_models,
        analytics_context=analytics_context,
    )
    voice_items = generate_dialogue_voices(data["turns"])
    total_dur = sum(v["dur"] for v in voice_items)
    print(f"Pass 1 dialogue duration: {total_dur:.2f}s")

    # Wider tolerance avoids double-burning 8 TTS calls when tempo lock can gently fit 55-60s
    if total_dur < 46.0 or total_dur > 65.0:
        hint = (
            f"Previous dialogue was {total_dur:.1f}s (TOO SHORT). Add 25% more natural Tamil explanation across turns to hit 56-59s."
            if total_dur < 46.0
            else f"Previous dialogue was {total_dur:.1f}s (TOO LONG). Trim 20% across turns so it stays punchy at 56-59s."
        )
        print("Re-tuning classroom dialogue naturally for 55-60s...")
        data = generate_dialogue_script(
            day_num,
            topic,
            next_topic,
            completed,
            text_models,
            analytics_context=analytics_context,
            length_hint=hint,
        )
        voice_items = generate_dialogue_voices(data["turns"])

    voice_items = gently_lock_duration(voice_items)
    turns = data["turns"]

    media_paths = generate_classroom_media(image_models)
    card_paths, sub_map = render_turn_overlays(day_num, turns, voice_items)

    turn_clips = []
    turn_durs = []
    for i, turn in enumerate(turns):
        shot_key = turn.get("shot", "wide")
        if shot_key not in media_paths:
            shot_key = "student" if turn.get("speaker") == "student" else "teacher"
        print(f"Rendering Turn {i + 1}/{len(turns)} [{turn.get('speaker')}] ({voice_items[i]['dur']:.2f}s)...")
        turn_media = media_paths[shot_key]
        is_lipsynced = False
        if require_lipsync() or os.environ.get("LIPSYNC_API_URL", "").strip():
            if not turn_media.lower().endswith((".mp4", ".mov", ".webm")):
                raise RuntimeError(
                    f"Lip-sync needs an animated video source, but turn {i + 1} uses {turn_media}. "
                    "Enable real-video generation or provide vid_<angle>.mp4 assets."
                )
            lipsync_out = f"lipsync_turn_{i:02d}.mp4"
            synced_media = apply_lipsync(
                turn_media,
                voice_items[i]["wav"],
                turn.get("speaker", "unknown"),
                lipsync_out,
            )
            is_lipsynced = synced_media == lipsync_out
            turn_media = synced_media
        clip = render_turn_clip(
            i,
            turn_media,
            card_paths[i],
            sub_map[i],
            voice_items[i]["wav"],
            voice_items[i]["dur"],
            is_lipsynced=is_lipsynced,
        )
        turn_clips.append(clip)
        turn_durs.append(voice_items[i]["dur"])

    filename = f"reel_day{day_num}_{int(time.time())}.mp4"
    print("Mixing final Classroom Reel with clean dialogue + ding SFX...")
    assemble_final_reel(turn_clips, turn_durs, turns, filename)
    final_info = validate_video(filename, min_duration=48.0)
    if not final_info["has_audio"]:
        raise RuntimeError("Final Reel has no audio stream.")
    if final_info["width"] != 1080 or final_info["height"] != 1920:
        raise RuntimeError(
            f"Final Reel must be 1080x1920, got {final_info['width']}x{final_info['height']}"
        )
    print(f"Final MP4 validated: {final_info}")

    completed.append(f"Day {day_num}: {data['title']}")
    save_state({
        "day": day_num + 1,
        "completed": completed[-60:],
        "analytics_log": state.get("analytics_log", []),
    })

    meta = {"filename": filename, "caption": data["caption"], "title": data["title"], "day": day_num}
    with open("latest_meta.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    print("Saved Classroom Dialogue Reel:", filename)


if __name__ == "__main__":
    main()
