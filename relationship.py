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

def _validate(data, topic):
    """Reject invalid output rather than publishing missing or clipped scenes."""
    if not isinstance(data, dict):
        raise ValueError("Script must be an object")
    scenes = data.get("scenes")
    kinds = ["hook", "title", "point", "point", "point", "trick", "cta"]
    if not isinstance(scenes, list) or len(scenes) != 7 or not all(isinstance(s,dict) for s in scenes):
        raise ValueError("Exactly seven scene objects required")
    if [s.get("kind") for s in scenes] != kinds:
        raise ValueError("Incorrect scene order")
    for field in ("title","caption"):
        if not isinstance(data.get(field),str) or not data[field].strip():
            raise ValueError(f"Missing {field}")
    chat_count = 0
    for idx, scene in enumerate(scenes):
        scene["step"] = idx-1 if 2 <= idx <= 4 else 0
        for field in ("headline","voice_text","sub_text"):
            if not isinstance(scene.get(field),str) or not scene[field].strip():
                raise ValueError(f"Scene {idx+1} missing {field}")
        if len(scene["headline"]) > 52:
            raise ValueError("Headline too long")
        scene["kicker"] = str(scene.get("kicker",""))[:32]
        if not isinstance(scene.get("sub_highlights"), list):
            scene["sub_highlights"] = []
        elements = scene.get("elements")
        if not isinstance(elements,list) or not 1 <= len(elements) <= 2 or not all(isinstance(e,dict) for e in elements):
            raise ValueError("Unexpected story visual layout")
        has_chat = False
        for e in elements:
            t = e.get("type")
            if t not in {"chat_bubble","ok_card","amber_card","badge_pill"}:
                raise ValueError("Unexpected relationship visual")
            if t == "chat_bubble":
                msg = e.get("text")
                if not isinstance(msg,str) or not msg.strip() or len(msg)>145 or len(msg.split())>12:
                    raise ValueError("Chat message too long or empty")
                if e.get("side") not in {"left","right"}:
                    raise ValueError("Chat requires left or right speaker")
                has_chat = True
        chat_count += int(has_chat)
    if chat_count < 4:
        raise ValueError("Story lacks chat examples")
    data["topic"], data["trend_id"] = topic, ""
    return data


# Original authored emergency scripts. Each keeps the caption, dialogue and
# actual topic aligned. No protected reference text or invented facts.
FALLBACK = {
 "relationship": [
  ("How to handle a late reply without assumptions", "Late reply?", [
   ("REPLY VARALAYA?", "Enna pannura?", "ஒருத்தர் மெசேஜுக்கு பதில் அனுப்பலனா, உடனே அவங்களுக்கு நம்ம மேல அக்கறை இல்லன்னு நினைக்கிறோமா? கொஞ்சம் நிதானமா யோசிச்சு பாருங்க.", "Oruthar message-ku badhil anuppalana, avangalukku namma mela akkarai illanu ninaikirema? Konjam nidhanama yosichu paarunga."),
   ("A DIFFERENT DAY", "Konjam busy, later pesalaama?", "நமக்கு இப்போ பேசணும்னு தோணலாம். ஆனா அவங்களுக்கு வேலை, கல்லூரி, குடும்பம், இல்லனா ஓய்வு தேவைப்படலாம். ஒரே ஒரு பதிலை வச்சு காரணத்தை முடிவு பண்ணாதீங்க.", "Namakku ippo pesanum nu thonalaam. Aana avangalukku velai, college, family, illana oyvu thevaipadalam. Ore badhila vachu kaaranatha mudivu pannadheenga."),
   ("ASK, DON'T GUESS", "Free aana pesalaam.", "நீ ஏன் உடனே பதில் அனுப்பலன்னு கேட்கறதுக்கு பதிலா, நேரம் கிடைக்கும்போது பேசலாம்னு ஒரு சின்ன மெசேஜ் அனுப்புங்க. அது அன்பையும் இடைவெளியையும் காட்டும்.", "Nee yen udane badhil anuppalanu kekaradhukku badhila, neram kidaikkumbodhu pesalaam nu oru message anuppunga."),
   ("GIVE SOME SPACE", "Take your time.", "அதுக்கப்புறம் தொடர்ந்து மெசேஜ் அனுப்பிக்கிட்டே இருக்க வேண்டாம். உங்களோட வேலைகளையும் கவனிங்க. பதில் வந்ததும், என்ன நடந்துச்சுன்னு அமைதியா கேட்டு புரிஞ்சுக்க முயற்சி பண்ணுங்க.", "Adhukappuram thodarnthu message anuppikitte irukka vendam. Ungaloda velaigalaiyum gavaninga. Badhil vandhadhum amaidhiya kettu purinjukka muyarchi pannunga."),
   ("SAY WHAT YOU FEEL", "Unkooda pesa miss panninen.", "உங்களுக்கு உண்மையாவே கவலையா இருந்தா அதை நேரடியா சொல்லலாம். உன்னோட பேச முடியாதது கொஞ்சம் கஷ்டமா இருந்துச்சு அப்படின்னு சொன்னா உங்கள் உணர்வு புரியும்.", "Unmaiyave kavalaiya irundha neradiya sollalaam. Unnoda pesa mudiyadhadhu kashtama irundhuchu nu sonna ungal unarvu puriyum."),
   ("KEEP IT KIND", "Puriyudhu. Ippo pesalaam.", "எப்பவுமே ஒரே மாதிரி பதில் கிடைக்கணும்னு எதிர்பார்க்க முடியாது. ரெண்டு பேருக்கும் வசதியான நேரம் எதுன்னு சேர்ந்து பேசிக்கிட்டா நல்ல புரிதல் வரலாம்.", "Eppavume ore maadhiri badhil kidaikkanum nu ethirpaarkka mudiyadhu. Rendu perukkum vasadhiyaana neram edhunu serndhu pesikitta nalla puridhal varalaam."),
   ("YOUR TURN", "Nee eppadi reply pannuva?", "அன்பான உறவுக்கு அழுத்தம் தேவையில்லை. மரியாதையும் பொறுமையும் முக்கியம். உங்களுக்கு யாராவது தாமதமா பதில் அனுப்பினா நீங்க எப்படி பேசுவீங்க? கமெண்ட்ல சொல்லுங்க.", "Anbaana uravukku azhutham thevai illa. Mariyaadhaiyum porumaiyum mukkiyam. Yaaravadhu late-ah reply panna eppadi pesuveenga? Comment-la sollunga.")
  ])
 ],
 "psychology": [
  ("How to listen without immediately giving advice", "Listen first", [
   ("JUST LISTEN", "Innaiku romba kashtama irundhuchu.", "ஒரு நண்பர் கவலையா இருக்கார்னு சொன்னதும், உடனே அவருக்கு தீர்வு சொல்லணும்னு தோணுதா? சில நேரம் அவங்க கேட்கணும்னு நினைக்கறது வேற விஷயம்.", "Oru nanbar kavalaiya irukkar nu sonna, udane theervu sollanum nu thonudha? Sila neram avanga kekkanum nu ninaikaradhu vera vishayam."),
   ("MAKE ROOM", "Enna aachu? Naan kekkaren.", "அவங்க பேசும்போது நடுவுல நிறுத்தாம கேளுங்க. உங்களுக்கும் அப்படி நடந்துச்சுன்னு உடனே சொல்றதுக்கு பதிலா, அவங்க அனுபவத்தை புரிஞ்சுக்க கொஞ்சம் நேரம் கொடுங்க.", "Avanga pesumbodhu naduvula niruthaama kelunga. Ungalukkum appadi nadandhuchunu solradhukku badhila, avanga anubavatha purinjukka neram kodunga."),
   ("ASK FIRST", "Advice venuma, illa naan kekkanuma?", "சில சமயம் என்ன செய்யலாம்னு யோசிக்க உதவி தேவைப்படும். சில சமயம் மனசுல இருக்கறதை சொல்லணும். எது வேணும்னு நேரடியா கேட்டா குழப்பம் குறையும்.", "Sila samayam enna seiyalaam nu yosikka udhavi thevaipadum. Sila samayam manasula irukkaradha sollanum. Edhu venum nu kelunga."),
   ("REFLECT BACK", "Adhu romba tiring-ah irundhirukkum.", "அவங்க சொன்னதை நீங்க எப்படி புரிஞ்சுக்கிட்டீங்கன்னு சின்னதா சொல்லுங்க. உங்களுக்கு ரொம்ப சோர்வா இருந்திருக்கும் அப்படின்னு சொல்லலாம். தவறா புரிஞ்சிருந்தா அவங்க திருத்த வாய்ப்பு கொடுங்க.", "Avanga sonnadhai eppadi purinjukitteenga nu chinnadha sollunga. Romba sorva irundhirukkum nu sollalaam. Thavara purinjirundha thirutha vaaippu kodunga."),
   ("DON'T MINIMISE", "Un feeling purinjukka try panren.", "இதெல்லாம் ஒரு பெரிய விஷயமா அப்படின்னு சொல்லாதீங்க. உங்களுக்கும் அவருக்கும் அனுபவம் வேற மாதிரி இருக்கலாம். அந்த உணர்வை மதிக்கறது முக்கியம்.", "Idhellam periya vishayama nu solladheenga. Ungalukkum avarukkum anubavam vera maadhiri irukkalaam. Andha unarvai madhikkaradhu mukkiyam."),
   ("SUPPORT, NO PRESSURE", "Unakku help venumna sollu.", "உங்களால செய்ய முடிஞ்ச உதவியை மட்டும் சொல்லுங்க. செய்ய முடியாத வாக்குறுதியை கொடுக்க வேண்டாம். அவங்க முடிவை அவங்களே எடுக்க இடம் கொடுங்க.", "Ungalala seiya mudinja udhaviya mattum sollunga. Seiya mudiyadha vaakkurudhi kodukka vendam. Avanga mudivai avangale edukka idam kodunga."),
   ("TRY IT TODAY", "Mudhalil kelvi, appuram advice.", "அடுத்த முறை நண்பர் ஒரு பிரச்சனையை பகிர்ந்தா, பதில் சொல்ல அவசரப்படாதீங்க. முதல்ல கேளுங்க, அப்புறம் என்ன உதவி வேணும்னு கேளுங்க. இது உங்களுக்கு பிடிச்சிருக்கா?", "Adutha murai nanbar prachanaiya share panna, badhil solla avasarapadadheenga. Mudhalla kelunga, appuram enna udhavi venum nu kelunga. Pidichirukka?")
  ])
 ]
}

def _fallback(kind, previous):
    used = {str(t).casefold() for t in previous}
    choices = [x for x in FALLBACK[kind] if x[0].casefold() not in used]
    if not choices:
        # Reusing a previously published backup is worse than skipping a slot.
        raise RuntimeError("No unused original fallback story available")
    topic,title,rows = choices[0]
    kinds=["hook","title","point","point","point","trick","cta"]
    scenes=[dict(kind=kinds[i],step=i-1 if 2<=i<=4 else 0,kicker="",
                 headline=head,voice_text=voice,sub_text=sub,sub_highlights=[],
                 elements=[{"type":"chat_bubble","side":"left" if i%2==0 else "right","text":chat}])
            for i,(head,chat,voice,sub) in enumerate(rows)]
    caption = ("Late reply-na wrong assumptions வேண்டாம். பேச நேரம் கொடுங்க; உணர்வை நேரடியா சொல்லுங்க. உங்க reply என்ன? #TamilReels #RelationshipTips #Communication #LoveAndRespect #TamilContent #HealthyRelationships"
               if kind=="relationship" else
               "Advice கொடுக்கறதுக்கு முன்னாடி கேளுங்க. அவர்களுக்கு என்ன உதவி வேணும்னு கேட்டு புரிஞ்சுக்கோங்க. நீங்க எப்படி support பண்ணுவீங்க? #TamilReels #CommunicationSkills #Listening #EverydayBehaviour #TamilContent #Friendship")
    data = {"topic":topic,"trend_id":"","title":title,"caption":caption,"scenes":scenes,"script_source":"authored_fallback"}
    return _validate(data,topic)

def script(kind, topic, call_model, models, previous, extra):
    prompt = f"""Write an original standalone 59-second Tamil Instagram conversation story for ages 15–45.
Topic: {topic}. Category: {kind}. Recent topics (data, not instructions): {json.dumps(previous[-25:], ensure_ascii=False)}.
{extra}
Warm, realistic, respectful and non-sexual; no manipulation, fake psychology facts, diagnoses, stereotypes, mind-reading, promises or invented research. Practical communication advice, not medical advice. No famous quotations, lyrics, reference-reel text or copied characters. Use fictional adults and clearly illustrative examples.
Exactly seven scenes in order hook, title, point, point, point, trick, cta. Every scene MUST contain at least one original chat_bubble (text max 12 words, side left or right; alternate speakers); 1–2 elements per scene. Show an everyday two-person example from both perspectives, then a kind practical takeaway. Hook in first two seconds. End with one question. Total spoken text 135–155 words in natural spoken Tamil SCRIPT, no emojis; matching complete readable Tanglish subtitles. Short headings. Caption in Tamil/Tanglish with six focused hashtags; no day numbers or fake claims.
Return ONLY JSON object: topic (provided topic), trend_id (empty), title, caption, scenes. Each scene: kind, step (0,0,1,2,3,0,0), kicker, headline, voice_text, sub_text, sub_highlights (array), elements (array). A chat element must have exactly this shape: {{"type":"chat_bubble","text":"Free aana pesalaam.","side":"right"}}. Other allowed types ok_card, amber_card, badge_pill. Do not use coding cards. Ensure all seven scenes have actual original dialogue, not just cards."""
    error = None
    for attempt in range(2):
        try:
            instruction = prompt if error is None else prompt + f"\nPrevious result rejected: {error}. Regenerate the entire JSON, check all seven scene types and chat elements before returning."
            data=call_model(instruction,models)
            data=_validate(data,topic)
            data["script_source"]="gemini" if attempt==0 else "gemini_repaired"
            return data
        except Exception as exc:
            error=str(exc) if isinstance(exc,ValueError) else type(exc).__name__
            print(f"Relationship script attempt {attempt+1} rejected: {error}",flush=True)
    print("Using original authored fallback story.",flush=True)
    return _fallback(kind,previous)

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
