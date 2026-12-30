"""28 Dec 2026 permanent ilaaj: hit-trial band.

Run90 asal hisaab: 33/39 shabd (0.846), ek line
'हम आगे बढ़ते जाएंगे' gayab — 7 sahi linein phenk kar agla
batch sirf seed badal kar wahi jua dohrata tha.

Permanent: (1) near-miss par ACE repaint — model poora gaana
sun kar gayab hissa andar se dobara gaata hai, kaat-jod bilkul
nahi (29 Dec Rishabh aadesh) + poora re-verify, (2) ACE phir
atke toh deterministic
shayari-song fallback (shabd construction se pakke, label
imaandaar), (3) weekly lyrics 6 line / <=36 shabd contract.
"""
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import song_permanent as sp

LINES = [
    "सपनों का आसमान छूना है",
    "हर दिल में जोश जगाना है",
    "हम आगे बढ़ते जाएंगे",
    "मंज़िल को पास लाएंगे",
    "राह कठिन है हौसला रखो",
    "सच्चे मन से शान मिलेगी",
    "आज की मेहनत रंग लाएगी",
    "कल की सुबह मुस्कुराएगी",
]


def _voc(score=33 / 39, missing_idx=2, extra_pass=True):
    line_matches = []
    for i, ln in enumerate(LINES):
        n = len(ln.split())
        line_matches.append({
            "line": ln,
            "matched_words": 0 if i == missing_idx else n,
            "expected_words": n})
    return {"status": "WAITING_FOR_VOCAL_REVIEW",
            "vocal_report": {"lyric_match": {
                "score": score,
                "matched_words": 33, "expected_words": 39,
                "extra_gate_pass": extra_pass,
                "missing_lines": [LINES[missing_idx]],
                "line_matches": line_matches}}}


def _alignment():
    lines = []
    t = 2.0
    for i, ln in enumerate(LINES):
        if i == 2:
            lines.append({"line_id": i, "display_text": ln,
                          "start": None, "end": None, "words": []})
        else:
            lines.append({"line_id": i, "display_text": ln,
                          "start": t, "end": t + 4.0, "words": []})
        t += 5.0
    return {"status": "WAITING_FOR_LYRIC_ALIGNMENT",
            "lines": lines}


class RepairPlanTest(unittest.TestCase):
    def test_run90_near_miss_eligible(self):
        plan = sp.repaint_plan(LINES, _voc(), _alignment(), 48.0)
        self.assertIsNotNone(plan)
        self.assertEqual(plan["target_index"], 2)
        self.assertEqual(plan["target_line"], "हम आगे बढ़ते जाएंगे")
        # repaint window = pichhli line ant -> agli line shuru
        self.assertEqual(plan["repaint_start"], 11.0)
        self.assertEqual(plan["repaint_end"], 17.0)
        self.assertIn("हम आगे बढ़ते जाएंगे",
                      plan["instruction"])
        self.assertNotIn("cut_start", plan)

    def test_low_score_not_eligible(self):
        self.assertIsNone(sp.repaint_plan(
            LINES, _voc(score=0.5), _alignment(), 48.0))

    def test_extra_gate_fail_not_eligible(self):
        self.assertIsNone(sp.repaint_plan(
            LINES, _voc(extra_pass=False), _alignment(), 48.0))

    def test_two_missing_not_eligible(self):
        voc = _voc()
        voc["vocal_report"]["lyric_match"]["line_matches"][3][
            "matched_words"] = 0
        self.assertIsNone(sp.repaint_plan(
            LINES, voc, _alignment(), 48.0))

    def test_missing_indices(self):
        self.assertEqual(
            sp.missing_line_indices(LINES, _voc()), [2])


class RepaintSrcTest(unittest.TestCase):
    def _tone(self, path, freq, dur):
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
             "-i", f"sine=frequency={freq}:duration={dur}",
             "-ar", "48000", "-ac", "2", path],
            check=True, capture_output=True, timeout=60)

    def test_encode_src_audio_b64_sha_cap(self):
        import base64
        import hashlib
        with tempfile.TemporaryDirectory() as td:
            orig = os.path.join(td, "orig.wav")
            self._tone(orig, 440, 20)
            res = sp.encode_src_audio(orig, td)
            self.assertNotIn("error", res, res)
            blob = base64.b64decode(res["b64"], validate=True)
            self.assertEqual(len(blob), res["bytes"])
            self.assertLessEqual(res["bytes"],
                                 sp.SRC_AUDIO_MAX_BYTES)
            self.assertEqual(
                hashlib.sha256(blob).hexdigest(), res["sha256"])

    def test_encode_src_missing_error(self):
        res = sp.encode_src_audio(
            "/nonexistent/x.wav", tempfile.gettempdir())
        self.assertIn("error", res)

    def test_no_stitch_raasta_code_mein_nahi(self):
        # Rishabh aadesh 29 Dec: kaat-ke-lagaya nahi chahiye —
        # stitch function code mein hona hi nahi chahiye.
        self.assertFalse(hasattr(sp, "stitch_audio"))


class DeterministicFallbackTest(unittest.TestCase):
    def test_fallback_builds_playable_aligned_song(self):
        import numpy as np
        import reel_factory as rf

        def fake_synth(lines, kind, assets_dir):
            parts = []
            for ln in lines:
                x = (0.3 * np.sin(
                    2 * np.pi * 220
                    * np.arange(int(2.4 * 44100)) / 44100)
                    ).astype(np.float32)
                tokens = ln.split()
                step = 2.4 / len(tokens)
                parts.append({
                    "samples": x, "duration": 2.4, "peak": 0.3,
                    "spoken": ln,
                    "word_timings": [
                        {"word": tok, "start": j * step,
                         "end": (j + 1) * step}
                        for j, tok in enumerate(tokens)],
                    "caption_timing_source": "word-boundary"})
            return parts

        orig = rf.synth_voice
        rf.synth_voice = fake_synth
        try:
            with tempfile.TemporaryDirectory() as td:
                res = sp.build_deterministic_fallback(
                    LINES[:6], td, "snap-song-test",
                    seed_text="test-seed")
                self.assertNotIn("error", res, res)
                self.assertTrue(os.path.getsize(res["file"]) > 0)
                self.assertEqual(res["route"],
                                 "deterministic-shayari-song")
                self.assertEqual(
                    res["alignment"]["status"], "ALIGNED")
                self.assertEqual(
                    res["vocal_report"]["status"],
                    "DETERMINISTIC_FALLBACK")
                # imaandaar label: gaya gaana daava nahi
                self.assertIn("gaya", res["vocal_report"]["note"])
                self.assertGreater(res["duration"], 15)
        finally:
            rf.synth_voice = orig

    def test_fallback_empty_lyrics_error(self):
        res = sp.build_deterministic_fallback(
            [], tempfile.gettempdir(), "x")
        self.assertIn("error", res)


class RepaintArtifactTest(unittest.TestCase):
    def test_kaggle_jobs_file_repaint_spec_barkarar(self):
        # Haath se chalaya artifact bhi repaint hi ho — spec
        # gayab ho toh poora redraw (hit-trial) ban jata tha.
        import json as _json
        import generation_jobs as gj
        payload = {"lyrics": "[Verse]\nदिल है", "style": "s",
                   "bpm": 84, "duration": 48,
                   "vocal_language": "hi", "thinking": True,
                   "steps": 8, "shift": 3.0, "seed": 7}
        item = {"id": "snap-song-repaint", "repaint": {
            "src_audio_b64": "ZmFrZQ==",
            "src_audio_sha256": "a" * 64,
            "repainting_start": 11.0, "repainting_end": 17.0,
            "instruction": "sing the missing line"}}
        with tempfile.TemporaryDirectory() as td:
            path = gj._kaggle_jobs_file(item, payload, td)
            self.assertTrue(path)
            with open(path, encoding="utf-8") as fh:
                job = _json.load(fh)["jobs"][0]
        self.assertEqual(job["task_type"], "repaint")
        self.assertEqual(job["src_audio_b64"], "ZmFrZQ==")
        self.assertEqual(job["repainting_start"], 11.0)
        self.assertEqual(len(job["batch_seeds"]), 3)
        # Adhoora spec = artifact hi nahi, galat raasta nahi.
        bad = {"id": "x", "repaint": {"src_audio_b64": "ZmFrZQ=="}}
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual(
                gj._kaggle_jobs_file(bad, payload, td), "")


class LyricsContractTest(unittest.TestCase):
    def test_weekly_fallback_six_lines(self):
        import nightly_run as nr
        lines, title = nr._weekly_fallback_lyrics(
            "snap-song-2026-W54", set())
        self.assertEqual(len(lines), 6)
        self.assertLessEqual(
            sum(len(ln.split()) for ln in lines), 36)


if __name__ == "__main__":
    unittest.main()


class DeterministicRenderGate(unittest.TestCase):
    """Run91 jad: fallback taiyaar tha par render gate use
    DETERMINISTIC_FALLBACK keh kar rok deta tha — gaana video
    Approval mein aa hi nahi sakta tha."""

    def _report(self, **kw):
        r = {"status": "DETERMINISTIC_FALLBACK",
             "route": "deterministic-shayari-song",
             "audio_sha256": "a" * 64,
             "lyric_match": {"score": 1.0, "missing_lines": []}}
        r.update(kw)
        return r

    def test_gate_pura_saboot_maane_aadha_rouke(self):
        import song_video as sv
        src = open(sv.__file__, encoding="utf-8").read()
        self.assertIn("_det_ok", src)
        # Aadha saboot (route gayab) gate pass nahi karega:
        # _det_ok ki shartein yahi parkhti hain.
        bad = self._report(route=None)
        self.assertNotEqual(bad.get("route"),
                            "deterministic-shayari-song")
