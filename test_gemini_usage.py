"""Gemini request policy. Offline only, no payment, account, or network access."""
import base64
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import Mock, call, patch

import generate as g
import relationship


def reply(code=200, parts=None, detail="", headers=None):
    body = {"candidates": [{"content": {"parts": parts}}],
            "usageMetadata": {"totalTokenCount": 42}}
    result = Mock(status_code=code, text=detail, headers=headers or {})
    result.json.return_value = body
    return result


def voice():
    pcm = base64.b64encode(bytes(24000 * 2)).decode()
    return reply(parts=[{"inlineData": {"mimeType": "audio/L16;rate=24000", "data": pcm}}])


class UsageTests(TestCase):
    def setUp(self):
        self.post = self.enterContext(patch.object(g.requests, "post"))
        self.get = self.enterContext(patch.object(g.requests, "get"))
        self.sleep = self.enterContext(patch.object(g.time, "sleep"))
        self.enterContext(patch.object(g, "GEMINI_API_KEY", "offline-key"))
        self.enterContext(patch.object(g, "GEMINI_AUTH_FAILED", False))
        self.enterContext(patch.object(g, "GEMINI_STATS", dict(script=0, voice=0, reported_tokens=0)))
        self.enterContext(patch.object(g, "DISABLED_TTS_MODELS", set()))
        self.enterContext(patch.object(g, "WORKING_TTS_CONFIG", {"mode": None}))
        self.enterContext(patch.dict(os.environ, REQUIRE_GEMINI_TTS="true"))
        self.log = self.enterContext(redirect_stdout(StringIO()))
        self.wav = str(Path(self.enterContext(TemporaryDirectory())) / "test.wav")

    def test_normal_split_json_real_ffmpeg_and_usage(self):
        self.post.side_effect = [
            reply(parts=[{"thought": True, "text": "skip"}, {"text": '{"x":'}, {"text": "2}"}]),
            voice(),
        ]
        self.assertEqual(g.call_gemini_json("test", ["a"]), {"x": 2})
        output, seconds, engine = g.synth_single_narration("வணக்கம்", self.wav)
        self.assertEqual(output, self.wav)
        self.assertAlmostEqual(seconds, 1.22, places=2)
        self.assertTrue(engine.endswith(":" + g.NARRATOR_VOICE))
        self.assertEqual(g.GEMINI_STATS, dict(script=1, voice=1, reported_tokens=84))
        for req in self.post.call_args_list:
            self.assertNotIn("offline-key", req.args[0])
            self.assertFalse(req.kwargs["allow_redirects"])
            self.assertEqual(req.kwargs["headers"]["x-goog-api-key"], "offline-key")

    def test_auth_rejection_stops_model_sweep_and_story_retries(self):
        self.post.return_value = reply(400, detail="API_KEY_INVALID offline-key")
        data = relationship.script("relationship", "topic", g.call_gemini_json, ["a", "b"], [], "")
        self.assertEqual(data["script_source"], "authored_fallback")
        with self.assertRaisesRegex(RuntimeError, "REQUIRE_GEMINI_TTS"):
            g.synth_single_narration("hello", self.wav)
        self.assertEqual(self.post.call_count, 1)
        self.assertNotIn("offline-key", self.log.getvalue())

    def test_model_discovery_unauthorized_no_posts(self):
        self.get.return_value = reply(401)
        self.assertEqual(g.discover_gemini_models(), [])
        with self.assertRaises(g.GeminiUnavailable):
            g.call_gemini_json("test", ["a"])
        self.post.assert_not_called()
        self.assertNotIn("offline-key", self.get.call_args.args[0])

    def test_timeout_does_not_repeat_speech_or_print_exception_payload(self):
        self.post.side_effect = g.requests.Timeout("offline-key")
        with self.assertRaisesRegex(RuntimeError, "REQUIRE_GEMINI_TTS"):
            g.synth_single_narration("hello", self.wav)
        self.assertEqual(self.post.call_count, 1)
        self.assertNotIn("offline-key", self.log.getvalue())

    def test_failed_local_conversion_does_not_request_new_speech(self):
        self.post.return_value = voice()
        with patch.object(g, "convert_audio_bytes_to_wav",
                          side_effect=subprocess.CalledProcessError(1, "ffmpeg")):
            with self.assertRaises(subprocess.CalledProcessError):
                g.synth_single_narration("hello", self.wav)
        self.assertEqual(self.post.call_count, 1)

    def test_transient_conversion_reuses_same_bytes_and_recovers(self):
        self.post.return_value = voice()
        with patch.object(g, "convert_audio_bytes_to_wav",
                          side_effect=[subprocess.CalledProcessError(1, "ffmpeg"), None]) as convert, \
                patch.object(g, "get_duration", return_value=59):
            self.assertEqual(g.synth_single_narration("hello", self.wav)[1], 59)
        self.assertEqual(convert.call_count, 2)
        self.assertEqual(convert.call_args_list[0], convert.call_args_list[1])
        self.post.assert_called_once()

    def test_respect_retry_after_and_service_backoff(self):
        self.post.side_effect = [reply(429, headers={"Retry-After": "29"}), reply(503), voice()]
        g.synth_single_narration("hello", self.wav)
        self.assertEqual(self.sleep.call_args_list, [call(29), call(50)])
        self.assertEqual(self.post.call_count, 3)

    def test_long_wait_changes_model_without_premature_retry(self):
        self.post.side_effect = [reply(429, detail='{"retryDelay":"120s"}'), voice()]
        g.synth_single_narration("hello", self.wav)
        self.sleep.assert_not_called()
        self.assertNotEqual(*(c.args[0] for c in self.post.call_args_list))

    def test_variant_reuse_and_missing_model_skip(self):
        self.post.side_effect = [reply(404), reply(400), voice(), voice()]
        g.synth_single_narration("first", self.wav)
        g.synth_single_narration("second", self.wav)
        self.assertEqual(self.post.call_count, 4)
        self.assertEqual(self.post.call_args_list[2].args, self.post.call_args_list[3].args)
        self.assertEqual(g.WORKING_TTS_CONFIG["mode"], ("snake", "prebuilt"))

    def test_reel_limits_and_redaction(self):
        self.post.return_value = reply(404, detail="offline-key")
        with self.assertRaises(g.GeminiUnavailable):
            g.call_gemini_json("test", [f"m{i}" for i in range(20)])
        self.assertEqual(self.post.call_count, 5)
        self.post.return_value = reply(400, detail="offline-key")
        with self.assertRaises(RuntimeError):
            g.synth_single_narration("test", self.wav)
        self.assertEqual(g.GEMINI_STATS["voice"], 8)
        self.assertNotIn("offline-key", self.log.getvalue())

    def test_no_key_no_api_or_implicit_voice_in_strict_mode(self):
        with patch.object(g, "GEMINI_API_KEY", ""):
            self.assertEqual(g.discover_gemini_models(), [])
            with self.assertRaisesRegex(RuntimeError, "REQUIRE_GEMINI_TTS"):
                g.synth_single_narration("hello", self.wav)
            self.get.assert_not_called()
            self.post.assert_not_called()

    def test_existing_optional_fallback_still_works(self):
        self.post.return_value = reply(parts=[{"text": "no audio"}])
        with patch.dict(os.environ, REQUIRE_GEMINI_TTS="false"), patch.object(
                g.subprocess, "run") as run, patch.object(g, "get_duration", return_value=59):
            self.assertEqual(g.synth_single_narration("voice", self.wav)[2], "edge-tts")
            self.assertEqual(run.call_count, 2)
        self.assertEqual(self.post.call_count, 1)

    def test_target_replaces_initial_word_range_preserving_original_evidence(self):
        trend = {"id": "T1", "title": "Example", "url": "https://example.org/extra"}
        sample = relationship._fallback("relationship", [])
        for kind in ("tech", "relationship"):
            with patch.object(g, "CONTENT_KIND", kind):
                self.post.return_value = reply(parts=[{"text": json.dumps(sample)}])
                g.generate_motion_script("tech", sample["topic"], "demo", ["a"],
                                         trends=[trend], target_words=112)
                prompt = self.post.call_args.kwargs["json"]["contents"][0]["parts"][0]["text"]
                self.assertIn("112", prompt)
                self.assertNotIn("135", prompt)
                self.assertNotIn("https://example.org/extra", prompt)
        self.assertIn("url", trend)

    def test_all_four_slots_record_gemini_script_and_voice(self):
        from contextlib import chdir
        from reel_growth import SLOTS

        self.enterContext(chdir(Path(self.wav).parent))
        self.enterContext(patch.object(g, "ACTIVE_THEME", "burgundy"))
        for name, result in {
            "presenter_mode": "off", "load_state": {}, "save_state": None,
            "fetch_recent_reels_analytics": ("", {}), "live_signals": [],
            "render_all_assets": [{} for _ in range(7)], "render_scene_clip": "mock.mp4",
            "add_presenter": None,
            "check_final_mp4": {"duration": 59.0},
        }.items():
            self.enterContext(patch.object(g, name, return_value=result))
        self.get.return_value = reply()
        self.get.return_value.json.return_value = {"models": [
            {"name": "models/test-flash", "supportedGenerationMethods": ["generateContent"]}
        ]}
        self.enterContext(patch.object(g,"assemble_final_reel",
            side_effect=lambda *args: Path(args[3]).write_bytes(b"fixture")))
        self.enterContext(patch.object(g.reel_rules,"media_checks",return_value=-18.0))
        pcm = subprocess.check_output(["ffmpeg","-v","error","-f","lavfi","-i",
            "sine=frequency=320:sample_rate=24000:duration=58.5","-f","s16le","-"])
        audio = base64.b64encode(pcm).decode()
        for label, (_, _, kind) in SLOTS.items():
            slot = "2026-12-31-" + label
            data = relationship._fallback("relationship" if kind == "tech" else kind, [])
            data.pop("script_source")
            topic = data["topic"]
            self.post.side_effect = [
                reply(parts=[{"text": json.dumps(data)}]),
                reply(parts=[{"inlineData": {"mimeType": "audio/L16;rate=24000", "data": audio}}]),
            ]
            with self.subTest(slot=slot), patch.dict(os.environ, REEL_SLOT=slot), \
                    patch.object(g, "CONTENT_KIND", kind), \
                    patch.object(g, "pick_viral_topic", return_value=(kind, topic, "demo")), \
                    patch.object(relationship, "pick_topic", return_value=(kind, topic, "demo")):
                g.main()
                meta = json.loads(Path("latest_meta.json").read_text())
                self.assertEqual(meta["scheduled_slot"], slot)
                g.reel_rules.validate_report(meta, g.hashlib.sha256(b"fixture").hexdigest())
                self.assertEqual(meta["edit_checks"]["action"], {
                    "tech":"save","relationship":"comment","psychology":"follow"}[kind])
                self.assertEqual(meta["content_kind"], kind)
                self.assertEqual(meta["script_source"], "gemini")
                self.assertEqual(meta["voice_engine"], f"gemini:{g.GEMINI_TTS_MODELS[0]}:{g.NARRATOR_VOICE}")
                self.assertEqual(g.GEMINI_STATS, dict(script=1, voice=1, reported_tokens=84))
        self.assertEqual(self.post.call_count, 2 * len(SLOTS))

    def test_history_keeps_ids_out_of_prompt(self):
        row = {"id": "private-id", "caption": "A useful title", "timestamp": "2026-01-01"}
        with patch.object(g, "_detect_ig_media_list", return_value=("test", [row])), patch.object(
                g, "_fetch_media_insights", return_value={"views": 250, "saved": 4}):
            context, state = g.fetch_recent_reels_analytics({})
        self.assertNotIn("private-id", context)
        self.assertIn("A useful title", context)
        self.assertEqual(state["analytics_log"][0]["latest"]["id"], "private-id")


if __name__ == "__main__":
    main()
