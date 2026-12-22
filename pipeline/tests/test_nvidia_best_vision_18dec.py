"""18 Dec 2026: NVIDIA best vision model pehle (Rishabh aadesh).

Catalogue exact ID: Step-5 Preview ~600B sabse bada, phir
GLM-5.3-Flash 320B, phir Nemotron 3.5 Super VL backup.
Ek mare toh dusra zinda rahe -- preflight + chain dono mein.
Mock test, live call bilkul nahi."""
import io
import json
import os
import sys
import unittest
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import model_preflight
import vision_models as vm

BEST = ("stepfun-ai/step-5-preview",
        "z-ai/glm-5.3-flash",
        "nvidia/nemotron-3.5-super-vl-120b-a12b")
VERDICT = {"choices": [{"message": {"content": json.dumps({
    "subject_match": True, "photorealistic": True,
    "detail_ok": True, "natural_appearance": True,
    "anatomy_ok": True, "text_free": True,
    "face_status": "uncropped", "reason": "ok"})}}]}


class NvidiaBestVisionTests(unittest.TestCase):
    def setUp(self):
        model_preflight.reset_live_call_budget()

    def test_best_first_order_exact_ids(self):
        self.assertEqual(vm.NVIDIA_VISION_MODELS_DEFAULT, BEST)
        self.assertEqual(vm.nvidia_review_models({}), BEST)
        names = vm.vision_chain_names({})
        self.assertEqual(names[3:6], list(BEST))

    def test_active_routes_three_nvidia_in_order(self):
        routes = vm.active_vision_routes({})
        self.assertEqual(
            routes[3:6],
            ["nvidia", "nvidia-glm", "nvidia-nemotron"])

    def test_alive_glm_returns_glm_route_not_stepfun(self):
        routes = vm.active_vision_routes(
            {}, preflight_results=[{
                "provider": "nvidia", "model": BEST[1],
                "status": "alive"}])
        # Run68: alive pehle, rescue baad mein
        self.assertEqual(routes[0], "nvidia-glm")

    def test_missing_stepfun_keeps_glm_and_nemotron(self):
        routes = vm.active_vision_routes(
            {}, preflight_results=[{
                "provider": "nvidia", "model": BEST[0],
                "status": "missing"}])
        self.assertNotIn("nvidia", routes)
        self.assertIn("nvidia-glm", routes)
        self.assertIn("nvidia-nemotron", routes)

    def test_preflight_400_retry_without_optional(self):
        seen = []

        def opener(req, timeout=None):
            seen.append(json.loads(req.data.decode()))
            if len(seen) == 1:
                raise urllib.error.HTTPError(
                    req.full_url, 400, "bad field", {},
                    io.BytesIO(b'{"error":"chat_template_kwargs"}'))
            return json.dumps(VERDICT).encode()

        live = model_preflight.live_probe_result(
            "nvidia", BEST[0], {"NVIDIA_API_KEY": "nvapi-test"},
            opener=opener)
        self.assertEqual(live["status"], "alive")
        self.assertEqual(len(seen), 2)
        self.assertIn("chat_template_kwargs", seen[0])
        self.assertNotIn("chat_template_kwargs", seen[1])
        self.assertEqual(seen[1]["model"], BEST[0])

    def test_per_model_cap_does_not_block_next_model(self):
        def opener(req, timeout=None):
            return json.dumps(VERDICT).encode()

        for _ in range(3):
            live = model_preflight.live_probe_result(
                "nvidia", BEST[0],
                {"NVIDIA_API_KEY": "nvapi-test"}, opener=opener)
            self.assertEqual(live["status"], "alive")
        blocked = model_preflight.live_probe_result(
            "nvidia", BEST[0], {"NVIDIA_API_KEY": "nvapi-test"},
            opener=opener)
        self.assertIsNone(blocked)
        live = model_preflight.live_probe_result(
            "nvidia", BEST[1], {"NVIDIA_API_KEY": "nvapi-test"},
            opener=opener)
        self.assertEqual(live["status"], "alive")


    def test_404_kills_only_that_nvidia_route(self):
        import reel_factory
        from PIL import Image
        seen = []

        def opener(req, timeout=None):
            model = json.loads(req.data.decode())["model"]
            seen.append(model)
            if model == BEST[0]:
                raise urllib.error.HTTPError(
                    req.full_url, 404, "no model", {},
                    io.BytesIO(b'{"error":"not found"}'))
            return json.dumps(VERDICT).encode()

        dead = set()
        review, wajah = reel_factory._vision_review_one_detailed_inner(
            Image.new("RGB", (8, 8), (80, 100, 120)), "line",
            "shayari", {"NVIDIA_API_KEY": "nvapi-test"}, opener,
            dead_routes=dead)
        self.assertEqual(review["route"], "nvidia-glm")
        self.assertEqual(seen, [BEST[0], BEST[1]])
        self.assertIn("nvidia", dead)
        self.assertNotIn("nvidia-glm", dead)
        self.assertNotIn("nvidia-nemotron", dead)

    def test_auth_kills_all_three_nvidia_routes(self):
        import reel_factory
        from PIL import Image

        def opener(req, timeout=None):
            raise urllib.error.HTTPError(
                req.full_url, 401, "bad key", {},
                io.BytesIO(b'{"error":"unauthorized"}'))

        dead = set()
        review, wajah = reel_factory._vision_review_one_detailed_inner(
            Image.new("RGB", (8, 8), (80, 100, 120)), "line",
            "shayari", {"NVIDIA_API_KEY": "nvapi-test"}, opener,
            dead_routes=dead)
        self.assertIsNone(review)
        self.assertTrue(
            {"nvidia", "nvidia-glm", "nvidia-nemotron"} <= dead)

    def test_chain_and_preflight_source_order(self):
        root = os.path.dirname(os.path.dirname(__file__))
        chain_src = open(os.path.join(root, "reel_factory.py"),
                         encoding="utf-8").read()
        i0 = chain_src.index('("nvidia", _nvidia_review_one')
        i1 = chain_src.index('("nvidia-glm", _nvidia_review_one')
        i2 = chain_src.index('("nvidia-nemotron", _nvidia_review_one')
        self.assertLess(i0, i1)
        self.assertLess(i1, i2)
        pre_src = open(os.path.join(root, "model_preflight.py"),
                       encoding="utf-8").read()
        live = pre_src.split("live_models = (")[1]
        self.assertLess(live.index("nvidia_review_models(env)[0]"),
                        live.index("nvidia_review_models(env)[1]"))
        self.assertLess(live.index("nvidia_review_models(env)[1]"),
                        live.index("nvidia_review_models(env)[2]"))


if __name__ == "__main__":
    unittest.main()
