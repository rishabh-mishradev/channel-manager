"""Guarantee-B 28 Dec regression: video/photo chunk ke 6 fix.

1) Agnes square photo ek kasauti (portrait/square, min-dim 512)
2) Exact-lyric prompt jaanch sanitize-roop par
3) Caption layout lambi line + khaali drawtext chain
4) <=0.4s segment padosi mein merge
5) Registry malformed entry quarantine
6) Package gate fail par usi run regen plan + photo exclusion
Network zero.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.abspath(__file__)), ".."))


def _sidecar_photo(path, size, route="agnes",
                   provider="agnes-ai",
                   model="agnes-image-2.1-flash", prompt="x"):
    from PIL import Image
    import gen_images
    Image.new("RGB", size, (90, 60, 140)).save(path, quality=92)
    with open(path, "rb") as _f:
        raw = _f.read()
    side = {
        "version": 2, "route": route, "provider": provider,
        "model": model, "width": size[0], "height": size[1],
        "sha256": hashlib.sha256(raw).hexdigest(),
        "bytes": len(raw),
        "prompt_sha256": hashlib.sha256(
            gen_images.canonical_prompt(prompt).encode()).hexdigest(),
        "source": "generated",
    }
    with open(path + ".json", "w", encoding="utf-8") as f:
        json.dump(side, f)
    return side


class SquarePhotoEkKasauti(unittest.TestCase):
    def test_square_pass_chhota_square_fail_landscape_fail(self):
        import reel_factory as rf
        with tempfile.TemporaryDirectory() as d:
            for size, want in (((1024, 1024), True),
                               ((576, 1024), True),
                               ((256, 256), False),
                               ((511, 1024), False),
                               ((1024, 576), False)):
                p = os.path.join(d, f"{size[0]}x{size[1]}.jpg")
                _sidecar_photo(p, size)
                ok, why = rf._verify_cached_line_photo(
                    p, "agnes", {"agnes"})
                self.assertEqual(ok, want, (size, why))

    def test_square_hero_stretch_nahi_cover_crop(self):
        import reel_factory as rf
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "sq.jpg")
            im = Image.new("RGB", (1024, 1024), (220, 30, 30))
            for x in range(512, 1024):
                for y in range(0, 1024, 16):
                    im.paste((30, 30, 220), (x, y, x + 1, y + 16))
            im.save(p, quality=95)
            variant = rf._hero_variants(p, 1, start=0, scrim=False)[0]
            self.assertEqual(variant.size, (rf.W, rf.H))
            # Stretch hota toh x=900 neela hota; cover-crop mein
            # wahan asal laal hissa hai (source x~480).
            r, _g, b = variant.getpixel((900, 960))
            self.assertGreater(r, b)


class ExactLyricSanitizeRoop(unittest.TestCase):
    def _manifest(self, line):
        import reel_factory as rf
        import gen_images
        prompt = rf.line_prompt("song", 0, line)
        return [{
            "line_id": 0, "line": line, "status": "ready",
            "route": "agnes", "provider": "agnes-ai",
            "model": "agnes-image-2.1-flash",
            "sha256": "a" * 64, "prompt": prompt,
            "prompt_sha256": hashlib.sha256(
                gen_images.canonical_prompt(prompt).encode()
            ).hexdigest(),
        }]

    def test_banned_comma_double_space_pass(self):
        import reel_factory as rf
        for line in ("dil cartoon jaisa toota hai,",
                     "meri  jaan  chali gayi",
                     "aaj lafzon mein bayaan karta hoon,",
                     "yeh painting si shaam hai."):
            problems = rf._photo_manifest_problems(
                self._manifest(line), [line])
            self.assertEqual(problems, [], (line, problems))

    def test_ghair_line_prompt_ab_bhi_fail(self):
        import reel_factory as rf
        line = "dil cartoon jaisa toota hai,"
        manifest = self._manifest("koi aur hi line hai yahan")
        manifest[0]["line"] = line
        problems = rf._photo_manifest_problems(manifest, [line])
        self.assertTrue(any("exact lyric" in p for p in problems),
                        problems)
        # Generic tukda bina anchor ke linkage saboot nahi hai.
        self.assertFalse(rf._prompt_includes_lyric(
            "real-life photo of a man", "cartoon"))


class CaptionLayoutLambiLine(unittest.TestCase):
    def test_reel_lambi_line_aur_lamba_shabd(self):
        import reel_factory as rf
        for line in (" ".join(["shabd"] * 40), "x" * 200,
                     " ".join(["shabd"] * 100)):
            rows, size = rf.layout_line(line, "song")
            boxes = [b for row in rows for b in row]
            self.assertTrue(rf.boxes_in_safe_zone(boxes),
                            (line[:30], size, boxes[-1]))
            self.assertLessEqual(size, 82)
        # Reel-bhar ek size bhi lambi line par fit dega.
        size = rf.caption_size_for(
            ["chhoti line", " ".join(["shabd"] * 40)], "song")
        rows, got = rf.layout_line(
            " ".join(["shabd"] * 40), "song", size=size)
        self.assertTrue(rf.boxes_in_safe_zone(
            [b for row in rows for b in row]))

    def test_song_lambi_line_aur_lamba_shabd(self):
        import song_video as sv
        for line, w, h in ((" ".join(["word"] * 40), 1080, 1920),
                           ("x" * 200, 1080, 1920),
                           (" ".join(["shabd"] * 60), 1920, 1080),
                           (" ".join(["shabd"] * 60), 1080, 1920)):
            boxes, size = sv._word_layout(line, w, h)
            self.assertTrue(boxes)
            self.assertGreaterEqual(min(b["x"] for b in boxes), 0)
            if h > w:
                self.assertLessEqual(max(b["y"] for b in boxes),
                                     1240 + 240)
        with tempfile.TemporaryDirectory() as td:
            chain = sv._drawtext_chain(
                "x" * 200 + " dil", 3.0, td, 1080, 1920)
            self.assertIn("drawtext=", chain)
            chain = sv._drawtext_chain(
                " ".join(["shabd"] * 100), 5.0, td, 1080, 1920)
            self.assertIn("drawtext=", chain)

    def test_khaali_chain_caption_skip_ffmpeg_crash_nahi(self):
        import song_video as sv
        import reel_factory as rf
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual(sv._drawtext_chain(
                "Prompt: secret meta", 3.0, td, 1080, 1920), "")
            self.assertEqual(rf._drawtext_chain(
                {"kind": "song", "hook_text": "Hook"},
                "Prompt: secret meta", 3.0, td), "")
        vf = sv._segment_vf(1080, 1920, "0", "0", "")
        self.assertNotIn(",,", vf)
        self.assertIn("format=yuv420p", vf)
        if shutil.which("ffmpeg"):
            r = subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                 "-i", "color=c=black:s=1080x1920:d=0.1:r=24",
                 "-vf", vf, "-frames:v", "1", "-f", "null", "-"],
                capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr[-500:])


class ChhotaSegmentMerge(unittest.TestCase):
    def test_estimated_strict_merge_total_wahi(self):
        import song_video as sv
        segs, total = sv._segments_for(
            ["a"] * 100, 30.0, 30.0, strict_all=True)
        self.assertEqual(total, 30.0)
        self.assertTrue(all(dur > 0.4 for _i, dur in segs))
        segs, total = sv._segments_for(["a", "b"], 60.0, 30.0)
        self.assertEqual((segs, total), ([(0, 30.0)], 30.0))

    def test_aligned_chhota_segment_padosi_mein(self):
        import song_video as sv
        lines = ["pehli line", "chhoti", "teesri line hai"]
        alignment = {"status": "ALIGNED", "lines": [
            {"display_text": lines[0], "start": 0.0, "end": 5.0,
             "words": [{"start": 0.0, "end": 2.0},
                       {"start": 2.0, "end": 5.0}]},
            {"display_text": lines[1], "start": 5.0, "end": 5.3,
             "words": [{"start": 5.0, "end": 5.3}]},
            {"display_text": lines[2], "start": 5.3, "end": 10.0,
             "words": [{"start": 5.3, "end": 7.0},
                       {"start": 7.0, "end": 8.5},
                       {"start": 8.5, "end": 10.0}]},
        ]}
        out = sv._aligned_segments(
            lines, alignment, 10.0, 10.0, strict_all=True)
        self.assertIsNotNone(out)
        segs, total, seg_words = out
        self.assertEqual(total, 10.0)
        self.assertEqual([i for i, _d in segs], [0, 2])
        self.assertTrue(all(dur > 0.4 for _i, dur in segs))
        # Teesri line ke shabd merged segment mein 0.3s khiske.
        self.assertAlmostEqual(seg_words[2][0]["start"], 0.3, places=3)


class RegistryQuarantine(unittest.TestCase):
    def test_asset_malformed_quarantine_match_block(self):
        import asset_registry as ar
        sha = "sha256-" + "a" * 64
        st = {"assetRegistry": ["junk", {"sha": "bad"}]}
        r = ar.check(st, sha, "job1", "snap")
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["quarantined"], 2)
        self.assertEqual(st["assetRegistry"], [])
        self.assertEqual(len(st["noveltyQuarantine"]), 2)
        # Candidate ke exact sha wali malformed entry block rahegi.
        st = {"assetRegistry": [
            {"sha": sha, "channel": "HACK", "job_id": "other"}]}
        r = ar.check(st, sha, "job1", "snap")
        self.assertFalse(r["ok"])
        self.assertEqual(len(st["assetRegistry"]), 1)

    def test_media_apne_channel_malformed_quarantine(self):
        import media_novelty as mn
        fp = {"ok": True, "kind": "image", "version": mn.FP_VERSION,
              "sha256": "b" * 64, "hashes": ["0123456789abcdef"]}
        bad = {"job_id": "old1", "channel": "snap", "role": "HACK",
               "fp": {"ok": True, "kind": "image",
                      "version": mn.FP_VERSION, "sha256": "c" * 64,
                      "hashes": ["fedcba9876543210"]}}
        st = {"mediaFingerprints": [bad], "posts": [],
              "generation_jobs": []}
        r = mn.check_media(st, fp, "new1", "snap", "per_line")
        self.assertTrue(r["ok"], r)
        self.assertEqual(len(st["noveltyQuarantine"]), 1)
        # Exact sha milti malformed entry repeat chhupa nahi sakti.
        bad2 = {"job_id": "old1", "channel": "snap", "role": "HACK",
                "fp": dict(fp)}
        st = {"mediaFingerprints": [bad2], "posts": [],
              "generation_jobs": []}
        r = mn.check_media(st, fp, "new1", "snap", "per_line")
        self.assertFalse(r["ok"])

    def test_audio_apne_channel_malformed_quarantine(self):
        import audio_novelty as an
        import numpy as np

        def make_fp(seed):
            rng = np.random.default_rng(seed)
            tokens = [-1 if i % 10 == 0 else
                      [int(rng.integers(0, an.QUANT_LEVELS))
                       for _ in range(an.NUM_BANDS)]
                      for i in range(100)]
            return {"kind": "audio", "version": an.FP_VERSION,
                    "duration_sec": 25.25, "tokens": tokens}

        fp, other = make_fp(1), make_fp(2)
        entry = {"kind": "audio", "channel": "snap",
                 "job_id": "other", "role": "HACK", "fp": other}
        st = {"mediaFingerprints": [entry]}
        r = an.check_and_register(st, fp, "job1", "snap", "song_long")
        self.assertTrue(r["ok"], r)
        self.assertEqual(len(st["noveltyQuarantine"]), 1)
        # Candidate jaisi hi malformed entry duplicate block rahegi.
        entry = {"kind": "audio", "channel": "snap",
                 "job_id": "other", "role": "HACK", "fp": fp}
        st = {"mediaFingerprints": [entry]}
        r = an.check_and_register(st, fp, "job1", "snap", "song_long")
        self.assertFalse(r["ok"])
        self.assertIn("malformed", r["wajah"])


class PackageGateRegenPlan(unittest.TestCase):
    def _report(self):
        return {"status": "HOLD", "problems": ["near-duplicate photo"],
                "occurrences": [
                    {"line_id": 0, "ok": False,
                     "problems": ["near-duplicate photo"],
                     "avg_hash": 0x0123456789ABCDEF,
                     "near_dup": [{"line_id": 0, "other_line_id": 1,
                                   "distance": 3, "hash": "dhash"}]},
                    {"line_id": 1, "ok": False,
                     "problems": ["near-duplicate photo"],
                     "avg_hash": 0x0123456789ABCDEE,
                     "near_dup": [{"line_id": 1, "other_line_id": 0,
                                   "distance": 3, "hash": "dhash"}]},
                    {"line_id": 2, "ok": True, "problems": []},
                ]}

    def _manifest(self):
        return [{"line_id": i, "sha256": chr(97 + i) * 64}
                for i in range(3)]

    def test_near_dup_plan_baad_wali_line_exclusion(self):
        import generation_jobs as gj
        plan = gj._song_package_regen_plan(
            ["photo gate: near-duplicate photo",
             "derivative verify: photo report not PASS"],
            self._report(), self._manifest(), 0)
        self.assertIsNotNone(plan)
        self.assertEqual(plan["regen_line_ids"], [1])
        self.assertIn("b" * 64, plan["exclude_sha256"])
        self.assertIn("0123456789abcdef", plan["exclude_dhash"])
        self.assertIn("0123456789abcdee", plan["exclude_dhash"])
        self.assertIn("near-duplicate", plan["feedback"][1])

    def test_quota_vocal_hadd_par_plan_nahi(self):
        import generation_jobs as gj
        self.assertIsNone(gj._song_package_regen_plan(
            ["photo gate: quota"], {"status": "WAITING_FOR_FREE_QUOTA",
                                    "occurrences": []},
            self._manifest(), 0))
        self.assertIsNone(gj._song_package_regen_plan(
            ["vocal verified nahi"], self._report(),
            self._manifest(), 0))
        self.assertIsNone(gj._song_package_regen_plan(
            ["photo gate: near-duplicate photo"], self._report(),
            self._manifest(), 2))

    def test_excluded_photo_backgrounds_mein_dobara_nahi(self):
        import reel_factory as rf
        import gen_images
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            first = os.path.join(d, "first.jpg")
            side = _sidecar_photo(first, (576, 1024))
            job = {"id": "pkg1", "kind": "song", "channel": "snap",
                   "_force_regen_photo": True,
                   "_regen_line_ids": [0],
                   "_photo_exclude_sha256": [side["sha256"]]}
            self.assertTrue(rf._photo_excluded(job, first))
            calls = []

            def fake_generate(prompt, out_path, seed=42,
                              prefer_route=None, **_kw):
                calls.append(seed)
                if len(calls) == 1:
                    _sidecar_photo(out_path, (576, 1024),
                                   prompt=prompt)
                    # Pehli baar wahi excluded photo wapas aayi.
                    import shutil as _sh
                    _sh.copyfile(first, out_path)
                    _sidecar_photo(out_path, (576, 1024),
                                   prompt=prompt)
                    # copy ke baad sha first wali hi hai kyunki
                    # _sidecar_photo wahi rang/size banata hai.
                else:
                    from PIL import ImageDraw
                    im = Image.new("RGB", (576, 1024), (20, 160, 60))
                    dr = ImageDraw.Draw(im)
                    dr.rectangle([0, 0, 288, 1024], fill=(240, 220, 40))
                    im.save(out_path, quality=92)
                    with open(out_path, "rb") as _f:
                        raw = _f.read()
                    side2 = {
                        "version": 2, "route": "agnes",
                        "provider": "agnes-ai",
                        "model": "agnes-image-2.1-flash",
                        "width": 576, "height": 1024,
                        "sha256": hashlib.sha256(raw).hexdigest(),
                        "bytes": len(raw),
                        "prompt_sha256": hashlib.sha256(
                            gen_images.canonical_prompt(
                                prompt).encode()).hexdigest(),
                        "source": "generated"}
                    with open(out_path + ".json", "w") as f:
                        json.dump(side2, f)
                with open(out_path + ".route", "w") as f:
                    f.write("agnes")
                return "agnes"

            orig = gen_images.generate
            gen_images.generate = fake_generate
            try:
                imgs, _label = rf.backgrounds(
                    job, 1, d, ["dil ki baat hai"])
            finally:
                gen_images.generate = orig
            self.assertEqual(len(calls), 2)
            self.assertEqual(len(imgs), 1)
            manifest = job["photo_manifest"]
            self.assertEqual(manifest[0]["status"], "ready")
            self.assertNotEqual(manifest[0]["sha256"],
                                side["sha256"])


if __name__ == "__main__":
    unittest.main()
