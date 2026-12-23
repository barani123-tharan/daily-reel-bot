import base64
import glob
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

# ====== CUSTOMIZE HERE ======
# Male Tamil: "ta-IN-ValluvarNeural" | Female Tamil: "ta-IN-PallaviNeural"
EDGE_VOICE = "ta-IN-ValluvarNeural"
# Sarvam AI Tamil speakers (used automatically if SARVAM_API_KEY secret is set):
# Male: "abhilash" / "karun" / "hitesh" | Female: "anushka" / "manisha" / "vidya"
SARVAM_SPEAKER = "abhilash"

# Consistent 3D animated theme across every scene (matches a fun coding mascot vibe)
CHARACTER_STYLE = (
    "3D Pixar-style stylized cute orange-and-white cat software developer wearing modern "
    "glasses and headphones in a cozy dark neon cyberpunk coding desk room with glowing monitors, "
    "cinematic volumetric lighting, ultra detailed 3D animation render, vertical 9:16 composition, "
    "NO text, NO letters, NO watermark"
)

TARGET_MIN_SEC = 55.0
TARGET_MAX_SEC = 60.0
# ============================

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"].strip()
PIXABAY_API_KEY = os.environ.get("PIXABAY_API_KEY", "").strip()
SARVAM_API_KEY = os.environ.get("SARVAM_API_KEY", "").strip()
STATE_FILE = "history.json"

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


def discover_gemini_models():
    text_preferred = [
        "gemini-2.5-flash-lite",
        "gemini-2.5-flash",
        "gemini-flash-latest",
        "gemini-3-flash-preview",
        "gemini-3.0-flash",
    ]
    image_preferred = [
        "gemini-2.5-flash-image",
        "gemini-2.5-flash-image-preview",
        "gemini-3-pro-image-preview",
    ]
    text_found, image_found = [], []
    skip_text = (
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
        out += [m for m in found if m not in out and "lite" in m.lower()]
        out += [m for m in found if m not in out and "preview" not in m.lower()]
        out += [m for m in found if m not in out]
        return out

    t_models = sort_models(text_found, text_preferred)
    i_models = sort_models(image_found, image_preferred)
    print("Text models:", t_models)
    print("Image models:", i_models)
    return t_models, i_models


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
        gen_config = {"responseMimeType": "application/json"}
        if "2.5-flash" in model and "lite" not in model:
            gen_config["thinkingConfig"] = {"thinkingBudget": 0}
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": gen_config,
        }
        try:
            print(f"Trying Gemini text model: {model} ...")
            res = requests.post(url, json=payload, timeout=45)
            if res.status_code == 400 and "thinkingConfig" in gen_config:
                payload["generationConfig"] = {"responseMimeType": "application/json"}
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


def generate_storyboard(day_num, topic, next_topic, completed, text_models, length_hint=""):
    extra_rule = f"\nIMPORTANT LENGTH ADJUSTMENT: {length_hint}\n" if length_hint else ""
    prompt = f"""
You are a top Tamil Tech Instagram Reels director creating Day {day_num} of "Full Stack Developer Journey".
Today's topic: {topic}
Tomorrow's Day {day_num + 1} topic (for ending cliffhanger): {next_topic}
Already covered: {completed[-8:]}
{extra_rule}
Create an ultra-engaging, high-retention 6-scene animated Reel storyboard (total spoken duration: 55 to 60 seconds).

CRITICAL TAMIL VOICE FLOW RULES:
- Write 100% natural, energetic SPOKEN conversational Tamil (பேச்சுத் தமிழ்) — NEVER formal bookish/newsreader Tamil!
- Use friendly creator expressions like "வெயிட் பண்ணுங்க!", "நெஜமாவே இது தெரியாம தான் நிறைய பேர் தப்பு பண்றாங்க", "சிம்பிளா சொல்லணும்னா", "இப்ப இந்த கோட பாருங்க", "செம ஈஸி தானே?".
- Keep short, punchy sentences with commas for natural breathing pauses.
- Keep common tech words clean in English (JavaScript, let, const, React, API, Node.js, Array, Function, Bug).
- NO emojis, NO hashtags, NO symbols like {{ }} ; < > inside "narration".
- Total words across all 6 scenes' "narration" MUST be around 110 to 125 words (roughly 17-22 words per scene).

EXACT 6 SCENES STRUCTURE:
1. Scene 1 (card_type: "hook") — Scroll-stopping curiosity hook or shocking mistake!
2. Scene 2 (card_type: "concept") — Relatable problem / core idea in simple words.
3. Scene 3 (card_type: "code") — Clean 3 to 5 line real code snippet in "code_snippet".
4. Scene 4 (card_type: "compare") — Real-life analogy or Wrong vs Right comparison ("left_label", "right_label").
5. Scene 5 (card_type: "tip") — Pro developer / interview takeaway.
6. Scene 6 (card_type: "teaser") — Cliffhanger teaser for Day {day_num + 1} ({next_topic}) + quick save & follow CTA.

Return ONLY valid JSON with these exact keys:
{{
  "title": "Short Punchy English Title (3-5 words)",
  "caption": "Engaging Tamil + English Instagram caption with Day {day_num}, quick bullet summary, CTA, and 10 Tamil coding hashtags",
  "scenes": [
    {{
      "card_type": "hook | concept | code | compare | tip | teaser",
      "badge": "Short punchy badge e.g. STOP SCROLLING! or PRO TIP or DAY {day_num + 1} NEXT",
      "card_title": "Short bold visual headline (English or Tamil, max 6 words)",
      "card_subtitle": "Short punchy supporting line (max 10 words)",
      "code_snippet": "Only for card_type=='code': 3-5 clean lines of JS/React/Node code, else empty string",
      "left_label": "Only for card_type=='compare': short ❌ wrong/old point, else empty string",
      "right_label": "Only for card_type=='compare': short ✅ right/pro point, else empty string",
      "narration": "Natural spoken Tamil narration for this scene (17-22 words, NO emojis or code symbols)",
      "image_prompt": "Specific visual action/emotion for our 3D animated character in this scene (English, 15-25 words, vibrant neon dark mood, NO text in image)"
    }}
  ]
}}
"""
    data = call_gemini_json(prompt, text_models)
    scenes = data.get("scenes", [])
    if len(scenes) < 4:
        raise RuntimeError(f"Storyboard returned too few scenes: {len(scenes)}")
    data["scenes"] = scenes[:6]
    return data


# ================= IMAGE GENERATION (3D ANIMATED SCENES) =================

def fit_vertical(img, w=1080, h=1920):
    img = img.convert("RGB")
    iw, ih = img.size
    scale = max(w / iw, h / ih)
    nw, nh = int(round(iw * scale)), int(round(ih * scale))
    img = img.resize((nw, nh), Image.LANCZOS)
    left = (nw - w) // 2
    top = (nh - h) // 2
    return img.crop((left, top, left + w, top + h))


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
                                print(f"  Generated 3D scene via Gemini ({model})")
                                return fit_vertical(img)
                elif res.status_code in (429, 403):
                    print(f"  Gemini image quota/limit on {model} ({res.status_code})")
                    break
            except Exception as e:
                print(f"  Gemini image error ({model}):", e)
                break
    return None


def try_pollinations_image(full_prompt, seed):
    encoded = quote(full_prompt, safe="")
    urls = [
        f"https://image.pollinations.ai/prompt/{encoded}?width=768&height=1344&model=flux&nologo=true&seed={seed}",
        f"https://image.pollinations.ai/prompt/{encoded}?width=768&height=1344&nologo=true&seed={seed}",
    ]
    for url in urls:
        for attempt in range(2):
            try:
                res = requests.get(url, timeout=55, headers={"User-Agent": "Mozilla/5.0"})
                ctype = res.headers.get("Content-Type", "")
                if res.status_code == 200 and "image" in ctype and len(res.content) > 15000:
                    img = Image.open(io.BytesIO(res.content))
                    if img.size[0] >= 300:
                        print("  Generated 3D scene via Pollinations Flux")
                        return fit_vertical(img)
            except Exception as e:
                print(f"  Pollinations attempt {attempt + 1} warning:", e)
            time.sleep(2)
    return None


def make_fallback_neon_art(scene_idx):
    palettes = [
        ((10, 14, 38), (92, 32, 168), (0, 224, 255)),
        ((12, 24, 36), (18, 118, 156), (56, 255, 198)),
        ((24, 12, 42), (168, 36, 128), (255, 196, 0)),
        ((10, 22, 40), (38, 72, 188), (0, 245, 212)),
        ((22, 16, 44), (120, 48, 210), (255, 108, 180)),
        ((8, 18, 34), (24, 134, 168), (250, 204, 21)),
    ]
    c1, c2, glow = palettes[scene_idx % len(palettes)]
    w, h = 1080, 1920
    img = Image.new("RGB", (w, h), c1)
    draw = ImageDraw.Draw(img, "RGBA")
    for y in range(0, h, 4):
        t = y / h
        r = int(c1[0] * (1 - t) + c2[0] * t)
        g = int(c1[1] * (1 - t) + c2[1] * t)
        b = int(c1[2] * (1 - t) + c2[2] * t)
        draw.rectangle([0, y, w, y + 4], fill=(r, g, b, 255))
    # Subtle glowing cyber grid + orbs
    for gx in range(0, w, 90):
        draw.line([(gx, 0), (gx, h)], fill=(glow[0], glow[1], glow[2], 22), width=2)
    for gy in range(0, h, 90):
        draw.line([(0, gy), (w, gy)], fill=(glow[0], glow[1], glow[2], 22), width=2)
    for radius, alpha in [(420, 26), (280, 38), (160, 52)]:
        cx = 540 + (scene_idx % 2 * 160 - 80)
        cy = 720
        draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill=(glow[0], glow[1], glow[2], alpha))
    return img


def generate_scene_images(scenes, image_models):
    paths = []
    use_gemini_img = bool(image_models)
    for i, sc in enumerate(scenes):
        out_path = f"scene_bg_{i}.png"
        full_prompt = f"{CHARACTER_STYLE}. Scene action: {sc.get('image_prompt', 'focused coding with glowing holographic JavaScript interface')}."
        print(f"Generating 3D visual for Scene {i + 1}/{len(scenes)}...")
        img = None
        if use_gemini_img:
            img = try_gemini_image(full_prompt, image_models)
            if img is None:
                use_gemini_img = False  # Don't waste time if free tier blocks images
        if img is None:
            img = try_pollinations_image(full_prompt, seed=int(time.time()) + i * 37)
        if img is None:
            print(f"  Using styled neon 3D grid fallback for scene {i + 1}")
            img = make_fallback_neon_art(i)
        img.save(out_path, "PNG")
        paths.append(out_path)
    return paths


# ================= NATURAL TAMIL VOICE + SUBTITLE TIMING =================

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


def chunk_text_to_timed_pills(text, start_t, end_t, max_words=4):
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


def parse_subtitles_file(sub_path, fallback_text, total_dur):
    pills = []
    if os.path.exists(sub_path) and os.path.getsize(sub_path) > 10:
        with open(sub_path, "r", encoding="utf-8", errors="ignore") as f:
            content = f.read()
        blocks = re.split(r"\n\s*\n", content.strip())
        for blk in blocks:
            lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
            ts_idx = next((idx for idx, ln in enumerate(lines) if "-->" in ln), None)
            if ts_idx is None:
                continue
            m = re.match(r"([\d:,.]+)\s*-->\s*([\d:,.]+)", lines[ts_idx])
            if not m:
                continue
            s_t = parse_timestamp(m.group(1))
            e_t = parse_timestamp(m.group(2))
            txt = " ".join(lines[ts_idx + 1 :])
            txt = re.sub(r"<[^>]+>", "", txt).strip()
            if txt and e_t > s_t:
                pills.extend(chunk_text_to_timed_pills(txt, s_t, e_t, max_words=4))
    if not pills:
        pills = chunk_text_to_timed_pills(fallback_text, 0.05, max(0.3, total_dur - 0.05), max_words=4)
    return pills


def synth_sarvam_scene(text, out_wav):
    headers = {"api-subscription-key": SARVAM_API_KEY, "Content-Type": "application/json"}
    attempts = [
        {
            "inputs": [text[:480]],
            "target_language_code": "ta-IN",
            "speaker": SARVAM_SPEAKER,
            "pitch": 0,
            "pace": 1.05,
            "loudness": 1.25,
            "speech_sample_rate": 22050,
            "enable_preprocessing": True,
            "model": "bulbul:v2",
        },
        {
            "text": text[:480],
            "target_language_code": "ta-IN",
            "speaker": "shubh",
            "pace": 1.05,
            "model": "bulbul:v3",
        },
    ]
    for body in attempts:
        try:
            res = requests.post("https://api.sarvam.ai/text-to-speech", headers=headers, json=body, timeout=45)
            if res.status_code == 200:
                audios = res.json().get("audios", [])
                if audios:
                    raw = base64.b64decode(audios[0])
                    tmp_wav = out_wav + ".raw.wav"
                    with open(tmp_wav, "wb") as f:
                        f.write(raw)
                    # Normalize to 44.1kHz stereo + add tiny 0.16s natural breath tail
                    subprocess.run(
                        [
                            "ffmpeg", "-y", "-i", tmp_wav,
                            "-af", "apad=pad_dur=0.16",
                            "-ar", "44100", "-ac", "2", out_wav,
                        ],
                        check=True,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    dur = get_duration(out_wav)
                    pills = chunk_text_to_timed_pills(text, 0.05, max(0.3, dur - 0.16), max_words=4)
                    return dur, pills
        except Exception as e:
            print("Sarvam TTS warning:", e)
    return None, None


def synth_edge_scene(text, out_wav, sub_path):
    tmp_mp3 = out_wav + ".mp3"
    subprocess.run(
        [
            "edge-tts",
            "--voice", EDGE_VOICE,
            "--rate=+4%",
            "--text", text,
            "--write-media", tmp_mp3,
            "--write-subtitles", sub_path,
        ],
        check=True,
    )
    # Trim dead silence at edges + add crisp 0.16s natural breath between scenes
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", tmp_mp3,
            "-af", "apad=pad_dur=0.16",
            "-ar", "44100", "-ac", "2", out_wav,
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    dur = get_duration(out_wav)
    pills = parse_subtitles_file(sub_path, text, max(0.3, dur - 0.16))
    return dur, pills


def generate_scene_voices(scenes):
    results = []
    use_sarvam = bool(SARVAM_API_KEY)
    if use_sarvam:
        print("SARVAM_API_KEY detected -> using Sarvam AI natural Tamil voice!")
    else:
        print("Using upgraded Edge-TTS conversational Tamil voice (add SARVAM_API_KEY secret anytime for studio AI voice).")

    for i, sc in enumerate(scenes):
        narration = re.sub(r"\s+", " ", sc.get("narration", "")).strip()
        out_wav = f"scene_audio_{i}.wav"
        sub_path = f"scene_sub_{i}.srt"
        dur, pills = None, None
        if use_sarvam:
            dur, pills = synth_sarvam_scene(narration, out_wav)
            if dur is None:
                print("Falling back to Edge-TTS...")
                use_sarvam = False
        if dur is None:
            dur, pills = synth_edge_scene(narration, out_wav, sub_path)
        results.append({"wav": out_wav, "dur": dur, "pills": pills})
    return results


def gently_lock_duration(voice_items):
    total = sum(v["dur"] for v in voice_items)
    print(f"Raw total Tamil voice duration: {total:.2f}s")
    if TARGET_MIN_SEC <= total <= TARGET_MAX_SEC:
        return voice_items

    # Only apply a tiny imperceptible tempo nudge (0.92x - 1.09x) so Tamil voice stays natural
    target = 57.5
    tempo = max(0.92, min(1.09, total / target))
    if abs(tempo - 1.0) < 0.015:
        return voice_items

    print(f"Applying gentle natural tempo lock ({tempo:.3f}x) to hit 55-60s...")
    for i, item in enumerate(voice_items):
        adj_wav = f"scene_audio_adj_{i}.wav"
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", item["wav"],
                "-af", f"atempo={tempo:.4f}",
                "-ar", "44100", "-ac", "2", adj_wav,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        new_dur = get_duration(adj_wav)
        new_pills = [(s / tempo, min(new_dur, e / tempo), txt) for (s, e, txt) in item["pills"]]
        item["wav"] = adj_wav
        item["dur"] = new_dur
        item["pills"] = new_pills

    print(f"Locked total duration: {sum(v['dur'] for v in voice_items):.2f}s")
    return voice_items


# ================= CHROMIUM ANIMATED CARDS & TAMIL SUBTITLES =================

BASE_CSS = """
@import url('https://fonts.googleapis.com/css2?family=Baloo+Thambi+2:wght@700;800&family=JetBrains+Mono:wght@600;700&family=Noto+Sans+Tamil:wght@700;800&family=Outfit:wght@700;800;900&display=swap');
* { box-sizing: border-box; margin: 0; padding: 0; }
html, body {
  width: 1080px;
  height: 1920px;
  background: transparent;
  overflow: hidden;
  font-family: 'Noto Sans Tamil', 'Baloo Thambi 2', 'Outfit', 'Lohit Tamil', sans-serif;
}
.top-pill {
  position: absolute;
  top: 74px;
  left: 50%;
  transform: translateX(-50%);
  display: inline-flex;
  align-items: center;
  gap: 14px;
  padding: 14px 34px;
  border-radius: 999px;
  background: rgba(8, 12, 26, 0.78);
  border: 2px solid rgba(56, 189, 248, 0.65);
  box-shadow: 0 12px 32px rgba(0, 0, 0, 0.55);
  color: #f8fafc;
  font-family: 'Outfit', sans-serif;
  font-size: 30px;
  font-weight: 800;
  letter-spacing: 1.5px;
  white-space: nowrap;
}
.top-pill .day {
  background: linear-gradient(90deg, #facc15, #fb923c);
  color: #090d16;
  padding: 6px 18px;
  border-radius: 999px;
  font-weight: 900;
}
.card-wrap {
  position: absolute;
  left: 64px;
  right: 64px;
  top: 205px;
}
.glass-card {
  background: linear-gradient(145deg, rgba(12, 18, 36, 0.84), rgba(18, 12, 42, 0.78));
  border: 2px solid rgba(148, 163, 184, 0.35);
  border-radius: 34px;
  padding: 34px 38px;
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.65), inset 0 1px 0 rgba(255, 255, 255, 0.14);
}
.hook-card {
  background: linear-gradient(135deg, rgba(220, 38, 38, 0.90), rgba(147, 51, 234, 0.88));
  border: 3px solid #fde047;
  box-shadow: 0 24px 70px rgba(220, 38, 38, 0.45);
}
.badge {
  display: inline-block;
  padding: 8px 22px;
  border-radius: 999px;
  background: #facc15;
  color: #0b1120;
  font-family: 'Outfit', sans-serif;
  font-size: 24px;
  font-weight: 900;
  letter-spacing: 1.4px;
  text-transform: uppercase;
  margin-bottom: 18px;
}
.card-title {
  color: #ffffff;
  font-size: 50px;
  font-weight: 800;
  line-height: 1.25;
  text-shadow: 0 4px 16px rgba(0,0,0,0.45);
}
.card-sub {
  margin-top: 14px;
  color: #cbd5e1;
  font-size: 32px;
  font-weight: 700;
  line-height: 1.35;
}
.vscode {
  background: rgba(15, 20, 32, 0.94);
  border: 2px solid rgba(56, 189, 248, 0.55);
  border-radius: 28px;
  overflow: hidden;
  box-shadow: 0 28px 65px rgba(0, 0, 0, 0.72);
}
.vscode-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 18px 26px;
  background: rgba(30, 41, 59, 0.95);
  border-bottom: 1px solid rgba(148, 163, 184, 0.2);
}
.dots { display: flex; gap: 12px; }
.dot { width: 18px; height: 18px; border-radius: 50%; }
.dot.r { background: #ef4444; }
.dot.y { background: #facc15; }
.dot.g { background: #22c55e; }
.fname {
  color: #94a3b8;
  font-family: 'JetBrains Mono', monospace;
  font-size: 24px;
  font-weight: 700;
}
.code-body {
  padding: 30px 32px;
  font-family: 'JetBrains Mono', monospace;
  font-size: 31px;
  font-weight: 600;
  line-height: 1.55;
  color: #e2e8f0;
  white-space: pre-wrap;
  word-break: break-word;
}
.kw { color: #c084fc; }
.str { color: #4ade80; }
.num { color: #fb923c; }
.fn { color: #38bdf8; }
.cmp-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 20px;
  margin-top: 22px;
}
.cmp-box {
  padding: 24px;
  border-radius: 24px;
  font-size: 30px;
  font-weight: 800;
  line-height: 1.35;
  color: #ffffff;
}
.cmp-bad {
  background: rgba(220, 38, 38, 0.28);
  border: 2px solid #f87171;
}
.cmp-good {
  background: rgba(22, 163, 74, 0.28);
  border: 2px solid #4ade80;
}
.sub-container {
  position: absolute;
  left: 54px;
  right: 54px;
  bottom: 270px;
  display: flex;
  justify-content: center;
}
.sub-pill {
  background: rgba(6, 10, 22, 0.86);
  border: 3px solid rgba(250, 204, 21, 0.92);
  border-radius: 30px;
  padding: 22px 36px;
  text-align: center;
  font-size: 48px;
  font-weight: 800;
  line-height: 1.38;
  color: #ffffff;
  box-shadow: 0 18px 45px rgba(0, 0, 0, 0.78);
  text-shadow: 0 3px 10px rgba(0, 0, 0, 0.9);
  max-width: 970px;
}
.sub-pill .hi {
  color: #fde047;
}
"""


def highlight_code_html(code_text):
    esc = html.escape(code_text.strip())
    esc = re.sub(r'(&quot;[^&]*?&quot;|&#x27;[^&]*?&#x27;)', r'<span class="str">\1</span>', esc)
    esc = re.sub(
        r'\b(const|let|var|function|return|async|await|if|else|for|while|import|export|from|try|catch|new|class)\b',
        r'<span class="kw">\1</span>',
        esc,
    )
    esc = re.sub(r'\b(console|log|fetch|map|filter|reduce|useState|useEffect|Promise)\b', r'<span class="fn">\1</span>', esc)
    esc = re.sub(r'\b(\d+)\b', r'<span class="num">\1</span>', esc)
    return esc


def build_card_html(day_num, sc):
    ctype = sc.get("card_type", "concept")
    badge = html.escape(sc.get("badge", f"DAY {day_num:02d}"))
    title = html.escape(sc.get("card_title", ""))
    sub = html.escape(sc.get("card_subtitle", ""))
    code = sc.get("code_snippet", "").strip()

    if ctype == "code" and code:
        inner = f"""
        <div class="vscode">
          <div class="vscode-bar">
            <div class="dots"><span class="dot r"></span><span class="dot y"></span><span class="dot g"></span></div>
            <div class="fname">day_{day_num:02d}.js</div>
          </div>
          <div class="code-body">{highlight_code_html(code)}</div>
        </div>
        """
    elif ctype == "compare":
        left = html.escape(sc.get("left_label") or "Common Mistake")
        right = html.escape(sc.get("right_label") or "Pro Developer Way")
        inner = f"""
        <div class="glass-card">
          <div class="badge">{badge}</div>
          <div class="card-title">{title}</div>
          <div class="cmp-grid">
            <div class="cmp-box cmp-bad">❌ {left}</div>
            <div class="cmp-box cmp-good">✅ {right}</div>
          </div>
        </div>
        """
    else:
        cls = "glass-card hook-card" if ctype == "hook" else "glass-card"
        sub_html = f'<div class="card-sub">{sub}</div>' if sub else ""
        inner = f"""
        <div class="{cls}">
          <div class="badge">{badge}</div>
          <div class="card-title">{title}</div>
          {sub_html}
        </div>
        """

    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>{BASE_CSS}</style></head>
    <body>
      <div class="top-pill"><span class="day">DAY {day_num:02d}</span><span>FULL STACK JOURNEY</span></div>
      <div class="card-wrap">{inner}</div>
    </body></html>"""


def build_subtitle_html(text):
    words = text.strip().split()
    styled = []
    for idx, w in enumerate(words):
        ew = html.escape(w)
        # Highlight English tech words or the punchy last word in yellow
        is_eng = bool(re.match(r"^[A-Za-z0-9_.#+-]+$", w.strip(".,!?")))
        if is_eng or (len(words) >= 3 and idx == len(words) - 1):
            styled.append(f'<span class="hi">{ew}</span>')
        else:
            styled.append(ew)
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>{BASE_CSS}</style></head>
    <body>
      <div class="sub-container"><div class="sub-pill">{' '.join(styled)}</div></div>
    </body></html>"""


def render_all_overlays(day_num, scenes, voice_items):
    print("Rendering crisp Tamil subtitles & animated UI cards with Chromium...")
    card_paths = []
    sub_png_map = []  # list per scene: [(start, end, png_path), ...]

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

        for i, sc in enumerate(scenes):
            cpath = f"overlay_card_{i}.png"
            snap(build_card_html(day_num, sc), cpath)
            card_paths.append(cpath)

            scene_subs = []
            for j, (s_t, e_t, txt) in enumerate(voice_items[i]["pills"]):
                spath = f"overlay_sub_{i}_{j}.png"
                snap(build_subtitle_html(txt), spath)
                scene_subs.append((s_t, e_t, spath))
            sub_png_map.append(scene_subs)

        browser.close()
    return card_paths, sub_png_map


# ================= AMBIENT LO-FI BGM & TRANSITION SFX =================

def write_stereo_wav(path, samples_l, samples_r, sr=44100):
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = bytearray()
        for l_val, r_val in zip(samples_l, samples_r):
            li = max(-32767, min(32767, int(l_val * 32767)))
            ri = max(-32767, min(32767, int(r_val * 32767)))
            frames.extend(struct.pack("<hh", li, ri))
        wf.writeframes(frames)


def generate_bgm_and_sfx(total_dur, scene_starts, sr=44100):
    n_samples = int(total_dur * sr) + sr
    # 1. Soft chill lo-fi ambient coding pad (Am9 -> Fmaj7 -> Cmaj7 -> G6)
    chords = [
        [220.0, 261.63, 329.63, 392.0],
        [174.61, 220.0, 261.63, 329.63],
        [130.81, 196.0, 246.94, 329.63],
        [196.0, 246.94, 293.66, 329.63],
    ]
    bgm_l = [0.0] * n_samples
    bgm_r = [0.0] * n_samples
    chord_len = 4.0
    for idx in range(n_samples):
        t = idx / sr
        c_idx = int(t // chord_len) % len(chords)
        c_pos = (t % chord_len) / chord_len
        env = math.sin(math.pi * min(1.0, max(0.0, c_pos))) ** 0.35
        fade = min(1.0, t / 1.5, max(0.0, (total_dur - t) / 1.5))
        val_l, val_r = 0.0, 0.0
        for f_i, freq in enumerate(chords[c_idx]):
            s1 = math.sin(2 * math.pi * freq * t)
            s2 = math.sin(2 * math.pi * (freq * 1.003) * t + 0.4)
            val_l += s1 * (0.22 if f_i == 0 else 0.14)
            val_r += s2 * (0.22 if f_i == 0 else 0.14)
        # Soft heartbeat sub-pulse every 0.5s
        beat_pos = t % 0.5
        if beat_pos < 0.09:
            kick = math.sin(2 * math.pi * (95.0 - 500.0 * beat_pos) * beat_pos) * math.exp(-beat_pos * 32.0) * 0.25
            val_l += kick
            val_r += kick
        gain = 0.32 * env * fade
        bgm_l[idx] = val_l * gain
        bgm_r[idx] = val_r * gain

    bgm_path = "bgm_synth.wav"
    write_stereo_wav(bgm_path, bgm_l, bgm_r, sr)

    # 2. Crisp attention pop at 0.0s + soft whoosh/pop at each scene cut
    sfx_l = [0.0] * n_samples
    sfx_r = [0.0] * n_samples
    for s_idx, st in enumerate(scene_starts):
        start_i = int(st * sr)
        dur_sfx = 0.24 if s_idx == 0 else 0.20
        cnt = int(dur_sfx * sr)
        for k in range(cnt):
            pos = start_i + k
            if pos >= n_samples:
                break
            kt = k / sr
            if s_idx == 0:
                # Hook attention chime-pop
                freq = 320.0 + 680.0 * (kt / dur_sfx)
                amp = math.sin(math.pi * (kt / dur_sfx)) * math.exp(-kt * 10.0) * 0.55
            else:
                # Subtle upward swish-pop
                freq = 180.0 + 420.0 * (kt / dur_sfx)
                amp = math.sin(math.pi * (kt / dur_sfx)) * math.exp(-kt * 12.0) * 0.40
            sig = math.sin(2 * math.pi * freq * kt) * amp
            sfx_l[pos] += sig
            sfx_r[pos] += sig

    sfx_path = "sfx_track.wav"
    write_stereo_wav(sfx_path, sfx_l, sfx_r, sr)
    return bgm_path, sfx_path


# ================= VIDEO COMPOSITING & FINAL MIX =================

def render_scene_clip(idx, bg_png, card_png, sub_entries, voice_wav, dur):
    out_clip = f"scene_clip_{idx}.mp4"
    frames = max(30, int(round(dur * 30)))

    # Alternate smooth Ken Burns camera motions across scenes
    motion = idx % 4
    if motion == 0:
        zp = f"zoompan=z='min(zoom+0.0007,1.15)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=1080x1920:fps=30"
    elif motion == 1:
        zp = f"zoompan=z='if(lte(on,1),1.15,max(1.0,zoom-0.0007))':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=1080x1920:fps=30"
    elif motion == 2:
        zp = f"zoompan=z='1.12':x='(iw-iw/zoom)*min(1,on/{frames})':y='(ih-ih/zoom)/2':d={frames}:s=1080x1920:fps=30"
    else:
        zp = f"zoompan=z='1.12':x='(iw-iw/zoom)*max(0,1-on/{frames})':y='(ih-ih/zoom)/2':d={frames}:s=1080x1920:fps=30"

    cmd = ["ffmpeg", "-y", "-i", bg_png, "-i", card_png]
    for _, _, spath in sub_entries:
        cmd.extend(["-i", spath])
    audio_idx = 2 + len(sub_entries)
    cmd.extend(["-i", voice_wav])

    filters = [
        f"[0:v]scale=1200:2134:force_original_aspect_ratio=increase,crop=1200:2134,"
        f"{zp},eq=brightness=-0.10:contrast=1.10:saturation=1.12,"
        f"fade=t=in:st=0:d=0.14[bg]",
        # Smooth slide-up animation for the Hook / VS Code / Comparison card
        "[bg][1:v]overlay=x=0:y='max(0,55*(1-t/0.24))':eof_action=repeat[v0]",
    ]
    prev = "v0"
    for k, (s_t, e_t, _) in enumerate(sub_entries):
        in_i = 2 + k
        nxt = f"vs{k}"
        s_str = f"{max(0.0, s_t):.3f}"
        e_str = f"{min(dur, max(s_t + 0.08, e_t)):.3f}"
        # Snappy pop-up entrance for each Tamil subtitle pill
        filters.append(
            f"[{prev}][{in_i}:v]overlay=x=0:"
            f"y='max(0,22*(1-(t-{s_str})/0.10))':"
            f"enable='between(t,{s_str},{e_str})':eof_action=repeat[{nxt}]"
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
        "-c:a", "pcm_s16le",
        "-t", f"{dur:.3f}",
        out_clip,
    ])
    subprocess.run(cmd, check=True)
    return out_clip


def assemble_final_reel(scene_clips, scene_durs, output_path):
    total_dur = sum(scene_durs)
    scene_starts = []
    cur = 0.0
    for d in scene_durs:
        scene_starts.append(cur)
        cur += d

    concat_list = "clips_concat.txt"
    with open(concat_list, "w", encoding="utf-8") as f:
        for cp in scene_clips:
            f.write(f"file '{os.path.abspath(cp)}'\n")

    raw_concat = "reel_raw.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe 0", "-i", concat_list, "-c", "copy", raw_concat],
        check=True,
    )

    synth_bgm, sfx_path = generate_bgm_and_sfx(total_dur, scene_starts)
    bgm_input = "bgm.mp3" if os.path.exists("bgm.mp3") else synth_bgm

    # Live animated neon top progress bar + warm podcast voice EQ + BGM + SFX mix
    filter_complex = (
        f"color=c=#38bdf8:s=1080x12:r=30:d={total_dur:.3f}[bar];"
        f"[0:v][bar]overlay=x='-w+w*(t/{total_dur:.3f})':y=0:shortest=1[vout];"
        "[0:a]highpass=f=85,lowpass=f=12500,"
        "acompressor=threshold=-18dB:ratio=3:attack=5:release=60,"
        "loudnorm=I=-15:TP=-1.5:LRA=11[voice];"
        "[1:a]volume=0.14[bgm];"
        "[2:a]volume=0.30[sfx];"
        "[voice][bgm][sfx]amix=inputs=3:duration=first:dropout_transition=2:normalize=0[aout]"
    )

    subprocess.run(
        [
            "ffmpeg", "-y",
            "-i", raw_concat,
            "-stream_loop", "-1", "-i", bgm_input,
            "-i", sfx_path,
            "-filter_complex", filter_complex,
            "-map", "[vout]",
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
        ],
        check=True,
    )


def main():
    for old_file in glob.glob("reel_*.mp4"):
        os.remove(old_file)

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

    print(f"Building Animated 3D Day {day_num}: {topic}")
    text_models, image_models = discover_gemini_models()

    # Pass 1: Storyboard + natural conversational Tamil voice
    data = generate_storyboard(day_num, topic, next_topic, completed, text_models)
    voice_items = generate_scene_voices(data["scenes"])
    total_dur = sum(v["dur"] for v in voice_items)
    print(f"Pass 1 voice duration: {total_dur:.2f}s")

    # If script duration is far from 55-60s, ask Gemini to naturally adjust script length instead of warping voice speed
    if total_dur < 50.0 or total_dur > 65.0:
        hint = (
            f"Previous script spoke for {total_dur:.1f}s which is TOO SHORT. Expand each scene narration naturally by 25% so total duration hits 56-59 seconds."
            if total_dur < 50.0
            else f"Previous script spoke for {total_dur:.1f}s which is TOO LONG. Trim each scene narration naturally by 20% so total duration hits 56-59 seconds."
        )
        print("Re-tuning Tamil script naturally for exact 55-60s flow...")
        data = generate_storyboard(day_num, topic, next_topic, completed, text_models, length_hint=hint)
        voice_items = generate_scene_voices(data["scenes"])

    voice_items = gently_lock_duration(voice_items)
    scenes = data["scenes"]

    bg_paths = generate_scene_images(scenes, image_models)
    card_paths, sub_png_map = render_all_overlays(day_num, scenes, voice_items)

    scene_clips = []
    scene_durs = []
    for i in range(len(scenes)):
        print(f"Rendering animated Scene {i + 1}/{len(scenes)} ({voice_items[i]['dur']:.2f}s)...")
        clip = render_scene_clip(
            i,
            bg_paths[i],
            card_paths[i],
            sub_png_map[i],
            voice_items[i]["wav"],
            voice_items[i]["dur"],
        )
        scene_clips.append(clip)
        scene_durs.append(voice_items[i]["dur"])

    filename = f"reel_day{day_num}_{int(time.time())}.mp4"
    print("Mixing final Reel with BGM, SFX & live progress bar...")
    assemble_final_reel(scene_clips, scene_durs, filename)

    completed.append(f"Day {day_num}: {data['title']}")
    save_state({"day": day_num + 1, "completed": completed[-60:]})

    meta = {"filename": filename, "caption": data["caption"], "title": data["title"], "day": day_num}
    with open("latest_meta.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    print("Saved animated Reel:", filename)


if __name__ == "__main__":
    main()
