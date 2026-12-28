"""28 Dec 2026 INPUT-pipe jaanch regression.

Sawaal: jo input Kaggle/HF ACE tak jaata hai woh bekar hai kya?
Har kadam ulta case samet: sahi input ACE tak ek jaisa pahunche,
galat input quota jalne se pehle saaf wajah se ruke.
Gate 0.85 untouched, network zero, posting band untouched.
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
import nightly_run as nr
import reel_factory as rf
import song_factory as sf

DISPLAY = ["Abhi shok ke liye likhta hu", "Kabhi jarurat ban jayegi",
           "Aaj lafzon mein bayaan karta hoon,",
           "Kal yehi mohabbat ban jayegi"]
SINGING = ["अभी शौक के लिए लिखता हूँ", "कभी ज़रूरत बन जाएगी",
           "आज लफ़्ज़ों में बयान करता हूँ", "कल यही मोहब्बत बन जाएगी"]


def _frozen_payload(**kw):
    style = gj._song_style_with_improvement(rf.ACE_STYLE,
                                            {"frozen": True})
    return rf.ace_payload(SINGING, style=style, env={}, **kw)


class FrozenInputSahi(unittest.TestCase):
    def test_display_se_devanagari_payload(self):
        rec = sf.canonical_lyrics_record(DISPLAY, "Gaana")
        self.assertEqual(rec["status"], "approved-lyrics")
        self.assertEqual([r["singing_text"] for r in rec["lines"]],
                         SINGING)
        p = _frozen_payload()
        self.assertEqual(p["lyrics"],
                         "[Verse]\n" + "\n".join(SINGING))
        self.assertEqual(p["vocal_language"], "hi")
        self.assertEqual(p["bpm"], 84)
        self.assertEqual(p["duration"], 30)
        self.assertEqual(p["shift"], 3.0)
        self.assertLessEqual(len(p["style"]), 512)
        self.assertEqual(sf.ace_payload_contract(p), [])

    def test_caption_near_duplicate_phrase_gaya(self):
        p = _frozen_payload()
        self.assertNotIn(
            "sparse acoustic piano and soft guitar, light", p["style"])
        self.assertIn("sparse acoustic piano and soft guitar only",
                      p["style"])
        self.assertIn("clear Hindi pronunciation", p["style"])

    def test_kaggle_default_job_frozen_recipe_barabar(self):
        p = _frozen_payload()
        job = akg.load_jobs(None)[0]
        self.assertEqual(job["lyrics"], p["lyrics"])
        self.assertEqual(job["style"], p["style"])
        self.assertEqual(job["seed"], p["seed"])
        self.assertEqual(job["duration"], p["duration"])
        self.assertEqual(job["shift"], 3.0)

    def test_batch_seeds_artifact_mein_bhi(self):
        p = _frozen_payload()
        with tempfile.TemporaryDirectory() as d:
            path = gj._kaggle_jobs_file({"id": "my song 1"}, p, d)
            job = json.load(open(path, encoding="utf-8"))["jobs"][0]
        self.assertEqual(job["id"], "my_song_1")
        self.assertEqual(len(job["batch_seeds"]), 6)
        self.assertEqual(len(set(job["batch_seeds"])), 6)
        self.assertEqual(job["batch_seeds"][0], p["seed"])


class GalatInputRuke(unittest.TestCase):
    def test_roman_anjaan_shabd_payload_par_ruke(self):
        with self.assertRaises(ValueError):
            rf.ace_payload(["zebra xylophone quantum"], env={})

    def test_roman_punctuation_wala_shabd_map_hoga(self):
        p = rf.ace_payload(['"dil" hai? (mohabbat) jayegi!'], env={})
        self.assertEqual(p["lyrics"], "[Verse]\nदिल है मोहब्बत जाएगी")

    def test_lambi_lyrics_4096_par_ruke(self):
        with self.assertRaises(ValueError):
            rf.ace_payload(
                ["दिल में है उम्मीद की एक छोटी सी लौ"] * 200, env={})

    def test_env_digit_string_bpm_duration(self):
        p = rf.ace_payload(SINGING, env={"ACE_BPM": "84",
                                         "ACE_DURATION": "60"})
        self.assertEqual(p["bpm"], 84)
        # 60s 21 shabd ke liye phaila hai — ceiling 49 lagegi.
        self.assertEqual(p["duration"], 49)
        with self.assertRaises((TypeError, ValueError)):
            rf.ace_payload(SINGING, env={"ACE_BPM": "tez"})

    def test_duration_phailav_ceiling(self):
        self.assertEqual(_frozen_payload(duration=300)["duration"], 49)
        self.assertEqual(_frozen_payload(duration=35)["duration"], 35)

    def test_style_chup_chaap_na_kate(self):
        style = ", ".join(f"phrase number {i} alag hai"
                           for i in range(60))
        with self.assertRaises(ValueError):
            rf.ace_payload(SINGING, style=style, env={})

    def test_supplied_singing_galat_script_review(self):
        rec = sf.canonical_lyrics_record(
            ["dil hai"], "t", singing_lines=["دل ہے 123"])
        self.assertEqual(rec["status"], "needs-pronunciation-review")
        rec = sf.canonical_lyrics_record(
            ["dil hai"], "t",
            singing_lines=["कुछ बिल्कुल अलग शब्द यहाँ हैं"])
        self.assertEqual(rec["status"], "needs-pronunciation-review")
        rec = sf.canonical_lyrics_record(["dil hai 2026"], "t")
        self.assertEqual(rec["status"], "needs-pronunciation-review")

    def test_run_song_input_galti_blocked_crash_nahi(self):
        with tempfile.TemporaryDirectory() as d:
            r = gj._run_song({"id": "x", "lines": ["दिल है"],
                              "duration": 60.5}, d, {})
        self.assertEqual(r["generation_status"], "blocked")
        self.assertIn("ACE input galat", r["generation_error"])

    def test_item_style_dict_garbage_caption_nahi(self):
        self.assertNotIn("{", gj._song_style_with_improvement(
            {"failed": "line"}, {"frozen": True}))


class SectionStructure(unittest.TestCase):
    def test_chorus_structure_ace_tak(self):
        p = rf.ace_payload(["[Verse 1]", "दिल है", "[Chorus x2]",
                            "मोहब्बत है"], env={})
        self.assertEqual(
            p["lyrics"], "[Verse]\nदिल है\n\n[Chorus]\nमोहब्बत है")

    def test_bina_header_purana_verse(self):
        self.assertEqual(sf.arrange(["दिल है"]), "[Verse]\nदिल है")

    def test_anjaan_bracket_tag_nahi_jayega(self):
        p = rf.ace_payload(["[दिल]", "दिल है"], env={})
        self.assertEqual(p["lyrics"], "[Verse]\nदिल है")


class KaggleLoadJobsSakhti(unittest.TestCase):
    def _load(self, job):
        with tempfile.NamedTemporaryFile(
                "w", suffix=".json", delete=False,
                encoding="utf-8") as f:
            json.dump({"jobs": [job]}, f, ensure_ascii=False)
            path = f.name
        try:
            return akg.load_jobs(path)
        finally:
            os.unlink(path)

    def _base(self, **kw):
        job = {"id": "t1", "lyrics": "[Verse]\nदिल है", "style": "x",
               "vocal_language": "hi", "bpm": 84, "duration": 30,
               "seed": 1, "thinking": True, "instrumental": False,
               "steps": 8, "shift": 3.0}
        job.update(kw)
        return job

    def test_sahi_job_chale(self):
        self.assertEqual(self._load(self._base())[0]["seed"], 1)

    def test_ulta_bool_string_instrumental_ruke(self):
        for bad in ({"instrumental": "false"}, {"thinking": "false"},
                    {"instrumental": True},
                    {"vocal_language": "en"}, {"bpm": 84.9},
                    {"seed": True}, {"seed": 99999999999},
                    {"style": 123}, {"duration": 600},
                    {"lyrics": "[Verse]\ndil hai"}):
            with self.assertRaises(ValueError, msg=str(bad)):
                self._load(self._base(**bad))


class HfRecipeSach(unittest.TestCase):
    def test_poori_recipe_wala_space_pehle(self):
        self.assertEqual(ace_spaces.FALLBACK_ORDER[0], "tk-ace-step")
        self.assertEqual(ace_spaces.FALLBACK_ORDER[-1], "yfc-demo")
        self.assertIn("seed", ace_spaces.RECIPE_GAPS["openvoicelabs"])
        self.assertIn("vocal_language",
                      ace_spaces.RECIPE_GAPS["yfc-demo"])

    def test_space_data_galat_payload_ruke(self):
        p = _frozen_payload()
        for bad in (dict(p, vocal_language="en"), dict(p, shift=1.0),
                    dict(p, style="x" * 600),
                    dict(p, lyrics="द" * 5000), dict(p, seed="1")):
            with self.assertRaises(ValueError):
                ace_spaces.space_data("openvoicelabs", bad)

    def test_tk_data_recipe_poori(self):
        p = _frozen_payload()
        data = ace_spaces.space_data("tk-ace-step", p)
        self.assertEqual(data[1], p["lyrics"])
        self.assertEqual(data[7], "hi")
        self.assertEqual(data[10], 3.0)
        self.assertEqual(data[11], p["seed"])


class FallbackKasauti(unittest.TestCase):
    def test_fallback_lines_llm_kasauti_par(self):
        for group in nr._WEEKLY_FALLBACK_LYRIC_GROUPS:
            self.assertEqual(len(group), 8)
            self.assertTrue(all(len(ln.split()) <= 7
                                for ln in group), group)
            self.assertLessEqual(
                sum(len(ln.split()) for ln in group), 52)


if __name__ == "__main__":
    unittest.main()
