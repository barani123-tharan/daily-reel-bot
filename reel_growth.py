"""Live topic evidence, schedule slots and 59-second narration checks."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import json
import re
import subprocess
import time
import xml.etree.ElementTree as ET

IST = timezone(timedelta(hours=5, minutes=30))
IG_GRAPH_VERSION = "v26.0"
TARGET_SECONDS = 59.0
MIN_SECONDS = 58.0
MAX_SECONDS = 60.0
SLOTS = {"0830": (8, 30, "tech"), "1230": (12, 30, "relationship"),
         "1630": (16, 30, "tech"), "2030": (20, 30, "psychology")}
EXAMPLE_CRON = "45 9 28 12 *"
SLOT_DETAILS = dict(SLOTS, **{"1527": (15, 27, "psychology")})
SCHEDULES = {
    EXAMPLE_CRON: (15, 27, "1527"),
    "40 1 * * *": (8, 30, "0830"),
    "40 5 * * *": (12, 30, "1230"),
    "40 9 * * *": (16, 30, "1630"),
    "40 13 * * *": (20, 30, "2030"),
    "40 2 * * *": (8, 30, "0830"), "3 3 * * *": (8, 30, "0830"),
    "40 6 * * *": (12, 30, "1230"), "3 7 * * *": (12, 30, "1230"),
    "40 10 * * *": (16, 30, "1630"), "3 11 * * *": (16, 30, "1630"),
    "40 14 * * *": (20, 30, "2030"), "3 15 * * *": (20, 30, "2030"),
    "0 1 * * *": (8, 30, "am"),   # 06:30 IST
    "23 1 * * *": (8, 30, "am"),  # Backup if the first run is lost
    "0 11 * * *": (18, 30, "pm"),
    "23 11 * * *": (18, 30, "pm"),
}
TECH = re.compile(r"\b(?:ai|artificial intelligence|coding|programming|developer|software|github|python|javascript|react|web|browser|database|sql|cloud|security|cybersecurity|linux|android|ios|app|api|data|server|open source|chip|computer|tech|machine learning|chatgpt|gemini|automation|robot|passkey|privacy)\b", re.I)

def duration(path):
    value = subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","default=noprint_wrappers=1:nokey=1",str(path)],text=True)
    return float(value.strip())

def fit_narration(source, output):
    """Keep voice natural; never stretch an excessively short recording into a minute."""
    original = duration(source)
    ratio = original / 58.2
    if not .80 <= ratio <= 1.24:
        raise ValueError(f"Narration is {original:.2f}s, outside safe tempo range 46.56–72.17s")
    subprocess.run(["ffmpeg","-v","error","-y","-i",str(source),
        "-af",f"atempo={ratio:.6f},apad=whole_dur={TARGET_SECONDS}",
        "-t",str(TARGET_SECONDS),"-ac","2","-ar","44100","-c:a","pcm_s16le",str(output)],check=True)
    actual=duration(output)
    if abs(actual-TARGET_SECONDS) > .10:
        raise RuntimeError(f"Unexpected fitted audio duration {actual}")
    print(f"Narration tempo {ratio:.3f}x; {original:.2f}s -> {actual:.2f}s")
    return str(output),actual

def target_for(cron, now=None):
    if not cron:
        return None
    if cron not in SCHEDULES:
        raise ValueError("Unknown automated publishing slot")
    now=now or datetime.now(IST)
    h,m,label=SCHEDULES[cron]
    target=now.astimezone(IST).replace(hour=h,minute=m,second=0,microsecond=0)
    return target, f"{target.date().isoformat()}-{label}"

def wait_for_slot(cron, max_late_minutes=15, *, lead_seconds=0):
    result=target_for(cron)
    if result is None:
        return
    target,slot=result
    now=datetime.now(IST)
    wait=(target-now).total_seconds()
    if wait < -max_late_minutes*60 or wait > 7200:
        raise RuntimeError(f"Outside approved publishing window for {slot}; not publishing")
    wait -= lead_seconds
    print(f"Publish slot: {target.isoformat()}, wait={max(0,wait):.1f}s",flush=True)
    if wait>0:
        time.sleep(wait)

def _get_json(url, timeout=6):
    import requests
    r=requests.get(url,timeout=timeout,headers={"User-Agent":"TamilReelBot/2.0"})
    r.raise_for_status()
    return r.json()

def live_signals(used_urls=()):
    """Free public tech trend signals, not private Instagram recommendation data."""
    import requests
    used=set(used_urls)
    now=datetime.now(timezone.utc)
    candidates=[]
    try:
        r=requests.get("https://trends.google.com/trending/rss?geo=IN",timeout=8,headers={"User-Agent":"TamilReelBot/2.0"})
        r.raise_for_status()
        root=ET.fromstring(r.content)
        for item in root.findall(".//item")[:30]:
            title=(item.findtext("title") or "").strip()
            try:
                published=parsedate_to_datetime(item.findtext("pubDate") or "").astimezone(timezone.utc)
            except (TypeError,ValueError):
                continue
            if not TECH.search(title) or not timedelta(0)<=now-published<=timedelta(hours=48):
                continue
            from urllib.parse import quote
            url="https://trends.google.com/trending?geo=IN&q="+quote(title)
            if url not in used:
                candidates.append({"source":"Google Trends India","title":title[:180],"url":url,"published_at":published.isoformat()})
    except Exception as exc:
        print("India trend feed unavailable:",type(exc).__name__)
    try:
        ids=_get_json("https://hacker-news.firebaseio.com/v0/topstories.json")[:24]
        def get_item(i):
            try:
                return _get_json(f"https://hacker-news.firebaseio.com/v0/item/{int(i)}.json")
            except Exception:
                return None
        with ThreadPoolExecutor(max_workers=8) as pool:
            for item in pool.map(get_item,ids):
                if not item or item.get("type")!="story" or item.get("dead") or item.get("deleted"):
                    continue
                title=str(item.get("title","")).strip()
                when=datetime.fromtimestamp(item.get("time",0),timezone.utc)
                url=f"https://news.ycombinator.com/item?id={int(item['id'])}"
                if TECH.search(title) and url not in used and timedelta(0)<=now-when<=timedelta(hours=48):
                    candidates.append({"source":"Hacker News top stories","title":title[:180],"url":url,
                                       "published_at":when.isoformat(),"interest":item.get("score",0)})
    except Exception as exc:
        print("HN trend feed unavailable:",type(exc).__name__)
    result=[dict(value,id=f"T{i+1}") for i,value in enumerate(candidates[:12])]
    print("Fresh relevant public trend signals:",len(result))
    return result

def choose_topic(data, fallback_topic, signals, used_topics):
    """Only accept a trend when its ID matches evidence; otherwise use the known fallback."""
    signal=next((s for s in signals if s["id"]==data.get("trend_id")),None)
    topic=str(data.get("topic","")).strip()[:180]
    used={str(t).strip().casefold() for t in used_topics}
    if signal and topic and topic.casefold() not in used:
        return topic,signal
    return fallback_topic,None
