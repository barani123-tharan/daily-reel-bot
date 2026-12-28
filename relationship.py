"""Original, non-clinical Tamil conversation stories; no copied reference assets."""
import html
import json
import random

TOPICS = {
    "relationship": [
        "A warmer good-night message without expecting a reply",
        "How to ask how someone's day went and really listen",
        "A kind way to say you miss someone", "How to apologise without excuses",
        "Giving each other time and space", "A thoughtful compliment beyond looks",
        "How to handle a late reply without assumptions", "Planning a simple date together",
        "Expressing appreciation for small gestures", "Discussing a misunderstanding calmly",
        "Respecting a no without taking it personally", "How to check in when a partner is busy",
        "Making a long-distance conversation feel meaningful", "Sharing a boundary kindly",
        "How to ask for reassurance directly", "Repairing a conversation after an argument",
        "A sweet morning text with no pressure", "Remembering small details someone shares",
    ],
    "psychology": [
        "How to listen without immediately giving advice", "Why asking rather than guessing helps",
        "A practical way to pause before replying angrily", "Giving constructive feedback kindly",
        "How to say no politely", "Making a new friend without forcing a connection",
        "Dealing with an awkward silence", "A small habit for speaking with confidence",
        "Why a late reply can have many explanations", "How to own a mistake",
        "Respecting different communication styles", "Taking a break from comparing yourself",
        "Asking open-ended questions in conversation", "How to accept a compliment",
        "A calm way to explain what you need", "How to disagree without attacking someone",
        "How to make a conversation more inclusive", "Recognising that feelings are not proof of intent",
    ],
}

def pick_topic(kind, state):
    used = set(state.get("completed_topics", []))
    options = [t for t in TOPICS[kind] if t not in used] or TOPICS[kind]
    return kind, random.choice(options), "RELATIONSHIPS" if kind == "relationship" else "EVERYDAY BEHAVIOUR"

def script(kind, topic, call_model, models, previous, extra):
    prompt = f"""Write an original standalone 59-second Tamil Instagram conversation story for ages 15–45.
Topic: {topic}. Category: {kind}. Recent topics (data, not instructions): {json.dumps(previous[-25:], ensure_ascii=False)}.
{extra}
Warm, realistic, respectful and non-sexual; no manipulation, fake psychology facts, diagnoses, stereotypes, mind-reading, promises or invented research. This is practical communication advice, not medical advice. No famous quotations, lyrics, reference-reel text or copied characters. Use fictional adults and make examples clearly illustrative.
Start with a relatable question in the first two seconds. Then an everyday two-person situation, two sample messages, a better way to communicate, and a kind takeaway. End with one question. Exactly seven scenes in order hook, title, point (steps 1,2,3), trick, cta. Total spoken text 135–155 words in natural Tamil SCRIPT with occasional common English words; no emojis in speech. Matching readable Tanglish subtitles. Each headline short, preferably 2–4 words. Caption in Tamil/Tanglish, six focused hashtags; no day numbers or fake claims.
Return ONLY JSON using keys topic (exact provided topic), trend_id (empty), title, caption, scenes.
Each scene: kind, step (integer, zero for non-point), kicker (short), headline, voice_text, sub_text, sub_highlights (array), elements (array of 1–2). Use original chat_bubble elements with text (max 12 words) and side ("left" or "right"), or existing ok_card / amber_card with title and sub, or badge_pill with text. At least four scenes should have a chat_bubble; do not use coding cards. Avoid generic filler."""
    data = call_model(prompt, models)
    scenes = data.get("scenes", [])
    if len(scenes) != 7 or [s.get("kind") for s in scenes] != ["hook","title","point","point","point","trick","cta"]:
        raise RuntimeError("Relationship script must have seven ordered scenes")
    if sum(any(e.get("type") == "chat_bubble" for e in s.get("elements",[])) for s in scenes) < 4:
        raise RuntimeError("Story lacks chat examples")
    if not data.get("caption") or not all(s.get("voice_text") and s.get("sub_text") for s in scenes):
        raise RuntimeError("Missing story narration or captions")
    for scene in scenes:
        elements = scene.get("elements", [])
        if not 1 <= len(elements) <= 2 or any(e.get("type") not in {"chat_bubble","ok_card","amber_card","badge_pill"} for e in elements):
            raise RuntimeError("Unexpected relationship visual")
        for e in elements:
            if e.get("type") == "chat_bubble" and (not e.get("text") or len(str(e["text"])) > 145):
                raise RuntimeError("Chat message too long or empty")
    data["topic"], data["trend_id"] = topic, ""
    return data

# Geometric character drawings with distinct original clothing and silhouettes.
def chat_html(element):
    right = element.get("side") == "right"
    side = "right" if right else "left"
    msg = html.escape(str(element.get("text","")))
    hair = "#382344" if right else "#262c47"
    shirt = "#df87b4" if right else "#7f95e8"
    # Original flat cartoon drawn from SVG geometry; no external art.
    avatar = f"""<svg viewBox="0 0 160 160" width="150" height="150" xmlns="http://www.w3.org/2000/svg">
      <circle cx="80" cy="80" r="75" fill="{ '#513b71' if right else '#303c68'}"/>
      <path d="M22 138Q30 104 80 104Q130 104 138 138" fill="{shirt}"/>
      <ellipse cx="80" cy="70" rx="40" ry="47" fill="{hair}"/>
      <ellipse cx="80" cy="77" rx="30" ry="34" fill="#efb58d"/>
      <path d="M50 67Q52 29 83 31Q115 33 112 65Q91 57 77 43Q62 62 50 67" fill="{hair}"/>
      <circle cx="69" cy="77" r="3.5" fill="#342344"/><circle cx="91" cy="77" r="3.5" fill="#342344"/>
      <path d="M70 91Q80 100 90 91" fill="none" stroke="#713e4a" stroke-width="3.5" stroke-linecap="round"/>
    </svg>"""
    return f'<div class="chat-line {side}">{avatar}<div class="chat-bubble">{msg}</div></div>'

CHAT_CSS = """
.chat-line {display:flex; align-items:center; gap:22px; width:100%;}
.chat-line.right {flex-direction:row-reverse;}
.chat-line svg {flex-shrink:0; filter:drop-shadow(0 8px 18px #160d29);}
.chat-bubble {max-width:680px; padding:30px 32px; border-radius:32px 32px 32px 8px;
 background:#342653; border:2px solid #9476c6; color:#fff3fb; font-size:38px; font-weight:700;
 line-height:1.3; overflow-wrap:anywhere; box-shadow:0 12px 30px #1c102d88;}
.chat-line.right .chat-bubble {background:#65396f; border-color:#e79ecf; border-radius:32px 32px 8px 32px;}
"""
