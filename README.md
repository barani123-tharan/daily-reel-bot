# daily-reel-bot

Daily Tamil coding reels: Gemini script/narration, motion graphics, FFmpeg,
GitHub Pages hosting and the existing Instagram publication workflow.

## Optional original 3D presenter (preview)

The current graphics pipeline and posting schedule are kept intact. The 3D
presenter is off by default. The experimental branch never publishes Instagram
reels. Its separate offline preview workflow renders a sample and uploads an
MP4 artifact without Gemini, Instagram, or other API credentials.

### Free local 3D mode

Set GitHub Actions repository variable `REEL_3D_PRESENTER=blender` after
reviewing the preview and merging. The workflow installs Blender and renders
an original stylized 3D cat with animated head, eyes, ears/body pose and
audio-energy-driven mouth movement. No paid video generation API is used.

The presenter is composited as a top-left inset; code, subtitles, narration and
motion graphics remain on the existing layout. This is actual 3D rendering,
but **audio-energy mouth motion is not phoneme-accurate Tamil lip-sync**.

### Google Flow or other uploaded original animation

Provide your own animated clip as `assets/presenter.mp4` (or a different file
through repository variable `PRESENTER_VIDEO`), set
`REEL_3D_PRESENTER=clip`. The clip is looped and cropped to a square presenter
inset. This mode does not automatically generate or download Flow clips.

### Real external lip-sync (optional, separately provisioned)

Use a service you have authorized that accepts the MP4 plus exact narration
WAV as multipart `video`, `audio`, and `speaker` fields, and returns MP4
bytes. Add Actions secrets `LIPSYNC_API_URL`, optionally `LIPSYNC_API_TOKEN`,
then set `REQUIRE_LIPSYNC=true` for strict service usage. The workflow rejects
missing services, invalid output and material duration mismatch. A model must
support the chosen character; the service is not bundled and its output must be
visually verified. No external lip-sync API is called in the default configuration.

`REQUIRE_REAL_VIDEO=true` makes an enabled presenter mode mandatory. The
Blender mode will stop on render errors; a supplied clip must be a valid video.
`REQUIRE_GEMINI_TTS` continues to control the existing narration behavior.

### Local offline test

Install Python 3.11+, Blender, FFmpeg and FFprobe. Linux headless systems can
use Xvfb and Mesa. Run:

```sh
python test_presenter.py
```

The test outputs `presenter-smoke.mp4`, verifying actual compositing, portrait
resolution, audio and duration using a synthetic test tone. It does not post
anything.

### Live workflow and secrets

The existing Gemini and Instagram secrets and twice-daily schedule are
unchanged. Keep the experimental mode off until the rendered sample and a
full-length Tamil reel are approved. To disable the presenter, set
`REEL_3D_PRESENTER=off`.
