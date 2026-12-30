"""Editing rules for both renderers. No model calls or publishing here."""
import hashlib
import math
import re
import subprocess
import wave
from pathlib import Path

RULES = """Open with the specific tension or result in the first 4–6 spoken words.
No greetings, throat-clearing, 'mmm', 'adhu vandhu', or stand-alone intro.
Hint at a concrete final reveal in scene one without asking viewers to wait.
The first 2–4 subtitle words must name the problem or result.
Build the example through scenes 3–5. Put the strongest actionable payoff in
scene 6 (trick): give a particular fix or the exact words someone could say.
Each scene needs a concise, complete, matching sub_text readable on mute.
Use ordinary words, no emojis in subtitles, 2+ words per scene.
No requests to follow, like, share, comment, subscribe or save anywhere, including
badges and the post caption. The editor supplies one action at the end.
Scene 7 is a short placeholder with a heading, speech and subtitle, 6 words each."""

KINDS = ["hook", "title", "point", "point", "point", "trick", "cta"]
# The closing action is authored once and shown in both languages.
ENDINGS = {
    "save": ("SAVE THIS", "அடுத்த முறை தேவைப்படும்போது பார்க்க, இந்த ரீலை சேவ் பண்ணிக்கோங்க.",
             "Save this Reel for the next time you need it.", "For next time"),
    "comment": ("YOUR TURN", "நீங்க என்ன சொல்லுவீங்கன்னு கமெண்ட்ல சொல்லுங்க.",
                "Comment with the words you would use.", "What would you say?"),
    "follow": ("@wordsof.barani", "இன்னும் இதுபோல தெரிஞ்சுக்க வேர்ட்ஸ் ஆஃப் பரணியை ஃபாலோ பண்ணுங்க.",
               "Follow @wordsof.barani for more stories like this.", "@wordsof.barani"),
}
GREET = re.compile(r"^[\W_]*(?:hi|hello|hey|hai|vanakkam|ஹாய்|ஹலோ|வணக்கம்)(?![\w\u0B80-\u0BFF])"
                   r"(?:[\s,!]+(?:guys|friends|everyone|makkale|கைஸ்|மக்களே|நண்பர்களே))?[\W_]*", re.I)
FILLER = re.compile(r"(?<![\w\u0B80-\u0BFF])(?:h?m{2,}|u+h+|u+m+|ஹ்?(?:ம்)+|(?:ம்){2,}|அது\s+வந்து|"
                    r"adh?u\s+van(?:dh|th|d)u)(?![\w\u0B80-\u0BFF])[, …]*", re.I)
# Recognize audience requests, while allowing phrases such as "save a file".
ASK = re.compile(r"(?:^|[.!?]\s+)(?:please\s+)?(?:save it|tag someone|share with|follow for|comment (?:yes|no)|drop a comment)\b"
                 r"|\b(?:save|share|follow|subscribe|like|comment|tag|repost|dm)"
                 r"(?:[\s-]+(?:(?:this|the reel|me|us|for more|below|now|to|a friend|your answer|your friends|and)\b|@|pan\w*|seiy\w*|soll\w*)|[!.,]*$)"
                 r"|(?<![\w\u0B80-\u0BFF])(?:சேவ்|ஷேர்|ஃ?பாலோ|கமெண்ட்|கமென்ட்|லைக்|சப்ஸ்கிரைப்|பகிருங்க|பின்தொடருங்)"
                 r"|(?:save|share|like|comment|follow)\s*பண்ண|#(?:follow|like|comment|share|save)(?:me|this)?\b", re.I)


def clean(s, start=False):
    s = FILLER.sub(" ", str(s)).strip(" ,…")
    if start:
        s = GREET.sub("", s, count=1)
    return " ".join(s.split())


def edit_script(data, kind):
    scenes = data["scenes"]
    if [s.get("kind") for s in scenes] != KINDS:
        raise ValueError("Require hook, title, three points, payoff, and ending")
    for i, scene in enumerate(scenes[:-1]):
        for key in ("voice_text", "sub_text", "headline"):
            line = clean(scene.get(key) or "", i == 0)
            if not line or (key == "sub_text" and len(line.split()) < 2):
                raise ValueError("Scene lacks readable narration or captions")
            if ASK.search(line) or (i == 0 and GREET.search(line)):
                raise ValueError("Unexpected greeting or audience request")
            scene[key] = line
        scene["kicker"] = clean(scene.get("kicker") or "", i == 0)
        if ASK.search(scene["kicker"]):
            scene["kicker"] = ""
        if not isinstance(scene.get("sub_highlights"), list):
            scene["sub_highlights"] = []
        elements = scene.get("elements") or []
        if not isinstance(elements, list) or not all(isinstance(e,dict) for e in elements):
            raise ValueError("Invalid visual elements")
        scene["elements"] = elements
        for el in elements:
            if el.get("type") == "cta_buttons" or any(
                ASK.search(str(v)) for value in el.values()
                for v in (value if isinstance(value, list) else [value])
            ):
                raise ValueError("Unexpected CTA on a card")
    tech = kind == "tech"
    scenes[0]["kicker"] = "THE FIX AT THE END" if tech else "ONE LINE AT THE END"
    scenes[5]["kicker"] = "THE FIX" if tech else "TRY THESE WORDS"
    action = {"tech": "save", "relationship": "comment", "psychology": "follow"}[kind]
    title, voice, sub, label = ENDINGS[action]
    el = ({"type": "badge_pill", "text": label} if tech else
          {"type": "chat_bubble", "side": "right", "text": label})
    scenes[-1] = dict(kind="cta", step=0, headline=title, voice_text=voice, sub_text=sub,
                      sub_highlights=[action], kicker="", elements=[el])
    # Strip stale promo lines from authored or model-generated post copy.
    lines = [ln for ln in data.get("caption","").splitlines() if not ASK.search(ln.strip())]
    caption = "\n".join(lines).strip().replace("@wirdsof.barani", "@wordsof.barani")
    if not caption or caption.startswith("#"):
        caption = scenes[0]["headline"] + "\n" + caption
    data["caption"] = caption
    return action


def caption_groups(text, seconds, measure=None):
    """Balance phrases at punctuation, keeping long words large and legible."""
    words = text.split()
    n = len(words)
    if n < 2 or not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("Caption must have at least two words and a duration")
    count = min(n // 2, max(math.ceil(n/4), math.ceil(seconds / 2.5)))
    ideal = n / count
    # Optimize the whole sequence. A greedy split can strand one word or leave
    # five long transliterated words together at the end of a scene.
    cost = [math.inf] * (n+1)
    cuts = [0] * n
    cost[n] = 0
    for pos in reversed(range(n-1)):
        for end in range(pos+2, min(n,pos+5)+1):
            if not math.isfinite(cost[end]):
                continue
            group = words[pos:end]
            size = measure(group)[1] if measure else 72
            if size < 42:
                continue
            pause = words[end-1].endswith((".", "!", "?", ",", "…"))
            score = (len(group)-ideal)**2/ideal + 0.6 - 1.25*pause
            score += max(0, 60-size)**2 / 36 + cost[end]
            if score < cost[pos]:
                cost[pos], cuts[pos] = score, end
    if not cuts[0]:
        raise ValueError("Caption contains an overlong word")
    pos = 0
    while pos < n:
        yield words[pos:cuts[pos]]
        pos = cuts[pos]


def _stamp(cs):
    return f"{cs//360000}:{cs//6000%60:02}:{cs//100%60:02}.{cs%100:02}"


ASS = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,72,&H00FFFFFF,&H00FFFFFF,&H00180F0C,&H70000000,-1,0,0,0,100,100,0,0,1,4,2,5,0,0,0,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def write_captions(path, scenes, timings, kind, accent):
    """One continuous subtitle track, independent of the scene image layers."""
    from PIL import ImageFont
    if len(scenes) != 7 or len(timings) != len(scenes):
        raise ValueError("Caption timeline has missing scenes")
    font = ImageFont.truetype("DejaVuSans-Bold.ttf", 72)
    widths = {}
    def width(words):
        text = " ".join(words)
        if text not in widths:
            widths[text] = font.getlength(text)
        return widths[text]

    def layout(group):
        # At most two lines inside the safe column, away from right-side buttons.
        if width(group) <= 820:
            return 0, 72
        widest, split = min((max(width(group[:k]),width(group[k:])), k)
                            for k in range(1, len(group)))
        return split, min(72, math.floor(72*820 / widest))

    bgr = accent[5:7] + accent[3:5] + accent[1:3]
    if not re.fullmatch(r"[0-9a-fA-F]{6}", bgr):
        raise ValueError("Invalid highlight colour")
    y = 1410 if kind == "tech" else 325
    lines, longest, last = [], 0, 0
    for scene, (start, end, duration) in zip(scenes, timings):
        clean_text = re.sub(r"[{}\\\x00-\x1f]", " ", scene["sub_text"])
        groups = list(caption_groups(clean_text, duration, layout))
        marks = {str(w).strip(".,?!").casefold() for w in scene.get("sub_highlights", [])}
        for j, group in enumerate(groups):
            a = round(100*(start+duration*j/len(groups)))
            b = round(100*(start+duration*(j+1)/len(groups)))
            if not 2 <= len(group) <= 5 or b-a < 35:
                raise ValueError("Unreadable caption density")
            split, size = layout(group)
            focus = next((i for i,w in enumerate(group) if w.strip(".,?!").casefold() in marks),
                         max(range(len(group)), key=lambda i: len(group[i])))
            # Keep an unusually slow phrase visible while moving its single accent.
            beats = math.ceil((b-a)/250)
            for beat in range(beats):
                left = a + round((b-a)*beat/beats)
                right = a + round((b-a)*(beat+1)/beats)
                if left != last or not 0 < right-left <= 250:
                    raise ValueError("Discontinuous or static caption timeline")
                last = right
                longest = max(longest, right-left)
                words = list(group)
                h = (focus+beat) % len(group)
                words[h] = r"{\c&H" + bgr + "&}" + words[h] + r"{\c&HFFFFFF&}"
                line = " ".join(words) if not split else " ".join(words[:split])+r"\N"+" ".join(words[split:])
                tag = r"{\an5\pos(500,"+str(y)+r")\fs"+str(size)+"}"
                lines.append(f"Dialogue: 0,{_stamp(left)},{_stamp(right)},Default,,0,0,0,,{tag}{line}")
        if last != round(end*100):
            raise ValueError("Captions out of sync")
    Path(path).write_text(ASS + "\n".join(lines)+"\n", encoding="utf-8")
    return {"caption_events":len(lines), "first_caption_cs":round(timings[0][0]*100), "longest_beat_cs":longest, "caption_end_cs":last}


def silence(path, minimum=.45):
    log = subprocess.run(["ffmpeg","-hide_banner","-nostats","-i",str(path),"-vn",
                          "-af",f"silencedetect=noise=-42dB:d={minimum}","-f","null","-"],
                         capture_output=True, text=True, check=True).stderr
    starts = re.findall(r"silence_start: ([\d.]+)",log)
    ends = re.findall(r"silence_end: ([\d.]+)",log)
    return [(float(a),float(b)) for a,b in zip(starts,ends)]


def tighten_voice(src, dst):
    """Cut only the centres of long low-energy gaps, keeping word edges intact."""
    gaps = silence(src, .18)
    if not gaps:
        return src
    with wave.open(str(src),"rb") as reader:
        params = reader.getparams()
        frames = reader.readframes(params.nframes)
    rate = params.framerate
    stride = params.sampwidth * params.nchannels
    total = params.nframes / rate
    pieces, cursor = [], 0
    for a,b in gaps:
        if b-a < .45 and a > .01 and b < total-.01:
            continue
        left = 0 if a <= .01 else round((a+.09)*rate)
        right = params.nframes if b >= total-.01 else round((b-.09)*rate)
        if right > left:
            pieces.append(frames[cursor*stride:left*stride])
            cursor = right
    pieces.append(frames[cursor*stride:])
    if sum(map(len,pieces)) < stride * rate:
        raise ValueError("Narration has no usable speech")
    with wave.open(str(dst),"wb") as writer:
        writer.setparams(params)
        writer.writeframes(b"".join(pieces))
    return dst


def check_voice(path, duration):
    for a,b in silence(path, .55):
        if a < .05 or b < duration-.05 or b-a > 1.2:
            raise ValueError("Long gap in edited narration")


def media_checks(filename):
    # Ignore the progress bar and presenter. Check actual encoded frames and mono audio.
    log = subprocess.run(["ffmpeg","-hide_banner","-nostats","-threads","2","-i",str(filename),
                          "-vf","crop=920:1440:40:270,scale=460:720,freezedetect=n=-55dB:d=3",
                          "-af","aformat=channel_layouts=mono,volumedetect","-f","null","-"],
                         capture_output=True,text=True,check=True).stderr
    if "freeze_start:" in log:
        raise ValueError("Visible content froze for three seconds")
    m = re.search(r"mean_volume: (-?[\d.]+) dB",log)
    if not m or float(m[1]) < -35:
        raise ValueError("Mono output is too quiet")
    return round(float(m[1]),2)


# Immutable release files already rendered before the editor shipped.
PREPARED = {
    "2026-12-30-1630": "4790da089eab9f2ba992d68b6dcc87b3c30b837928c8aabfe108364f4e67e738",
    "2026-12-30-2030": "b9b8f416dafe33d45ef8c1ef8099371dd206d6d3dfc5cedc2718158e5ff5fcc6",
}


def validate_report(meta, digest):
    q = meta.get("edit_checks")
    if not q:
        if digest and PREPARED.get(meta.get("scheduled_slot")) == digest:
            return
        raise ValueError("Missing edit checks")
    if not (q.get("version")==1 and q.get("sha256")==digest
            and q.get("caption_sha256")==hashlib.sha256(meta["caption"].encode()).hexdigest()
            and q.get("action") in ENDINGS and q.get("hook") and q.get("payoff")
            and not GREET.search(q["hook"]) and q.get("first_caption_cs")==0
            and 0 < q.get("longest_beat_cs",0) <= 250 and q.get("caption_events",0) >= 24
            and 5800 <= q.get("caption_end_cs",0) <= 6000 and q.get("mono_db",-100) >= -35):
        raise ValueError("Edited Reel did not pass pre-publication checks")
