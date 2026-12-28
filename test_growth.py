import tempfile
import subprocess
from datetime import datetime
from pathlib import Path
from reel_growth import IST, target_for, fit_narration, duration, choose_topic

with tempfile.TemporaryDirectory() as raw:
    for seconds in (48,67):
        wav=Path(raw)/f"in{seconds}.wav"
        out=Path(raw)/f"out{seconds}.wav"
        subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i",f"sine=frequency=200:duration={seconds}",
            "-ar","24000","-ac","1","-c:a","pcm_s16le",str(wav)],check=True)
        fit_narration(wav,out)
        assert 58 <= duration(out) <= 60
from plan_slot import resolve
from reel_growth import wait_for_slot
from unittest.mock import patch
now = datetime(2026, 12, 28, 6, 30, tzinfo=IST)
for cron in ("0 1 * * *", "23 1 * * *"):
    assert target_for(cron, now) == (now.replace(hour=8), "2026-12-28-am")
for cron in ("0 11 * * *", "23 11 * * *"):
    assert target_for(cron, now) == (now.replace(hour=18), "2026-12-28-pm")
assert resolve("schedule", "0 1 * * *", "", now) == ("0 1 * * *", "2026-12-28-am")
assert resolve("schedule", "0 1 * * *", "", now.replace(hour=9)) is None
assert resolve("schedule", "0 11 * * *", "", now) is None
assert resolve("workflow_dispatch", "", "scheduled", now) == ("0 1 * * *", "2026-12-28-am")
assert resolve("workflow_dispatch", "", "scheduled", now.replace(hour=10)) is None
assert resolve("workflow_dispatch", "", "scheduled", now.replace(hour=16))[1].endswith("-pm")
assert resolve("workflow_dispatch", "", "extra", now) == ("", None)
for invalid in [("push", "", ""), ("workflow_dispatch", "", "invalid"), ("schedule", "unknown", "")]:
    try:
        resolve(*invalid, now)
    except ValueError:
        pass
    else:
        raise AssertionError("An unknown event could trigger a publication")
with patch("reel_growth.datetime") as clock, patch("reel_growth.time.sleep") as sleep:
    clock.now.return_value = now
    wait_for_slot("0 1 * * *")
    sleep.assert_called_once_with(7200)
    clock.now.return_value = now.replace(hour=8, minute=46)
    try:
        wait_for_slot("0 1 * * *")
    except RuntimeError:
        pass
    else:
        raise AssertionError("Late publication must be rejected")
signal={"id":"T1","title":"Fresh tech","url":"https://example.org"}
assert choose_topic({"trend_id":"T1","topic":"New lesson"},"Fallback",[signal],[])==("New lesson",signal)
assert choose_topic({"trend_id":"BAD","topic":"Made up"},"Fallback",[signal],[])==("Fallback",None)
print("Duration, slot, and evidence-selection tests passed")
