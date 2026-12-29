"""Daily midnight generation and independent, fail-closed publication slots."""
from datetime import datetime, date
import json
import os
from pathlib import Path
import subprocess
import sys

from reel_growth import IST, SLOTS, SLOT_DETAILS, SCHEDULES, EXAMPLE_CRON, target_for
from video_engine import validate_video

CUTOVER = date(2026, 12, 29)
BATCH_CRONS = {"30 18 * * *", "53 18 * * *", "47 22 * * *", "47 3 * * *", "47 7 * * *", "47 11 * * *"}
TEST_DATE = date(2026, 12, 28)
TEST_SLOT = "2026-12-28-relationship-test"
EXAMPLE_CRONS = {EXAMPLE_CRON, "44 9 28 12 *"}
LEGACY_CRONS = {"0 1 * * *", "23 1 * * *", "0 11 * * *", "23 11 * * *"}
PUBLISH_CRONS = {k: v for k, v in SCHEDULES.items() if v[2] in SLOTS}

def future_slots(now):
    now = now.astimezone(IST)
    return [(label, details) for label, details in SLOTS.items()
            if now < now.replace(hour=details[0], minute=details[1], second=0, microsecond=0)]


def resolve(event, cron, mode, now):
    """Only prepare today's videos; never publish outside the selected window."""
    now = now.astimezone(IST)
    # Old deadline-bound examples are cancelled; this is a new manual test only.
    if (event == "schedule" and cron in EXAMPLE_CRONS) or (event == "workflow_dispatch" and mode == "example"):
        return None
    if event == "workflow_dispatch" and mode == "relationship_test":
        return ("test", "", TEST_SLOT) if now.date() == TEST_DATE and now.hour < 16 else None
    if event == "workflow_dispatch" and mode in {"extra", "extra_relationship"}:
        return mode, "", None
    if event == "workflow_dispatch" and mode == "prepare" or event == "schedule" and cron in BATCH_CRONS:
        return ("prepare", "", None) if now.date() >= CUTOVER and future_slots(now) else None
    if event == "workflow_dispatch" and mode == "scheduled":
        candidates = LEGACY_CRONS if now.date() < CUTOVER else PUBLISH_CRONS
    elif event == "schedule" and cron in SCHEDULES:
        candidates = [cron]
    else:
        raise ValueError("Unknown workflow event, mode or cron")
    for candidate in candidates:
        target, slot = target_for(candidate, now)
        legacy = candidate in LEGACY_CRONS
        if legacy != (now.date() < CUTOVER):
            continue
        if -900 <= (target-now).total_seconds() <= (7200 if legacy else (5400 if event == "schedule" else 1800)):
            return ("legacy" if legacy else "publish", candidate, slot)
    return None

def receipt(slot):
    return Path("publish_receipts") / (slot + ".json")

def attempt(slot):
    return Path("publish_attempts") / (slot + ".json")

def metadata(slot):
    return Path("scheduled") / (slot + ".json")

def prepared(slot):
    path = metadata(slot)
    if not path.exists():
        return False
    data = json.loads(path.read_text(encoding="utf-8"))
    label = slot.rsplit("-",1)[-1]
    return (data.get("scheduled_slot") == slot and data.get("content_kind") == ("relationship" if slot == TEST_SLOT else SLOT_DETAILS[label][2])
            and (Path(data["filename"]).is_file() or bool(data.get("release_tag"))))

def plan():
    result = resolve(os.environ["GITHUB_EVENT_NAME"], os.getenv("EVENT_CRON",""),
                     os.getenv("DISPATCH_MODE",""), datetime.now(IST))
    if result is None:
        print("Stale or out-of-window trigger; skip.")
        return
    action, cron, slot = result
    if slot and receipt(slot).exists():
        print(f"Already published: {slot}")
        return
    if slot and attempt(slot).exists():
        raise RuntimeError(f"Unconfirmed publication for {slot}; verify Instagram before retry.")
    if action == "publish" and not prepared(slot):
        raise RuntimeError(f"Missing validated midnight render for {slot}; no publication")
    if action == "prepare":
        now = datetime.now(IST)
        today = now.date().isoformat()
        if all(prepared(f"{today}-{label}") or receipt(f"{today}-{label}").exists() or attempt(f"{today}-{label}").exists()
               for label, _ in future_slots(now)):
            print("All remaining slots already prepared/published/reserved.")
            return
    with open(os.environ["GITHUB_OUTPUT"], "a") as out:
        print(f"action={action}", file=out)
    with open(os.environ["GITHUB_ENV"], "a") as env:
        print(f"REEL_CRON={cron}", file=env)
        if action in {"publish","test"}:
            print(f"REEL_META_PATH={metadata(slot)}", file=env)
        if action == "test":
            print(f"REEL_ONE_OFF_SLOT={TEST_SLOT}", file=env)
        if action == "extra_relationship":
            print("REEL_CONTENT=relationship", file=env)
            print("REEL_SLOT=", file=env)
            print("REEL_ONE_OFF_SLOT=", file=env)
            print("REEL_META_PATH=latest_meta.json", file=env)

def run(*args):
    subprocess.run(args, check=True)

def commit(paths, message):
    run("git","add","--",*map(str,paths))
    run("git","commit","-m",message)
    run("git","pull","--rebase","origin","main")
    run("git","push","origin","HEAD:main")

def host_media(data, tag):
    import hashlib
    import re
    media = Path(data["filename"])
    if not re.fullmatch(r"reel_[a-z0-9_]+\.mp4", media.name) or str(media) != media.name:
        raise ValueError("Invalid media filename")
    if subprocess.run(["gh","release","view",tag],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode:
        run("gh","release","create",tag,"--title",tag,"--notes","Temporary Reel media")
    run("gh","release","upload",tag,str(media))
    data.update(release_tag=tag, media_sha256=hashlib.sha256(media.read_bytes()).hexdigest())
    return data

def host_manual():
    path = Path("latest_meta.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    tag = "reel-manual-" + os.environ["GITHUB_RUN_ID"]
    host_media(data, tag)
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
    commit([path,"history.json"], "Host manual Reel metadata")

def prepare(test=False):
    today = datetime.now(IST).date()
    if test:
        if today != TEST_DATE or datetime.now(IST).hour >= 16:
            raise RuntimeError("One-time test preparation outside authorized window")
    elif today < CUTOVER:
        raise RuntimeError("Preparation before cutover")
    failed = []
    for label, (hour, minute, kind) in ({"relationship-test": (0,0,"relationship")} if test else SLOTS).items():
        slot = f"{today.isoformat()}-{label}"
        if datetime.now(IST).date() != today:
            raise RuntimeError("Batch crossed midnight; stop")
        now = datetime.now(IST)
        deadline = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if not test and now >= deadline:
            print(f"Missed slot; skip rendering: {slot}")
            continue
        if receipt(slot).exists() or attempt(slot).exists() or prepared(slot):
            print(f"Already prepared or reserved: {slot}")
            continue
        try:
            env = dict(os.environ, REEL_CRON="", REEL_SLOT=slot, REEL_CONTENT=kind)
            # A new process per slot isolates all TTS, render and theme globals.
            timeout = max(1, (now.replace(hour=16,minute=10,second=0,microsecond=0)-now).total_seconds()) if test else min(2400, max(1, (deadline-now).total_seconds()-120))
            subprocess.run([sys.executable,"-u","generate.py"],env=env,check=True,timeout=timeout)
            data = json.loads(Path("latest_meta.json").read_text(encoding="utf-8"))
            if data.get("scheduled_slot") != slot or data.get("content_kind") != kind:
                raise RuntimeError("Generated metadata mismatch")
            media = Path(data["filename"])
            info = validate_video(media,min_duration=58)
            if info["duration"] > 60 or not info["has_audio"] or (info["width"], info["height"]) != (1080,1920):
                raise RuntimeError("Invalid video dimensions/duration/audio")
            path = metadata(slot)
            path.parent.mkdir(exist_ok=True)
            path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
        except Exception as e:
            print(f"Failed {slot}: {type(e).__name__}: {e}",flush=True)
            failed.append(slot)
            continue
        if test and datetime.now(IST) >= datetime.now(IST).replace(hour=16,minute=10,second=0,microsecond=0):
            raise RuntimeError("Missed one-time test preparation deadline; no publication")
        # Persist this slot independently. Git conflicts stop the batch safely.
        tag = f"reel-{today.isoformat()}"
        host_media(data, tag)
        path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
        commit([path,"latest_meta.json","history.json"],f"Prepare scheduled Reel {slot}")
        print(f"Prepared {slot}: {media}",flush=True)
    if failed:
        raise RuntimeError("Missing renders: " + ", ".join(failed))

if __name__ == "__main__":
    if sys.argv[1:] == ["plan"]:
        plan()
    elif sys.argv[1:] == ["prepare"]:
        prepare()
    elif sys.argv[1:] == ["host"]:
        host_manual()
    elif sys.argv[1:] == ["test"]:
        prepare(test=True)
    else:
        raise SystemExit("Use plan or prepare")
