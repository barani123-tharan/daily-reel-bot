"""Offline procedural story art. Model input is data, never executable markup."""
import hashlib
import html
import json
import random
import re
import xml.etree.ElementTree as ET

PALETTES = dict(zip(('plum','ocean','ember','forest','indigo','rose','slate','amber'), [
 ('#100B19','#58345E','#79EBD3','#4A6BC2','#D7A7F2'),('#081522','#244C68','#83DFFF','#345D91','#77B8D5'),('#1C1010','#713C30','#FFD0A0','#944E42','#ECA36E'),('#091B16','#285C49','#B5F29B','#346D60','#8BC9A1'),('#101126','#414A86','#C4C8FF','#515AA0','#A8A3E9'),('#200E1A','#713B58','#FFC0D5','#954C76','#E9A2BB'),('#11191E','#425B68','#D1F2EE','#45677A','#9BB8C9'),('#1C160D','#73572D','#FFE19A','#87602E','#D9B66C')]))
SETTINGS = ('cafe','bedroom','office','rainy_street','balcony','park','metro','kitchen','study','phone_split','rooftop','metaphor')
PROPS = ('phone','mug','laptop','umbrella','notebook','headphones','plant','book')
SHOTS = ('wide','close_up','half_body','profile','over_shoulder','split_screen','full_body')
BUBBLES = ('solid','dashed','typing','notification','sticky','split_chat')
EXPRESSIONS = ('neutral','blink','smile','thinking','surprised','talking','sad','relieved')
TRAITS = {'skin':('#F2C5A5','#DCA77D','#B97C54','#925B40','#704632','#E7B78C'), 'hair':('curly','bob','bun','fade','ponytail','waves'), 'hair_color':('#251D28','#48302B','#171D26','#684438'), 'outfit':('hoodie','kurta','tee','shirt','sweater'), 'accessory':('none','glasses','beard','earrings'), 'color':('#6294C9','#D78C83','#83B69B','#C5A16D','#A48BC9','#D3B6A1')}

def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:24]

def character(seed, traits=None):
    rng=random.Random(str(seed)); traits=traits if isinstance(traits,dict) else {}
    return {k: traits[k] if traits.get(k) in v else rng.choice(v) for k,v in TRAITS.items()}

# Deliberately narrow: no CSS, links, external resources, events, text, animation or transforms.
def sanitize_svg(raw):
    if not isinstance(raw,str) or len(raw)>6000 or '<!' in raw or '<?' in raw: return ''
    tags={'g','path','circle','ellipse','rect','line','polyline','polygon'}
    numeric={'x','y','x1','y1','x2','y2','cx','cy','r','rx','ry','width','height','stroke-width','opacity'}
    try:
        root=ET.fromstring('<g>'+raw+'</g>'); nodes=list(root.iter())
        if len(nodes)>60: return ''
        for node in nodes:
            if node.tag not in tags or (node.text or '').strip() or (node.tail or '').strip(): return ''
            for k,v in node.attrib.items():
                if k in numeric:
                    if not re.fullmatch(r'-?\d{1,4}(?:\.\d{1,3})?',v) or abs(float(v))>3000: return ''
                elif k in ('fill','stroke'):
                    if not re.fullmatch(r'#[0-9a-fA-F]{6}|none',v): return ''
                elif k=='d' and node.tag=='path':
                    if not re.fullmatch(r'[MmLlHhVvCcSsQqTtAaZz0-9., +\-]{1,1000}',v): return ''
                elif k=='points' and node.tag in ('polygon','polyline'):
                    if not re.fullmatch(r'[0-9., +\-]{1,500}',v): return ''
                else: return ''
        return ''.join(ET.tostring(n,encoding='unicode') for n in root)
    except (ET.ParseError,ValueError): return ''

def plan(data, history):
    recent=[s for s in history[-5:] if isinstance(s,dict)]
    blocked_settings={s['setting_ids'][0] for s in recent if s.get('setting_ids')}
    blocked_palettes={s.get('palette_id') for s in recent}
    blocked_chars={h for s in recent for h in s.get('character_hashes',[])}
    blocked_layouts={tuple(s.get('layout_pattern',[])) for s in recent}
    seed=str(data.get('character_seed') or digest([data.get('topic'),data.get('title'),history]))
    rng=random.Random(seed)
    topic=str(data.get('topic','')).lower()
    preferences=[(('reply','message','distance','call'),('phone_split','metro','bedroom')), (('listen','apolog','disagree','conversation'),('cafe','park','kitchen')), (('work','feedback','compliment'),('office','study','metro')), (('space','rest','boundary','no politely'),('balcony','park','rooftop'))]
    preferred=next((v for keys,v in preferences if any(k in topic for k in keys)),('cafe','park','study'))
    available=[s for s in SETTINGS if s not in blocked_settings]
    palettes=[p for p in PALETTES if p not in blocked_palettes]
    requested=data.get('palette_id'); palette=requested if requested in palettes else rng.choice(palettes)
    cast=data.get('characters'); cast=cast if isinstance(cast,list) else []
    chars=[]
    for i in range(2):
        for attempt in range(100):
            c=character(f'{seed}:{i}:{attempt}',cast[i] if attempt==0 and i<len(cast) else None)
            if digest(c) not in blocked_chars and c not in chars: chars.append(c); break
        else: raise ValueError('No unused character appearance')
    scenes=data['scenes']; first=scenes[0].get('setting')
    primary=first if first in available else rng.choice([s for s in preferred if s in available] or available)
    for attempt in range(100):
        layouts=[]; settings=[]
        for i,s in enumerate(scenes):
            setting=primary if i==0 else s.get('setting') if s.get('setting') in SETTINGS else rng.choice([primary,*preferred])
            shot=s.get('camera_shot') if attempt==0 and s.get('camera_shot') in SHOTS else rng.choice(SHOTS)
            bubble=s.get('bubble_style') if attempt==0 and s.get('bubble_style') in BUBBLES else rng.choice(BUBBLES)
            settings.append(setting); layouts.append(f'{setting}:{shot}:{bubble}')
        if tuple(layouts) not in blocked_layouts: break
    else: raise ValueError('No unused layout sequence')
    for i,s in enumerate(scenes):
        setting,shot,bubble=layouts[i].split(':'); props=s.get('props'); props=[p for p in props if p in PROPS][:3] if isinstance(props,list) else []
        default={'cafe':'mug','bedroom':'phone','office':'laptop','rainy_street':'umbrella','balcony':'plant','park':'book','metro':'headphones','kitchen':'mug','study':'notebook','phone_split':'phone','rooftop':'phone','metaphor':'book'}
        s.update(setting=setting,camera_shot=shot,bubble_style=bubble,palette_id=palette,characters=chars,props=props or [default[setting]],custom_svg=sanitize_svg(s.get('custom_svg')),expression=s.get('expression') if s.get('expression') in EXPRESSIONS else rng.choice(EXPRESSIONS))
    data['character_seed']=seed; data['visual_signature']={'setting_ids':settings,'palette_id':palette,'character_hashes':[digest(c) for c in chars],'layout_pattern':layouts}
    return data['visual_signature']

def prop(name):
    return {'phone':'<rect x="-25" y="-45" width="50" height="90" rx="9" fill="#617CA8"/><path d="M-12 -30H12"/>','mug':'<rect x="-32" y="-25" width="60" height="60" rx="10" fill="#F4D9B4"/><path d="M28 -15Q65 -15 50 15H28" fill="none"/>','laptop':'<rect x="-75" y="-55" width="150" height="90" rx="8" fill="#7894AA"/><path d="M-90 35H90L70 50H-70Z" fill="#C4D0DA"/>','umbrella':'<path d="M-110 -60Q0 -210 110 -60Q55 -85 0 -60Q-55 -85 -110 -60Z" fill="#C77D92"/><path d="M0 -60V80Q20 110 40 80" fill="none"/>','notebook':'<rect x="-50" y="-40" width="100" height="80" rx="5" fill="#E6D5B5"/><path d="M-30 -20H30M-30 0H30M-30 20H30"/>','headphones':'<path d="M-45 15V-10Q0 -100 45 -10V15" fill="none"/><rect x="-55" y="0" width="22" height="45" rx="8" fill="#8F9DC0"/><rect x="33" y="0" width="22" height="45" rx="8" fill="#8F9DC0"/>','plant':'<path d="M0 0Q-70 -70 -10 -80L0 0Q70 -70 10 -80Z" fill="#78B69A"/><path d="M-30 0H30L20 45H-20Z" fill="#C78C72"/>','book':'<path d="M0 -35Q-40 -55 -80 -35V35Q-40 15 0 35Q40 15 80 35V-35Q40 -55 0 -35Z" fill="#E9DCC6"/><path d="M0 -35V35"/>'}.get(name,'')

def person(c,x,y,scale,expression,held,flip=False):
    skin,hair,shirt=c['skin'],c['hair_color'],c['color']; h=c['hair']
    hair_shapes={'curly':''.join(f'<circle cx="{a}" cy="{b}" r="28"/>' for a,b in [(-65,-65),(-40,-95),(0,-105),(40,-95),(65,-65)]),'bob':'<path d="M-90 45V-55Q-90 -125 0 -125Q90 -125 90 -55V45L65 20V-50L-65 -20V45Z"/>','bun':'<circle cx="30" cy="-135" r="38"/><path d="M-85 -30Q-100 -125 0 -120Q95 -120 85 -30L45 -70Z"/>','fade':'<path d="M-82 -35L-70 -90Q0 -125 70 -90L82 -35L55 -65H-55Z"/>','ponytail':'<path d="M65 -65Q145 -65 115 90L80 55Z"/><path d="M-85 -30Q-95 -120 0 -120Q90 -120 85 -30L40 -70Z"/>','waves':'<path d="M-85 -25Q-120 -90 -60 -110Q-20 -140 15 -100Q90 -140 90 -25L45 -65Q-10 -30 -85 -25Z"/>'}
    eyes='<path d="M-48 -10q12 12 24 0M24 -10q12 12 24 0" fill="none"/>' if expression in ('blink','relieved') else '<circle cx="-36" cy="-10" r="7"/><circle cx="36" cy="-10" r="7"/>'
    mouth={'neutral':'<path d="M-18 34H18"/>','blink':'<path d="M-18 34H18"/>','smile':'<path d="M-25 28Q0 65 25 28Z" fill="#F5E9DC"/>','thinking':'<path d="M-15 35L15 29"/>','surprised':'<ellipse cy="36" rx="13" ry="17"/>','talking':'<ellipse cy="36" rx="22" ry="10"/>','sad':'<path d="M-24 44Q0 15 24 44" fill="none"/>','relieved':'<path d="M-20 30Q0 48 20 30" fill="none"/>'}[expression]
    accessory={'none':'','glasses':'<g fill="none"><rect x="-65" y="-30" width="55" height="40" rx="12"/><rect x="10" y="-30" width="55" height="40" rx="12"/><path d="M-10 -10H10"/></g>','beard':f'<path d="M-65 28Q0 115 65 28L45 65Q0 100 -45 65Z" fill="{hair}"/>','earrings':'<circle cx="-82" cy="35" r="11" fill="#F5D083"/><circle cx="82" cy="35" r="11" fill="#F5D083"/>'}[c['accessory']]
    outfit={'hoodie':'<path d="M-65 85Q0 145 65 85M-20 120V160M20 120V160" fill="none"/>','kurta':'<path d="M0 85V210M-8 120H8M-8 150H8"/>','tee':'<path d="M-35 85Q0 115 35 85" fill="none"/>','shirt':'<path d="M-45 80L0 120L45 80M0 120V220" fill="none"/>','sweater':'<path d="M-85 140H85M-85 165H85"/> '}[c['outfit']]
    return f'<g transform="translate({x} {y}) scale({-scale if flip else scale} {scale})" stroke="#211A29" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"><path d="M-70 215L-80 345H-15L0 235L15 345H80L70 215Z" fill="#45445A"/><path d="M-110 220V125Q-100 75 0 75Q100 75 110 125V220Z" fill="{shirt}"/>{outfit}<ellipse cy="-5" rx="82" ry="92" fill="{skin}"/><g fill="{hair}">{hair_shapes[h]}</g><g fill="#211A29">{eyes}{mouth}</g>{accessory}<path d="M-90 130Q-65 190 15 150" stroke="{skin}" stroke-width="25" fill="none"/><g transform="translate(35 150)">{prop(held)}</g></g>'

def environment(setting, accent, glow):
    window='<rect x="120" y="420" width="840" height="570" rx="45" fill="#202C46"/><path d="M540 420V990M120 705H960" stroke="#64758A" stroke-width="12"/>'
    skyline=''.join(f'<rect x="{i*105}" y="{870-(i%3)*90}" width="90" height="{350+(i%3)*90}" fill="#263044"/>' for i in range(11))
    desk='<path d="M100 1220H980V1300H100Z" fill="#886F65"/><path d="M170 1300V1530M910 1300V1530"/>'
    shelf=''.join(f'<rect x="{130+i*70}" y="{480+(i%2)*20}" width="55" height="160" fill="{accent}"/>' for i in range(11))
    rain=''.join(f'<path d="M{i*53} {430+(i%4)*110}l-35 85" stroke="#829CB8"/>' for i in range(22))
    return {'cafe':window+'<path d="M120 420H960L890 510H190Z" fill="'+accent+'"/>'+desk,
    'bedroom':'<rect x="100" y="650" width="880" height="650" rx="100" fill="'+glow+'"/><rect x="170" y="700" width="740" height="250" rx="90" fill="#E8DCC8"/><rect x="120" y="1200" width="840" height="180" rx="50" fill="'+accent+'"/>',
    'office':window+desk+'<rect x="760" y="530" width="160" height="100" fill="#A3B4C0"/>',
    'rainy_street':skyline+rain+'<path d="M0 1400H1080M0 1460H1080" stroke="#829CB8"/>',
    'balcony':'<circle cx="780" cy="640" r="150" fill="#E9A16E"/>'+skyline+'<path d="M0 1250H1080M0 1400H1080" stroke="#9D8792"/>'+''.join(f'<path d="M{x} 1250V1450"/>' for x in range(50,1080,120)),
    'park':''.join(f'<g><rect x="{x}" y="720" width="45" height="570" fill="#73584B"/><circle cx="{x+22}" cy="650" r="170" fill="#365B50"/></g>' for x in (80,900))+'<rect x="100" y="1050" width="880" height="130" rx="20" fill="#9B7861"/><path d="M120 1300H960M180 1300V1450M900 1300V1450" stroke="#9B7861" stroke-width="35"/>',
    'metro':'<rect x="50" y="400" width="980" height="1000" rx="80" fill="#414D63"/>'+window+'<path d="M80 510H1000M80 1200H1000" stroke="'+accent+'" stroke-width="25"/>',
    'kitchen':'<rect x="100" y="450" width="880" height="360" fill="#685D68"/><path d="M390 450V810M690 450V810" stroke="#BBAA9C"/>'+desk,
    'study':shelf+'<path d="M100 650H980" stroke="#B79C82" stroke-width="22"/>'+desk,
    'phone_split':'<rect x="65" y="450" width="450" height="950" rx="65" fill="#29374C"/><rect x="565" y="450" width="450" height="950" rx="65" fill="#47364F"/><path d="M540 460V1400" stroke="'+accent+'"/>',
    'rooftop':skyline+'<circle cx="810" cy="510" r="100" fill="#E5DCC8"/><path d="M0 1250H1080V1500H0Z" fill="#394052"/>',
    'metaphor':'<circle cx="540" cy="960" r="420" fill="none" stroke="'+accent+'" stroke-dasharray="20 30"/><path d="M100 1370H980" stroke="'+accent+'" stroke-width="12"/>'}[setting]

def render(scene,index,phase):
    bg,glow,hi,bubble,accent=PALETTES[scene['palette_id']]; setting=scene['setting']; shot=scene['camera_shot']; style=scene['bubble_style']; chars=scene['characters']; props=scene['props']
    expression=scene['expression']; exp=(expression,'blink','relieved' if expression=='sad' else 'talking')[phase]
    msg=next((e['text'] for e in scene['elements'] if e['type']=='chat_bubble'),scene.get('headline','')); side=next((e.get('side') for e in scene['elements'] if e['type']=='chat_bubble'),'left'); speaker=int(side=='right')
    if shot=='split_screen' or setting=='phone_split': positions=[(290,850,1.65),(790,850,1.65)]
    elif shot=='wide': positions=[(320,900,1.45),(760,900,1.45)]
    elif shot=='over_shoulder': positions=[(230,1130,2.3),(720,820,1.65)]
    elif shot=='full_body': positions=[(540,800,1.65)]
    else: positions=[(540,850,{'close_up':3.1,'half_body':2.5,'profile':2.4}.get(shot,2))]
    people=''.join(person(chars[j if len(positions)>1 else speaker],x,y,s,exp if j==speaker or len(positions)==1 else 'neutral',props[j%len(props)],flip=(shot=='profile' or j==1)) for j,(x,y,s) in enumerate(positions))
    extras=''.join(f'<g transform="translate({180+i*350} 1350) scale(.8)">{prop(p)}</g>' for i,p in enumerate(props[1:]))
    rng=random.Random(digest([scene['characters'],index])); dust=''.join(f'<circle cx="{rng.randrange(30,1050)}" cy="{rng.randrange(400,1700)+phase*9}" r="{rng.randrange(2,7)}" fill="{accent}" opacity=".35"/>' for _ in range(32))
    dash='border:4px dashed '+hi if style=='dashed' else 'border:3px solid '+accent
    radius={'solid':60,'dashed':60,'typing':40,'notification':22,'sticky':8,'split_chat':28}[style]
    prefix={'typing':'•••  ','notification':'MESSAGE · ','sticky':'NOTE · ','split_chat':'↔  '}.get(style,'')
    note = scene.get("kicker", "") if index in (0,5) else ""
    ribbon = f'<div class="note">{html.escape(note)}</div>' if note else ""
    return f'''<!doctype html><html><head><meta charset="utf-8"><style>body{{margin:0;background:{bg};font-family:DejaVu Sans,sans-serif}} .note{{position:absolute;top:152px;left:70px;right:150px;color:{hi};font-weight:700;letter-spacing:3px;font-size:27px;text-align:center;text-shadow:0 2px 6px #000}} .bubble{{position:absolute;bottom:404px;left:90px;width:820px;min-height:90px;padding:24px 30px;text-align:center;font-size:41px;font-weight:bold;color:#fff;background:{bubble};{dash};border-radius:{radius}px;box-sizing:border-box;overflow-wrap:anywhere}}</style></head><body><svg width="1080" height="1920" viewBox="0 0 1080 1920"><defs><radialGradient id="spot"><stop stop-color="{glow}"/><stop offset="1" stop-color="{bg}"/></radialGradient></defs><rect width="1080" height="1920" fill="{bg}"/><ellipse cx="540" cy="960" rx="650" ry="850" fill="url(#spot)"/>{dust}<g stroke="#211A29" stroke-width="9" stroke-linejoin="round">{environment(setting,accent,glow)}{people}{extras}</g><g transform="translate(80 390)">{sanitize_svg(scene.get('custom_svg'))}</g></svg>{ribbon}<div class="bubble">{html.escape(prefix+msg)}</div></body></html>'''
