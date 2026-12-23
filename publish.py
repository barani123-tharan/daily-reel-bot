import json
import os
import time
import requests

IG_ACCESS_TOKEN = os.environ["IG_ACCESS_TOKEN"].strip()
IG_USER_ID = os.environ["IG_USER_ID"].strip()
REPO = os.environ["GITHUB_REPOSITORY"]  # e.g. barani123-tharan/daily-reel-bot
OWNER, REPO_NAME = REPO.split("/")

API_HOST = "https://graph.instagram.com/v21.0" if IG_ACCESS_TOKEN.startswith("IG") else "https://graph.facebook.com/v21.0"


def wait_for_pages(video_url, timeout=300):
    print("Waiting for GitHub Pages URL:", video_url)
    start = time.time()
    while time.time() - start < timeout:
        try:
            r = requests.head(video_url, allow_redirects=True, timeout=15)
            if r.status_code == 200:
                print("Video is live on GitHub Pages!")
                return
        except requests.RequestException:
            pass
        time.sleep(15)
    raise TimeoutError("GitHub Pages took too long to serve the video.")


def publish_reel(video_url, caption):
    # Step 1: Create Reel container
    create_url = f"{API_HOST}/{IG_USER_ID}/media"
    payload = {
        "media_type": "REELS",
        "video_url": video_url,
        "caption": caption,
        "access_token": IG_ACCESS_TOKEN,
    }
    res = requests.post(create_url, data=payload, timeout=60)
    print("Container response:", res.text)
    res.raise_for_status()
    creation_id = res.json()["id"]

    # Step 2: Wait for Instagram to finish processing video
    status_url = f"{API_HOST}/{creation_id}"
    for _ in range(24):
        time.sleep(10)
        s = requests.get(
            status_url,
            params={"fields": "status_code,status", "access_token": IG_ACCESS_TOKEN},
            timeout=30,
        ).json()
        print("Processing status:", s)
        code = s.get("status_code")
        if code == "FINISHED":
            break
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram processing failed: {s}")
    else:
        raise TimeoutError("Instagram took too long to process the Reel.")

    # Step 3: Publish Reel
    pub_url = f"{API_HOST}/{IG_USER_ID}/media_publish"
    pub = requests.post(
        pub_url,
        data={"creation_id": creation_id, "access_token": IG_ACCESS_TOKEN},
        timeout=60,
    )
    print("Publish response:", pub.text)
    pub.raise_for_status()
    print("Reel published successfully! Media ID:", pub.json().get("id"))


def main():
    with open("latest_meta.json", "r", encoding="utf-8") as f:
        meta = json.load(f)

    video_url = f"https://{OWNER}.github.io/{REPO_NAME}/{meta['filename']}"
    wait_for_pages(video_url)
    publish_reel(video_url, meta["caption"])


if __name__ == "__main__":
    main()
