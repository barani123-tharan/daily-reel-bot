# Legacy am/pm planner retained for historical tests; daily_batch.py plan is the active entry point.
"""Resolve one job before any rendering. All slot IDs use India local time."""
from datetime import datetime
import json
import os
from pathlib import Path

from reel_growth import IST, SCHEDULES, target_for


def resolve(event, cron, mode, now):
    """Only explicit manual extras are allowed outside the two daily windows."""
    now = now.astimezone(IST)
    if event == "workflow_dispatch" and mode == "extra":
        return "", None
    if event == "workflow_dispatch" and mode == "scheduled":
        candidates = [c for c,v in SCHEDULES.items() if v[2] in {"am", "pm"}]
    elif event == "schedule" and cron in SCHEDULES:
        candidates = [cron]
    else:
        raise ValueError("Unknown event, dispatch mode or schedule")
    for candidate in candidates:
        when, slot = target_for(candidate, now)
        if -900 <= (when - now).total_seconds() <= 7200:
            return candidate, slot
    return None


def plan():
    result = resolve(os.environ["GITHUB_EVENT_NAME"], os.getenv("EVENT_CRON", ""),
                     os.getenv("DISPATCH_MODE", ""), datetime.now(IST))
    if result is None:
        print("Skipping stale or out-of-window trigger.")
        return
    cron, slot = result
    reuse = False
    if slot:
        if Path(f"publish_receipts/{slot}.json").exists():
            print(f"Already processed {slot}.")
            return
        if Path(f"publish_attempts/{slot}.json").exists():
            raise RuntimeError(f"Unconfirmed publication for {slot}. Check Instagram before retrying.")
        meta = Path("latest_meta.json")
        if meta.exists():
            data = json.loads(meta.read_text())
            reuse = data.get("scheduled_slot") == slot and Path(data["filename"]).is_file()
    print(f"Preparing {slot or 'manual'} (reuse={reuse})")
    with open(os.environ["GITHUB_OUTPUT"], "a") as out:
        print("proceed=true", file=out)
        print(f"reuse={str(reuse).lower()}", file=out)
    with open(os.environ["GITHUB_ENV"], "a") as env:
        print(f"REEL_CRON={cron}", file=env)


if __name__ == "__main__":
    plan()
