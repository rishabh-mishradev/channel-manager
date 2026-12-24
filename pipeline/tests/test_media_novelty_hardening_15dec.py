"""Hardening tests for media_novelty.py (15 Dec).
Offline, deterministic, no network, no real ffmpeg (injected runner).
Run: python3 pipeline/tests/test_media_novelty_hardening_15dec.py
"""
import io
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from PIL import Image, ImageDraw, ImageOps, ImageFilter
import media_novelty as mn


def _textured_image(size=(400, 400), seed=1):
    """Deterministic textured image with shapes + blur."""
    img = Image.new("RGB", size, (seed * 20 % 255, 60, 90))
    d = ImageDraw.Draw(img)
    for i in range(20):
        x = (i * 37 + seed * 53) % size[0]
        y = (i * 61 + seed * 29) % size[1]
        d.ellipse([x, y, x + 40 + i * 3, y + 55],
                  fill=(200 - i * 9, 80 + i * 7, 40))
        d.rectangle([x // 2, y // 2, x // 2 + 30, y // 2 + 90],
                    fill=(30, 180 - i * 6, 150))
    # blur for stable hashes
    img = img.filter(ImageFilter.GaussianBlur(1.5))
    return img


def _save(img, path):
    img.save(path)
    return path


class TestMediaNoveltyHardening(unittest.TestCase):

    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.base = _textured_image(seed=1)
        self.base_path = _save(self.base, os.path.join(self.td.name, "base.png"))

    def _fp_image(self, img, sha=""):
        return mn.fingerprint_image_pil(img, sha)

    # --- transform variants ---
    def test_mirror_flip_invert_rot180_blocked(self):
        st = {}
        fp1 = mn.fingerprint_image_path(self.base_path)
        self.assertTrue(mn.check_and_register(st, fp1, "job1", "snap", "per_line").get("ok"))
        transforms = [
            ("mirror", self.base.transpose(Image.FLIP_LEFT_RIGHT)),
            ("flip", self.base.transpose(Image.FLIP_TOP_BOTTOM)),
            ("invert", ImageOps.invert(self.base.convert("RGB"))),
            ("rot180", self.base.transpose(Image.ROTATE_180)),
        ]
        for name, img in transforms:
            p = os.path.join(self.td.name, f"{name}.png")
            _save(img, p)
            fp = mn.fingerprint_image_path(p)
            r = mn.check_and_register(st, fp, "job2", "editing", "per_line")
            self.assertFalse(r.get("ok"), f"{name} should be blocked")
            self.assertEqual(r.get("status"), "blocked", f"{name} status")

    def test_old_entry_3_hashes_mirror_blocked(self):
        # Simulate old registry entry with only 3 plain hashes
        img = self.base
        old_fp = {
            "ok": True, "kind": "image", "version": mn.FP_VERSION,
            "width": img.width, "height": img.height, "sha256": "",
            "hashes": [mn._dhash(img),
                        mn._dhash(img.crop((img.width//10, img.height//10,
                                            9*img.width//10, 9*img.height//10))),
                        mn._dhash(img.crop((img.width//5, img.height//5,
                                            4*img.width//5, 4*img.height//5)))],
            "solid": False,
        }
        st = {"mediaFingerprints": [{"job_id": "old1", "channel": "snap",
                                      "role": "per_line", "fp": old_fp}]}
        # mirror of same image
        mirror = self.base.transpose(Image.FLIP_LEFT_RIGHT)
        p = os.path.join(self.td.name, "mirror_old.png")
        _save(mirror, p)
        fp = mn.fingerprint_image_path(p)
        r = mn.check_and_register(st, fp, "job2", "editing", "per_line")
        self.assertFalse(r.get("ok"), "old entry mirror should be blocked")

    # --- EXIF orientation ---
    def test_exif_rotation_matches_upright(self):
        # Create a JPEG with EXIF orientation 6 (rotate 90 CW)
        upright = self.base
        rotated = upright.rotate(-90, expand=True)  # simulate stored rotated
        exif = Image.Exif()
        exif[274] = 6
        buf = io.BytesIO()
        rotated.save(buf, format="JPEG", exif=exif)
        data = buf.getvalue()
        fp_rotated = mn.fingerprint_image_bytes(data)
        self.assertTrue(fp_rotated.get("ok"))
        # Upright fingerprint
        fp_upright = mn.fingerprint_image_pil(upright)
        # They should be very close (distance <= 10)
        d = mn._dist_variant(fp_rotated["hashes"], fp_upright["hashes"])
        self.assertLessEqual(d, mn.IMAGE_DUP_DIST, f"EXIF rotated should match upright, dist={d}")

    def test_exif_transpose_fail_closed(self):
        # Force ImageOps.exif_transpose to raise
        with patch.object(mn.ImageOps, "exif_transpose", side_effect=Exception("boom")):
            fp = mn.fingerprint_image_pil(self.base)
            self.assertFalse(fp.get("ok"))

    # --- solid thumbnails ---
    def test_solid_thumbnail_same_color_blocked_without_sha(self):
        solid = Image.new("RGB", (100, 100), (128, 128, 128))
        p1 = os.path.join(self.td.name, "solid1.png")
        p2 = os.path.join(self.td.name, "solid2.png")
        _save(solid, p1)
        _save(solid.copy(), p2)
        st = {}
        fp1 = mn.fingerprint_image_path(p1)  # sha256 will be set
        # Force sha empty to simulate caller without sha
        fp1["sha256"] = ""
        self.assertTrue(mn.check_and_register(st, fp1, "job1", "snap", "thumbnail").get("ok"))
        fp2 = mn.fingerprint_image_path(p2)
        fp2["sha256"] = ""
        r = mn.check_and_register(st, fp2, "job2", "editing", "thumbnail")
        self.assertFalse(r.get("ok"), "same solid color should be blocked")
        self.assertEqual(r.get("status"), "blocked")

    def test_solid_thumbnail_different_color_allowed(self):
        solid1 = Image.new("RGB", (100, 100), (128, 128, 128))
        solid2 = Image.new("RGB", (100, 100), (200, 50, 50))
        p1 = os.path.join(self.td.name, "solid_red.png")
        p2 = os.path.join(self.td.name, "solid_blue.png")
        _save(solid1, p1)
        _save(solid2, p2)
        st = {}
        fp1 = mn.fingerprint_image_path(p1)
        fp1["sha256"] = ""
        self.assertTrue(mn.check_and_register(st, fp1, "job1", "snap", "thumbnail").get("ok"))
        fp2 = mn.fingerprint_image_path(p2)
        fp2["sha256"] = ""
        r = mn.check_and_register(st, fp2, "job2", "editing", "thumbnail")
        self.assertTrue(r.get("ok"), "different solid colors should be allowed")

    # --- legacy solid entries without solid_color ---
    def test_legacy_solid_without_color_review(self):
        # Old registry entry: solid=True but no solid_color
        old_fp = {
            "ok": True, "kind": "image", "version": mn.FP_VERSION,
            "width": 100, "height": 100, "sha256": "",
            "hashes": ["0" * 16], "solid": True,
        }
        st = {"mediaFingerprints": [{"job_id": "old", "channel": "snap",
                                      "role": "thumbnail", "fp": old_fp}]}
        # New solid thumbnail with color
        new_solid = Image.new("RGB", (100, 100), (10, 20, 30))
        p = os.path.join(self.td.name, "new_solid.png")
        _save(new_solid, p)
        fp = mn.fingerprint_image_path(p)
        fp["sha256"] = ""
        r = mn.check_and_register(st, fp, "job2", "editing", "thumbnail")
        self.assertEqual(r.get("status"), "WAITING_FOR_MEDIA_REVIEW", r)
        self.assertFalse(r.get("ok"))

    def test_legacy_solid_without_color_vs_nonsolid_ok(self):
        # Old solid without color, new non-solid image -> should be ok (no review)
        old_fp = {
            "ok": True, "kind": "image", "version": mn.FP_VERSION,
            "width": 100, "height": 100, "sha256": "",
            "hashes": ["0" * 16], "solid": True,
        }
        st = {"mediaFingerprints": [{"job_id": "old", "channel": "snap",
                                      "role": "thumbnail", "fp": old_fp}]}
        # New non-solid textured image
        new_img = _textured_image(seed=5)
        p = os.path.join(self.td.name, "new_nonsolid.png")
        _save(new_img, p)
        fp = mn.fingerprint_image_path(p)
        r = mn.check_and_register(st, fp, "job2", "editing", "thumbnail")
        self.assertTrue(r.get("ok"), r)

    # --- cross-kind review band ---
    def test_cross_kind_review_band(self):
        # Crafted hashes: distance pakka 12 (review band 11..16) — koi
        # skip nahi, asal assert. Image register, phir video-kind check.
        st = {}
        fp_img = {"ok": True, "kind": "image", "version": mn.FP_VERSION,
                  "width": 100, "height": 100, "sha256": "a" * 64,
                  "hashes": ["0" * 16], "solid": False}
        self.assertTrue(mn.check_and_register(
            st, fp_img, "job1", "snap", "per_line").get("ok"))

        def vid_fp(dist_bits, sha_char):
            return {"ok": True, "kind": "video", "version": mn.FP_VERSION,
                    "duration": 5.0, "sha256": sha_char * 64,
                    "hashes": ["%016x" % ((1 << dist_bits) - 1)],
                    "solid": False}

        # distance 12 -> review (pehle cross-kind par ye ok nikal jata tha)
        fp12 = vid_fp(12, "b")
        self.assertEqual(mn._dist_variant(fp_img["hashes"], fp12["hashes"]), 12)
        r = mn.check_media(st, fp12, "job2", "editing", "per_line")
        self.assertFalse(r.get("ok"), r)
        self.assertEqual(r.get("status"), "WAITING_FOR_MEDIA_REVIEW", r)
        # distance 5 -> blocked; distance 20 -> ok
        r = mn.check_media(st, vid_fp(5, "c"), "job2", "editing", "per_line")
        self.assertEqual(r.get("status"), "blocked", r)
        r = mn.check_media(st, vid_fp(20, "d"), "job2", "editing", "per_line")
        self.assertTrue(r.get("ok"), r)

    # --- registry aliasing ---
    def test_registry_deepcopy(self):
        st = {}
        fp = mn.fingerprint_image_path(self.base_path)
        self.assertTrue(mn.check_and_register(st, fp, "job1", "snap", "per_line").get("ok"))
        # Mutate original fp
        fp["hashes"][0] = "0" * 16
        # Registry entry should be unchanged
        entry = st["mediaFingerprints"][0]["fp"]
        self.assertNotEqual(entry["hashes"][0], "0" * 16, "registry should be deep-copied")

    # --- shadow idempotent (corrected scenario) ---
    def test_shadow_idempotent(self):
        st = {}
        fp = mn.fingerprint_image_path(self.base_path)
        env = {"MEDIA_NOVELTY_SHADOW": "1"}
        # Register base fp as job1 first (ok)
        self.assertTrue(mn.check_and_register(st, fp, "job1", "snap", "per_line").get("ok"))
        # Now try to register SAME fp as job2 (different job, blocked as repeat) in shadow mode 3 times
        r1 = mn.check_and_register(st, fp, "job2", "snap", "per_line", env=env)
        r2 = mn.check_and_register(st, fp, "job2", "snap", "per_line", env=env)
        r3 = mn.check_and_register(st, fp, "job2", "snap", "per_line", env=env)
        self.assertTrue(r1.get("shadow"))
        self.assertTrue(r2.get("shadow"))
        self.assertTrue(r3.get("shadow"))
        # Only one shadow entry should exist for job2+role+sha
        shadow_entries = [e for e in st["mediaFingerprints"]
                          if e["job_id"] == "job2" and e["role"] == "per_line"]
        self.assertEqual(len(shadow_entries), 1, "shadow should be idempotent")

    # --- strict _valid_fp ---
    def test_valid_fp_strict_types(self):
        good = {"ok": True, "kind": "image", "version": mn.FP_VERSION,
                "width": 100, "height": 100, "sha256": "",
                "hashes": ["0" * 16], "solid": False}
        self.assertTrue(mn._valid_fp(good))
        # solid as string
        bad = dict(good, solid="false")
        self.assertFalse(mn._valid_fp(bad))
        # width as float
        bad = dict(good, width=100.0)
        self.assertFalse(mn._valid_fp(bad))
        # width as bool (subclass of int)
        bad = dict(good, width=True)
        self.assertFalse(mn._valid_fp(bad))
        # height as bool
        bad = dict(good, height=False)
        self.assertFalse(mn._valid_fp(bad))
        # duration bool
        bad = dict(good, kind="video", duration=True)
        self.assertFalse(mn._valid_fp(bad))
        # duration negative
        bad = dict(good, kind="video", duration=-1.0)
        self.assertFalse(mn._valid_fp(bad))
        # hash not hex
        bad = dict(good, hashes=["zz" * 8])
        self.assertFalse(mn._valid_fp(bad))
        # solid without solid_color is allowed (legacy)
        legacy_solid = dict(good, solid=True)
        self.assertTrue(mn._valid_fp(legacy_solid))
        # solid with invalid solid_color
        bad = dict(good, solid=True, solid_color="#12345")
        self.assertFalse(mn._valid_fp(bad))
        # solid with valid solid_color ok
        good_solid = dict(good, solid=True, solid_color="#808080")
        self.assertTrue(mn._valid_fp(good_solid))

    # --- video fractions ---
    def test_video_invalid_fractions_runner_not_called(self):
        calls = []
        def runner(cmd):
            calls.append(cmd)
            return b""
        # empty tuple
        r = mn.fingerprint_video_path(self.base_path, runner=runner, fractions=())
        self.assertFalse(r.get("ok"))
        self.assertEqual(calls, [], "runner should not be called for invalid fractions")
        # out of range
        r = mn.fingerprint_video_path(self.base_path, runner=runner, fractions=(1.5,))
        self.assertFalse(r.get("ok"))
        self.assertEqual(calls, [])
        # NaN
        r = mn.fingerprint_video_path(self.base_path, runner=runner, fractions=(float('nan'),))
        self.assertFalse(r.get("ok"))
        self.assertEqual(calls, [])
        # duplicate
        r = mn.fingerprint_video_path(self.base_path, runner=runner, fractions=(0.1, 0.1))
        self.assertFalse(r.get("ok"))
        self.assertEqual(calls, [])
        # non-numeric
        r = mn.fingerprint_video_path(self.base_path, runner=runner, fractions=("0.1",))
        self.assertFalse(r.get("ok"))
        self.assertEqual(calls, [])

    def test_video_solid_via_runner(self):
        # Create a solid video by having runner write solid PNG frames
        solid_color = (128, 128, 128)
        def runner(cmd):
            # ffprobe returns duration
            if cmd[0] == "ffprobe":
                return b"10.0\n"
            # ffmpeg writes a solid frame to cmd[-1]
            frame_path = cmd[-1]
            img = Image.new("RGB", (100, 100), solid_color)
            img.save(frame_path)
            return b""
        # Need a real file path (any existing file works)
        dummy = os.path.join(self.td.name, "dummy.mp4")
        with open(dummy, "wb") as f:
            f.write(b"dummy")
        fp = mn.fingerprint_video_path(dummy, runner=runner)
        self.assertTrue(fp.get("ok"))
        self.assertTrue(fp.get("solid"), "video should be marked solid")
        self.assertEqual(fp.get("solid_color"), "#808080")

    # --- animated image rejection ---
    def test_animated_gif_blocked(self):
        # Create a multi-frame GIF
        frames = [Image.new("RGB", (10, 10), (i*20, 0, 0)) for i in range(3)]
        buf = io.BytesIO()
        frames[0].save(buf, format="GIF", save_all=True, append_images=frames[1:], duration=100, loop=0)
        data = buf.getvalue()
        fp = mn.fingerprint_image_bytes(data)
        self.assertFalse(fp.get("ok"))
        self.assertIn("animated", fp.get("wajah", "").lower())

    def test_single_frame_gif_ok(self):
        img = Image.new("RGB", (10, 10), (10, 20, 30))
        buf = io.BytesIO()
        img.save(buf, format="GIF")
        fp = mn.fingerprint_image_bytes(buf.getvalue())
        self.assertTrue(fp.get("ok"))

    # --- regression tests ---
    def test_same_image_blocked_cross_channel(self):
        st = {}
        fp = mn.fingerprint_image_path(self.base_path)
        self.assertTrue(mn.check_and_register(st, fp, "job1", "snap", "per_line").get("ok"))
        r = mn.check_and_register(st, fp, "job2", "ramtech", "per_line")
        self.assertFalse(r.get("ok"))
        self.assertEqual(r.get("status"), "blocked")

    def test_resize_reencode_still_blocked(self):
        st = {}
        fp1 = mn.fingerprint_image_path(self.base_path)
        self.assertTrue(mn.check_and_register(st, fp1, "job1", "snap", "per_line").get("ok"))
        # resize and save as JPEG
        small = self.base.resize((200, 200))
        p2 = os.path.join(self.td.name, "small.jpg")
        small.save(p2, quality=80)
        fp2 = mn.fingerprint_image_path(p2)
        r = mn.check_and_register(st, fp2, "job2", "editing", "per_line")
        self.assertFalse(r.get("ok"))

    def test_different_image_ok(self):
        st = {}
        fp1 = mn.fingerprint_image_path(self.base_path)
        self.assertTrue(mn.check_and_register(st, fp1, "job1", "snap", "per_line").get("ok"))
        other = _textured_image(seed=99)
        p2 = os.path.join(self.td.name, "other.png")
        _save(other, p2)
        fp2 = mn.fingerprint_image_path(p2)
        r = mn.check_and_register(st, fp2, "job2", "editing", "per_line")
        self.assertTrue(r.get("ok"))

    def test_same_job_thumbnail_ok(self):
        st = {}
        fp = mn.fingerprint_image_path(self.base_path)
        self.assertTrue(mn.check_and_register(st, fp, "job1", "snap", "per_line").get("ok"))
        # same job thumbnail should be allowed
        r = mn.check_and_register(st, fp, "job1", "snap", "thumbnail")
        self.assertTrue(r.get("ok"))

    def test_audio_entry_coexists(self):
        # Insert a fake audio entry (valid structure) and ensure media gate still works
        audio_entry = {
            "job_id": "song1", "channel": "snap", "role": "song_master",
            "kind": "audio",
            "fp": {"kind": "audio", "version": "an-v1", "tokens": [1, 2, 3]}
        }
        st = {"mediaFingerprints": [audio_entry]}
        fp = mn.fingerprint_image_path(self.base_path)
        r = mn.check_and_register(st, fp, "job2", "snap", "per_line")
        self.assertTrue(r.get("ok"), "audio entry should not poison media gate")

    def test_malformed_registry_fail_closed(self):
        st = {"mediaFingerprints": "notalist"}
        fp = mn.fingerprint_image_path(self.base_path)
        r = mn.check_and_register(st, fp, "job1", "snap", "per_line")
        self.assertFalse(r.get("ok"))

    def test_corrupt_image_blocked(self):
        p = os.path.join(self.td.name, "corrupt.png")
        with open(p, "wb") as f:
            f.write(b"notanimage")
        fp = mn.fingerprint_image_path(p)
        self.assertFalse(fp.get("ok"))


if __name__ == "__main__":
    unittest.main()
