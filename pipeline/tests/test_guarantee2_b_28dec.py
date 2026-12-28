"""Guarantee2-B 28 Dec: song video/photo/derivative/package jad fix.

1) Pixabay rescue photo_post + Approval proof + app teeno par zinda
2) Pixabay ek hit gire toh agli hit, gate wahi
3) Square >=512 photo route geometry par ek kasauti
4) _run_image mari key par turant agla route; square aspect pass
5) Teaser duration container chhoot ek kasauti (30.5)
6) MP3 loudnorm gire toh plain encode fallback
7) Package derivative/acceptance par re-render plan; photo regen
   acceptance wajah se nahi rukegi; vocal par ab bhi nahi
8) Vision mari route cap nahi khayegi, rescue route chalega
9) photo_post prompt mein channel pehchan
Network zero.
"""
import hashlib
import io
import json
import os
import random
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.abspath(__file__)), ".."))


def _noise_jpeg(w, h, seed=7):
    from PIL import Image
    rng = random.Random(seed)
    im = Image.new("RGB", (w, h))
    im.putdata([(rng.randrange(256), rng.randrange(256),
                 rng.randrange(256)) for _ in range(w * h)])
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=90)
    return buf.getvalue()


class PixabayRescueZinda(unittest.TestCase):
    def _result(self, route, model):
        sha = "a" * 64
        return {
            "image_route": route, "image_model": model,
            "media_sha256": "sha256-" + sha,
            "image_route_proof": {
                "version": 1, "verified": True, "source": "generated",
                "route": route, "model": model,
                "source_sha256": sha, "prompt_sha256": sha,
                "final_sha256": sha, "caption_lines_sha256": sha,
                "source_bytes": 1000, "source_width": 576,
                "source_height": 1024, "final_bytes": 2000,
                "media_bytes": 2000, "final_width": 1080,
                "final_height": 1350, "caption_line_count": 0,
                "seed": 1, "created_at": "2026-12-28T00:00:00Z"},
            "media_bytes": 2000}

    def test_pixabay_proof_pass_zhipu_fail(self):
        import supabase_sync as ss
        self.assertTrue(ss._photo_route_proof_ok(
            self._result("pixabay", "pixabay-photo")))
        self.assertFalse(ss._photo_route_proof_ok(
            self._result("zhipu", "glm-image")))
        self.assertFalse(ss._photo_route_proof_ok(
            self._result("pollinations", "draft")))

    def test_app_route_list_pixabay(self):
        root = os.path.join(os.path.dirname(
            os.path.abspath(__file__)), "..", "..")
        with open(os.path.join(root, "app.js"),
                  encoding="utf-8") as f:
            src = f.read()
        self.assertIn('["cloudflare","agnes","pixabay"]', src)
        self.assertNotIn('["cloudflare","agnes","zhipu"]', src)

    def test_pixabay_pehli_hit_gire_dusri_chale(self):
        import gen_images
        good = _noise_jpeg(576, 1024)
        hits = {"hits": [
            {"largeImageURL": "https://cdn.example.com/a.jpg",
             "imageWidth": 576, "imageHeight": 1024},
            {"largeImageURL": "https://cdn.example.com/b.jpg",
             "imageWidth": 576, "imageHeight": 1024}]}
        calls = []

        def fake_urlopen(url, data=None, headers=None, timeout=180,
                         max_bytes=0):
            calls.append(url)
            if "pixabay.com/api" in url:
                return json.dumps(hits).encode()
            if url.endswith("a.jpg"):
                raise OSError("download fail")
            return good

        with patch.dict(os.environ, {"PIXABAY_API_KEY": "test-key"}), \
                patch.object(gen_images, "_urlopen", fake_urlopen):
            img = gen_images.pixabay(
                gen_images.scene_prompt("man at river steps"),
                seed=0)
        self.assertEqual(img, good)
        self.assertEqual(len(calls), 3)

    def test_pixabay_saari_hit_gire_fail(self):
        import gen_images
        hits = {"hits": [
            {"largeImageURL": "https://cdn.example.com/a.jpg",
             "imageWidth": 576, "imageHeight": 1024}]}

        def fake_urlopen(url, data=None, headers=None, timeout=180,
                         max_bytes=0):
            if "pixabay.com/api" in url:
                return json.dumps(hits).encode()
            raise OSError("download fail")

        with patch.dict(os.environ, {"PIXABAY_API_KEY": "test-key"}), \
                patch.object(gen_images, "_urlopen", fake_urlopen):
            with self.assertRaises(RuntimeError):
                gen_images.pixabay(
                    gen_images.scene_prompt("man at river steps"),
                    seed=0)


class SquareEkKasauti(unittest.TestCase):
    def test_square512_pass_chhota_landscape_fail(self):
        import gen_images
        self.assertEqual(
            gen_images._check_geometry_or_square(
                _noise_jpeg(1024, 1024, 1), 576, 1024),
            (1024, 1024))
        with self.assertRaises(ValueError):
            gen_images._check_geometry_or_square(
                _noise_jpeg(256, 256, 2), 576, 1024)
        with self.assertRaises(ValueError):
            gen_images._check_geometry_or_square(
                _noise_jpeg(1024, 576, 3), 576, 1024)


class RunImageRouteSwitch(unittest.TestCase):
    def test_mari_key_turant_agla_route_square_pass(self):
        import gen_images
        import generation_jobs as gj
        calls = {"cloudflare": 0, "agnes": 0}

        def cf(prompt, w=576, h=1024, seed=42):
            calls["cloudflare"] += 1
            raise RuntimeError("cloudflare failed: http 403")

        def ag(prompt, w=736, h=1312, seed=42):
            calls["agnes"] += 1
            return _noise_jpeg(1024, 1024, 5)
        ag._provenance_model = "agnes-image-2.5-flash"
        env = {"CLOUDFLARE_ACCOUNT_ID": "acc",
               "CLOUDFLARE_API_TOKEN": "tok",
               "AGNES_API_KEY": "key",
               "PHOTO_RETRY_SLEEP_SECONDS": "0"}
        with tempfile.TemporaryDirectory() as d, \
                patch.object(gen_images, "ROUTES",
                             [("cloudflare", cf), ("agnes", ag)]):
            out = gj._run_image(
                {"id": "t1", "image_prompt": "man at river"},
                d, env)
        self.assertEqual(out.get("generation_status"), "done", out)
        self.assertEqual(out.get("image_route"), "agnes")
        self.assertEqual(calls, {"cloudflare": 1, "agnes": 1})


class TeaserDurationEkKasauti(unittest.TestCase):
    def _accept(self, dur):
        import song_media_acceptance as sma
        probe = {"ok": True, "problems": [], "width": 1080,
                 "height": 1920, "duration": dur, "bytes": 50000,
                 "video_streams": 1, "audio_streams": 1,
                 "max_volume_db": -3.0}
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "t.mp4")
            with open(p, "wb") as f:
                f.write(b"x" * 2000)
            with patch.object(sma, "probe_media",
                              return_value=probe), \
                    patch.object(sma, "_average_luma",
                                 return_value=80.0):
                return sma.accept_song_teaser(p)

    def test_container_30_4_pass_30_6_fail(self):
        self.assertTrue(self._accept(30.4)["ok"])
        self.assertFalse(self._accept(30.6)["ok"])


class Mp3Fallback(unittest.TestCase):
    def test_loudnorm_gire_plain_mp3_bane(self):
        import generation_jobs as gj
        if not _ffmpeg():
            self.skipTest("ffmpeg nahi")
        with tempfile.TemporaryDirectory() as d:
            wav = os.path.join(d, "a.wav")
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                 "-i", "sine=frequency=440:duration=6", wav],
                check=True, timeout=60)
            real_run = subprocess.run
            state = {"loudnorm_tried": 0}

            def flaky(cmd, **kw):
                if any("loudnorm" in str(c) for c in cmd):
                    state["loudnorm_tried"] += 1
                    raise subprocess.CalledProcessError(1, cmd)
                return real_run(cmd, **kw)

            with patch.object(subprocess, "run", flaky):
                out = gj._make_mp3_derivative(wav, d, "job1")
            self.assertNotIn("error", out, out)
            self.assertIs(out["loudnorm_applied"], False)
            self.assertTrue(os.path.getsize(out["file"]) > 0)

    def test_saara_encode_gire_error(self):
        import generation_jobs as gj
        with tempfile.TemporaryDirectory() as d:
            wav = os.path.join(d, "a.wav")
            with open(wav, "wb") as f:
                f.write(b"not audio" * 100)
            out = gj._make_mp3_derivative(wav, d, "job2")
            self.assertIn("error", out)


def _ffmpeg():
    from shutil import which
    return bool(which("ffmpeg") and which("ffprobe"))


class PackageLoopPlan(unittest.TestCase):
    def test_derivative_rerender_vocal_nahi_hadd(self):
        import generation_jobs as gj
        self.assertIsNotNone(gj._song_package_rerender_plan(
            ["derivative verify: teaser loudness out of range"], 0))
        self.assertIsNotNone(gj._song_package_rerender_plan(
            ["acceptance long: black video (avg luma 16.0)"], 0))
        self.assertIsNone(gj._song_package_rerender_plan(
            ["derivative verify: vocal evidence missing"], 0))
        self.assertIsNone(gj._song_package_rerender_plan(
            ["derivative verify: mp3 sha256 mismatch"], 0))
        self.assertIsNone(gj._song_package_rerender_plan(
            ["derivative verify: teaser loudness out of range"], 1))

    def test_photo_regen_acceptance_wajah_se_nahi_rukegi(self):
        import generation_jobs as gj
        report = {"status": "FAIL", "occurrences": [
            {"line_id": 1, "problems": ["near-duplicate photo"],
             "near_dup": [{"other_line_id": 0}], "avg_hash": 123}]}
        manifest = [{"line_id": 0, "sha256": "a" * 64},
                    {"line_id": 1, "sha256": "b" * 64}]
        plan = gj._song_package_regen_plan(
            ["photo gate: near-duplicate",
             "acceptance teaser: black video (avg luma 16.0)"],
            report, manifest, 0)
        self.assertIsNotNone(plan)
        self.assertEqual(plan["regen_line_ids"], [1])
        # Vocal wajah par ab bhi plan nahi (quota band).
        self.assertIsNone(gj._song_package_regen_plan(
            ["derivative verify: vocal evidence missing"],
            report, manifest, 0))


class VisionRescueCap(unittest.TestCase):
    def test_mari_route_cap_na_khaye_rescue_chale(self):
        import reel_factory as rf
        from PIL import Image
        pass_verdict = {
            "subject_match": True, "photorealistic": True,
            "detail_ok": True, "natural_appearance": True,
            "anatomy_ok": True, "text_free": True,
            "face_status": "uncropped", "reason": "ok"}
        calls = []

        def dead(name):
            def fn(img_b64, line, kind, env, opener, model=None):
                calls.append(name)
                return None, f"{name}: HTTP 404 model mara"
            return fn

        def alive(img_b64, line, kind, env, opener, model=None):
            calls.append("nvidia-glm")
            return dict(pass_verdict), ""

        # nvidia fn dono model par alag vyavhaar: pehla mara,
        # dusra (glm) zinda.
        def nvidia(img_b64, line, kind, env, opener, model=None):
            if model == "m-glm":
                return alive(img_b64, line, kind, env, opener)
            calls.append("nvidia")
            return None, "nvidia: HTTP 404 model mara"

        active = ["gemini", "zhipu-vision", "gemini-lite",
                  "nvidia", "nvidia-glm"]
        img = Image.new("RGB", (64, 64), (120, 80, 40))
        with patch.object(rf, "active_vision_routes",
                          return_value=active), \
                patch.object(rf, "gemini_review_models",
                             return_value=["g1", "g2"]), \
                patch.object(rf, "nvidia_review_models",
                             return_value=["m1", "m-glm", "m3"]), \
                patch.object(rf, "_gemini_review_one",
                             dead("gemini")), \
                patch.object(rf, "_zhipu_review_one",
                             dead("zhipu-vision")), \
                patch.object(rf, "_nvidia_review_one", nvidia):
            review, wajah = rf._vision_review_one_detailed(
                img, "dil ki baat", "song", {}, None,
                dead_routes=set(), hard_dead_routes=set())
        self.assertIsNotNone(review, wajah)
        self.assertEqual(review["route"], "nvidia-glm")


class PhotoPostChannelPehchan(unittest.TestCase):
    def test_channel_suffix_prompt_mein(self):
        import generation_jobs as gj
        captured = {}

        def fake_run_image(item, out_dir, env):
            captured["prompt"] = item.get("image_prompt") or ""
            return {"generation_status": "blocked",
                    "generation_error": "test rok"}

        with tempfile.TemporaryDirectory() as d, \
                patch.object(gj, "_run_image", fake_run_image):
            gj._run_photo_post(
                {"id": "p1", "channel": "ramtech",
                 "image_prompt": "a man smiling"},
                d, {})
        self.assertIn("chhote business",
                      captured["prompt"])


if __name__ == "__main__":
    unittest.main()
