#!/usr/bin/env python3
"""Batch26 lane E (15 Dec 2026): voice pace profile + history cap.

Draft sudhaar jo yahan pakke hain:
- Channel naam asal code wale: snap/ramtech/editing (editing =
  FrameWala). Shayari snap par hai, FrameWala par NAHI.
- Shayari pace asal profile (-8%/+2Hz) + misra-thahraav; draft ke
  anumaanit +15% comedy / -10% FrameWala-shayari reject.
- History cap pehle se tha (500/60); asal fix keep-last dedupe hai
  taaki haal ka hash cap mein gir kar novelty na khole, saath mein
  entry-lambai seema aur ajnabi hook-channel saaf.
Sab offline: edge_tts/websockets stub, koi network/posting nahi.
"""
import asyncio
import os
import sys
import types
import unittest
from pathlib import Path

# --- edge_tts_tunnel ke bahari import stub (hardening test jaisa) ---
_ws = types.ModuleType("websockets")
_ws.connect = None
sys.modules.setdefault("websockets", _ws)
for _name, _attrs in {
    "edge_tts.constants": {"WSS_URL": "wss://example.invalid/",
                           "WSS_HEADERS": {}, "SEC_MS_GEC_VERSION": "1"},
    "edge_tts.communicate": {"connect_id": lambda: "cid"},
    "edge_tts.protocol": {
        "mkssml": lambda cfg, text: f"<speak>{text}</speak>",
        "ssml_headers_plus_data": lambda cid, ts, ssml: ssml,
        "date_to_string": lambda: "Thu, 01 Jan 2026 00:00:00 GMT"},
}.items():
    _m = types.ModuleType(_name)
    for _k, _v in _attrs.items():
        setattr(_m, _k, _v)
    sys.modules.setdefault(_name, _m)
_drm = types.ModuleType("edge_tts.drm")
_drm.DRM = type("DRM", (), {
    "generate_sec_ms_gec": staticmethod(lambda: "gec"),
    "headers_with_muid": staticmethod(lambda h: dict(h))})
sys.modules.setdefault("edge_tts.drm", _drm)
_cfg = types.ModuleType("edge_tts.config")


class _Cfg:
    last = None

    def __init__(self, **kw):
        self.__dict__.update(kw)
        _Cfg.last = self


_cfg.TTSConfig = _Cfg
sys.modules.setdefault("edge_tts.config", _cfg)

PIPELINE_DIR = Path(__file__).resolve().parent.parent
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

import edge_tts_tunnel as tts  # noqa: E402
import supabase_sync as ss  # noqa: E402

ZWJ, ZWNJ, ZWSP = "\u200d", "\u200c", "\u200b"


class TestPaceProfile(unittest.TestCase):
    def test_snap_shayari_asal_profile(self):
        p = tts.channel_pace_profile("snap", "shayari")
        self.assertEqual((p["rate"], p["pitch"], p["pause_lines"]),
                         ("-8%", "+2Hz", True))

    def test_snap_default_shayari_bakchodi_spasht(self):
        self.assertEqual(tts.channel_pace_profile("snap")["kind"],
                         "shayari")
        for kind in ("bakchodi", "comedy"):
            p = tts.channel_pace_profile("snap", kind)
            self.assertEqual((p["rate"], p["pitch"]), ("-4%", "+0Hz"))

    def test_ramtech_editing_neutral_shayari_wahan_nahi(self):
        for ch in ("ramtech", "editing"):
            p = tts.channel_pace_profile(ch)
            self.assertEqual((p["rate"], p["pitch"], p["pause_lines"]),
                             ("+0%", "+0Hz", False))
            # Draft ki galti: shayari FrameWala/ramtech par nahi hai.
            with self.assertRaises(ValueError):
                tts.channel_pace_profile(ch, "shayari")

    def test_draft_ke_invented_naam_reject(self):
        for ch in ("snapbakchod", "framewala", "Snap", "", None, 3):
            with self.assertRaises(ValueError):
                tts.channel_pace_profile(ch)
        with self.assertRaises(ValueError):
            tts.channel_pace_profile("snap", "song")

    def test_profile_copy_mutation_asal_nahi_bigadta(self):
        tts.channel_pace_profile("snap", "shayari")["rate"] = "+99%"
        self.assertEqual(
            tts.channel_pace_profile("snap", "shayari")["rate"], "-8%")


class TestPreparePaceText(unittest.TestCase):
    def test_shayari_misra_thahraav(self):
        text = "दिल है कि मानता नहीं\nधड़कन है कि रुकती नहीं"
        self.assertEqual(
            tts.prepare_pace_text(text, "snap", "shayari"),
            "दिल है कि मानता नहीं।\nधड़कन है कि रुकती नहीं।")

    def test_pehle_se_punctuated_aur_khaali_line_unchanged(self):
        text = "पहली line।\n\nदूसरी, line,\nतीसरी!"
        self.assertEqual(tts.prepare_pace_text(text, "snap", "shayari"),
                         text)

    def test_idempotent(self):
        once = tts.prepare_pace_text("एक\nदो", "snap", "shayari")
        self.assertEqual(tts.prepare_pace_text(once, "snap", "shayari"),
                         once)

    def test_baaki_channel_kind_unchanged(self):
        text = "एक\nदो"
        for ch, kind in (("snap", "bakchodi"), ("ramtech", None),
                         ("editing", None)):
            self.assertEqual(tts.prepare_pace_text(text, ch, kind), text)

    def test_zwj_zwnj_barkarar_shaping_nahi_tooti(self):
        # Conjunct ke beech ZWJ/ZWNJ jaise-ke-taise rahe; sirf
        # line-aakhir danda jude.
        text = f"क्{ZWJ}षत्रिय का दिल\nक्{ZWNJ}षमा कर दो"
        out = tts.prepare_pace_text(text, "snap", "shayari")
        self.assertEqual(out, text.replace("\n", "।\n") + "।")
        self.assertEqual(out.count(ZWJ), 1)
        self.assertEqual(out.count(ZWNJ), 1)

    def test_zwj_par_khatm_line_par_danda_nahi(self):
        text = f"अधूरा क्{ZWJ}\nपूरी line"
        out = tts.prepare_pace_text(text, "snap", "shayari")
        self.assertEqual(out, f"अधूरा क्{ZWJ}\nपूरी line।")

    def test_forbidden_char_launder_nahi_hota(self):
        out = tts.prepare_pace_text(f"बुरी{ZWSP}line", "snap", "shayari")
        self.assertIn(ZWSP, out)  # synth ki jaanch ise rokegi


class _FakeWS:
    sent = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def send(self, msg):
        _FakeWS.sent.append(msg)

    def __aiter__(self):
        async def gen():
            yield "Path:turn.end\r\n\r\n"
        return gen()


class TestSynthProfileWiring(unittest.TestCase):
    def setUp(self):
        self._saved = {k: os.environ.pop(k, None) for k in
                       ("https_proxy", "HTTPS_PROXY",
                        "http_proxy", "HTTP_PROXY")}
        self._old_connect = tts.websockets.connect
        tts.websockets.connect = lambda url, **kw: _FakeWS()
        _FakeWS.sent = []
        _Cfg.last = None

    def tearDown(self):
        tts.websockets.connect = self._old_connect
        for k, v in self._saved.items():
            if v is not None:
                os.environ[k] = v

    def _synth(self, **kw):
        # Audio khaali milegi (fake WS) — RuntimeError pakka hai,
        # par usse pehle cfg/ssml record ho chuke honge.
        with self.assertRaises(RuntimeError):
            asyncio.run(tts.synth(kw.pop("text", "दिल की बात\n"
                                                 "धड़कन की बात"),
                                  "hi-IN-SwaraNeural", "/tmp/x.mp3",
                                  **kw))

    def test_channel_profile_rate_pitch_pause_lagta_hai(self):
        self._synth(channel="snap", kind="shayari")
        self.assertEqual((_Cfg.last.rate, _Cfg.last.pitch),
                         ("-8%", "+2Hz"))
        self.assertIn("दिल की बात।", _FakeWS.sent[-1])

    def test_spasht_rate_override_pitch_profile_se(self):
        self._synth(rate="-20%", channel="snap", kind="shayari")
        self.assertEqual((_Cfg.last.rate, _Cfg.last.pitch),
                         ("-20%", "+2Hz"))

    def test_bina_channel_purana_vyavhaar(self):
        self._synth()
        self.assertEqual((_Cfg.last.rate, _Cfg.last.pitch),
                         ("+0%", "+0Hz"))
        self.assertNotIn("बात।", _FakeWS.sent[-1])

    def test_editing_shayari_synth_par_bhi_reject(self):
        with self.assertRaises(ValueError):
            asyncio.run(tts.synth("दिल", "hi-IN-SwaraNeural",
                                  "/tmp/x.mp3", channel="editing",
                                  kind="shayari"))

    def test_latin_zwnj_aur_zwsp_network_se_pehle_reject(self):
        for bad in (f"hello{ZWNJ}world", f"दिल{ZWSP}बात"):
            with self.assertRaises(ValueError):
                asyncio.run(tts.synth(bad, "hi-IN-SwaraNeural",
                                      "/tmp/x.mp3", channel="snap",
                                      kind="shayari"))

    def test_devanagari_zwnj_validation_pass(self):
        self._synth(text=f"क्{ZWNJ}षमा कर दो", channel="snap",
                    kind="shayari")
        self.assertEqual(_Cfg.last.rate, "-8%")


class TestCliParse(unittest.TestCase):
    def test_purana_positional(self):
        cli = tts._parse_cli_args(["text", "hi-IN-SwaraNeural", "o.mp3",
                                   "-8%", "+2Hz"])
        self.assertEqual((cli["rate"], cli["pitch"], cli["channel"]),
                         ("-8%", "+2Hz", None))

    def test_channel_kind_flag(self):
        cli = tts._parse_cli_args(["text", "hi-IN-SwaraNeural", "o.mp3",
                                   "--channel", "snap",
                                   "--kind", "shayari"])
        self.assertEqual((cli["channel"], cli["kind"], cli["rate"]),
                         ("snap", "shayari", "+0%"))

    def test_ajnabi_dohra_adhoora_flag_reject(self):
        for args in (["t", "v", "o", "--bogus", "x"],
                     ["t", "v", "o", "--channel", "snap",
                      "--channel", "snap"],
                     ["t", "v", "o", "--channel"],
                     ["t", "v"]):
            with self.assertRaises(ValueError):
                tts._parse_cli_args(args)


class TestHistoryCap(unittest.TestCase):
    def test_cap_500_haal_ke_barkarar(self):
        hashes = [f"h{i:04d}" for i in range(800)]
        out, _ = ss.extract_histories({"nightlyPromptHistory": hashes})
        self.assertEqual(out, hashes[-500:])

    def test_haal_mein_dohraaya_hash_cap_mein_nahi_girta(self):
        # target sabse purana hai par aakhir mein dohraaya gaya —
        # pehli-occurrence dedupe use gira deta, keep-last bachata hai.
        hashes = ["target"] + [f"h{i:04d}" for i in range(600)] \
            + ["target"]
        out, _ = ss.extract_histories({"nightlyPromptHistory": hashes})
        self.assertEqual(len(out), 500)
        self.assertEqual(out[-1], "target")  # novelty suraksha barkarar

    def test_prompt_hash_purana_ho_tab_bhi_haal_mein(self):
        hashes = ["target"] + [f"h{i:04d}" for i in range(499)]
        state = {"nightlyPromptHistory": hashes,
                 "nightlyPrompts": [{"channel": "snap",
                                     "hash": "target",
                                     "hook_id": "pov"}]}
        out, hooks = ss.extract_histories(state)
        self.assertEqual((len(out), out[-1]), (500, "target"))
        self.assertEqual(hooks["snap"], ["pov"])

    def test_hook_cap_60_keep_last_ajnabi_channel_saaf(self):
        hooks_in = {"snap": ["pov"] + [f"hook{i}" for i in range(80)]
                    + ["pov"],
                    "framewala": ["pov"], "bogus": ["x"]}
        _, hooks = ss.extract_histories({"nightlyHookHistory": hooks_in})
        self.assertEqual(set(hooks), {"snap"})
        self.assertEqual(len(hooks["snap"]), 60)
        self.assertEqual(hooks["snap"][-1], "pov")

    def test_vishaal_aur_junk_entry_saaf(self):
        state = {"nightlyPromptHistory": [
                     "ok-hash", "x" * 129, "has space", "bad\x01ctl",
                     "", None, 42, "y" * 128],
                 "nightlyHookHistory": {"snap": ["pov", "z" * 201,
                                                 "w" * 200]}}
        out, hooks = ss.extract_histories(state)
        self.assertEqual(out, ["ok-hash", "y" * 128])
        self.assertEqual(hooks["snap"], ["pov", "w" * 200])

    def test_carried_fallback_haal_ki_copy(self):
        state = {"nightlyPrompts": [
            {"channel": "snap", "hash": "h1",
             "prompt_history": ["purana1", "purana2"],
             "hook_history": {"snap": ["sawaal"], "bogus": ["x"]}},
            {"channel": "ramtech", "hash": "h2",
             "prompt_history": ["naya1", "naya2"],
             "hook_history": {"ramtech": ["pov"]}}]}
        out, hooks = ss.extract_histories(state)
        # Barabar lambai par baad (haal) wali copy + prompt hash aakhir mein.
        self.assertEqual(out, ["naya1", "naya2", "h1", "h2"])
        self.assertEqual(hooks, {"ramtech": ["pov"]})

    def test_khaali_junk_state(self):
        for state in (None, {}, {"nightlyPromptHistory": "junk",
                                 "nightlyHookHistory": [],
                                 "nightlyPrompts": "junk"}):
            self.assertEqual(ss.extract_histories(state), ([], {}))

    def test_cap_constants_asal_moolya(self):
        self.assertEqual((ss.HISTORY_CAP, ss.HOOK_HISTORY_CAP), (500, 60))


if __name__ == "__main__":
    unittest.main()
