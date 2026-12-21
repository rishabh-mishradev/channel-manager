"""Rishabh 16 Dec 13:22 quality shikayat test (asal MP4 dekh kar).

1. FrameWala har baar sirf before/after — 17 format ka alag
   template/lines/edit render tak pahunche, sirf naam nahi.
2. Before/after edit itna halka ki farak dikhe nahi — har format
   ka pixel farak naap kar mazboot pakka.
3. Neeche lines ka font upar-neeche — poori reel ek font size,
   ek seedhi baseline (pehli row hamesha CAPTION_Y0).
"""
import hashlib
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import reel_factory as rf
import weekly_queue


def _photo(path):
    """Rang-birangi asal-jaisi test photo (gradient + aakar)."""
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (720, 1280))
    d = ImageDraw.Draw(img)
    for y in range(1280):
        d.line([(0, y), (720, y)],
               fill=(40 + y // 8, 120, 200 - y // 10))
    d.ellipse([220, 260, 500, 540], fill=(240, 190, 140))
    d.rectangle([180, 560, 540, 1050], fill=(200, 60, 50))
    d.ellipse([60, 120, 240, 300], fill=(60, 180, 80))
    d.rectangle([480, 820, 700, 1120], fill=(250, 220, 90))
    img.save(path, quality=92)
    return path


class TestFormatTemplateAlag(unittest.TestCase):
    def test_17_format_17_template_17_lines(self):
        fmts = [f[0] for f in weekly_queue.FRAMEWALA_FORMATS]
        self.assertEqual(len(fmts), 17)
        templates = [rf.FRAMEWALA_TEMPLATES[f] for f in fmts]
        self.assertEqual(len(set(templates)), 17, templates)
        # split-wipe sirf ai_before_after ka hai
        self.assertEqual(templates.count("split_wipe"), 1)
        self.assertEqual(rf.FRAMEWALA_TEMPLATES["ai_before_after"],
                         "split_wipe")
        line_sets = {tuple(rf.FRAMEWALA_FORMAT_LINES[f][:3])
                     for f in fmts}
        self.assertEqual(len(line_sets), 17)

    def test_script_lines_format_topic_overwrite_nahi(self):
        for fmt, label, topic in weekly_queue.FRAMEWALA_FORMATS:
            job = {"id": f"fw-{fmt}", "channel": "editing",
                   "kind": "editing", "lines": None, "topic": topic,
                   "format": fmt, "format_label": label}
            lines, src = rf.script_lines(job)
            self.assertEqual(job["topic"], topic, fmt)
            self.assertNotIn("variety", job, fmt)
            self.assertEqual(src, f"framewala-format:{fmt}")
            # 21 Dec hook pehli line; format lines uske baad
            self.assertIn(lines[0], rf.HOOK_POOLS["editing"])
            self.assertEqual(lines[1:4],
                             rf.FRAMEWALA_FORMAT_LINES[fmt][:3])
            self.assertEqual(len(lines), 6)
            if fmt != "ai_before_after":
                self.assertNotIn("before", " ".join(lines).lower(),
                                 fmt)

    def test_render_frame_har_format_alag(self):
        with tempfile.TemporaryDirectory() as td:
            ai = _photo(os.path.join(td, "ai.jpg"))
            hashes = {}
            for fmt, label, topic in weekly_queue.FRAMEWALA_FORMATS:
                job = {"id": "fw-q", "kind": "editing",
                       "channel": "editing", "format": fmt,
                       "format_label": label, "topic": topic,
                       "ai_photo_path": ai}
                imgs, src = rf.backgrounds(job, 4, td)
                self.assertIn(rf.FRAMEWALA_TEMPLATES[fmt], src)
                hashes[fmt] = hashlib.sha256(
                    imgs[-1].tobytes()).hexdigest()
                # pehla frame before, aakhri after — dono alag
                self.assertNotEqual(
                    hashlib.sha256(imgs[0].tobytes()).hexdigest(),
                    hashes[fmt], fmt)
            self.assertEqual(len(set(hashes.values())), 17, hashes)


class TestEditMazboot(unittest.TestCase):
    def test_har_format_pixel_farak_saaf(self):
        import numpy as np
        with tempfile.TemporaryDirectory() as td:
            from PIL import Image
            img = Image.open(_photo(os.path.join(td, "ai.jpg"))) \
                .convert("RGB")
            a = np.asarray(img).astype(int)
            for fmt, _label, _topic in weekly_queue.FRAMEWALA_FORMATS:
                out = rf.apply_edit_filter(img, fmt)
                self.assertEqual(out.size, img.size, fmt)
                diff = np.abs(np.asarray(out).astype(int) - a)
                # pehle bee_falls 3.8 / bhopal 6.8 mean farak tha —
                # aankh se dikhta hi nahi tha. Ab sab >= 10.
                self.assertGreaterEqual(diff.mean(), 10.0,
                                        f"{fmt} mean diff {diff.mean()}")
                pct = (diff.max(axis=2) > 12).mean() * 100
                self.assertGreaterEqual(pct, 25.0, f"{fmt} pct {pct}")


class TestCaptionSeedhiBaseline(unittest.TestCase):
    def test_shayari_ek_size_ek_baseline(self):
        size = rf.caption_size_for(rf.SHAYARI, "shayari")
        for line in rf.SHAYARI:
            rows, got = rf.layout_line(line, "shayari", size=size)
            self.assertEqual(got, size, line)
            self.assertEqual(rows[0][0]["y"], rf.CAPTION_Y0, line)
            if len(rows) > 1:
                self.assertEqual(rows[1][0]["y"],
                                 rf.CAPTION_Y0 + int(size * 1.32), line)
            self.assertTrue(rf.boxes_in_safe_zone(
                [b for row in rows for b in row]), line)

    def test_ek_row_aur_do_row_pehli_row_wahi(self):
        size = rf.caption_size_for(
            ["Raw se pro tak", "Ek click, poora transformation"],
            "editing")
        one, _ = rf.layout_line("Raw se pro tak", "editing", size=size)
        two, _ = rf.layout_line("Ek click, poora transformation",
                                "editing", size=size)
        self.assertEqual(len(one), 1)
        self.assertEqual(len(two), 2)
        self.assertEqual(one[0][0]["y"], two[0][0]["y"])

    def test_lambi_line_size_chhota_par_sabke_liye_ek(self):
        lines = ["Chhoti line",
                 "Warna saanson mein bas tu hi thi bas tu hi thi"]
        size = rf.caption_size_for(lines, "shayari")
        sizes = {rf.layout_line(ln, "shayari", size=size)[1]
                 for ln in lines}
        self.assertEqual(sizes, {size})
        self.assertLess(size, 82)   # lambi line ne size tay kiya

    def test_all_recipe_effect_intensities_change_the_image(self):
        import effect_recipe
        from PIL import Image

        with tempfile.TemporaryDirectory() as td:
            path = _photo(os.path.join(td, "source.jpg"))
            source = Image.open(path).convert("RGB")
            hashes = set()
            for effect_id in effect_recipe.AXES["effect"]:
                family_hashes = set()
                for variant in range(128):
                    rendered = {
                        "effect_id": effect_id,
                        "format": "portrait_grade",
                        "variant": variant,
                        "signature": (
                            f"render:v1:portrait_grade:"
                            f"{effect_id}:{variant:03d}"),
                        "renderer": "pillow",
                    }
                    output = rf.apply_recipe_effect(source, rendered)
                    digest = hashlib.sha256(output.tobytes()).hexdigest()
                    family_hashes.add(digest)
                    hashes.add(digest)
                self.assertEqual(len(family_hashes), 128, effect_id)
            self.assertEqual(len(hashes), 1024)

    def test_selected_effect_reaches_framewala_backgrounds(self):
        with tempfile.TemporaryDirectory() as td:
            photo = _photo(os.path.join(td, "source.jpg"))
            common = {
                "id": "effect-test", "kind": "editing",
                "channel": "editing", "format": "portrait_grade",
                "format_label": "Portrait grade", "topic": "portrait",
                "ai_photo_path": photo,
            }
            beat = {
                "effect_id": "beat_pop", "format": "portrait_grade",
                "variant": 1,
                "signature": "render:v1:portrait_grade:beat_pop:001",
                "renderer": "pillow",
            }
            glitch = {
                "effect_id": "glitch_cut", "format": "portrait_grade",
                "variant": 4,
                "signature": "render:v1:portrait_grade:glitch_cut:004",
                "renderer": "pillow",
            }
            first, first_source = rf.backgrounds(
                dict(common, rendered_effect=beat), 4, td)
            second, second_source = rf.backgrounds(
                dict(common, rendered_effect=glitch), 4, td)
            self.assertIn(beat["signature"], first_source)
            self.assertIn(glitch["signature"], second_source)
            self.assertNotEqual(
                hashlib.sha256(first[-1].tobytes()).hexdigest(),
                hashlib.sha256(second[-1].tobytes()).hexdigest())

    def test_transition_slide_nahi_text_hile_na(self):
        for kind in ("song", "shayari", "bakchodi", "editing",
                     "ramtech"):
            self.assertEqual(rf._transition_for(kind, 1), "dissolve")
            self.assertEqual(rf._transition_for(kind, 2), "dissolve")

    def test_framewala_transitions_rotate_and_captions_use_global_time(self):
        rendered = {"variant": 0}
        transitions = {
            rf._framewala_transition_for(rendered, idx)
            for idx in range(1, 7)
        }
        self.assertEqual(transitions, set(rf._FRAMEWALA_TRANSITIONS))
        rendered["variant"] = 3
        self.assertEqual(
            rf._framewala_transition_for(rendered, 1), "wiperight")

        with tempfile.TemporaryDirectory() as td:
            job = {"kind": "editing"}
            timings = rf.word_timings("Raw edit", 4.0)
            chain = rf._drawtext_chain(
                job, "Raw edit", 4.0, td, timings, start_time=10.0,
                text_prefix="line0_")
        self.assertIn("between(t,10.25,", chain)
        self.assertIn("line0_w0.txt", chain)


if __name__ == "__main__":
    unittest.main()
