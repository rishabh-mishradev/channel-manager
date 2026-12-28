"""28 Dec 2026 guarantee3 code audit regression.

Har fix ke saath ulta case: sahi gaana galat wajah se na ruke,
galat gaana ab bhi ruke. Kasauti (0.85) dheeli nahi.
Network zero, posting band untouched, secret nahi.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import generation_jobs as gj
import song_factory as sf
import song_video as sv
import whisper_captions as wc
from song_lyric_alignment import align_reference_lyrics, _token_eq
from song_vocal_quality import _lyric_match

SUNG = [
    "dil se dil tak baat gayi hai",
    "teri yaadon mein raat gayi hai",
    "mohabbat ban jayegi ye kahani",
    "sachchi lagan se milti hai nishani",
]


def _words(lines, start=0.0):
    out, t = [], start
    for ln in lines:
        for w in ln.split():
            out.append({"word": w, "start": round(t, 3),
                        "end": round(t + 0.4, 3)})
            t += 0.5
    return out


class SectionHeaderEkNiyam(unittest.TestCase):
    def test_verse1_shuruaat_par_alignment_pass(self):
        # Pehle: vocal 0.92 pass, alignment WAITING (exempt
        # antar nahi mila) — sahi gaana header par rukta tha.
        lines = ["[Verse 1]"] + SUNG[:2] + ["[Chorus x2]"] + SUNG[2:]
        words = _words(SUNG)
        m = _lyric_match(lines, words)
        self.assertEqual(m["score"], 1.0, m)
        self.assertEqual(m["missing_lines"], [], m)
        a = align_reference_lyrics(lines, words, 30.0)
        self.assertEqual(a["status"], "ALIGNED", a["problems"])
        # Header caption nahi banta: uski timing khaali hai.
        self.assertIsNone(a["lines"][0]["start"])

    def test_lines_arrange_canonical_ek_nishan(self):
        item = {"lines": ["[Verse 1]", SUNG[0], "[Pre Chorus]",
                          SUNG[1], "[Bridge - soft]", SUNG[2]]}
        self.assertEqual(gj._lines(item, limit=None),
                         [SUNG[0], SUNG[1], SUNG[2]])
        # Input-pipe (28 Dec): section structure ACE tak jayega,
        # sab [Verse] mein chapta nahi hoga.
        self.assertEqual(
            sf.arrange(["[Verse 1]", "ek line", "[Chorus x2]",
                        "dusri line"]),
            "[Verse]\nek line\n\n[Chorus]\ndusri line")
        self.assertTrue(sf.is_section_header("[Hook: soft]"))
        # Ulta: bracket ke baad shabd = sung line, header nahi.
        self.assertFalse(sf.is_section_header("[Verse] dil se"))
        m = _lyric_match(["[Verse] dil se dil tak baat gayi hai"]
                         + SUNG[1:], _words(SUNG))
        self.assertLess(m["score"], 1.0, m)

    def test_khaali_header_gaana_ab_bhi_fail(self):
        a = align_reference_lyrics(["[Verse 1]", "[Chorus x2]"],
                                   _words(SUNG), 30.0)
        self.assertEqual(a["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        m = _lyric_match(["[Verse 1]"], _words(SUNG))
        self.assertEqual(m["score"], 0.0, m)


class DevanagariFoldClass(unittest.TestCase):
    def test_asal_shabd_cross_script_milein(self):
        for dev, rom in [("दुःख", "dukh"), ("ॐ", "om"),
                         ("ओं", "om"), ("यंत्र", "yantra"),
                         ("समय", "samaya"), ("विजय", "vijaya"),
                         ("हृदय", "hridaya"), ("जंग", "jung"),
                         ("संबंध", "sambandh"),
                         ("मोहब्बत", "mohabbat"), ("माया", "maya")]:
            self.assertTrue(_token_eq(dev, rom), (dev, rom))

    def test_galat_shabd_ab_bhi_na_milein(self):
        for dev, rom in [("दुःख", "sukh"), ("समय", "samajh"),
                         ("जंग", "rang"), ("ॐ", "on"),
                         ("यंत्र", "mantra")]:
            self.assertFalse(_token_eq(dev, rom), (dev, rom))


class AlignedSegmentsViramOverlap(unittest.TestCase):
    def _alignment(self, lines, words, dur=30.0):
        a = align_reference_lyrics(lines, words, dur)
        self.assertEqual(a["status"], "ALIGNED", a["problems"])
        return a

    def test_standalone_viram_token_render_timing(self):
        # Pehle: ALIGNED gaana bhi _aligned_segments None de
        # kar estimated timing par quality gate fail hota tha.
        lines = ["dil se — baat gayi hai aaj",
                 "teri yaadon mein raat gayi hai",
                 "mohabbat ban jayegi ye kahani ।",
                 "sachchi lagan se milti hai nishani"]
        sung = ["dil se baat gayi hai aaj"] + SUNG[1:]
        a = self._alignment(lines, _words(sung))
        segs = sv._aligned_segments(lines, a, 30.0, 30.0)
        self.assertIsNotNone(segs)
        # Har display token ki timing hai (viram samet).
        for i, ln in enumerate(lines):
            self.assertEqual(len(segs[2][i]), len(ln.split()))

    def test_30ms_overlap_pass_bada_overlap_fail(self):
        lines = SUNG[:2]
        a = self._alignment(lines, _words(lines))
        a["lines"][1]["start"] = a["lines"][0]["end"] - 0.02
        a["lines"][1]["words"][0]["start"] = a["lines"][1]["start"]
        self.assertIsNotNone(sv._aligned_segments(lines, a, 30.0, 30.0))
        # Ulta: bada overlap asal mismatch hai, None barkarar.
        a["lines"][1]["start"] = a["lines"][0]["end"] - 0.5
        a["lines"][1]["words"][0]["start"] = a["lines"][1]["start"]
        self.assertIsNone(sv._aligned_segments(lines, a, 30.0, 30.0))

    def test_shabd_ginati_mismatch_ab_bhi_none(self):
        lines = SUNG[:2]
        a = self._alignment(lines, _words(lines))
        a["lines"][0]["words"] = a["lines"][0]["words"][:-1]
        self.assertIsNone(sv._aligned_segments(lines, a, 30.0, 30.0))


def _ffmpeg():
    from shutil import which
    return bool(which("ffmpeg") and which("ffprobe"))


class Mp3PlainRetryHarFailPar(unittest.TestCase):
    def test_probe_duration_fail_par_plain_retry(self):
        if not _ffmpeg():
            self.skipTest("ffmpeg nahi")
        with tempfile.TemporaryDirectory() as d:
            wav = os.path.join(d, "a.wav")
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                 "-i", "sine=frequency=440:duration=6", wav],
                check=True, timeout=60)
            real_run = subprocess.run
            state = {"mp3_probe": 0}

            def flaky(cmd, **kw):
                # Pehli (loudnorm) koshish ka MP3 probe galat
                # duration de — plain retry asal probe se pass ho.
                if cmd and cmd[0] == "ffprobe" and \
                        str(cmd[-1]).endswith(".mp3"):
                    state["mp3_probe"] += 1
                    if state["mp3_probe"] == 1:
                        return SimpleNamespace(
                            returncode=0,
                            stdout=json.dumps({
                                "streams": [{"codec_type": "audio"}],
                                "format": {"duration": "100.0"}}))
                return real_run(cmd, **kw)

            with mock.patch.object(subprocess, "run", flaky):
                out = gj._make_mp3_derivative(wav, d, "job1")
            self.assertNotIn("error", out, out)
            self.assertIs(out["loudnorm_applied"], False)
            self.assertGreater(os.path.getsize(out["file"]), 0)

    def test_dono_raaste_girein_error_dono_wajah(self):
        with tempfile.TemporaryDirectory() as d:
            wav = os.path.join(d, "a.wav")
            with open(wav, "wb") as f:
                f.write(b"not audio" * 100)
            out = gj._make_mp3_derivative(wav, d, "job2")
            self.assertIn("error", out)
            self.assertIn("plain retry", out["error"])


class WinnerSeedBache(unittest.TestCase):
    def test_snap_wait_winner_carry(self):
        winner = {"seed": 42, "lyrics_sha256": "x" * 64}
        job = {"song_winner": winner,
               "song_attempt_log": [{"attempt": 1}]}
        for quota in (True, False):
            e = SimpleNamespace(missing=[2], reasons=["wajah"],
                                quota_like=quota)
            out = gj._snap_wait_response(e, job)
            self.assertEqual(out.get("song_winner"), winner, out)
            self.assertEqual(out.get("song_attempt_log"),
                             [{"attempt": 1}], out)

    def test_bina_winner_jhootha_winner_nahi(self):
        e = SimpleNamespace(missing=[1], reasons=[], quota_like=True)
        out = gj._snap_wait_response(e, {})
        self.assertNotIn("song_winner", out)


class GroqGinatiAsalCallPar(unittest.TestCase):
    def test_key_model_fail_par_ginati_nahi_jalti(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.wav")
            with open(p, "wb") as f:
                f.write(b"x" * 100)
            before = len(wc._WHISPER_DAY_CALLS)
            # Key nahi
            res, err = wc._groq_words(p, {})
            self.assertIsNone(res)
            self.assertEqual(len(wc._WHISPER_DAY_CALLS), before)
            # Model galat (key hai, call nahi hui)
            res, err = wc._groq_words(
                p, {"GROQ_API_KEY": "testkey123",
                    "WHISPER_MODEL": "bad model!"})
            self.assertIsNone(res)
            self.assertEqual(len(wc._WHISPER_DAY_CALLS), before)

    def test_asal_call_par_ginati_jalti_hai(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.wav")
            with open(p, "wb") as f:
                f.write(b"x" * 100)
            before = len(wc._WHISPER_DAY_CALLS)

            def opener(url, body, headers):
                return {"words": [{"word": "dil", "start": 0.0,
                                   "end": 0.4}],
                        "text": "dil"}

            with mock.patch.object(wc, "_halki_copy",
                                   return_value=(p, False)):
                res, err = wc._groq_words(
                    p, {"GROQ_API_KEY": "testkey123"}, opener=opener)
            self.assertIsNotNone(res, err)
            self.assertEqual(len(wc._WHISPER_DAY_CALLS), before + 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
