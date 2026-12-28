"""One-shot original Tamil tech explainer renderer for daily-reel-bot.
Secrets are not required. Uses existing Edge TTS fallback, HyperFrames + local FFmpeg.
"""
import argparse
import html
import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path

DURATION=59.0
SCENES=[
 ("SEARCH BAR","Every key = a request?", "Typing should feel fast.", "type",
  "ஒரு சர்ச் பாக்ஸ்ல டைப் பண்ணும்போது, ஒவ்வொரு எழுத்துக்கும் ஏ பி ஐ கால் போனா என்ன ஆகும்? ஒரு சின்ன டெக்னிக் இந்த பிரச்சனையை சரி பண்ணும்."),
 ("THE PROBLEM","Too many requests", "One request for every keystroke.", "flood",
  "நீங்க ரியாக்ட் சர்ச் பாக்ஸ்ல லேப்டாப் என்று டைப் பண்ணுறீங்க. ஒவ்வொரு எழுத்துக்கும் கால் போனால், தேவையில்லாத ரிக்வெஸ்ட்கள் சர்வருக்கு போகும்."),
 ("DEBOUNCE","Wait before sending", "Start a short timer.", "timer",
  "இதுக்கு பேர் டிபவுன்ஸ். யூசர் டைப் பண்ணும்போது, உடனே சர்வருக்கு அனுப்பாம கொஞ்ச நேரம் காத்திருக்கணும்."),
 ("RESET THE TIMER","New keystroke? Reset.", "Keep only the latest input.", "reset",
  "அடுத்த எழுத்தை டைப் பண்ணினா, பழைய டைமரை கேன்சல் பண்ணிட்டு புதுசா ஆரம்பிக்கணும். இப்படியே யூசர் டைப் பண்ணி முடிக்கட்டும்."),
 ("ONE REQUEST","Typing stops. Send.", "Send the latest search query.", "send",
  "உதாரணத்துக்கு முன்னூறு மில்லி செகண்ட் யூசர் டைப் பண்ணாமல் இருந்தால் மட்டும், கடைசி சர்ச் குவெரியை சர்வருக்கு அனுப்பலாம்."),
 ("REACT PATTERN","Clear the old timeout", "Cleanup prevents stale timers.", "code",
  "ரியாக்ட்ல யூஸ் எஃபெக்ட் உள்ளே செட் டைம் அவுட் வச்சு, கிளீன் அப் ஃபங்க்ஷன்ல அதை கிளியர் பண்ணலாம். ஒவ்வொரு குவெரிக்கும் இது நடக்கும்."),
 ("BEFORE / AFTER","More efficient search", "Example: 6 requests → 1.", "compare",
  "இந்த மாதிரி தொடர்ச்சியான டைப்பிங்கில், ஆறு ரிக்வெஸ்ட் போக வேண்டிய இடத்துல ஒரு ரிக்வெஸ்ட் போனா போதும். யூசருக்கும் சர்வருக்கும் நல்லது."),
 ("YOUR TURN","Debounce or throttle?", "Which one would you use?", "end",
  "ஆனா எல்லா இடத்துக்கும் டிபவுன்ஸ் சரியில்லை. ஸ்க்ரோல் மாதிரி நிகழ்வுகளுக்கு த்ராட்டில் தேவைப்படலாம். அடுத்த வீடியோ அதைப் பத்தி வேணுமா? கமெண்ட்ல சொல்லுங்க.")
]

def run(*args, cwd=None, capture=False):
    p=subprocess.run([str(x) for x in args],cwd=cwd,check=True,text=True,capture_output=capture)
    return p.stdout if capture else ""

def probe(path):
    return json.loads(run("ffprobe","-v","error","-show_streams","-show_format","-of","json",path,capture=True))

def duration(path):
    return float(probe(path)["format"]["duration"])

def make_voice(path):
    raw=path.with_suffix(".raw.mp3")
    narration=" ".join(row[4] for row in SCENES)
    run("edge-tts","--voice","ta-IN-ValluvarNeural","--rate=+5%","--text",narration,"--write-media",raw)
    seconds=duration(raw); ratio=seconds/58.65
    if not 0.76<=ratio<=1.35:
        raise RuntimeError("Narration duration too far from 59 seconds; no publication.")
    run("ffmpeg","-v","error","-y","-i",raw,"-af",f"atempo={ratio:.6f},apad=whole_dur=59","-ar","44100","-ac","2","-t","59",path)
    raw.unlink(missing_ok=True)

def align(audio):
    """Use silence boundaries close to text-proportional positions; report estimates."""
    p=subprocess.run(["ffmpeg","-hide_banner","-i",str(audio),"-af","silencedetect=noise=-33dB:d=0.13","-f","null","-"],text=True,capture_output=True,check=True)
    starts=[float(x) for x in re.findall(r"silence_start: ([0-9.]+)",p.stderr)]
    ends=[float(x) for x in re.findall(r"silence_end: ([0-9.]+)",p.stderr)]
    cuts=[0.0]; used=set()
    weights=[len(re.sub(r"\s+","",s[4]))+15 for s in SCENES]
    for i in range(1,len(SCENES)):
        expected=DURATION*sum(weights[:i])/sum(weights)
        low=cuts[-1]+3
        high=DURATION-(len(SCENES)-i)*3
        candidates=[(abs(e-expected),e,j) for j,(s,e) in enumerate(zip(starts,ends)) if low<e<high and abs(e-expected)<1.7 and j not in used]
        if candidates:
            _,cut,j=min(candidates); used.add(j)
        else: cut=max(low,min(high,expected))
        cuts.append(round(cut,3))
    cuts.append(DURATION)
    return cuts

def visual(kind):
    search='<div class="search"><span class="glass">⌕</span><span class="query">lap<span class="cursor">|</span></span><span class="key">↵</span></div>'
    if kind=="type":
        return '<div class="visual search-visual"><div class="browser"><div class="browserbar"><i></i><i></i><i></i><span>search.example</span></div>'+search+'<div class="result"><span class="load"></span> Looking for products...</div></div><div class="pulse-caption">KEYSTROKE <span>→</span> API</div></div>'
    if kind=="flood":
        packets=''.join(f'<div class="packet anim-item"><b>{x}</b><span>GET /search</span></div>' for x in "l a p t o p".split())
        return '<div class="visual"><div class="network"><div class="packets">'+packets+'</div><div class="server"><div class="server-lights"><i></i><i></i><i></i></div><div class="rack"></div><div class="rack"></div><div class="rack"></div><b>SERVER</b></div></div><div class="metric"><b>6</b> requests <span class="warn">unnecessary traffic</span></div></div>'
    if kind=="timer":
        return '<div class="visual"><div class="timer"><div class="timer-ring"><div class="timer-inner"><b>300</b><span>ms</span></div></div><div class="timer-caption">WAIT WINDOW</div></div><div class="progress-track"><div class="progress-fill"></div></div><div class="center-note">⌕ &nbsp; Latest query stays here</div></div>'
    if kind=="reset":
        return '<div class="visual"><div class="steps">'+''.join(f'<div class="step anim-item"><span class="step-letter">{x}</span><div class="step-time"><b>300 ms</b><span>timer reset</span><div class="mini-track"><div class="mini-fill"></div></div></div><b class="reset-icon">↻</b></div>' for x in ['l','a','p'])+'</div><div class="center-note">Older timeout cancelled.</div></div>'
    if kind=="send":
        return '<div class="visual"><div class="success-search">'+search.replace('lap<span','laptop<span')+'<div class="ready"><span></span> Waiting finished</div></div><div class="send-rail"><div class="send-dot">GET</div><div class="arrow">→</div><div class="server small"><div class="rack"></div><div class="rack"></div><b>API</b></div></div><div class="metric"><b>1</b> request <span class="good">latest query only</span></div></div>'
    if kind=="code":
        return '<div class="visual"><div class="code-box"><div class="browserbar"><i></i><i></i><i></i><span>Search.jsx</span></div><pre><span class="purple">useEffect</span>(() =&gt; {\n  <span class="purple">const</span> id = <span class="cyan">setTimeout</span>(\n    () =&gt; search(query),\n    <span class="orange">300</span>\n  );\n  <span class="purple">return</span> () =&gt;\n    <span class="cyan">clearTimeout</span>(id);\n}, [query]);</pre><div class="code-highlight anim-item">CLEANUP → CANCEL OLD TIMER</div></div></div>'
    if kind=="compare":
        return '<div class="visual"><div class="compare"><div class="compare-card"><span>WITHOUT DEBOUNCE</span><b>6</b><div class="bars">'+''.join('<i class="anim-item"></i>' for _ in range(6))+'</div><p>requests</p></div><div class="compare-card green"><span>WITH DEBOUNCE</span><b>1</b><div class="bars"><i class="anim-item"></i></div><p>request</p></div></div><div class="center-note">Illustrative continuous typing example</div></div>'
    return '<div class="visual"><div class="final-card"><b>WAIT</b><span>until typing stops</span><div class="divider"></div><b>SEND</b><span>the latest query</span></div><div class="cta anim-item">COMMENT: THROTTLE? ↓</div></div>'

CSS="""
*{box-sizing:border-box}html,body{margin:0;width:1080px;height:1920px;background:#0c1323;overflow:hidden;font-family:Arial,sans-serif;color:#f7fbff}
#root{position:relative;width:1080px;height:1920px}.scene{position:absolute;inset:0;width:1080px;height:1920px;overflow:hidden;background:radial-gradient(ellipse at 75% 12%,#233555 0%,#101e34 40%,#090f1d 92%)}
.scene:nth-of-type(3n){background:radial-gradient(ellipse at 24% 22%,#153c42 0%,#102638 40%,#090e1a 92%)}
.scene:nth-of-type(3n+1){background:radial-gradient(ellipse at 76% 25%,#35254c 0%,#17243c 42%,#0c1221 92%)}
.grid-bg{position:absolute;inset:0;background-image:linear-gradient(#ffffff09 1px,transparent 1px),linear-gradient(90deg,#ffffff09 1px,transparent 1px);background-size:72px 72px}
.header{position:absolute;left:112px;top:240px;width:790px}.kicker{font-size:29px;font-weight:800;color:#80edd8;letter-spacing:4px;line-height:1.3}.heading{font-size:74px;line-height:1.08;letter-spacing:-2.5px;margin-top:20px;font-weight:800;max-width:790px;overflow-wrap:break-word}
.visual{position:absolute;left:105px;top:620px;width:780px;height:630px;display:flex;flex-direction:column;justify-content:center;align-items:center;gap:38px}.caption{position:absolute;left:112px;top:1290px;width:770px;font-size:37px;line-height:1.35;color:#c1d5e9;font-weight:600}.brand{position:absolute;left:112px;top:1450px;font-size:24px;font-weight:700;letter-spacing:1.3px;color:#80edd8}.num{position:absolute;right:130px;top:240px;color:#91a8bc;font-size:24px}
.browser,.code-box,.success-search{width:780px;border:2px solid #5b738b;background:#101b2d;border-radius:28px;box-shadow:0 28px 72px #0008;overflow:hidden}.browserbar{display:flex;align-items:center;gap:12px;height:72px;padding:0 28px;background:#1c2b42;border-bottom:1px solid #40536e}.browserbar i{width:16px;height:16px;border-radius:50%;background:#ff856c}.browserbar i:nth-child(2){background:#e8b96c}.browserbar i:nth-child(3){background:#80edd8}.browserbar span{font-size:24px;color:#d1deec;margin-left:14px}
.search{display:flex;align-items:center;gap:22px;margin:36px 26px;padding:28px;border:3px solid #80edd8;background:#0a1323;border-radius:20px;color:#f7fbff;font-size:48px;font-weight:700}.glass{font-size:55px;color:#80edd8}.query{flex:1}.cursor{color:#80edd8}.key{font-size:34px;color:#80edd8}.result{display:flex;align-items:center;margin:24px 36px 50px;font-size:32px;color:#bdcede;gap:16px}.load{height:16px;width:16px;background:#80edd8;border-radius:50%}.pulse-caption{font-size:43px;font-weight:800;color:#f2f7fa}.pulse-caption span{color:#80edd8;margin:0 14px}
.network{width:100%;display:flex;align-items:center;gap:40px}.packets{flex:1;display:grid;gap:13px}.packet{display:flex;align-items:center;gap:18px;border-radius:15px;background:#192b44;border:1px solid #6f8299;padding:12px 18px}.packet b{display:inline-flex;align-items:center;justify-content:center;width:45px;height:45px;border-radius:9px;background:#f1bd75;color:#142033;font-size:32px}.packet span{font-size:26px;color:#e8f3ff}.server{width:235px;border:3px solid #8597b0;background:#15263d;border-radius:22px;padding:25px;box-shadow:0 16px 40px #0006;text-align:center}.server-lights{display:flex;gap:12px;margin-bottom:18px}.server-lights i{height:14px;width:14px;border-radius:50%;background:#ff8c77}.rack{height:48px;background:#0a1422;border:2px solid #465c79;border-radius:9px;margin:0 0 13px}.server b{font-size:26px;color:#c8def1}.metric{display:flex;align-items:baseline;gap:17px;font-size:38px;font-weight:700}.metric b{font-size:94px;color:#ffb67e}.metric span{font-size:25px;font-weight:600;max-width:250px}.warn{color:#ffbe8f}.good{color:#80edd8}
.timer{text-align:center}.timer-ring{width:346px;height:346px;border:22px solid #80edd8;border-radius:50%;display:flex;justify-content:center;align-items:center;box-shadow:0 0 65px #80edd842}.timer-inner{display:flex;align-items:baseline;gap:14px}.timer-inner b{font-size:98px;color:#f9ffff}.timer-inner span{font-size:40px;color:#80edd8}.timer-caption{margin-top:21px;font-size:31px;letter-spacing:3px;color:#bdd4e5}.progress-track{width:660px;height:18px;background:#344b60;border-radius:12px;overflow:hidden}.progress-fill{height:100%;width:100%;background:#80edd8;transform-origin:left}.center-note{font-size:30px;text-align:center;color:#bfd3e5;font-weight:600;line-height:1.3}
.steps{width:100%;display:flex;flex-direction:column;gap:23px}.step{display:flex;align-items:center;gap:26px;padding:20px 24px;background:#18283d;border:2px solid #587089;border-radius:24px}.step-letter{display:flex;align-items:center;justify-content:center;border-radius:16px;width:96px;height:92px;background:#80edd8;color:#0e2637;font-size:60px;font-weight:800}.step-time{flex:1}.step-time b{display:block;font-size:37px}.step-time span{display:block;color:#b1c8df;font-size:26px}.mini-track{margin-top:12px;height:12px;background:#445873;border-radius:10px}.mini-fill{width:70%;height:100%;background:#80edd8;border-radius:10px;transform-origin:left}.reset-icon{font-size:56px;color:#80edd8}
.ready{margin:0 32px 30px;display:flex;gap:14px;align-items:center;font-size:29px;color:#80edd8}.ready span{width:14px;height:14px;background:#80edd8;border-radius:50%}.send-rail{width:100%;display:flex;align-items:center;justify-content:center;gap:35px}.send-dot{padding:25px 37px;border:3px solid #80edd8;background:#154147;color:#eafff5;border-radius:22px;font-size:40px;font-weight:900}.arrow{font-size:68px;color:#80edd8}.server.small{width:190px;padding:19px}.small .rack{height:30px}.metric:has(.good) b{color:#80edd8}
.code-box pre{margin:0;padding:28px 35px;color:#e1ecf6;font:29px/1.55 'DejaVu Sans Mono',monospace;white-space:pre-wrap}.purple{color:#d2a5ff}.cyan{color:#80edd8}.orange{color:#f8be7c}.code-highlight{padding:20px 28px;background:#214457;color:#a5ffde;font-size:25px;font-weight:800;border-top:1px solid #69828c}
.compare{display:grid;grid-template-columns:1fr 1fr;gap:24px;width:100%}.compare-card{background:#172940;border-radius:25px;border:2px solid #716579;padding:25px 18px;text-align:center}.compare-card span{font-size:21px;font-weight:800;color:#f2bc8f}.compare-card b{display:block;font-size:120px;line-height:1.2;color:#ffb67e}.compare-card p{margin:9px 0 0;font-size:30px;color:#cee1f1}.bars{display:flex;height:85px;align-items:flex-end;justify-content:center;gap:7px}.bars i{width:37px;height:76px;background:#f1ad79;border-radius:8px;transform-origin:bottom}.green{border-color:#80edd8}.green span,.green b{color:#80edd8}.green .bars i{background:#80edd8}
.final-card{background:#16283e;border:2px solid #80edd8;border-radius:30px;padding:35px;text-align:center;width:100%}.final-card b{display:block;font-size:66px;color:#80edd8;line-height:1.1}.final-card span{display:block;margin-top:10px;font-size:35px;color:#eef9ff}.divider{height:2px;background:#385c70;margin:27px 0}.cta{width:100%;border-radius:18px;background:#80edd8;text-align:center;padding:23px;color:#112838;font-size:32px;font-weight:900}
"""
CSS += """
.grid-bg{inset:-28px}
.header{left:145px;top:305px;width:650px}
.heading{font-size:62px;max-width:650px}
.kicker{font-size:32px;letter-spacing:3px}
.visual{left:145px;top:555px;scale:.81;transform-origin:top left}
.caption{left:145px;top:1120px;width:635px;font-size:35px}
.brand{left:145px;top:1210px;font-size:29px}
.browserbar span,.step-time span,.packet span,.server b,.metric span,.ready,.center-note,.timer-caption{font-size:35px}
.result,.key,.timer-caption,.code-highlight,.cta{font-size:35px}
.code-box pre{font-size:35px;line-height:1.36}
.code-highlight{font-size:35px}
.compare-card span{font-size:35px}
.compare-card p{font-size:35px}
"""
def locate_gsap(explicit):
    if explicit and Path(explicit).is_file(): return Path(explicit)
    raise RuntimeError("Pass an existing local GSAP minified JS path; no CDN at render time.")

def build(project, audio, gsap, test=False):
    project.mkdir(parents=True,exist_ok=True)
    assets=project/"assets"; assets.mkdir(exist_ok=True)
    wav=assets/"voice.wav"
    if audio: shutil.copyfile(audio,wav)
    else: make_voice(wav)
    if abs(duration(wav)-DURATION)>0.04: raise RuntimeError("Expected 59s voice.")
    shutil.copyfile(locate_gsap(gsap),assets/"gsap.min.js")
    cuts=align(wav)
    sections=[]; javascript=[]
    for i,(k,h,desc,kind,_) in enumerate(SCENES):
        start=cuts[i]; d=cuts[i+1]-start; sid=f"scene{i+1}"
        sections.append(f'<section id="{sid}" class="scene clip" data-start="{start}" data-duration="{d:.3f}" data-track-index="0" data-layout-allow-overlap><div class="grid-bg" data-layout-allow-overflow></div><div class="header"><div class="kicker">{html.escape(k)}</div><div class="heading">{html.escape(h)}</div></div>{visual(kind)}<div class="caption">{html.escape(desc)}</div><div class="brand">@WORDSOF.BARANI</div></section>')
        # Root timeline is seekable; only transform/opacity of child nodes. Clip visibility owned by HyperFrames.
        # Keep first title visible at frame 0. Visual group enters quickly and the focal motion continues.
        javascript.append(f'''
tl.fromTo("#{sid} .visual",{{y:45,opacity:0.2}},{{y:0,opacity:1,duration:.4,ease:"power3.out"}},{start});
tl.fromTo("#{sid} .grid-bg",{{x:-20,y:-20}},{{x:18,y:18,duration:{d:.3f},ease:"none"}},{start});
tl.fromTo("#{sid} .caption",{{opacity:.35}},{{opacity:1,duration:.45,ease:"power2.out"}},{start+.2});''')
        if kind in ("flood","reset","code","compare","end"):
            javascript.append(f'tl.fromTo("#{sid} .anim-item",{{y:20,opacity:.18}},{{y:0,opacity:1,duration:.45,stagger:.18,ease:"power2.out"}},{start+.55});')
        if kind=="timer": javascript.append(f'tl.fromTo("#{sid} .progress-fill",{{scaleX:0}},{{scaleX:1,duration:{max(d-1,.5):.3f},ease:"none"}},{start+.5});')
        if kind=="send": javascript.append(f'tl.fromTo("#{sid} .send-dot",{{x:-40,opacity:.2}},{{x:0,opacity:1,duration:.75,ease:"power3.out"}},{start+.75});')
        if kind=="reset": javascript.append(f'tl.fromTo("#{sid} .mini-fill",{{scaleX:.1}},{{scaleX:1,duration:1.2,stagger:.3,ease:"none"}},{start+1});')
        if kind=="type": javascript.append(f'tl.fromTo("#{sid} .cursor",{{opacity:.15}},{{opacity:1,duration:.45,yoyo:true,repeat:5}},{start+.2});')
    timeline='\n'.join(javascript)
    document=f'''<!doctype html><html lang="en" data-resolution="portrait"><head><meta charset="utf-8"><meta name="viewport" content="width=1080,height=1920"><script src="assets/gsap.min.js"></script><style>{CSS}</style></head><body><div id="root" data-composition-id="main" data-start="0" data-duration="{DURATION}" data-width="1080" data-height="1920" data-fps="30" data-layout-allow-overlap>{''.join(sections)}<audio id="voice" class="clip" src="assets/voice.wav" data-start="0" data-duration="{DURATION}" data-track-index="8"></audio></div><script>const tl=gsap.timeline({{paused:true}});{timeline}\nwindow.__timelines=window.__timelines||{{}};window.__timelines.main=tl;tl.seek(0);</script></body></html>'''
    (project/"index.html").write_text(document,encoding="utf8")
    (project/"script.txt").write_text("\n".join(s[4] for s in SCENES)+"\n",encoding="utf8")
    (project/"shots.json").write_text(json.dumps({"timing":"pause-aligned estimates","cuts":cuts,"shots":[s[1] for s in SCENES]},ensure_ascii=False,indent=2),encoding="utf8")
    (project/"hyperframes.json").write_text(json.dumps({"paths":{"blocks":"compositions","components":"compositions/components","assets":"assets"},"media":{"autoProxy":True}}))
    return cuts

def validate(file):
    info=probe(file); fmt=info["format"]; video=next(s for s in info["streams"] if s["codec_type"]=="video")
    if not (58<=float(fmt["duration"])<=60 and video["width"]==1080 and video["height"]==1920 and video["codec_name"]=="h264" and any(s["codec_type"]=="audio" for s in info["streams"])):
        raise RuntimeError("Invalid final portrait video.")
    # Guard against blank/silent exports; require detectable audio peaks.
    p=subprocess.run(["ffmpeg","-hide_banner","-i",str(file),"-vn","-af","volumedetect","-f","null","-"],check=True,capture_output=True,text=True)
    m=re.search(r"max_volume:\s*(-?[\d.]+) dB",p.stderr)
    if not m or float(m[1])<-35: raise RuntimeError("Narration audio is nearly silent.")
    print("Verified MP4:",fmt["duration"],video["width"],video["height"],"audio yes")
    return float(fmt["duration"])

def main():
    pa=argparse.ArgumentParser()
    pa.add_argument("--project",required=True);pa.add_argument("--gsap",required=True)
    pa.add_argument("--audio",help="59-second supplied narration or local synthetic smoke audio")
    pa.add_argument("--output");pa.add_argument("--quality",choices=["draft","delivery"],default="delivery")
    args=pa.parse_args()
    project=Path(args.project).resolve(); wrapper=Path(__file__).with_name("hf_local.py")
    if project.exists(): raise RuntimeError("Use a fresh project path.")
    cuts=build(project,args.audio,args.gsap)
    run(sys.executable,wrapper,"lint",cwd=project)
    if args.output:
        out=Path(args.output).resolve()
        run(sys.executable,wrapper,"check","--json",cwd=project)
        run(sys.executable,wrapper,"render","--quality",args.quality,"--workers","3","-o",out,cwd=project)
        validate(out)
    print("Scene cuts:",cuts)

if __name__=="__main__": main()
