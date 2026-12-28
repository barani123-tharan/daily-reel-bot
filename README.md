# daily-reel-bot

Two automated Tamil 3D tech reels daily. Intended audience: ages 15–45,
from curious beginners to working developers.

- **08:30 and 18:30 IST** target publication times. Jobs start at 06:30 and
  16:30 IST with backups 23 minutes later. Each job re-reads main after
  acquiring the shared lock. The backup skips a finished slot, can reuse a
  validated render, and stops on an unconfirmed publish attempt. The bot
  prepares the Instagram container in advance and waits for the target.
  GitHub or Instagram can run late. Scheduled publication stops 15 minutes
  past the target. Look for the link in `publish_receipts/YYYY-MM-DD-am.json`
  or the corresponding `-pm.json`. If there is only a reservation in
  `publish_attempts/`, check the account before taking further action.
- Manual dispatch defaults to `scheduled`. It can independently start the
  current slot during the two-hour preparation window and up to 15 minutes
  after the target. It uses the same lock and duplicate guards. Select
  `extra` only for an explicitly requested immediate additional post.
  Code pushes and merges do not trigger Reel publication.
- **58–60 seconds mandatory**: narration fits to 59 seconds with bounded tempo,
  and final MP4 must have portrait 1080×1920 video plus audio; out-of-range
  videos are not published.
- **Trend signals:** relevant recent titles from Google Trends India RSS and the
  public Hacker News top stories API; no paid trend API. Select a relevant
  learning topic using current evidence, otherwise use an evergreen topic.
  Evidence is recorded in metadata. These are public interest signals, not
  Instagram's private recommendation algorithm.
- **Analytics:** check the latest ten Instagram reels where insights are
  available, record each snapshot, and use watch time, views, skips, saves
  and shares to improve hooks and content. Missing insights are reported as
  unknown, not as observed zero. No guarantee of viral reach.
- **Hook:** first two seconds are designed to be accessible, compelling,
  truthful and visual. Tamil voice with natural English tech terms, readable
  Tanglish subtitles, practical examples, and a simple question.
- **3D:** Blender original presenter; free offline Rhubarb phonetic mouth cues
  (language independent, not certified perfectly accurate for Tamil). Set
  `REEL_3D_PRESENTER=off` to opt out or `REEL_LOCAL_VISEMES=energy` to use the
  original amplitude-based mouth movement.
- **Publication:** exact hosted bytes checked, same-caption duplicate check,
  one publish request, plus per-slot receipt with Instagram permalink. No
  manual publish action required.
- **Preview:** experimental growth branch only renders a sample and uploads
  a workflow artifact; it never posts to Instagram.

Existing secrets: GEMINI_API_KEY, IG_ACCESS_TOKEN, IG_USER_ID. Optional
LIPSYNC_API_URL / LIPSYNC_API_TOKEN are only needed for strict external
lip-sync mode; do not enable unless the service is configured and authorized.
No keys are embedded in source.

### Offline checks

With Python 3.11+, FFmpeg and the project dependencies installed, run
`python test_growth.py` and `python test_slot_guard.py`. The second suite
mocks Instagram, Git, video validation and time. It never publishes.
