"""28 Dec 2026 guarantee3 MODEL jaanch regression.

Jad jo mili: Kaggle primary raaste par ACE-Step turbo ko shift
jaata hi nahi tha — GenerationParams default shift=1.0 (base/SFT
ke liye) lag raha tha, jabki turbo ka documented shift 3.0 hai aur
woh khud sudharta nahi. Caption 524 akshar thi, documented seema
512 — aakhiri vocal hissa model tak pahunchta hi nahi tha, aadhe
phrase dohraaye the. LM use_cot_caption se frozen caption har take
dobara likhta tha.

Har fix ke saath ulta case: sahi recipe chale, galat recipe
(shift 1.0, lambi caption/lyrics) quota jalne se pehle ruke.
Gate (0.85) untouched, network zero, posting band untouched.
"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__),
                                "..", "ace_kaggle"))

import ace_kaggle_generate as akg
import ace_spaces
import generation_jobs as gj
import reel_factory as rf
import song_factory as sf

LINES = ["अभी शौक के लिए लिखता हूँ", "कभी ज़रूरत बन जाएगी",
         "आज लफ़्ज़ों में बयान करता हूँ", "कल यही मोहब्बत बन जाएगी"]


def _frozen_payload(**kw):
    style = gj._song_style_with_improvement(rf.ACE_STYLE,
                                            {"frozen": True})
    return rf.ace_payload(LINES, style=style, env={}, **kw)


class ShiftRecipe(unittest.TestCase):
    def test_payload_shift_turbo_3(self):
        p = _frozen_payload()
        self.assertEqual(p["shift"], 3.0)
        self.assertEqual(p["steps"], 8)
        self.assertIs(p["thinking"], True)
        self.assertEqual(sf.ace_payload_contract(p), [])

    def test_ulta_shift_1_contract_par_ruke(self):
        p = _frozen_payload()
        p["shift"] = 1.0  # purana Kaggle default — ab galat maana jaye
        problems = sf.ace_payload_contract(p)
        self.assertTrue(any("shift" in x for x in problems), problems)
        p2 = _frozen_payload()
        del p2["shift"]  # gayab shift bhi ruke, default par na gire
        self.assertTrue(any("shift" in x
                            for x in sf.ace_payload_contract(p2)))

    def test_gradio_data_shift_aur_lm(self):
        p = _frozen_payload()
        data = rf.ace_gradio_data(p)
        self.assertEqual(data[27], 3.0)    # shift
        self.assertEqual(data[31], 0.7)    # LM temperature
        self.assertIs(data[38], False)     # use_cot_caption band
        self.assertIs(data[37], True)      # use_cot_metas chalu

    def test_tk_space_shift(self):
        p = _frozen_payload()
        data = ace_spaces.space_data("tk-ace-step", p)
        self.assertEqual(data[10], 3.0)
        self.assertEqual(data[13], 0.7)
        bad = dict(p, shift=1.0)
        with self.assertRaises(ValueError):
            ace_spaces.space_data("tk-ace-step", bad)


class CaptionSeema(unittest.TestCase):
    def test_frozen_caption_512_ke_andar_dedupe(self):
        p = _frozen_payload()
        self.assertLessEqual(len(p["style"]), 512)
        low = p["style"].lower()
        # Dohraaye phrase ek hi baar; vocal tail ab kata nahi.
        self.assertEqual(low.count("dry upfront male lead vocal"), 1)
        self.assertEqual(low.count("no reverb"), 1)
        self.assertIn("clear hindi pronunciation", low)
        self.assertIn("every word clearly sung", low)

    def test_ulta_lambi_caption_quota_se_pehle_ruke(self):
        long_style = ", ".join(f"phrase number {i} with words"
                               for i in range(60))
        with self.assertRaises(ValueError):
            rf.ace_payload(LINES, style=long_style, env={})

    def test_contract_lambi_style_aur_lyrics_pakde(self):
        p = _frozen_payload()
        p["style"] = "x" * 513
        self.assertTrue(any("style" in x
                            for x in sf.ace_payload_contract(p)))
        p = _frozen_payload()
        p["lyrics"] = "[Verse]\n" + "शब्द " * 1200
        self.assertTrue(any("lyrics" in x
                            for x in sf.ace_payload_contract(p)))


class KaggleRecipe(unittest.TestCase):
    def _jobs_file(self, job):
        fd, path = tempfile.mkstemp(suffix=".json")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"jobs": [job]}, f, ensure_ascii=False)
        self.addCleanup(os.unlink, path)
        return path

    def _job(self, **over):
        job = {"id": "take1", "lyrics": "[Verse]\n" + "\n".join(LINES),
               "style": "Hindi ballad, male vocal", "bpm": 84,
               "duration": 40, "seed": 42, "vocal_language": "hi"}
        job.update(over)
        return job

    def test_load_jobs_default_shift_steps(self):
        jobs = akg.load_jobs(self._jobs_file(self._job()))
        self.assertEqual(jobs[0]["shift"], 3.0)
        self.assertEqual(jobs[0]["steps"], 8)

    def test_ulta_galat_shift_job_ruke(self):
        with self.assertRaises(ValueError):
            akg.load_jobs(self._jobs_file(self._job(shift=1.0)))
        with self.assertRaises(ValueError):
            akg.load_jobs(self._jobs_file(self._job(style="x" * 513)))
        with self.assertRaises(ValueError):
            akg.load_jobs(self._jobs_file(
                self._job(lyrics="[Verse]\n" + "शब्द " * 1200)))

    def test_build_params_recipe(self):
        class FakeParams:
            def __init__(self, caption="", lyrics="", instrumental=False,
                         vocal_language="hi", bpm=84, duration=40,
                         thinking=True, inference_steps=8, shift=1.0,
                         seed=-1, lm_temperature=0.85,
                         use_cot_caption=True):
                self.__dict__.update(locals())
                del self.self

        job = akg.load_jobs(self._jobs_file(self._job()))[0]
        params = akg.build_generation_params(FakeParams, job, True)
        self.assertEqual(params.shift, 3.0)
        self.assertEqual(params.inference_steps, 8)
        self.assertEqual(params.lm_temperature, 0.7)
        self.assertIs(params.use_cot_caption, False)
        self.assertIs(params.thinking, True)
        # LM na ho toh thinking band — jhootha thinking nahi.
        params2 = akg.build_generation_params(FakeParams, job, False)
        self.assertIs(params2.thinking, False)

    def test_ulta_upstream_shift_field_gayab_fail_loud(self):
        class NoShiftParams:
            def __init__(self, caption="", lyrics=""):
                pass

        job = akg.load_jobs(self._jobs_file(self._job()))[0]
        with self.assertRaises(RuntimeError):
            akg.build_generation_params(NoShiftParams, job, True)


class LyricsFormat(unittest.TestCase):
    def test_chorus_se_pehle_khaali_line(self):
        text = sf.arrange(LINES, chorus_repeat=True)
        self.assertIn("\n\n[Chorus]\n", text)
        # Bina repeat ke purana shape waisa hi.
        self.assertNotIn("[Chorus]", sf.arrange(LINES))


if __name__ == "__main__":
    unittest.main(verbosity=2)
