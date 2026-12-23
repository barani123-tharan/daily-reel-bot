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
  padding: 34
