"""30 Dec 2026 quality jad-fix vyavhaar test.

Paanch khule mudde: photo channel-pehchan, negative prompt,
caption fallback, verdict sachai, views-learning. Har test asal
code chala kar parkhta hai, source-grep nahi.
"""
import io
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import generation_jobs as gj  # noqa: E402
import quality_learning as ql  # noqa: E402
import quality_recipes as qr  # noqa: E402
import reel_factory as rf  # noqa: E402
from real_photo_rules import (  # noqa: E402
    banned_style_in, sanitize_banned_style)


class PhotoPehchan(unittest.TestCase):
    def test_teeno_channel_suffix_alag_english_pehchan_samet(self):
        suffixes = {}
        for ch in qr.CHANNELS:
            sfx = qr.recipe_photo_suffix(ch)
            suffixes[ch] = sfx
            self.assertIsNone(banned_style_in(sfx), ch)
            self.assertLessEqual(len(sfx), 600, ch)
            self.assertIn("Avoid: no blank frame", sfx, ch)
            self.assertNotIn("cartoon", sfx, ch)
        self.assertEqual(len(set(suffixes.values())), 3)
        self.assertIn("SnapBakchod look", suffixes["snap"])
        self.assertIn("RamTech look", suffixes["ramtech"])
        self.assertIn("FrameWala look", suffixes["editing"])
        # Hinglish visual photo model tak nahi jayega.
        for sfx in suffixes.values():
            self.assertNotIn("ek asli jaisa", sfx)
            self.assertNotIn("kaamkaj", sfx)

    def test_alias_aur_format_sahi_channel(self):
        self.assertEqual(qr.channel_for_kind(None, "FrameWala"),
                         "editing")
        self.assertEqual(qr.channel_for_kind(None, "RamTech Labs"),
                         "ramtech")
        self.assertEqual(qr.channel_for_kind("portrait_grade"),
                         "editing")
        self.assertEqual(qr.channel_for_kind("ui_demo"), "ramtech")
        self.assertIn("FrameWala look",
                      qr.recipe_photo_suffix(None, "portrait_grade"))
        self.assertIn("RamTech look",
                      qr.recipe_photo_suffix(None, "ui_demo"))

    def test_anjaana_channel_snap_nahi_banega(self):
        with self.assertRaises(ValueError):
            qr.recipe_photo_suffix("anjaana-channel")
        with self.assertRaises(ValueError):
            qr.recipe_photo_suffix(None, "anjaana-kind")
        with self.assertRaises(ValueError):
            qr.recipe_photo_suffix(None, "long_video")
        self.assertIn("RamTech look", qr.recipe_photo_suffix(
            "ramtech", "long_video"))

    def test_line_prompt_mein_pehchan_aur_negative(self):
        snap = rf.line_prompt("bakchodi", 0)
        ram = rf.line_prompt("ramtech", 0)
        self.assertIn("SnapBakchod look", snap)
        self.assertIn("RamTech look", ram)
        self.assertIn("no shop counter", snap)
        self.assertIn("no bedroom", ram)
        self.assertLessEqual(len(snap), 2000)
        self.assertLessEqual(len(ram), 2000)

    def test_video_suffix_pehchan_motion_negative(self):
        sfx = qr.video_prompt_suffix("editing")
        self.assertIn("FrameWala look", sfx)
        self.assertIn("Real moving people", sfx)
        self.assertIn("no frozen photo", sfx)
        self.assertIsNone(banned_style_in(sfx))


class NegativePrompt(unittest.TestCase):
    def test_negative_list_script_aur_visual_dono(self):
        out = qr.negative_list("snap")
        self.assertIn("blank or text-only frame", out)
        self.assertIn("no blank frame", out)
        self.assertIn("no shop counter", out)
        self.assertEqual(len(out), len(set(out)))

    def test_sanitize_negative_ka_matlab_ulta_nahi_karega(self):
        s = "a man, no cartoon, no anime, no painting, no text"
        self.assertEqual(sanitize_banned_style(s), s)
        # Asal banned maang ab bhi saaf hogi.
        out = sanitize_banned_style("cartoon style ladka")
        self.assertNotIn("cartoon", out)
        # Canonical prompt (model tak jaane wala) negative rakhega
        # aur prompt-hash dono raaste se ek jaisa hoga.
        import gen_images as gi
        p = rf.line_prompt("song", 0, "Kal yehi mohabbat ban jayegi")
        self.assertNotIn("cartoon", gi.canonical_prompt(p))
        self.assertEqual(gi._subject_lock_prompt(p),
                         gi.canonical_prompt(p))

    def test_har_kind_suffix_mein_visual_negative(self):
        for kind in ("shayari", "bakchodi", "song", "ramtech",
                     "editing"):
            sfx = qr.recipe_photo_suffix(None, kind)
            self.assertIn("Avoid: no blank frame", sfx, kind)
            self.assertIsNone(banned_style_in(sfx), kind)


def _img():
    from PIL import Image
    import random
    rnd = random.Random(7)
    im = Image.new("RGB", (270, 480))
    px = im.load()
    for y in range(480):
        for x in range(270):
            px[x, y] = (rnd.randrange(256), rnd.randrange(256),
                        rnd.randrange(256))
    return im


class CaptionVerdict(unittest.TestCase):
    def test_ek_line_bina_caption_gate_fail(self):
        gate = rf.quality_gate(
            [_img()], ["Visual: sirf prompt hai"], "editing")
        self.assertFalse(gate["ok"])
        self.assertTrue(any("caption gayab" in r
                            for r in gate["reasons"]), gate)

    def test_do_line_ek_caption_gate_fail(self):
        gate = rf.quality_gate(
            [_img(), _img()],
            ["asal boli line hai", "Prompt: meta line hai"],
            "editing")
        self.assertFalse(gate["ok"])
        self.assertTrue(any("caption gayab" in r
                            for r in gate["reasons"]), gate)

    def test_hook_chhoot_sirf_asal_hook_line_ko(self):
        lines = ["hook wali line", "dusri asal line"]
        gate = rf.quality_gate(
            [_img(), _img()], lines, "editing",
            hook_text="hook wali line")
        self.assertFalse(any("caption gayab" in r
                             for r in gate["reasons"]), gate)
        gate2 = rf.quality_gate(
            [_img(), _img()], lines, "editing",
            hook_text="koi aur hook")
        # Hook line caption mein hai, isliye caption poore hain.
        self.assertFalse(any("caption gayab" in r
                             for r in gate2["reasons"]), gate2)
        gate3 = rf.quality_gate(
            [_img(), _img()],
            ["Prompt: meta hai", "dusri asal line"], "editing",
            hook_text="koi aur hook")
        self.assertTrue(any("caption gayab" in r
                            for r in gate3["reasons"]), gate3)

    def test_soft_warning_hard_unknown_rok(self):
        manifest = [{
            "line_id": 0, "line": "asal line", "status": "ready",
            "route": "cloudflare",
            "provider": "cloudflare-workers-ai",
            "model": "flux-2-klein-4b", "sha256": "a" * 64,
            "prompt": "asal line same adult indian real-life "
                      "photograph of the exact subject",
            "prompt_sha256": "b" * 64,
            "image_quality": {"verdict": "soft",
                              "reasons": ["photo dhundhli"]},
        }]
        warnings = rf._photo_manifest_warnings(manifest)
        self.assertTrue(any("soft" in w for w in warnings), warnings)
        manifest[0]["image_quality"] = {"verdict": "hard",
                                        "reasons": ["khaali"]}
        problems = rf._photo_manifest_problems(manifest, ["asal line"])
        self.assertTrue(any("image quality verdict hard" in p
                            for p in problems), problems)
        manifest[0]["image_quality"] = {"verdict": "unknown",
                                        "reasons": ["gate fail"]}
        problems = rf._photo_manifest_problems(manifest, ["asal line"])
        self.assertTrue(any("unknown" in p for p in problems),
                        problems)


class ViewsLearning(unittest.TestCase):
    def test_ek_video_se_winner_nahi(self):
        led = ql.build_learning({"posts": []}, analytics_rows=[
            {"channel": "snap", "format": "shayari", "views": 99999},
        ])
        snap = led["channels"]["snap"]
        self.assertNotIn("views:shayari", snap["winning_format"])
        self.assertFalse(any("views data:" in d
                             for d in snap["directives"]),
                         snap["directives"])
        self.assertIn("provisional", snap["analytics_basis"])

    def test_unknown_format_winner_nahi(self):
        rows = [{"channel": "snap", "format": "unknown",
                 "views": v} for v in (5000, 6000, 7000)]
        led = ql.build_learning({"posts": []}, analytics_rows=rows)
        snap = led["channels"]["snap"]
        self.assertFalse(any("views data:" in d
                             for d in snap["directives"]))

    def test_asal_saboot_par_winner_directive(self):
        rows = [
            {"channel": "snap", "format": "shayari", "views": 1200},
            {"channel": "snap", "format": "shayari", "views": 1500},
            {"channel": "snap", "format": "bakchodi", "views": 300},
        ]
        led = ql.build_learning({"posts": []}, analytics_rows=rows)
        snap = led["channels"]["snap"]
        self.assertTrue(any("views data: 'shayari' aage" in d
                            for d in snap["directives"]))

    def test_wahi_post_do_baar_nahi_ginega(self):
        state = {"posts": [{
            "id": "p1", "channel": "snap", "format": "shayari",
            "status": "POSTED", "views": 1000}]}
        led = ql.build_learning(state, analytics_rows=[
            {"id": "p1", "channel": "snap", "format": "shayari",
             "views": 1000},
            {"id": "p2", "channel": "snap", "format": "shayari",
             "views": 1100},
            {"id": "p3", "channel": "snap", "format": "bakchodi",
             "views": 100},
        ])
        self.assertEqual(led["analytics"]["rows_with_views"], 3)

    def test_learning_directives_job_tak(self):
        state = {
            "posts": [], "generation_jobs": [],
            "learningDirectives": {"directives": [
                "winner format 'shayari' ka andaaz rakho"]},
        }
        ql.update_state(state)
        item = {"id": "j1", "channel": "snap", "kind": "bakchodi",
                "topic": "hostel", "title": "hostel"}
        run_item = gj._prepare_run_item(item, state, "reel", "j1",
                                        [], {})
        self.assertIn("winner format 'shayari' ka andaaz rakho",
                      run_item.get("quality_directives") or [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
