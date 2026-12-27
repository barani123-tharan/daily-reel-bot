# daily-reel-bot

Two automated Tamil 3D tech reels daily. Intended audience: ages 15–45,
from curious beginners to working developers.

- **09:00 and 18:30 IST** target publication times. GitHub Actions starts 34
  minutes earlier, renders and hosts the MP4, prepares the Instagram container,
  and waits until the target slot. GitHub scheduling delays and API latency can
  cause a late post; the bot stops instead of publishing more than 15 minutes
  late.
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
  manual publish action required. Manual workflow dispatch remains available
  for an explicit extra run.
- **Preview:** experimental growth branch only renders a sample and uploads
  a workflow artifact; it never posts to Instagram.

Existing secrets: GEMINI_API_KEY, IG_ACCESS_TOKEN, IG_USER_ID. Optional
LIPSYNC_API_URL / LIPSYNC_API_TOKEN are only needed for strict external
lip-sync mode; do not enable unless the service is configured and authorized.
No keys are embedded in source.
