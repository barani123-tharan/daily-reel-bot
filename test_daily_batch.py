"""Offline only; never call Instagram, Gemini or GitHub."""
from datetime import datetime
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import patch, Mock

from reel_growth import IST, SLOTS, target_for
from daily_batch import resolve, PUBLISH_CRONS, prepared, plan, future_slots, prepare

class BatchTests(TestCase):
    def test_all_ist_times(self):
        for cron, (h,m,label) in PUBLISH_CRONS.items():
            minute, hour, *_ = cron.split()
            start = (int(hour)*60 + int(minute) + 330)%1440
            now = datetime(2026,12,29,start//60,start%60,tzinfo=IST)
            self.assertEqual(resolve("schedule",cron,"",now), ("publish",cron,f"2026-12-29-{label}"))
            self.assertEqual(target_for(cron,now)[0],now.replace(hour=h,minute=m))
        self.assertEqual(len({v[2] for v in PUBLISH_CRONS.values()}),4)

    def test_batch_and_cutover(self):
        midnight = datetime(2026,12,29,0,0,tzinfo=IST)
        self.assertEqual(resolve("schedule","30 18 * * *","",midnight),("prepare","",None))
        self.assertEqual(resolve("schedule","30 18 * * *","",midnight.replace(hour=6)),("prepare","",None))
        self.assertEqual(resolve("workflow_dispatch","","prepare",midnight.replace(hour=13)),("prepare","",None))
        self.assertIsNone(resolve("workflow_dispatch","","prepare",midnight.replace(hour=20,minute=30)))
        self.assertEqual(resolve("schedule","0 11 * * *","",midnight.replace(day=28,hour=16,minute=30))[0],"legacy")
        self.assertIsNone(resolve("schedule","0 11 * * *","",midnight.replace(hour=16,minute=30)))
        self.assertIsNone(resolve("schedule","40 2 * * *","",midnight.replace(hour=9)))
        self.assertEqual(resolve("workflow_dispatch","","scheduled",midnight.replace(hour=12,minute=10))[2],"2026-12-29-1230")

    def test_future_only_recovery(self):
        now = datetime(2026,12,29,13,0,tzinfo=IST)
        self.assertEqual([label for label, _ in future_slots(now)], ["1630", "2030"])
        self.assertEqual(resolve("schedule","47 7 * * *","",now),("prepare","",None))
        self.assertEqual(resolve("schedule","40 9 * * *","",now.replace(hour=15,minute=10))[2],"2026-12-29-1630")
        self.assertIsNone(resolve("workflow_dispatch","","scheduled",now.replace(hour=15,minute=10)))
        self.assertIsNone(resolve("schedule","47 11 * * *","",now.replace(hour=21)))
    
    def test_one_off_example(self):
        d = datetime(2026,12,28,15,10,tzinfo=IST)
        self.assertIsNone(resolve("schedule","45 9 28 12 *","",d))
        self.assertIsNone(resolve("workflow_dispatch","","example",d))
        self.assertEqual(resolve("workflow_dispatch","","relationship_test",d),("test","","2026-12-28-relationship-test"))
        self.assertIsNone(resolve("workflow_dispatch","","relationship_test",d.replace(hour=16)))
        self.assertIsNone(resolve("workflow_dispatch","","relationship_test",d.replace(day=29)))
        self.assertIsNone(resolve("schedule","45 9 28 12 *","",d.replace(day=29)))
        self.assertIsNone(resolve("schedule","40 14 * * *","",d.replace(hour=20,minute=10)))
        self.assertIsNone(resolve("schedule","40 10 * * *","",d.replace(hour=16,minute=10)))

    def test_extra_relationship_is_unrestricted_manual_run(self):
        for day in (28, 29, 30):
            for hour in (0, 8, 16, 23):
                now = datetime(2026, 12, day, hour, 0, tzinfo=IST)
                self.assertEqual(resolve("workflow_dispatch", "", "extra_relationship", now),
                                 ("extra_relationship", "", None))
        self.assertEqual(resolve("workflow_dispatch", "", "extra", now), ("extra", "", None))
        self.assertEqual(resolve("schedule", "40 6 * * *", "extra_relationship",
                                 now.replace(hour=12, minute=10))[0], "publish")

    def test_extra_relationship_plan_uses_manual_metadata(self):
        with TemporaryDirectory() as tmp:
            out, env = Path(tmp) / "out", Path(tmp) / "env"
            with patch.dict(os.environ, {"GITHUB_EVENT_NAME": "workflow_dispatch",
                            "DISPATCH_MODE": "extra_relationship", "EVENT_CRON": "",
                            "GITHUB_OUTPUT": str(out), "GITHUB_ENV": str(env)}):
                plan()
            self.assertEqual(out.read_text(), "action=extra_relationship\n")
            self.assertEqual(dict(line.split("=", 1) for line in env.read_text().splitlines()),
                             {"REEL_CRON": "", "REEL_CONTENT": "relationship", "REEL_SLOT": "",
                              "REEL_ONE_OFF_SLOT": "", "REEL_META_PATH": "latest_meta.json"})

    def test_ready_slot_isolated(self):
        old = Path.cwd()
        with TemporaryDirectory() as tmp:
            try:
                os.chdir(tmp)
                Path("scheduled").mkdir()
                slot = "2026-12-29-1230"
                data = {"filename":"reel_x.mp4","scheduled_slot":slot,"content_kind":"relationship"}
                Path("reel_x.mp4").touch()
                Path(f"scheduled/{slot}.json").write_text(json.dumps(data))
                self.assertTrue(prepared(slot))
                self.assertFalse(prepared("2026-12-29-2030"))
                now = datetime(2026,12,29,12,10,tzinfo=IST)
                with patch.dict(os.environ, {"GITHUB_EVENT_NAME":"schedule","EVENT_CRON":"40 6 * * *","GITHUB_OUTPUT":"out","GITHUB_ENV":"env"}), patch("daily_batch.datetime") as clk:
                    clk.now.return_value = now
                    plan()
                    self.assertEqual(Path("out").read_text(),"action=publish\n")
                    self.assertIn(f"REEL_META_PATH=scheduled/{slot}.json",Path("env").read_text())
                    Path("publish_attempts").mkdir()
                    Path(f"publish_attempts/{slot}.json").touch()
                    with self.assertRaisesRegex(RuntimeError,"Unconfirmed"):
                        plan()
            finally:
                os.chdir(old)

    def test_relationship_art(self):
        import relationship
        for kind in ("relationship","psychology"):
            self.assertEqual(relationship.pick_topic(kind,{})[0],kind)
        rendered=relationship.chat_html({"side":"right","text":"<hello>"})
        self.assertIn("&lt;hello&gt;",rendered)
        self.assertIn("chat-line right",rendered)

    def test_relationship_script_retry_and_original_fallback(self):
        import relationship
        from copy import deepcopy
        valid = relationship._fallback("relationship",[])
        invalid = deepcopy(valid)
        for scene in invalid["scenes"]:
            scene["elements"] = [{"type":"ok_card","text":"Test"}]
        call = Mock(side_effect=[invalid, deepcopy(valid)])
        result=relationship.script("relationship",valid["topic"],call,[],[],"")
        self.assertEqual(call.call_count,2)
        self.assertEqual(result["script_source"],"gemini_repaired")
        call=Mock(side_effect=[invalid, invalid])
        result=relationship.script("relationship","Other topic",call,[],[],"")
        self.assertEqual(result["script_source"],"authored_fallback")
        self.assertEqual(result["topic"],valid["topic"])
        self.assertEqual(len(result["scenes"]),7)
        self.assertTrue(all(s["elements"][0]["type"]=="chat_bubble" for s in result["scenes"]))
        with self.assertRaisesRegex(RuntimeError,"No unused"):
            relationship._fallback("relationship",[x[0] for x in relationship.FALLBACK["relationship"]])
        relationship._fallback("psychology",[])

if __name__ == "__main__":
    main()
