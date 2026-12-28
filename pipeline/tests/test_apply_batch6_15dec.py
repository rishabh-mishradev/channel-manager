"""Apply batch 6 (15 Dec) — reel/song full gate + edge/remotion/telegram.

Offline only: koi asal network nahi (opener stub / dry-run), posting
taale chhue nahi gaye.
"""
import asyncio
import os
import sys
import tempfile
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import reel_factory as rf
import song_video as sv
import remotion_render as rr
import telegram_alert as ta
import telegram_chat_id as tg
import whisper_captions as wc

FAKE_TOKEN = "123456789:AAEfake-token_1234567890abcd"
ENV_ON = {"TELEGRAM_ALERTS_ENABLED": "true",
          "TELEGRAM_BOT_TOKEN": FAKE_TOKEN,
          "TELEGRAM_CHAT_ID": "123"}


def _stub_edge_modules():
    """websockets/edge_tts VM par nahi — import ke liye stub, network nahi."""
    if "edge_tts_tunnel" in sys.modules:
        return sys.modules["edge_tts_tunnel"]
    for name in ("websockets", "edge_tts", "edge_tts.constants",
                 "edge_tts.drm", "edge_tts.communicate",
                 "edge_tts.protocol", "edge_tts.config"):
        sys.modules.setdefault(name, types.ModuleType(name))
    c = sys.modules["edge_tts.constants"]
    c.WSS_URL = "wss://example.invalid"
    c.WSS_HEADERS = {}
    c.SEC_MS_GEC_VERSION = "1"
    sys.modules["edge_tts.drm"].DRM = object
    sys.modules["edge_tts.communicate"].connect_id = lambda: "x"
    p = sys.modules["edge_tts.protocol"]
    p.mkssml = p.ssml_headers_plus_data = p.date_to_string = lambda *a, **k: ""
    sys.modules["edge_tts.config"].TTSConfig = object
    import edge_tts_tunnel
    return edge_tts_tunnel


class ReelGate(unittest.TestCase):
    def test_script_lines_generation_path_barkarar(self):
        # draft mein generation/fallback gayab tha — merge se wapas
        import copy
        for j in rf.QUEUE:
            lines, _src = rf.script_lines(copy.deepcopy(j))
            self.assertGreaterEqual(len(lines), 4, j["id"])

    def test_script_lines_no_cap_no_dedupe(self):
        # Defect 5: poori lyrics, duplicates samet, order mein
        given = ["a", "a"] + [f"line {i}" for i in range(30)]
        lines, _ = rf.script_lines(
            {"kind": "song", "channel": "snap", "lines": given})
        self.assertEqual(lines, given)

    def test_script_lines_malformed(self):
        with self.assertRaises((TypeError, ValueError)):
            rf.script_lines({"kind": "song", "channel": "snap",
                             "lines": "ek line"})
        with self.assertRaises((TypeError, ValueError)):
            rf.script_lines({"kind": "galat", "channel": "snap",
                             "lines": ["x"]})

    def test_ace_payload_env_mapping_and_negative(self):
        payload = rf.ace_payload(["दिल है"], env=dict(os.environ))
        self.assertIn("lyrics", payload)
        with self.assertRaises(ValueError):
            rf.ace_payload(["दिल है"], bpm=-5, env={})

    def test_current_lyrics_os_environ(self):
        # env=None -> os.environ (Mapping) par crash nahi
        self.assertEqual(rf.current_lyrics(), []
                         if not os.environ.get("ACE_LYRICS")
                         else rf.current_lyrics())

    def test_quality_gate_truthy_voice_and_count(self):
        gate = rf.quality_gate([], ["line"], "shayari", {"voice": 1})
        self.assertFalse(gate["ok"])
        gate = rf.quality_gate(["x"], ["line"], "galat-kind",
                               {"voice": True})
        self.assertFalse(gate["ok"])

    def test_word_timings_nan(self):
        with self.assertRaises((TypeError, ValueError)):
            rf.word_timings("ek do", float("nan"))

    def test_render_missing_audio_loud(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                rf.render_with_meta(
                    {"id": "x", "kind": "song", "channel": "snap"},
                    ["line"], d, audio_path="/nope.mp3")

    def test_main_bad_flag(self):
        with self.assertRaises(ValueError):
            rf.main(["--only"])


class SongGate(unittest.TestCase):
    def test_segments_strict_all_loud(self):
        # Guarantee-B 28 Dec: <=0.4s segment padosi mein milega,
        # poora gaana band nahi hoga; kul samay wahi rahega.
        segs, total = sv._segments_for(
            ["a"] * 100, 30.0, 30.0, strict_all=True)
        self.assertEqual(total, 30.0)
        self.assertTrue(all(dur > 0.4 for _i, dur in segs))

    def test_segments_teaser_window(self):
        segs, total = sv._segments_for(["a", "b"], 60.0, 30.0)
        self.assertLessEqual(total, 30.5)

    def test_render_missing_audio(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                sv.render_song_outputs({"id": "s", "channel": "snap"},
                                       ["line"], d, "/nope.mp3")


class EdgeGate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.et = _stub_edge_modules()

    def test_clean_proxy(self):
        et = self.et
        self.assertEqual(et._clean_proxy("http://127.0.0.1:9"),
                         "http://127.0.0.1:9")
        for bad in ("https://127.0.0.1:9", "http://127.0.0.1:0",
                    "http://user:pass@127.0.0.1:9", "http://:9"):
            with self.assertRaises(ValueError, msg=bad):
                et._clean_proxy(bad)

    def test_synth_validation_before_network(self):
        et = self.et
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "o.mp3")
            with self.assertRaises((TypeError, ValueError)):
                asyncio.run(et.synth("", "hi-IN-SwaraNeural", out))
            with self.assertRaises((TypeError, ValueError)):
                asyncio.run(et.synth("namaste", "galat-voice", out))


class RemotionGate(unittest.TestCase):
    def test_dry_run_no_file(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "o.mp4")
            r = rr.render("HookCard", {"title": "x"}, out, env={})
            self.assertTrue(r["dry_run"])
            self.assertFalse(os.path.exists(out))

    def test_secret_props_reject(self):
        with self.assertRaises(ValueError):
            rr.render("HookCard", {"nested": {"api_key": "x"}},
                      "/tmp/o.mp4", env={})

    def test_env_and_out_validation(self):
        with self.assertRaises(ValueError):
            rr.render("HookCard", {}, "/tmp/o.mp4", env="galat")
        with self.assertRaises(ValueError):
            rr.render("HookCard", {}, "/tmp/o.mov", env={})
        with self.assertRaises(ValueError):
            rr.render("HookCard", {}, "/tmp/o.mp4", env={}, timeout=0)


class TelegramGate(unittest.TestCase):
    def test_dry_and_invalid_token(self):
        self.assertTrue(ta.send_alert("x", env={})["dry_run"])
        env = dict(ENV_ON, TELEGRAM_BOT_TOKEN="chhota")
        self.assertTrue(ta.send_alert("x", env=env)["dry_run"])

    def test_os_environ_mapping(self):
        # env=None -> os.environ; _env Mapping maane, warna hamesha dry
        old = {k: os.environ.get(k) for k in ENV_ON}
        os.environ.update(ENV_ON)
        try:
            ok, _ = ta.alert_gate()
            self.assertTrue(ok)
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def test_kind_injection_coerce_and_ok_not_true(self):
        seen = {}

        def opener(url, payload):
            seen.update(payload)
            return {"ok": 1, "description": f"fail {FAKE_TOKEN} 123"}

        r = ta.send_alert("x", kind="approval; DROP", env=ENV_ON,
                          opener=opener)
        self.assertIn("[Channel Manager:info]", seen["text"])
        self.assertFalse(r["dry_run"])
        self.assertNotIn(FAKE_TOKEN, r["error"])

    def test_429_retry(self):
        import urllib.error
        calls = []

        def opener(url, payload):
            calls.append(1)
            if len(calls) == 1:
                raise urllib.error.HTTPError(url, 429, "slow", {}, None)
            return {"ok": True}

        r = ta.send_alert("x", env=ENV_ON, opener=opener,
                          sleep=lambda s: None)
        self.assertTrue(r["result"]["ok"])
        self.assertEqual(len(calls), 2)

    def test_chat_id_extract_malformed(self):
        chats = tg.extract_chats([
            {"message": {"chat": {"id": 111, "type": "private",
                                  "first_name": "R"}, "date": 10}},
            {"message": {"chat": {"id": True}, "date": "galat"}},
            "kuch-bhi", None,
        ])
        self.assertEqual([c["chat_id"] for c in chats], [111])

    def test_chat_id_fetch_invalid_token_no_network(self):
        def boom(url):
            raise AssertionError("network nahi hona chahiye")

        chats, error = tg.fetch_chats("galat", opener=boom)
        self.assertIsNone(chats)  # purana contract: error par None
        self.assertTrue(error)


class WhisperGate(unittest.TestCase):
    def test_clean_words_sort_and_reject(self):
        words = wc._clean_words([
            {"word": " do ", "start": 1, "end": 2},
            {"word": "ek", "start": 0, "end": 1},
            {"word": "bad", "start": float("nan"), "end": 3},
            {"word": 5, "start": 0, "end": 1},
        ])
        self.assertEqual([w["word"] for w in words], ["ek", "do"])

    def test_transcribe_missing_and_bad_path(self):
        self.assertIn("error", wc.transcribe_words("/nope.mp3", env={}))
        self.assertIn("error", wc.transcribe_words(123, env={}))

    def test_status_no_key_leak(self):
        st = wc.status({"GROQ_API_KEY": "x" * 40})
        self.assertNotIn("x" * 40, str(st))


if __name__ == "__main__":
    unittest.main(verbosity=1)
