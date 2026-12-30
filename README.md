# daily-reel-bot

Four original Tamil Reels per day, starting 29 December 2026.

| Publish time (IST) | Content |
| --- | --- |
| 08:30 | Coding and technology |
| 12:30 | Love and relationship communication |
| 16:30 | Coding and AI |
| 20:30 | Everyday behaviour and communication |

- **00:00 IST** starts the batch; 00:23 backup recovers missing renders.
  Rendering takes time; four videos cannot be guaranteed ready at midnight.
  Each validated render and per-slot metadata are committed independently to
  `scheduled/YYYY-MM-DD-HHMM.json`. Actual video files are at the repository root.
- Coding retains the existing 3D presenter, trend discovery and voice pipeline.
  Relationship and everyday behaviour use original 2D cartoon chat examples,
  purple theme, natural Tamil narration and matching captions. The examples
  are not clinical claims or guaranteed psychological tricks.
- Publication starts 20 minutes before each target and has a backup at target
  plus three minutes. The shared lock prevents overlapping writes; each
  publication reads only its prepared slot and refuses to publish after a
  15-minute late window. Check `publish_receipts/YYYY-MM-DD-HHMM.json` for
  the actual Instagram permalink; an attempt without receipt requires manual
  verification before retrying. A missed render fails closed rather than
  publishing the wrong video. GitHub/Instagram delays are possible.
- Manual dispatch: `prepare` recovers missing videos within the midnight
  preparation window; `scheduled` publishes only the selected current slot;
  `extra` remains an explicitly requested immediate additional post.
  The old evening slot is honored on Dec 28 only. No push or merge publishes.
- This is API-based auto-publishing, not Instagram native Scheduled Content.
  Editable cover images in the native app are not created. The local video
  metadata and preview video can be viewed on GitHub before publication.
- Four daily renders increase compute/storage/API usage. Keep an eye on
  provider quotas and free-tier limits; no paid services are newly enabled.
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
  short subtitles, practical examples and one closing action.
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

### Gemini usage per render

The normal path needs one script generation and one narration generation.
Each render process allows up to five script requests and eight voice requests,
including model fallbacks, payload compatibility checks, and timing repairs.
An exhausted limit can stop a render or trigger an existing fallback. Set
`REQUIRE_GEMINI_TTS=true` if a voice substitution is unacceptable.

Each prepared Reel records its script source and actual voice engine in the slot metadata.
The generation log reports request attempts and the sum of token counts
returned by Gemini. Discovery requests are excluded. Missing usage data,
including a request that timed out, may still be billable. The limits reset
for each new process, including recovery runs. They do not cap charges.

Run `python -m unittest -q test_gemini_usage test_growth test_character_factory test_daily_batch test_slot_guard test_reel_rules`
to check request handling, narration,
and the publishing safeguards offline. Gemini and Instagram are simulated.

### Offline checks

With Python 3.11+, FFmpeg and the project dependencies installed, run
`python test_growth.py`, `python test_slot_guard.py`, and `python test_daily_batch.py`. The second suite
mocks Instagram, Git, video validation and time. It never publishes.

### Release retention (operator controlled)
New scheduled and manual media are Release assets, not Git commits. Keep assets at least 14 days after verified publication; retain all assets with missing receipts, unresolved attempts, or future scheduled metadata. Review `gh release list` and each asset against scheduled metadata and receipts before deleting an individual asset with `gh release delete-asset TAG FILE`. Never delete receipts, history, or tags blindly. No automatic deletion is enabled. Existing Git blobs are not rewritten. Public unauthenticated asset access must be verified before enabling publishing. Independent concurrency lanes avoid cross-slot cancellation; Git conflicts fail closed and require review. Manual scheduled dispatch can overlap a cron lane, so the persisted attempt reservation remains essential.


## Seven editing rules for every new Reel

1. Change the caption or its one highlighted word at least every 2.5 seconds. Check the encoded picture for freezes lasting three seconds.
2. Open directly on the problem. Request the subject in the first spoken words and start the captions at frame zero. Strip common greetings.
3. Hint at the final answer at the start. Reserve scene six for the exact fix or line of dialogue.
4. Show 2–5 words at a time above the Instagram controls. Use the same timed subtitles in both renderers. Timing follows scene and pause estimates.
5. Remove common Tamil and English fillers and shorten interior silences of 450 ms or more to about 180 ms before fitting the narration.
6. Normalize the continuous voice track, soften effects and lower any music during speech. Check mono levels and pauses.
7. End with one action. Tech asks for a save, relationships ask for a comment and everyday behaviour asks for a follow. Reject competing engagement requests in the script and remove promotional lines from the post copy.

The publisher verifies the video and caption against the stored edit report before contacting Instagram. Two specific pre-rendered files from December 30 retain their original release checks. The four daily times stay unchanged.

CI renders a 59-second story and a short tech example with synthetic test tones. To run those tests locally, install Chromium for Playwright and set `REEL_RENDER_TEST=1`. No Instagram or Gemini credentials are needed. The automated checks cannot judge how compelling a hook is or replace listening on an actual phone.
