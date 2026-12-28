"""Explicitly authorized single Instagram test; never modify main or scheduled slots."""
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path

FILE = "reel_hyperframes_debounce_20261228.mp4"
TAG = "reel-hyperframes-test-20261228-2245"
BRANCH = "refs/heads/hyperframes-test-20261228-2245"

def guard():
    from reel_growth import IST
    if (os.environ.get("GITHUB_REF") != BRANCH or os.environ.get("GITHUB_RUN_ATTEMPT") != "1"
            or datetime.now(IST) >= datetime(2026,12,28,23,55,tzinfo=IST)):
        raise SystemExit("Test authorization expired or invalid run; no publication")

def main():
    guard()
    import publish
    from video_engine import validate_video
    assert publish.api("GET", publish.UID, params={"fields":"username"})["username"].lower() == "wordsof.barani", "Expected Instagram account not found"
    info = validate_video(FILE,min_duration=58)
    if not (info["duration"] <= 60 and info["width"] == 1080 and info["height"] == 1920 and info["has_audio"]):
        raise RuntimeError("Invalid video")
    # This release is reserved before we call the existing publisher, whose
    # caption check and single media_publish request prevent duplicate posts.
    meta = {"filename":FILE,"topic":"Debouncing in search bars","content_kind":"tech","release_tag":TAG,
            "media_sha256":hashlib.sha256(Path(FILE).read_bytes()).hexdigest(),
            "caption":"Search box-la every key press-kum API call? 😳\n\nDebouncing waits until typing stops before sending the latest query. 300 ms is just an example — choose a delay that fits your UI.\n\nSave this React tip! Next: debounce vs throttle.\n\n#ReactJS #JavaScript #TamilCoding #WebDevelopment #DeveloperTips"}
    Path("latest_meta.json").write_text(json.dumps(meta, ensure_ascii=False),encoding="utf-8")
    original_api=publish.api
    def guarded_api(method,path,**kwargs):
        # Check again immediately before the irreversible API call.
        if method=="POST" and path.endswith("/media_publish"): guard()
        return original_api(method,path,**kwargs)
    publish.api=guarded_api
    os.environ["REEL_CRON"]=""
    os.environ["REEL_ONE_OFF_SLOT"]=""
    os.environ["REEL_META_PATH"]="latest_meta.json"
    publish.main()

if __name__=="__main__":
    main()
