"""Offline checks for the shared Reel editor. No account access or live posts."""
from contextlib import chdir
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

import generate as g
import reel_rules as rules
import relationship


def audio(path, source):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", source,
                    "-ar", "44100", "-ac", "2", path], check=True)


class EditTests(TestCase):
    def setUp(self):
        self.enterContext(chdir(self.enterContext(TemporaryDirectory())))
        self.data = relationship._fallback("relationship", [])
        self.scenes = self.data["scenes"]

    def test_open_directly_and_reveal_before_a_single_action(self):
        self.scenes[0].update(voice_text="ஹாய் கைஸ், ம்ம், அது வந்து ரிப்ளை வரலையா?",
                              sub_text="Hi guys! Mmm, adhu vandhu Reply varalaiya?")
        self.scenes[-1]["voice_text"] = "Follow me and save this!"
        self.data["caption"] = "Missed a reply?\nLike this!\nFollow @wirdsof.barani"
        action = rules.edit_script(self.data, "relationship")
        self.assertEqual(self.scenes[0]["voice_text"], "ரிப்ளை வரலையா?")
        self.assertEqual(self.scenes[0]["sub_text"], "Reply varalaiya?")
        self.assertIn("END", self.scenes[0]["kicker"])
        self.assertEqual(self.scenes[-2]["kind"], "trick")
        self.assertEqual(self.data["caption"], "Missed a reply?")
        self.assertEqual(action, "comment")
        self.assertEqual(self.scenes[-1]["voice_text"], rules.ENDINGS[action][1])
        self.assertEqual(self.scenes[-1]["sub_text"], rules.ENDINGS[action][2])

    def test_all_backup_stories_use_editor(self):
        for kind, items in relationship.FALLBACK.items():
            used = []
            for topic, *_ in items:
                item = relationship._fallback(kind, used)
                used.append(topic)
                action = rules.edit_script(item, kind)
                self.assertIn(action, rules.ENDINGS)
                self.assertNotIn("@wirdsof.", str(item))
                scenes = item["scenes"]
                with patch.object(g,"detect_silence_midpoints",return_value=[]):
                    timeline = g.align_scenes_to_audio(scenes, 59, "mock.wav")
                result = rules.write_captions("backup.ass", scenes, timeline, kind, "#79ebd3")
                self.assertEqual(result["caption_end_cs"], 5900)
                self.assertLessEqual(result["longest_beat_cs"], 250)
                self.assertGreaterEqual(result["caption_events"], 24)

    def test_block_competing_requests_and_missing_payoff(self):
        for key, value in [("voice_text","இப்பவே ஃபாலோ பண்ணுங்க"),
                           ("sub_text","Share with a friend!"),
                           ("sub_text","Save this for later"),
                           ("elements",[dict(type="chips_row",items=["Like", "Follow"])]),
                           ("elements",[dict(type="cta_buttons")]),
                           ("headline","Share pannunga"), ("kind","cta")]:
            with self.subTest(field=key), patch.dict(self.scenes[2], {key:value}):
                with self.assertRaises(ValueError):
                    rules.edit_script(self.data, "tech")

    def test_no_caption_orphans_and_one_coloured_word_per_beat(self):
        self.assertEqual(next(rules.caption_groups("Reply varalaya? Wait a little longer", 4)),
                         ["Reply","varalaya?"])
        for n in range(2, 65):
            words = [str(i) for i in range(n)]
            groups = list(rules.caption_groups(" ".join(words), 7))
            self.assertEqual(sum(groups, []), words)
            self.assertTrue(all(2 <= len(group) <= 5 for group in groups))
        for kind, y in [("tech",1410),("psychology",325)]:
            for scene in self.scenes:
                scene.update(sub_text="Choose these two words wisely", sub_highlights=["two","wisely"])
            timings = [(8*i,8*i+8,8) for i in range(7)]
            result = rules.write_captions("sample.ass", self.scenes, timings, kind, "#79EBD3")
            self.assertLessEqual(result["longest_beat_cs"], 250)
            events = [s for s in Path("sample.ass").read_text().splitlines() if s.startswith("Dialogue:")]
            self.assertEqual(len(events),result["caption_events"])
            self.assertTrue(events[0].startswith("Dialogue: 0,0:00:00.00,"))
            for line in events:
                self.assertIn(r"\pos(500,"+str(y)+")", line)
                self.assertEqual(line.count(r"{\c&HD3EB79&}"), 1)
                phrase = re.sub(r"\{[^}]*\}", "", line.split(",,", 2)[-1]).replace(r"\N", " ")
                self.assertIn(len(phrase.split()), range(2,6))

    def test_bad_caption_timeline(self):
        for text in ("One", "Too "+"x"*140):
            self.scenes[0]["sub_text"] = text
            with self.assertRaises(ValueError):
                rules.write_captions("a.ass", self.scenes, [(i,i+1,1) for i in range(7)],
                                     "relationship", "#ddee99")

    def test_trim_gaps_without_cutting_the_words(self):
        audio("gaps.wav", "sine=duration=4,volume=0:enable='between(t,1,3)'")
        with self.assertRaisesRegex(ValueError, "Long gap"):
            rules.check_voice("gaps.wav", 4)
        path = rules.tighten_voice("gaps.wav", "tight.wav")
        self.assertAlmostEqual(g.get_duration(path), 2.18, delta=.06)
        rules.check_voice(path, g.get_duration(path))
        audio("empty.wav","anullsrc=d=3")
        with self.assertRaisesRegex(ValueError, "usable speech"):
            rules.tighten_voice("empty.wav","missing.wav")

    def test_check_exact_media_post_copy_and_valid_edits(self):
        q = dict(version=1, action="follow", hook="Too soon?", payoff="Ask first",
                 first_caption_cs=0, caption_end_cs=5900, mono_db=-17, caption_events=35,
                 longest_beat_cs=240, sha256="abc", caption_sha256=g.hashlib.sha256(b"Test").hexdigest())
        meta = dict(caption="Test",edit_checks=q)
        rules.validate_report(meta,"abc")
        for bad in [dict(hook="Hi guys"),dict(payoff=""),dict(action="save and follow"),
                    dict(longest_beat_cs=301),dict(first_caption_cs=400),dict(mono_db=-50),
                    dict(sha256="wrong"),dict(caption_sha256="changed")]:
            with patch.dict(q,bad), self.assertRaises(ValueError):
                rules.validate_report(meta,"abc")
        for slot, digest in rules.PREPARED.items():
            rules.validate_report({"scheduled_slot":slot}, digest)
            with self.assertRaises(ValueError):
                rules.validate_report({"scheduled_slot":slot}, "other")
        with self.assertRaises(ValueError):
            rules.validate_report({"scheduled_slot":"2026-12-31-0830"}, digest)

    def test_three_second_freeze_fails_even_with_audio(self):
        subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=s=1080x1920:d=3.4:r=10",
                        "-f","lavfi","-i","sine=duration=3.4","-c:v","libx264","-threads","2",
                        "-preset","ultrafast","-c:a","aac","static.mp4"], check=True)
        with self.assertRaisesRegex(ValueError,"froze"):
            rules.media_checks("static.mp4")

    @skipUnless(os.getenv("REEL_RENDER_TEST")=="1","Needs Chromium")
    def test_portrait_story_and_tech_renders(self):
        # Real Chromium, H.264, captions, motion, music ducking and mono output.
        # Replace only the external voice provider and web fonts.
        css = g.build_css
        def offline(theme):
            return re.sub(r"@import [^\n]+", "", css(theme))
        self.enterContext(patch.object(g,"build_css",side_effect=offline))
        self.enterContext(patch.object(g,"ACTIVE_THEME","burgundy"))
        self.enterContext(patch.dict(os.environ, REEL_PREVIEW_PRESET="ultrafast"))
        for kind in ("relationship","tech"):
            with self.subTest(kind=kind), patch.object(g, "CONTENT_KIND", kind):
                rules.edit_script(self.data, kind)
                if kind == "relationship":
                    g.character_factory.plan(self.data, [])
                    audio("bgm.mp3", "sine=frequency=180:duration=2")
                    seconds = 59
                else:
                    Path("bgm.mp3").unlink(missing_ok=True)
                    self.scenes[0].update(headline="Why the rounding?", elements=[
                        dict(type="code_card", code="0.1 + 0.2 === 0.3"),
                        dict(type="alert_card", title="False", sub="A tiny difference")])
                    captions = ["Two decimals", "One sum", "Why false?", "Binary numbers",
                                "Tiny errors", "Compare distances", "Save this"]
                    for scene, phrase in zip(self.scenes, captions):
                        scene["sub_text"] = phrase
                    seconds = 7
                audio("mock.wav", f"sine=frequency=440:duration={seconds}")
                if kind=="tech":
                    timing = [(i,i+1,1) for i in range(7)]
                    parts = [(0,7,7)]
                else:
                    timing = parts = g.align_scenes_to_audio(self.scenes, seconds, "mock.wav")
                report = rules.write_captions("sample.ass", self.scenes, timing, kind, "#79ebd3")
                assets = g.render_all_assets(self.scenes[:len(parts)], parts)
                clips = [g.render_scene_clip(i, assets[i], start, d, "mock.wav")
                         for i, (start, _, d) in enumerate(parts)]
                g.assemble_final_reel(clips, parts, assets, "sample.mp4", "mock.wav", "sample.ass")
                info = g.validate_video("sample.mp4", min_duration=seconds-.1)
                self.assertEqual((info["width"],info["height"],info["has_audio"]),(1080,1920,True))
                mono = rules.media_checks("sample.mp4")
                print("Render verified", kind, info["duration"], "seconds", report, "mono dB", mono)
