"""Prepare the Reel container early, then publish automatically at the requested IST slot."""
import hashlib
import json
import os
from pathlib import Path
import re
import time
from datetime import datetime
import requests

from reel_growth import IST, target_for, wait_for_slot, MIN_SECONDS, MAX_SECONDS
from video_engine import validate_video

TOKEN = os.environ["IG_ACCESS_TOKEN"].strip()
UID = os.environ["IG_USER_ID"].strip()
OWNER, REPO = os.environ["GITHUB_REPOSITORY"].split("/")
HOST = "https://graph.instagram.com/v21.0" if TOKEN.startswith("IG") else "https://graph.facebook.com/v21.0"
HEADERS = {"Authorization": "Bearer "+TOKEN}

def api(method, path, **kw):
    try:
        response = requests.request(method, HOST+"/"+path, headers=HEADERS, timeout=60, **kw)
    except requests.RequestException:
        raise RuntimeError("Instagram API request failed or timed out; no blind publication retry") from None
    if not response.ok:
        try:
            error=response.json().get("error",{})
            code=error.get("code")
            subcode=error.get("error_subcode")
        except Exception:
            code=subcode=None
        raise RuntimeError(f"Instagram HTTP {response.status_code} code={code} subcode={subcode}")
    return response.json()

def normalized(text):
    return " ".join(str(text).split()).casefold()

def duplicate(caption):
    items=api("GET",UID+"/media",params={"fields":"id,caption,permalink,timestamp","limit":50})
    return next((x for x in items.get("data",[]) if normalized(x.get("caption",""))==normalized(caption)),None)

def save_receipt(path, record):
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(record,indent=2,ensure_ascii=False),encoding="utf-8")
    print("Instagram publication receipt:",json.dumps(record,ensure_ascii=False),flush=True)

def wait_for_pages(url, expected):
    for _ in range(30):
        try:
            response=requests.get(url,timeout=20)
            if response.ok and hashlib.sha256(response.content).hexdigest()==expected:
                print("Hosted MP4 hash verified",flush=True)
                return
        except requests.RequestException:
            pass
        time.sleep(10)
    raise RuntimeError("Exact MP4 not hosted; publication skipped")

def main():
    meta=json.loads(Path("latest_meta.json").read_text(encoding="utf-8"))
    filename=meta["filename"]
    if not re.fullmatch(r"reel_[a-z0-9_]+\.mp4",filename):
        raise RuntimeError("Unexpected video file")
    info=validate_video(filename,min_duration=MIN_SECONDS)
    if info["duration"]>MAX_SECONDS or not info["has_audio"] or (info["width"],info["height"])!=(1080,1920):
        raise RuntimeError("Only valid 58–60 second portrait reels are published")
    caption=meta["caption"].strip()
    if not caption:
        raise RuntimeError("Empty caption")
    cron=os.getenv("REEL_CRON","")
    target=target_for(cron)
    slot=target[1] if target else "manual-"+filename.removesuffix(".mp4")
    if target and meta.get("scheduled_slot")!=slot:
        raise RuntimeError("Generated reel slot mismatch")
    if target and (datetime.now(IST)-target[0]).total_seconds()>15*60:
        raise RuntimeError("Missed publishing window; publication skipped")
    receipt=Path("publish_receipts")/(slot+".json")
    if receipt.exists():
        print("Slot already recorded; skipping duplicate publication")
        return
    prior=duplicate(caption)
    if prior:
        save_receipt(receipt,{"status":"already_published","slot":slot,"id":prior["id"],"permalink":prior.get("permalink")})
        return
    expected=hashlib.sha256(Path(filename).read_bytes()).hexdigest()
    video_url=f"https://{OWNER}.github.io/{REPO}/{filename}"
    wait_for_pages(video_url,expected)
    creation=api("POST",UID+"/media",data={"media_type":"REELS","video_url":video_url,"caption":caption})["id"]
    for _ in range(30):
        status=api("GET",creation,params={"fields":"status_code"}).get("status_code")
        print("Container status:",status,flush=True)
        if status=="FINISHED":break
        if status in {"ERROR","EXPIRED"}:
            raise RuntimeError("Instagram rejected video container")
        time.sleep(10)
    else:
        raise RuntimeError("Instagram processing timed out; no publish attempted")
    # Container is ready before the target. No manual action is required.
    wait_for_slot(cron)
    prior=duplicate(caption)
    if prior:
        save_receipt(receipt,{"status":"already_published","slot":slot,"id":prior["id"],"permalink":prior.get("permalink")})
        return
    # One publication request only. Never retry an ambiguous response blindly.
    media_id=api("POST",UID+"/media_publish",data={"creation_id":creation})["id"]
    result={"status":"published","slot":slot,"id":media_id,"duration":info["duration"],"topic":meta.get("topic"),"trend_source":meta.get("trend_source"),"published_at":datetime.now(IST).isoformat()}
    save_receipt(receipt,result)
    for _ in range(5):
        try:
            media=api("GET",media_id,params={"fields":"id,permalink,timestamp"})
            if media.get("permalink"):
                result["permalink"]=media["permalink"]
                result["instagram_timestamp"]=media.get("timestamp")
                save_receipt(receipt,result)
                break
        except RuntimeError:
            pass
        time.sleep(6)

if __name__=="__main__":
    main()
