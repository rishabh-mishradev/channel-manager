"""30 Dec 2026: teen channel alag pehchan + prompt engineering jad-fix.

Parkha gaya sach: style JSON mein Snap cartoon / FrameWala lyric
template brand-bible se takra raha tha, style fields job par chipke
the par generation padhta nahi tha, video_prompt banta hi nahi tha
(khaali topic jata tha), LLM script bina pehchan jaanch pass hoti
thi, photo-post prompt teeno channel ek jaisa tha, effect cooldown
ghoshit tha par ledger padha nahi jata tha.

Ye test har jad-fix ko bandhta hai. Asal quality parkh Rishabh ke
dekhne par hogi — yahan sirf code-path sach hai.
"""
import copy
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import brand_bible as bb  # noqa: E402
import dynamic_prompt_engine as dpe  # noqa: E402
import quality_recipes as qr  # noqa: E402
import style_profiles as sp  # noqa: E402
import weekly_queue as wq  # noqa: E402
from real_photo_rules import banned_style_in  # noqa: E402

CHANNELS = ("snap", "ramtech", "editing")


class BrandBiblePehchan(unittest.TestCase):
    def test_teeno_pehchan_fields_alag(self):
        bible = bb.load_bible()
        for field in bb.IDENTITY_FIELDS:
            vals = [bible["channels"][c][field] for c in CHANNELS]
            self.assertEqual(len(set(vals)), 3, field)

    def test_pehchan_copy_paste_validate_fail(self):
        bible = copy.deepcopy(bb.load_bible())
        bible["channels"]["ramtech"]["vishay"] = \
            bible["channels"]["snap"]["vishay"]
        errors = bb.validate_bible(bible)
        self.assertTrue(any("pehchan ghul" in e for e in errors),
                        errors)

    def test_banned_style_pehchan_mein_fail(self):
        bible = copy.deepcopy(bb.load_bible())
        bible["channels"]["snap"]["visual"] = \
            "2D cartoon scene har reel mein"
        errors = bb.validate_bible(bible)
        self.assertTrue(any("banned style" in e for e in errors),
                        errors)

    def test_ban_zikr_chalega(self):
        # "cartoon kabhi nahi" asal ban hai, positive nahi — sahi
        # cheez rule se na ruke.
        bible = bb.load_bible()
        self.assertEqual(bb.validate_bible(bible), [])


class StyleProfilePehchan(unittest.TestCase):
    def test_generation_fields_banned_style_bina(self):
        for ch in CHANNELS:
            for slot in range(14):
                t = sp.pick_template(ch, "2026-W01", slot,
                                     topic="test")
                self.assertTrue(t, ch)
                for key in ("style_prompt_template",
                            "style_caption_tareeka",
                            "style_family_tareeka",
                            "style_template_rules"):
                    val = t.get(key) or ""
                    self.assertIsNone(
                        sp._banned_positive(val), (ch, slot, key, val))

    def test_framewala_lyric_pehchan_gayab(self):
        fams = {sp.pick_template("editing", "2026-W01", i,
                                 topic="x")["style_family"]
                for i in range(14)}
        self.assertFalse(fams & {"lyric_illustration",
                                 "faceless_couple",
                                 "devotional_emotion"}, fams)

    def test_effect_signature_cooldown_ledger(self):
        t1 = sp.pick_template("snap", "2026-W01", 1, topic="x")
        t2 = sp.pick_template(
            "snap", "2026-W01", 1, topic="x",
            used_signatures={t1["style_effect_signature"]})
        self.assertNotEqual(t1["style_effect_signature"],
                            t2["style_effect_signature"])

    def test_weekly_ledger_state_se(self):
        state = {"posts": [
            {"channel": "snap", "style_effect_signature": "s1"},
            {"channel": "ramtech", "style_effect_signature": "r1"}],
            "generation_jobs": [
            {"channel": "snap", "style_effect_signature": "s2"}]}
        self.assertEqual(wq.used_style_signatures(state, "snap"),
                         ["s1", "s2"])


class PromptPehchan(unittest.TestCase):
    def test_prompt_mein_pehchan_aur_alag(self):
        prompts = {}
        for ch in CHANNELS:
            out = dpe.local_generate(ch, "test topic", seed=3)
            prompts[ch] = out["prompt"]
            self.assertIn("Vishay pehchan:", out["prompt"], ch)
            self.assertIn("Bolne ka andaaz:", out["prompt"], ch)
            self.assertIn("Hook niyam:", out["prompt"], ch)
            self.assertIn("Caption style:", out["prompt"], ch)
        self.assertEqual(len(set(prompts.values())), 3)

    def test_snap_camera_photo_zoom_nahi(self):
        joined = " ".join(dpe.BLOCKS["snap"]["camera"]).lower()
        self.assertNotIn("ken burns", joined)
        self.assertNotIn("zoom", joined)

    def test_blocks_combo_bade(self):
        for ch in CHANNELS:
            total = 1
            for vals in dpe.BLOCKS[ch].values():
                total *= len(vals)
            self.assertGreaterEqual(total, 200, ch)

    def test_style_fields_prompt_tak(self):
        out = dpe.local_generate(
            "ramtech", "cafe billing", seed=1,
            style={"style_family": "niche_build_proof",
                   "style_family_tareeka": "ek occupation, ek problem",
                   "style_caption_tareeka": "pehli line dard"})
        self.assertIn("niche_build_proof", out["prompt"])
        self.assertIn("ek occupation, ek problem", out["prompt"])

    def test_banned_style_field_prompt_mein_nahi(self):
        out = dpe.local_generate(
            "snap", "hostel", seed=1,
            style={"style_family_tareeka": "cartoon dialogue chalega"})
        self.assertNotIn("cartoon dialogue", out["prompt"])


class ScriptIdentityGate(unittest.TestCase):
    def test_sahi_script_teeno_pass(self):
        cases = {
            "snap": ("Exam kal hai, syllabus aaj khula hai\n"
                     "Notes dost ke, neend gayab hai\n"
                     "Padhai kam, confidence full hai\n"
                     "Tumhare saath bhi hua hai?"),
            "ramtech": ("Cafe mein order parchi par kho jata hai\n"
                        "Customer intezaar, bill mein galti\n"
                        "QR system se order seedha kitchen tak\n"
                        "Comment DEMO"),
            "editing": ("Raw photo pheeka lag raha hai?\n"
                        "Ek colour grade slider ghumao\n"
                        "Farak dusre second mein saaf dikhega\n"
                        "Apni photo bhejo, aisa edit pao"),
        }
        for ch, script in cases.items():
            ok, reasons = qr.script_identity_check(ch, None, script)
            self.assertTrue(ok, (ch, reasons))

    def test_dusra_channel_cta_roka(self):
        ok, reasons = qr.script_identity_check(
            "snap", None,
            "Exam kal hai, syllabus aaj khula hai\n"
            "Notes dost ke hain\n"
            "Confidence full hai\n"
            "Comment DEMO")
        self.assertFalse(ok)
        self.assertTrue(any("dusre channel" in r for r in reasons))

    def test_generic_opener_aur_lambi_hook_roki(self):
        ok, reasons = qr.script_identity_check(
            "ramtech", None,
            "Aaj hum baat karenge ek bahut hi bade aur khaas "
            "vishay ke baare mein doston\n"
            "Beech wali line\n"
            "Comment DEMO")
        self.assertFalse(ok)
        self.assertGreaterEqual(len(reasons), 2)

    def test_shayari_gate_se_bahar(self):
        ok, _ = qr.script_identity_check(
            "snap", "shayari", "दिल कुछ कहना चाहता है")
        self.assertTrue(ok)

    def test_llm_pehchan_fail_correction_retry(self):
        bad = "Yeh ek achhi script hai."
        good = ("Exam kal hai, syllabus aaj khula hai\n"
                "Notes dost ke, neend gayab hai\n"
                "Padhai kam, confidence full hai\n"
                "Tumhare saath bhi hua hai?")
        calls = []

        def fake_llm(prompt):
            calls.append(prompt)
            return "groq", (bad if len(calls) == 1 else good)

        with mock.patch.object(dpe, "_llm", side_effect=fake_llm):
            out = dpe.generate("snap", "exam", use_llm=True,
                               kind="bakchodi")
        self.assertEqual(len(calls), 2)
        self.assertIn("ruki", calls[1])
        self.assertEqual(out.get("script"), good)

    def test_llm_dono_baar_fail_fallback_wajah_ke_saath(self):
        with mock.patch.object(
                dpe, "_llm",
                return_value=("groq", "Yeh ek achhi script hai.")):
            out = dpe.generate("snap", "exam", use_llm=True,
                               kind="bakchodi")
        self.assertEqual(out["source"], "local-dynamic-engine")
        self.assertIn("script invalid", out["llm_error"])


class VideoAurPhotoPrompt(unittest.TestCase):
    def test_video_prompt_motion_pehchan_alag(self):
        prompts = {ch: qr.video_prompt(ch, None, "chai ki dukaan")
                   for ch in CHANNELS}
        self.assertEqual(len(set(prompts.values())), 3)
        self.assertIn("bolta-hilta", prompts["snap"])
        self.assertIn("tap-scroll", prompts["ramtech"])
        self.assertIn("transition", prompts["editing"])
        for p in prompts.values():
            self.assertIn("no static photo zoom", p)
            self.assertIsNone(banned_style_in(p))

    def test_video_prompt_khaali_scene_fail(self):
        with self.assertRaises(ValueError):
            qr.video_prompt("snap", None, "  ")

    def test_video_prompt_banned_scene_sanitize(self):
        p = qr.video_prompt("snap", None, "cartoon ladka hostel mein")
        self.assertIsNone(banned_style_in(p))

    def test_photo_post_prompt_channel_alag(self):
        prompts = {ch: wq._photo_post_prompt(ch, "chai ki dukaan")
                   for ch in CHANNELS}
        self.assertEqual(len(set(prompts.values())), 3)
        for p in prompts.values():
            self.assertIsNone(banned_style_in(p))


if __name__ == "__main__":
    unittest.main(verbosity=2)
