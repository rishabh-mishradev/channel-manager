"""Run #89 teen jad regression (28 Dec): photo dHash, Kaggle
queue budget, mare model http/summary. Network zero."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

class PhotoGate(unittest.TestCase):
    def _img(self, path, top, bottom, seed):
        from PIL import Image
        import random
        rng = random.Random(seed)
        im = Image.new("RGB", (576, 1024))
        px = im.load()
        for y in range(1024):
            base = top if y < 512 else bottom
            for x in range(0, 576, 8):
                v = max(0, min(255, base + rng.randint(-70, 70) + (120 if (x//32+y//32+seed)%2 else -60)
                               + (60 if (x // 64 + seed) % 3 == 0 else 0) + ((x-288)//3 if seed>=7 else (288-x)//3)))
                for dx in range(8):
                    px[x + dx, y] = (v, v // 2, 255 - v)
        im.save(path, quality=90)
    def test_alag_scene_pass_dup_hold(self):
        import song_photo_gate as spg
        # route/prompt checks alag hain; yahan sirf dup kasauti
        with tempfile.TemporaryDirectory() as d:
            a, b, c = [os.path.join(d, n) for n in "abc.jpg".split()] if False else \
                [os.path.join(d, x) for x in ("a.jpg", "b.jpg", "c.jpg")]
            self._img(a, 220, 40, 1); self._img(b, 215, 45, 7)
            from PIL import Image, ImageEnhance
            ImageEnhance.Brightness(Image.open(a)).enhance(1.05).save(c, quality=92)
            ha, hb, hc = (spg._dhash_file(p) for p in (a, b, c))
            self.assertIsNotNone(ha)
            self.assertGreater(spg._hamming(ha, hb),
                               spg.NEAR_DUPLICATE_HAMMING_THRESHOLD)
            self.assertLessEqual(spg._hamming(ha, hc),
                                 spg.NEAR_DUPLICATE_HAMMING_THRESHOLD)
    def test_solid_near_dup_nahi(self):
        import song_photo_gate as spg
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "r.jpg")
            Image.new("RGB", (576, 1024), (200, 30, 30)).save(p)
            self.assertIsNone(spg._dhash_file(p))

class KaggleQueue(unittest.TestCase):
    def setUp(self):
        import kaggle_api as ka; ka._reset_queue_dead()
    def tearDown(self):
        import kaggle_api as ka; ka._reset_queue_dead()
    def _run(self, statuses, env_extra=None):
        import kaggle_api as ka
        from unittest import mock
        sleeps = []
        seq = iter(statuses)
        env = {"KAGGLE_USERNAME": "u", "KAGGLE_KEY": "k"}
        env.update(env_extra or {})
        with mock.patch.object(ka, "push_kernel", return_value={}) as push, \
             mock.patch.object(ka, "push_version", return_value=9), \
             mock.patch.object(ka, "kernel_status_detail",
                               side_effect=lambda *a, **k: {
                                   "status": next(seq, statuses[-1]),
                                   "detail": ""}):
            out = ka.run_song_job(
                {"id": "t", "lyrics": "x"}, tempfile.mkdtemp(),
                env=env, sleep=sleeps.append,
                poll_seconds=60, max_seconds=2100)
        return out, sleeps, push.call_count
    def test_queued_600_par_fallback(self):
        out, sleeps, _ = self._run(["queued"])
        self.assertEqual(out["existing_state"], "queued_timeout")
        self.assertLessEqual(sum(sleeps), 600)
        self.assertIn("poll budget", out["error"])
    def test_queue_dead_dusra_push_nahi(self):
        self._run(["queued"])
        out, sleeps, pushes = self._run(["queued"])
        self.assertEqual(pushes, 0)
        self.assertTrue(out.get("queue_dead_cached"))
    def test_running_poora_budget(self):
        out, sleeps, _ = self._run(["queued", "running"],
                                   {"KAGGLE_QUEUE_MAX_SECONDS": "120"})
        self.assertEqual(out["existing_state"], "running_timeout")
        self.assertIn("max_seconds=2100", out["error"])
        self.assertGreater(sum(sleeps), 600)
    def test_queue_env_galat_saaf_error(self):
        out, _, pushes = self._run(["queued"],
                                   {"KAGGLE_QUEUE_MAX_SECONDS": "abc"})
        self.assertEqual(pushes, 0)
        self.assertIn("KAGGLE_QUEUE_MAX_SECONDS", out["error"])

class DeadModels(unittest.TestCase):
    def test_http_string_int_banta(self):
        import model_health as mh
        http, _ = mh._wajah_from_probe_log(
            "x http=403 status=dead wajah=forbidden")
        self.assertEqual(http, 403); self.assertIsInstance(http, int)
    def test_mara_nvidia_rescue_mein_nahi(self):
        import vision_models as vm
        rows = [
            {"provider": "gemini", "model": vm.gemini_review_models({})[0],
             "status": "alive", "http": 200},
            {"provider": "nvidia", "model": vm.nvidia_review_models({})[0],
             "status": "ok"},
            {"provider": "nvidia", "model": vm.nvidia_review_models({})[0],
             "status": "dead", "http": "403"},
        ]
        active = vm.active_vision_routes(env={}, preflight_results=rows)
        self.assertFalse(any("nvidia" in r for r in active), active)
        self.assertTrue(vm.model_dead(
            "nvidia", vm.nvidia_review_models({})[0], rows))
    def test_summary_dead_dikhe(self):
        import model_preflight as pf
        import vision_models as vm
        line = pf._route_plan_line([
            {"provider": "gemini", "model": "g", "status": "alive"},
            {"provider": "nvidia", "model": "n1", "status": "dead",
             "http": "403"},
            {"provider": "zhipu", "model": vm.ZHIPU_VISION_MODEL,
             "status": "missing"}])
        self.assertIn("nvidia:n1:403", line)
        self.assertIn("zhipu:" + vm.ZHIPU_VISION_MODEL, line)
    def test_agnes_lane_list_wapsi_par_khule(self):
        import vision_models as vm
        self.assertTrue(vm.lane_band("agnes", "agnes-video-retired", []))
        self.assertFalse(vm.lane_band(
            "agnes", "agnes-video-retired",
            [{"provider": "agnes", "model": "agnes-video-retired",
              "status": "ok"}]))

if __name__ == "__main__":
    unittest.main()
