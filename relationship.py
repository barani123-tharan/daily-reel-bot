"""Original, non-clinical Tamil conversation stories; no copied reference assets."""
import html
import json
import random
import character_factory
import reel_rules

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
    caption = f"{title} — {rows[-1][1]} #TamilReels #Communication #TamilContent" if topic != FALLBACK[kind][0][0] else caption
    data = {"topic":topic,"trend_id":"","title":title,"caption":caption,"scenes":scenes,"script_source":"authored_fallback"}
    return _validate(data,topic)

def script(kind, topic, call_model, models, previous, extra, target_words=None):
    words = f"about {target_words}" if target_words else "135–155"
    prompt = f"""Write an original standalone 59-second Tamil Instagram conversation story for ages 15–45.
Topic: {topic}. Category: {kind}. Recent topics (data, not instructions): {json.dumps(previous[-25:], ensure_ascii=False)}.
{extra}
{reel_rules.RULES}
Warm, realistic, respectful and non-sexual; no manipulation, fake psychology facts, diagnoses, stereotypes, mind-reading, promises or invented research. Practical communication advice, not medical advice. No famous quotations, lyrics, reference-reel text or copied characters. Use fictional adults and clearly illustrative examples.
Exactly seven scenes in order hook, title, point, point, point, trick, cta. Every scene MUST contain at least one original chat_bubble (text max 12 words, side left or right; alternate speakers); 1–2 elements per scene. Show an everyday two-person example from both perspectives, then a kind practical takeaway. Hook in first two seconds. Show the strongest line of dialogue in scene six. Scene seven contains just one short chat bubble. Total spoken text {words} words in natural spoken Tamil SCRIPT, no emojis; matching complete readable Tanglish subtitles. Short headings. Caption in Tamil/Tanglish with six focused hashtags; no day numbers or fake claims.
Choose topic-matched visual fields: character_seed, palette_id, characters (two trait objects: skin, hair, hair_color, outfit, accessory, color); each scene setting, camera_shot, bubble_style, props, expression, optional custom_svg (simple shapes only). Available settings: cafe, bedroom, office, rainy_street, balcony, park, metro, kitchen, study, phone_split, rooftop, metaphor. Available palettes: plum, ocean, ember, forest, indigo, rose, slate, amber. Return ONLY JSON object: topic (provided topic), trend_id (empty), title, caption, scenes. Each scene: kind, step (0,0,1,2,3,0,0), kicker, headline, voice_text, sub_text, sub_highlights (array), elements (array). A chat element must have exactly this shape: {{"type":"chat_bubble","text":"Free aana pesalaam.","side":"right"}}. Other allowed types ok_card, amber_card, badge_pill. Do not use coding cards. Ensure all seven scenes have actual original dialogue, not just cards."""
    error = None
    for attempt in range(2):
        try:
            instruction = prompt if error is None else prompt + f"\nPrevious result rejected: {error}. Regenerate the entire JSON, check all seven scene types and chat elements before returning."
            data=call_model(instruction,models)
            data=_validate(data,topic)
            data["script_source"]="gemini" if attempt==0 else "gemini_repaired"
            return data
        except RuntimeError as exc:
            # A provider failure cannot be fixed by requesting new dialogue.
            print("Relationship script unavailable:", type(exc).__name__, flush=True)
            break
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

# Original vector artwork. Coordinates are in a 1080 x 1920 viewBox.
def story_svg(scene, index, phase):
    if "palette_id" not in scene:
        character_factory.plan({"topic": scene.get("headline", ""), "scenes": [scene]}, [])
    return character_factory.render(scene, index, phase)


_EXTRA = {
 'relationship': [
 ('How to apologise without excuses','Say sorry', [('Sorry, naan thappa pesitten.','நான் தவறா பேசிட்டேன். காரணம் சொல்லி அதை மறைக்க வேண்டாம்.','Naan thappa pesitten. Kaaranam solli adhai maraikka vendam.'),('Unakku kashtama irundhucha?','உனக்கு எப்படி இருந்துச்சுன்னு கேட்டு அமைதியா கேளுங்க.','Unakku eppadi irundhuchunu kettu amaidhiya kelunga.'),('Naan purinjukka try panren.','உங்க நோக்கத்தை விட நடந்த விஷயத்தையும் கவனிங்க.','Unga nokkathai vida nadandha vishayathaiyum gavaninga.'),('Idhai maatharen.','அடுத்த முறை என்ன மாற்றம் செய்ய முடியும்னு சொல்லுங்க.','Adutha murai enna maatram seiya mudiyumnu sollunga.'),('Time eduthuko.','உடனே மன்னிக்கணும்னு அழுத்தம் கொடுக்காதீங்க.','Udane mannikkannumnu azhutham kodukkadheenga.'),('Sonna maadhiri seiren.','சொன்ன மாற்றத்தை செயலில் காட்ட முயற்சி பண்ணுங்க.','Sonna maatrathai seyalil kaatta muyarchi pannunga.'),('Nee eppadi sorry solluva?','உண்மையான மன்னிப்பு எப்படி இருக்கும்? உங்க கருத்தை சொல்லுங்க.','Unmaiyaana mannippu eppadi irukkum? Unga karuthai sollunga.')]),
 ('Giving each other time and space','Room to breathe', [('Innaiku konjam rest venum.','சில நாள் தனியா ஓய்வு எடுக்க தோணலாம். அது தவறில்லை.','Sila naal thaniya oyvu edukka thonalaam. Adhu thavarillai.'),('Seri, later pesalaam.','அதை தனிப்பட்ட நிராகரிப்பா எடுத்துக்க வேண்டாம்.','Adhai thanippatta niragarippa eduthukka vendam.'),('Eppo free?','ரெண்டு பேருக்கும் வசதியான நேரத்தை கேளுங்க.','Rendu perukkum vasadhiyaana nerathai kelunga.'),('Naanum en velai paakaren.','உங்களோட நண்பர்கள், வேலை, பொழுதுபோக்குக்கும் நேரம் கொடுங்க.','Ungaloda nanbargal, velai, pozhudupokkukkum neram kodunga.'),('Unna miss panren.','அன்பை சொல்லலாம், ஆனா உடனே பதில் கேட்க வேண்டாம்.','Anbai sollalaam, aana udane badhil kekka vendam.'),('Naalaiku pesalaam.','சேர்ந்து ஒரு நேரத்தை முடிவு பண்ணிக்கோங்க.','Serndhu oru nerathai mudivu pannikkonga.'),('Unakku space mukkiyama?','உறவில் தனிப்பட்ட நேரம் பற்றி நீங்க என்ன நினைக்கிறீங்க?','Uravil thanippatta neram pathi neenga enna ninaikireenga?')]),
 ('Expressing appreciation for small gestures','Notice kindness', [('Thanks, nyabagam vachirundhiya!','ஒரு சின்ன உதவியை கூட கவனிச்சு நன்றி சொல்லலாம்.','Oru chinna udhaviyai kooda gavanichu nandri sollalaam.'),('Adhu enakku romba help.','எந்த உதவி உங்களுக்கு பயனுள்ளதா இருந்துச்சுன்னு சொல்லுங்க.','Endha udhavi ungalukku payanulladha irundhuchunu sollunga.'),('Nee kettadhu nalla irundhuchu.','கேட்டு புரிஞ்சுக்க முயற்சி பண்ணதையும் பாராட்டலாம்.','Kettu purinjukka muyarchi pannadhaiyum paaraattalaam.'),('Naanum help panren.','உங்களால முடிஞ்ச உதவியை திருப்பி செய்யலாம்.','Ungalala mudinja udhaviyai thiruppi seiyalaam.'),('Edhuvum expect pannala.','நன்றி சொல்றது ஒரு பரிமாற்ற ஒப்பந்தம் இல்லை.','Nandri solradhu oru parimaatra oppandham illai.'),('Un effort theriyudhu.','செய்த முயற்சியை குறிப்பிட்டு மனசார பாராட்டுங்க.','Seidha muyarchiyai kurippittu manasaara paaraattunga.'),('Innaiku yaarukku thanks?','இன்னைக்கு யாருக்கு நன்றி சொல்ல விரும்புறீங்க?','Innaikku yaarukku nandri solla virumbureenga?')])],
 'psychology': [
 ('How to say no politely','Kind boundaries',[('Innaiku mudiyadhu.','எல்லா கோரிக்கைக்கும் சரின்னு சொல்ல வேண்டிய அவசியம் இல்லை.','Ella korikkaikkum sarinnu solla vendiya avasiyam illai.'),('Enakku vera velai irukku.','உங்க நேரத்தையும் தேவையையும் மதிக்கலாம்.','Unga nerathaiyum thevaiyaiyum madhikkalaam.'),('Sorry, vara mudiyadhu.','சுருக்கமா மரியாதையோட பதில் சொல்லுங்க.','Surukkama mariyaadhaiyoda badhil sollunga.'),('Naalaiku mudiyum.','உண்மையிலேயே முடிஞ்சா மட்டும் மாற்று நேரம் சொல்லுங்க.','Unmaiyileye mudinja mattum maatru neram sollunga.'),('Purinjadhukku thanks.','மற்றவர் ஏமாற்றத்தை அமைதியா ஏத்துக்கலாம்.','Matravar emaatrathai amaidhiya ethukkalaam.'),('En mudivu idhudhaan.','அழுத்தம் வந்தாலும் உங்க முடிவை தெளிவா சொல்லலாம்.','Azhutham vandhaalum unga mudivai theliva sollalaam.'),('Nee no solluviya?','மரியாதையா மறுக்க நீங்க என்ன வார்த்தை பயன்படுத்துவீங்க?','Mariyaadhaiya marukka neenga enna vaarthai payanpaduthuveenga?')]),
 ('How to accept a compliment','Accept praise',[('Nalla pannirukka!','யாராவது பாராட்டினா உடனே அதை மறுக்க தோணுதா?','Yaaravadhu paaraattina udane adhai marukka thonudha?'),('Thanks, romba sandhosham.','ஒரு எளிமையான நன்றி போதும்.','Oru elimaiyaana nandri podhum.'),('Naan practice panninen.','உங்க முயற்சியை நீங்களும் மதிக்கலாம்.','Unga muyarchiyai neengalum madhikkalaam.'),('Team help pannanga.','மற்றவர்களின் உதவியையும் உண்மையா குறிப்பிடலாம்.','Matravargalin udhaviyaiyum unmaiya kurippidalaam.'),('Innum kathukaren.','பாராட்டை ஏத்துக்கறதும் கத்துக்கறதும் சேர்ந்து நடக்கலாம்.','Paaraattai ethukkaradhum kathukkaradhum serndhu nadakkalaam.'),('Thanks for noticing.','உங்களை கவனிச்சதுக்கு நன்றி சொல்லுங்க.','Ungalai gavanichadhukku nandri sollunga.'),('Un reply enna?','அடுத்த முறை பாராட்டு கிடைச்சா என்ன சொல்வீங்க?','Adutha murai paaraattu kidaicha enna solveenga?')]),
 ('How to disagree without attacking someone','Disagree kindly',[('Enakku vera opinion.','கருத்து வேறுபாடு வந்தா நபரை குறை சொல்ல வேண்டாம்.','Karuthu verupaadu vandha nabarai kurai solla vendam.'),('Un reason enna?','அவர் காரணத்தை முதல்ல கேட்டு புரிஞ்சுக்கோங்க.','Avar kaaranathai mudhalla kettu purinjukkonga.'),('Naan ippadi paakaren.','உங்க பார்வையை உங்களோட அனுபவத்திலிருந்து சொல்லுங்க.','Unga paarvaiyai ungaloda anubavathilirundhu sollunga.'),('Indha point agree panren.','ஒத்துப்போகும் விஷயம் இருந்தா அதை குறிப்பிடுங்க.','Othuppogum vishayam irundha adhai kurippidunga.'),('Konjam break edukkalaam.','பேச்சு சூடானா சிறிது நேரம் ஓய்வு எடுக்கலாம்.','Pechu soodaana siridhu neram oyvu edukkalaam.'),('Later discuss pannalaam.','அமைதியான நேரத்தில் மீண்டும் பேச முயற்சி பண்ணுங்க.','Amaidhiyaana nerathil meendum pesa muyarchi pannunga.'),('Un style enna?','கருத்து வேறுபாட்டை நீங்க எப்படி கையாளுவீங்க?','Karuthu verupaattai neenga eppadi kaiyaaluveenga?')])]
}
for _kind, _stories in _EXTRA.items():
    for _topic, _title, _beats in _stories:
        FALLBACK[_kind].append((_topic,_title,[( _title.upper(),msg,voice,sub) for msg,voice,sub in _beats]))

# Additional concrete examples for the short authored stories, one per beat.
_EXPANSIONS = {
'How to apologise without excuses': [
('உதாரணத்துக்கு கோபத்துல நண்பரை எல்லாருக்கும் முன்னாடி குறை சொல்லிட்டீங்கன்னு வச்சுக்கோங்க.','Udharanathukku kobathula nanbarai ellarukkum munnadi kurai sollitteengannu vachukkonga.'),
('அவர் பேசும்போது உங்களை நியாயப்படுத்த அவசரப்படாம அவர் சொல்றதை முழுசா கேளுங்க.','Avar pesumbodhu ungalai niyaayapadutha avasarapadama avar solradhai muzhusa kelunga.'),
('நான் விளையாட்டுக்குத்தான் சொன்னேன் என்றாலும் அவருக்கு அது கஷ்டமா இருந்திருக்கலாம்.','Naan vilayattukkuthaan sonnen endraalum avarukku adhu kashtama irundhirukkalaam.'),
('இனி ஏதாவது பிரச்சனை இருந்தா தனியா பேசறேன்னு தெளிவா சொல்லலாம்.','Ini edhavathu prachanai irundha thaniya pesaren nu theliva sollalaam.'),
('அவருக்கு யோசிக்க நேரம் தேவைப்பட்டா அந்த நேரத்தை மரியாதையோட கொடுங்க.','Avarukku yosikka neram thevaipatta andha nerathai mariyaadhaiyoda kodunga.'),
('மறுபடியும் அதே சூழ்நிலை வந்தா அமைதியா பேசற பழக்கத்தை முயற்சி பண்ணுங்க.','Marubadiyum adhe soozhnilai vandha amaidhiya pesara pazhakkathai muyarchi pannunga.'),
('மன்னிப்பு கேட்பது மட்டும் இல்லாம நம்பிக்கையை மீண்டும் வளர்க்கவும் நேரம் கொடுக்கலாம்.','Mannippu ketpadhu mattum illama nambikkaiyai meendum valarkkavum neram kodukkalaam.')],
'Giving each other time and space': [
('ஒரு நாள் முழுக்க வேலை பார்த்துட்டு வீட்டுக்கு வந்தவருக்கு அமைதியா இருக்க தோணலாம்.','Oru naal muzhukka velai paathuttu veettukku vandhavarukku amaidhiya irukka thonalaam.'),
('அவர் உங்களை பிடிக்கலைன்னு முடிவு பண்ணாம என்ன தேவையோ அதை கேளுங்க.','Avar ungalai pidikkalainnu mudivu pannama enna thevaiyo adhai kelunga.'),
('இன்னைக்கு முடியலைனா நாளைக்கு மாலை பேசலாமான்னு ஒரு நேரத்தை பரிந்துரை செய்யலாம்.','Innaikku mudiyalaina naalaikku maalai pesalaama nu oru nerathai parindhurai seiyalaam.'),
('நீங்க விரும்புற புத்தகம் படிக்கலாம் அல்லது நண்பரோட கொஞ்ச நேரம் பேசலாம்.','Neenga virumbura puthagam padikkalaam alladhu nanbaroda konja neram pesalaam.'),
('ஒரே மெசேஜை அனுப்பிட்டு அவங்க வசதியான நேரத்தில் பதில் சொல்ல விடுங்க.','Ore message anuppittu avanga vasadhiyaana nerathil badhil solla vidunga.'),
('திட்டம் மாறினா அதை முன்னாடியே சொல்லிக்கிட்டா தேவையில்லாத குழப்பம் குறையலாம்.','Thittam maarina adhai munnadiye sollikitta thevaiyilladha kuzhappam kuraiyalaam.'),
('ரெண்டு பேரோட தேவைகளையும் மதிச்சு பேசறது நல்ல ஆரம்பமா இருக்கலாம்.','Rendu peroda thevaigalaiyum madhichu pesuradhu nalla aarambama irukkalaam.')],
'Expressing appreciation for small gestures': [
('உதாரணத்துக்கு நீங்க சோர்வா இருக்கும்போது நண்பர் உங்களுக்கு தண்ணீர் கொண்டு வந்து கொடுக்கலாம்.','Udharanathukku neenga sorva irukkumbodhu nanbar ungalukku thanneer kondu vandhu kodukkalaam.'),
('நீ கொடுத்த தண்ணீர் எனக்கு அந்த நேரத்துல ரொம்ப உதவியா இருந்துச்சுன்னு சொல்லலாம்.','Nee kodutha thanneer enakku andha nerathula romba udhaviya irundhuchunu sollalaam.'),
('அவங்க செலவழிச்ச நேரத்தையும் காட்டிய அக்கறையையும் குறிப்பிட்டு பேசினா நல்லா இருக்கும்.','Avanga selavazhicha nerathaiyum kaattiya akkaraiyaiyum kurippittu pesina nalla irukkum.'),
('அவருக்கு ஏதாவது உதவி தேவைப்படுதான்னு கேட்டு உங்களால முடிஞ்சதை செய்யலாம்.','Avarukku edhavathu udhavi thevaipadudha nu kettu ungalala mudinjadhai seiyalaam.'),
('நன்றி சொன்னதுக்காக அவங்க மறுபடியும் அதே உதவியை செய்யணும்னு எதிர்பார்க்க வேண்டாம்.','Nandri sonnadhukkaga avanga marubadiyum adhe udhaviyai seiyanumnu edhirpaarkka vendam.'),
('பெரிய பரிசு இல்லாம ஒரு உண்மையான வார்த்தை கூட உங்க அக்கறையை காட்டலாம்.','Periya parisu illama oru unmaiyaana vaarthai kooda unga akkaraiyai kaattalaam.'),
('இன்னைக்கு நடந்த ஒரு நல்ல விஷயத்தை நினைச்சு அந்த நபரிடம் சொல்லி பாருங்க.','Innaikku nadandha oru nalla vishayathai ninaichu andha nabaridam solli paarunga.')],
'How to say no politely': [
('உதாரணத்துக்கு நண்பர் வெளியே போக கூப்பிடும்போது உங்களுக்கு படிக்க வேண்டிய வேலை இருக்கலாம்.','Udharanathukku nanbar veliye poga koopidumbodhu ungalukku padikka vendiya velai irukkalaam.'),
('அவரை காயப்படுத்தாம உங்களோட சூழ்நிலையை நேரடியா சொல்ல முடியும்.','Avarai kaayapaduthama ungaloda soozhnilaiyai neradiya solla mudiyum.'),
('நீண்ட காரணம் சொல்லி உங்களை நிரூபிக்க வேண்டிய கட்டாயம் எதுவும் இல்லை.','Neenda kaaranam solli ungalai nirubikka vendiya kattaayam edhuvum illai.'),
('நாளைக்கும் வேலை இருந்தா பொய்யான வாக்குறுதி கொடுக்காம உண்மையை சொல்லுங்க.','Naalaikkum velai irundha poiyaana vaakkurudhi kodukkama unmaiyai sollunga.'),
('அவர் வருத்தப்பட்டாலும் அந்த உணர்வை மதிச்சு உங்க முடிவை மாற்றாம இருக்கலாம்.','Avar varuthapattalum andha unarvai madhichu unga mudivai maatrama irukkalaam.'),
('மீண்டும் கேட்டா அதே பதிலை அமைதியான குரலில் சொல்லி பேச்சை முடிக்கலாம்.','Meendum ketta adhe badhilai amaidhiyaana kuralil solli pechai mudikkalaam.'),
('சின்ன விஷயங்களில் ஆரம்பிச்சு இந்த பழக்கத்தை மெதுவா பயிற்சி செய்து பாருங்க.','Chinna vishayangalil aarambichu indha pazhakkathai medhuva payirchi seidhu paarunga.')],
'How to accept a compliment': [
('நீங்க செய்த ஒரு வேலை நல்லா இருக்குன்னு நண்பர் சொல்லும்போது சங்கடமா இருக்கலாம்.','Neenga seidha oru velai nalla irukkunnu nanbar sollumbodhu sangadama irukkalaam.'),
('இல்லை இது சாதாரண விஷயம்தான்னு சொல்லாம ஒரு நிமிஷம் அந்த வார்த்தையை ஏத்துக்கோங்க.','Illai idhu saadhaarana vishayamthaan nu sollama oru nimisham andha vaarthaiyai ethukkonga.'),
('அந்த வேலைக்காக நீங்க செலவழிச்ச நேரத்தையும் கத்துக்கிட்ட விஷயங்களையும் நினைச்சு பாருங்க.','Andha velaikkaga neenga selavazhicha nerathaiyum kathukitta vishayangalaiyum ninaichu paarunga.'),
('குழுவா செய்த வேலைனா உங்களோட பங்கையும் மற்றவர்களோட பங்கையும் சேர்த்து சொல்லலாம்.','Kuzhuva seidha velaina ungaloda pangaiyum matravargaloda pangaiyum serthu sollalaam.'),
('இன்னும் மேம்படுத்த வேண்டிய விஷயம் இருந்தாலும் இப்ப செய்த முயற்சியை மதிக்கலாம்.','Innum membadutha vendiya vishayam irundhalum ippo seidha muyarchiyai madhikkalaam.'),
('அடுத்தவரை திருப்பி பாராட்டணும்னு கட்டாயம் இல்லை உண்மையா தோணினா மட்டும் சொல்லுங்க.','Aduthavarai thiruppi paaraattanumnu kattaayam illai unmaiya thonina mattum sollunga.'),
('ஒரு சின்ன நன்றி சொல்லி அந்த நல்ல தருணத்தை அனுபவிச்சு பாருங்க.','Oru chinna nandri solli andha nalla tharunathai anubavichu paarunga.')],
'How to disagree without attacking someone': [
('நண்பரோட ஒரு திட்டத்தை பற்றி பேசும்போது ரெண்டு பேருக்கும் வேற யோசனை இருக்கலாம்.','Nanbaroda oru thittathai pathi pesumbodhu rendu perukkum vera yosanai irukkalaam.'),
('அவர் சொல்றதை முழுசா கேட்காம உடனே தவறுன்னு முடிவு பண்ண வேண்டாம்.','Avar solradhai muzhusa ketkama udane thavarunnu mudivu panna vendam.'),
('எனக்கு இந்த வழி வசதியா இருக்குன்னு காரணத்தோட சொன்னா பேச்சு தெளிவாகும்.','Enakku indha vazhi vasadhiya irukkunnu kaaranathoda sonna pechu thelivaagum.'),
('ரெண்டு பேருக்கும் பொதுவான நோக்கம் என்னன்னு கண்டுபிடிச்சு அங்கிருந்து பேசலாம்.','Rendu perukkum podhuvaana nokkam enna nu kandupidichu angirundhu pesalaam.'),
('கோபத்துல வார்த்தை விடறதுக்கு பதிலா கொஞ்ச நேரம் கழிச்சு பேசலாம்னு சொல்லுங்க.','Kobathula vaarthai vidradhukku badhila konja neram kazhichu pesalaam nu sollunga.'),
('எல்லா கருத்திலும் ஒத்துப்போக வேண்டிய அவசியம் இல்லை மரியாதை மட்டும் இருக்கட்டும்.','Ella karuthilum othuppoga vendiya avasiyam illai mariyaadhai mattum irukkattum.'),
('அடுத்த முறை வேற கருத்து வந்தா நபரையும் கருத்தையும் தனித்தனியா பார்க்க முயற்சி பண்ணுங்க.','Adutha murai vera karuthu vandha nabaraiyum karuthaiyum thanithaniya paarkka muyarchi pannunga.')]
}
for _stories in FALLBACK.values():
    for _i, (_topic,_title,_rows) in enumerate(_stories):
        if _topic in _EXPANSIONS:
            _stories[_i] = (_topic,_title,[(h,c,v+' '+a,s+' '+b) for (h,c,v,s),(a,b) in zip(_rows,_EXPANSIONS[_topic])])
