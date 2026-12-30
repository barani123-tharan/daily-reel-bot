"""Offline publication and backup tests. No Instagram, Git or credentials required."""
from contextlib import chdir
from datetime import datetime, timedelta
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import call, patch

from reel_growth import IST
import plan_slot


class SlotTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.dict(os.environ, {
            "GITHUB_REPOSITORY": "example/test",
            "IG_ACCESS_TOKEN": "dummy", "IG_USER_ID": "account",
            "GITHUB_EVENT_NAME": "schedule", "EVENT_CRON": "23 1 * * *",
            "GITHUB_OUTPUT": "output", "GITHUB_ENV": "env",
        }))
        import publish
        self.enterContext(chdir(tmp.name))
        self.pub = publish
        self.slot = "2026-12-28-am"
        self.now = datetime(2026, 12, 28, 6, 30, tzinfo=IST)
        for module in ("reel_growth", "publish", "plan_slot"):
            clock = self.enterContext(patch(module + ".datetime", wraps=datetime))
            clock.now.side_effect = lambda tz: self.now.astimezone(tz)
        self.enterContext(patch("reel_growth.time.sleep", side_effect=self.advance))
        self.enterContext(patch("publish.validate_video", return_value={
            "duration": 59.0, "has_audio": True, "width": 1080, "height": 1920}))
        self.enterContext(patch("publish.wait_for_pages", return_value="https://example.org/test.mp4"))
        self.git = self.enterContext(patch("publish.subprocess.run"))
        self.posts = []
        self.ambiguous = False
        self.enterContext(patch("publish.api", side_effect=self.api))
        self.meta = {"filename": "reel_test.mp4", "caption": "New reel", "scheduled_slot": self.slot}
        self.meta["edit_checks"] = dict(version=1, sha256=hashlib.sha256(b"mock").hexdigest(),
            caption_sha256=hashlib.sha256(self.meta["caption"].encode()).hexdigest(), action="save",
            hook="Which bug?", payoff="Fix the query", longest_beat_cs=210, caption_events=38,
            first_caption_cs=0, caption_end_cs=5900, mono_db=-16)
        Path("latest_meta.json").write_text(json.dumps(self.meta))
        Path(self.meta["filename"]).write_bytes(b"mock")
        os.environ["REEL_CRON"] = "0 1 * * *"

    def advance(self, seconds):
        self.now += timedelta(seconds=seconds)

    def api(self, method, path, **kwargs):
        if path == "account/media":
            return {"data": []} if method == "GET" else {"id": "container"}
        if path == "container":
            return {"status_code": "FINISHED"}
        if path == "account/media_publish":
            self.assertTrue(Path(f"publish_attempts/{self.slot}.json").exists())
            # Ensure the reservation has reached origin before calling Instagram.
            refresh = call(["git", "pull", "--rebase", "origin", "main"], check=True)
            self.assertEqual(self.git.call_args_list, [
                refresh,
                call(["git", "add", str(Path("publish_attempts") / f"{self.slot}.json")], check=True),
                call(["git", "commit", "-m", f"Reserve Instagram publish slot {self.slot}"], check=True),
                refresh,
                call(["git", "push", "origin", "HEAD:main"], check=True),
            ])
            self.posts.append(self.now)
            if self.ambiguous:
                raise RuntimeError("Ambiguous response")
            return {"id": "published"}
        if path == "published":
            return {"permalink": "https://example.org/reel", "timestamp": self.now.isoformat()}
        raise AssertionError(path)

    def test_invalid_edit_fails_before_upload_or_publish(self):
        Path(self.meta["filename"]).write_bytes(b"changed")
        with patch("publish.api") as api, patch("publish.wait_for_pages") as upload:
            with self.assertRaisesRegex(ValueError,"pre-publication"):
                self.pub.main()
            api.assert_not_called()
            upload.assert_not_called()
        self.assertEqual(self.posts, [])

    def test_on_time_and_backup_skips(self):
        target = self.now + timedelta(hours=2)
        self.pub.main()
        self.pub.main()
        plan_slot.plan()
        self.assertEqual(self.posts, [target])
        self.assertFalse(Path("output").exists())
        receipt = json.loads(Path(f"publish_receipts/{self.slot}.json").read_text())
        self.assertEqual(receipt["permalink"], "https://example.org/reel")

    def test_uncertain_response_blocks_second_post(self):
        self.ambiguous = True
        with self.assertRaisesRegex(RuntimeError, "Ambiguous"):
            self.pub.main()
        with self.assertRaisesRegex(RuntimeError, "Unconfirmed"):
            plan_slot.plan()
        self.assertEqual(len(self.posts), 1)

    def test_backup_reuses_same_slot_only(self):
        self.advance(23 * 60)
        plan_slot.plan()
        self.assertIn("reuse=true", Path("output").read_text())
        self.now = self.now.replace(day=29)
        Path("output").write_text("")
        plan_slot.plan()
        self.assertIn("reuse=false", Path("output").read_text())

    def test_four_independent_duplicate_windows(self):
        media = {"caption":"Earlier Reel", "media_product_type":"REELS",
                 "timestamp":"2026-12-29T07:00:05+00:00", "id":"existing"}
        with patch("publish.api", return_value={"data":[media]}):
            for label in ("0830","1630","2030"):
                self.assertIsNone(self.pub.duplicate("New Reel",f"2026-12-29-{label}"))
            self.assertEqual(self.pub.duplicate("New Reel","2026-12-29-1230"),media)

    def test_new_one_time_test_isolated(self):
        self.slot = "2026-12-28-relationship-test"
        self.now = self.now.replace(hour=15,minute=30)
        self.meta.update(scheduled_slot=self.slot,content_kind="relationship")
        Path("latest_meta.json").write_text(json.dumps(self.meta))
        with patch.dict(os.environ,{"REEL_CRON":"","REEL_ONE_OFF_SLOT":self.slot}):
            self.pub.main()
            self.pub.main()
            self.assertEqual(len(self.posts),1)
            receipt=json.loads(Path(f"publish_receipts/{self.slot}.json").read_text())
            self.assertEqual(receipt["status"],"published")
            self.now=self.now.replace(hour=16,minute=15)
            with self.assertRaisesRegex(RuntimeError,"expired"):
                self.pub.main()

    def test_same_slot_different_caption(self):
        media = {"caption": "Another caption", "media_product_type": "REELS",
                 "timestamp": "2026-12-28T03:00:05+0000", "id": "existing"}
        with patch("publish.api", return_value={"data": [media]}):
            self.assertEqual(self.pub.duplicate("New reel", self.slot), media)
            self.assertIsNone(self.pub.duplicate("New reel", "2026-12-28-pm"))


if __name__ == "__main__":
    main()
