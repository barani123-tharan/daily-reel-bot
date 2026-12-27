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
now=datetime(2026,12,28,8,26,tzinfo=IST)
assert target_for("56 2 * * *",now)[0].hour==9
assert target_for("56 2 * * *",now)[0].minute==0
assert target_for("26 12 * * *",now)[0].hour==18
assert target_for("26 12 * * *",now)[0].minute==30
signal={"id":"T1","title":"Fresh tech","url":"https://example.org"}
assert choose_topic({"trend_id":"T1","topic":"New lesson"},"Fallback",[signal],[])==("New lesson",signal)
assert choose_topic({"trend_id":"BAD","topic":"Made up"},"Fallback",[signal],[])==("Fallback",None)
print("Duration, slot, and evidence-selection tests passed")
