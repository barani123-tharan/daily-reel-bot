"""Prepare the Reel container early, then publish automatically at the requested IST slot."""
import hashlib
from reel_rules import validate_report
import json
import os
from pathlib import Path
import re
import time
import subprocess
from datetime import datetime
import requests

from reel_growth import IG_GRAPH_VERSION, IST, target_for, wait_for_slot, MIN_SECONDS, MAX_SECONDS, SLOT_DETAILS
from video_engine import validate_video
from daily_batch import TEST_DATE, TEST_SLOT

TOKEN = os.environ["IG_ACCESS_TOKEN"].strip()
UID = os.environ["IG_USER_ID"].strip()
OWNER, REPO = os.environ["GITHUB_REPOSITORY"].split("/")
HOST = f"https://graph.instagram.com/{IG_GRAPH_VERSION}" if TOKEN.startswith("IG") else f"https://graph.facebook.com/{IG_GRAPH_VERSION}"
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

def duplicate(caption, slot=None):
    items=api("GET",UID+"/media",params={"fields":"id,caption,permalink,timestamp,media_product_type","limit":50})
    for item in items["data"]:
        if normalized(item.get("caption", "")) == normalized(caption):
            return item
        if slot and item.get("media_product_type") == "REELS":
            stamp = datetime.fromisoformat(item["timestamp"].replace("Z", "+00:00")).astimezone(IST)
            label = slot.rsplit("-", 1)[-1]
            if label in SLOT_DETAILS:
                hour, minute, _ = SLOT_DETAILS[label]
                target = stamp.replace(hour=hour, minute=minute, second=0, microsecond=0)
                if slot == f"{stamp.date()}-{label}" and -120 <= (stamp-target).total_seconds() <= 900:
                    return item
            else:
                old_label = "am" if stamp.hour < 12 else "pm"
                if slot == f"{stamp.date()}-{old_label}" and stamp.hour >= (6 if old_label == "am" else 16):
                    return item
    return None


def record_attempt(slot, filename):
    # Persist BEFORE media_publish. A network failure must never provoke a second POST.
    # Refresh main before reserving so unrelated render commits do not cause a lost slot.
    subprocess.run(["git", "pull", "--rebase", "origin", "main"], check=True)
    if (Path("publish_receipts") / (slot + ".json")).exists():
        raise RuntimeError(f"Publication already recorded for {slot}; do not publish")
    path = Path("publish_attempts") / (slot + ".json")
    path.parent.mkdir(exist_ok=True)
    with path.open("x", encoding="utf-8") as f:
        json.dump({"slot":slot, "filename":filename, "created_at":datetime.now(IST).isoformat()}, f)
    for args in (["add", str(path)], ["commit", "-m", f"Reserve Instagram publish slot {slot}"],
                 ["pull", "--rebase", "origin", "main"], ["push", "origin", "HEAD:main"]):
        subprocess.run(["git", *args], check=True)


def save_receipt(path, record):
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(record,indent=2,ensure_ascii=False),encoding="utf-8")
    print("Instagram publication receipt:",json.dumps(record,ensure_ascii=False),flush=True)

def wait_for_pages(url, expected):
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    raw = f"https://raw.githubusercontent.com/{OWNER}/{REPO}/{revision}/{url.rsplit('/',1)[1]}"
    for attempt in range(30):
        # A workflow token push may not trigger a GitHub Pages build.
        source = raw if attempt >= 3 and attempt % 2 else url
        try:
            response=requests.get(source,timeout=20)
            if response.ok and hashlib.sha256(response.content).hexdigest()==expected:
                print("Hosted MP4 hash verified:",source,flush=True)
                return source
        except requests.RequestException:
            pass
        time.sleep(10)
    raise RuntimeError("Exact MP4 not hosted; publication skipped")

def check_manual_test(slot):
    if slot:
        now = datetime.now(IST)
        if slot != TEST_SLOT or now.date() != TEST_DATE or (now.hour,now.minute) >= (16,15):
            raise RuntimeError("One-time test authorization expired; no publication")

def main():
    meta=json.loads(Path(os.getenv("REEL_META_PATH","latest_meta.json")).read_text(encoding="utf-8"))
    filename=meta["filename"]
    if not re.fullmatch(r"reel_[a-z0-9_]+\.mp4",filename):
        raise RuntimeError("Unexpected video file")
    if meta.get("release_tag"):
        subprocess.run(["gh","release","download",meta["release_tag"],"--pattern",filename,"--clobber"],check=True)
        if hashlib.sha256(Path(filename).read_bytes()).hexdigest()!=meta["media_sha256"]:
            raise RuntimeError("Release asset hash mismatch")
    info=validate_video(filename,min_duration=MIN_SECONDS)
    if info["duration"]>MAX_SECONDS or not info["has_audio"] or (info["width"],info["height"])!=(1080,1920):
        raise RuntimeError("Only valid 58–60 second portrait reels are published")
    caption=meta["caption"].strip()
    if not caption:
        raise RuntimeError("Empty caption")
    expected=hashlib.sha256(Path(filename).read_bytes()).hexdigest()
    validate_report(meta,expected)
    cron=os.getenv("REEL_CRON","")
    target=target_for(cron)
    manual_test = os.getenv("REEL_ONE_OFF_SLOT","")
    check_manual_test(manual_test)
    if manual_test and (target or meta.get("content_kind") != "relationship"):
        raise RuntimeError("One-off test metadata or cron mismatch")
    scheduled_slot = manual_test or (target[1] if target else None)
    slot = scheduled_slot or "manual-"+filename.removesuffix(".mp4")
    if scheduled_slot and meta.get("scheduled_slot")!=slot:
        raise RuntimeError("Generated reel slot mismatch")
    late_limit = 59 if scheduled_slot == "2026-12-28-1527" else 900
    if target and (datetime.now(IST)-target[0]).total_seconds()>late_limit:
        raise RuntimeError("Missed publishing window; publication skipped")
    receipt=Path("publish_receipts")/(slot+".json")
    if receipt.exists():
        print("Slot already recorded; skipping duplicate publication")
        return
    if scheduled_slot and Path(f"publish_attempts/{slot}.json").exists():
        raise RuntimeError(f"Unconfirmed publication for {slot}. Check Instagram before retrying.")
    prior=duplicate(caption, scheduled_slot)
    if prior:
        save_receipt(receipt,{"status":"already_published","slot":slot,"id":prior["id"],"permalink":prior.get("permalink"),"instagram_timestamp":prior.get("timestamp")})
        return
    video_url=f"https://{OWNER}.github.io/{REPO}/{filename}"
    if meta.get("release_tag"):
        video_url=f"https://github.com/{OWNER}/{REPO}/releases/download/{meta['release_tag']}/{filename}"
        response=requests.get(video_url,timeout=60)
        if not response.ok or hashlib.sha256(response.content).hexdigest()!=expected:
            raise RuntimeError("Public release asset unavailable or hash mismatch")
    else:
        video_url=wait_for_pages(video_url,expected)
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
    # Reserve the slot shortly before the deadline, keeping Git I/O off the final second.
    wait_for_slot(cron, lead_seconds=30)
    prior=duplicate(caption, scheduled_slot)
    if prior:
        save_receipt(receipt,{"status":"already_published","slot":slot,"id":prior["id"],"permalink":prior.get("permalink"),"instagram_timestamp":prior.get("timestamp")})
        return
    record_attempt(slot, filename)
    if scheduled_slot:
        wait_for_slot(cron)
    # One publication request only. Never retry an ambiguous response blindly.
    if target and (datetime.now(IST)-target[0]).total_seconds() > late_limit:
        raise RuntimeError("Publishing deadline passed; reservation requires review")
    check_manual_test(manual_test)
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
