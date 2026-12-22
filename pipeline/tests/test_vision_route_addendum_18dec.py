"""18 Dec vision route addendum: strict chain, live verdict, quota and fail-close."""
import base64
import hashlib
import os
import sys
import unittest
import json
import socket
import urllib.error
from unittest.mock import patch

from PIL import Image
import io
import tempfile
from contextlib import redirect_stdout
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import model_preflight
import reel_factory
import vision_models
sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(__file__)), "ace_kaggle"))
import ace_spaces


def _tiny_photo_b64():
    buf = io.BytesIO()
    Image.new("RGB", (1, 1), (100, 120, 140)).save(
        buf, format="JPEG", quality=80)
    return base64.b64encode(buf.getvalue()).decode("ascii")


class VisionRouteAddendumTests(unittest.TestCase):
    def setUp(self):
        model_preflight.reset_live_call_budget()

    def test_live_call_cap_and_secret_redaction(self):
        model_preflight.reset_live_call_budget()
        calls = {"n": 0}
        def opener(req, timeout):
            calls["n"] += 1
            return json.dumps({
                "choices": [{"message": {"content":
                    "Authorization: Bearer FAKESECRET "
                    '{"subject_match":true,"photorealistic":true}'
                }}]
            }).encode("utf-8")
        log = io.StringIO()
        with redirect_stdout(log):
            for i in range(25):
                model_preflight.live_probe_result(
                    "nvidia", "nvidia/test-model",
                    {"NVIDIA_API_KEY": "nvapi-test"}, opener=opener)
        self.assertEqual(calls["n"], 3)
        self.assertNotIn("FAKESECRET", log.getvalue())
        self.assertIn("live-call-budget", log.getvalue())

    def test_first_alive_route_stops_chain(self):
        env = {
            "GEMINI_API_KEY": "test",
            "ZHIPU_API_KEY": "test",
            "CLOUDFLARE_API_TOKEN": "test",
            "CLOUDFLARE_ACCOUNT_ID": "test",
            "NVIDIA_API_KEY": "nvapi-test",
        }
        routes = vision_models.active_vision_routes(
            env, preflight_results=[
                {"provider": "gemini", "model":
                 "gemini-3.5-flash-lite", "status": "alive"}
            ])
        self.assertEqual(routes[0], "gemini")  # run68 rescue

    def test_timeout_first_retry_second_alive(self):
        calls = {"n": 0}
        payload = json.dumps({
            "choices": [{"message": {"content":
                '{"subject_match":true,"photorealistic":true}'
            }}]
        }).encode("utf-8")
        def opener(req, timeout):
            calls["n"] += 1
            self.assertEqual(timeout, 60)
            if calls["n"] == 1:
                raise socket.timeout("slow route")
            return payload
        result = model_preflight.live_probe_result(
            "nvidia", "nvidia/nemotron-3.5-super-vl-120b-a12b",
            {"NVIDIA_API_KEY": "nvapi-test"}, opener=opener)
        self.assertEqual(calls["n"], 2)
        self.assertEqual(result["status"], "alive")

    def test_both_timeouts_dead(self):
        calls = {"n": 0}
        def opener(req, timeout):
            calls["n"] += 1
            self.assertEqual(timeout, 60)
            raise TimeoutError("timeout")
        result = model_preflight.live_probe_result(
            "nvidia", "nvidia/nemotron-3.5-super-vl-120b-a12b",
            {"NVIDIA_API_KEY": "nvapi-test"}, opener=opener)
        self.assertEqual(calls["n"], 2)
        self.assertIsNone(result)

    def test_dead_model_filter(self):
        routes = vision_models.active_vision_routes({})
        joined = "|".join(routes)
        self.assertNotIn("zhipu:glm-4.6v-flash", joined)
        self.assertNotIn("nvidia:nemotron-nano-12b-v2-vl", joined)
        self.assertNotIn("nvidia-llama-vision", routes)

    def test_alive_route_verdict_persistence(self):
        image = Image.new("RGB", (8, 8), (80, 100, 120))
        _, image_b64 = reel_factory._vision_thumb(image)
        sha = hashlib.sha256(
            base64.b64decode(image_b64)).hexdigest()
        verdict = reel_factory._parse_vision_verdict(
            '{"subject_match":true,"photorealistic":true,"detail_ok":true,'
            '"natural_appearance":true,"anatomy_ok":true,"text_free":true,'
            '"face_status":"uncropped","reason":"clear"}')
        proof = reel_factory.build_visual_proof(
            verdict, "gemini-3.5-flash-lite", sha)
        self.assertTrue(proof["verified"])
        self.assertEqual(proof["model"], "gemini-3.5-flash-lite")
        self.assertEqual(proof["sha256"], sha)
        self.assertTrue(proof["verdict"])

    def test_all_routes_dead_stops_run(self):
        self.assertIsNone(model_preflight.live_probe_result(
            "gemini", "gemini-3.5-flash-lite", {}, opener=lambda *a, **k:
            (_ for _ in ()).throw(RuntimeError("dead"))))
        verdict = model_preflight.all_routes_dead(
            {"gemini": "dead", "zhipu": "dead",
             "cloudflare": "dead", "nvidia": "dead"})
        self.assertFalse(verdict["ok"])
        self.assertIn(
            "FATAL: VISION_ROUTE_DEAD. No alive vision route.",
            verdict["error"])

    def test_quota_limit_enforced(self):
        calls = {"n": 0}
        cap = vision_models.cloudflare_vision_call_limit(
            env={"VISION_CLOUDFLARE_MAX_CALLS": "25"})
        for _ in range(26):
            allowed = vision_models.cloudflare_vision_allow(
                calls["n"], cap)
            if allowed:
                calls["n"] += 1
        self.assertEqual(calls["n"], 25)
        self.assertFalse(
            vision_models.cloudflare_vision_allow(calls["n"], cap))

    def test_preflight_http_200_required(self):
        class Http500(Exception):
            code = 500
        def opener(*args, **kwargs):
            raise Http500("server")
        result = model_preflight.live_probe_result(
            "gemini", "gemini-3.5-flash-lite", {
                "GEMINI_API_KEY": "test",
            }, opener=opener)
        self.assertIsNone(result)

    def test_http_401_log_contains_route_status_and_wajah(self):
        class Http401(Exception):
            code = 401
        def opener(*args, **kwargs):
            raise Http401("key invalid")
        log = io.StringIO()
        with redirect_stdout(log):
            result = model_preflight.live_probe_result(
                "gemini", "gemini-3.5-flash-lite",
                {"GEMINI_API_KEY": "test"}, opener=opener)
        self.assertIsNone(result)
        text = log.getvalue()
        self.assertIn("route=gemini", text)
        self.assertIn("http=401", text)
        self.assertIn("wajah=", text)

    def test_http_200_bad_json_log_parse_wajah(self):
        def opener(*args, **kwargs):
            return b'{"error":"unexpected"}'
        log = io.StringIO()
        with redirect_stdout(log):
            result = model_preflight.live_probe_result(
                "gemini", "gemini-3.5-flash-lite",
                {"GEMINI_API_KEY": "test"}, opener=opener)
        self.assertIsNone(result)
        text = log.getvalue()
        self.assertIn("http=200", text)
        self.assertIn("verdict parse failed", text)

    def test_http_500_then_200_retries(self):
        calls = {"n": 0}
        payload = json.dumps({
            "choices": [{"message": {"content":
                '{"subject_match":true,"photorealistic":true}'
            }}]
        }).encode("utf-8")
        class Http500(Exception):
            code = 500
        def opener(*args, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                raise Http500("server")
            return payload
        result = model_preflight.live_probe_result(
            "gemini", "gemini-3.5-flash-lite",
            {"GEMINI_API_KEY": "test"}, opener=opener)
        self.assertEqual(calls["n"], 2)
        self.assertEqual(result["status"], "alive")

    def test_workflow_preflight_timeout_allows_live_retry_window(self):
        workflow_path = os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            "..", ".github", "workflows", "nightly.yml")
        with open(workflow_path, encoding="utf-8") as handle:
            workflow = handle.read()
        marker = workflow.find(
            "- name: Preflight — model health-check")
        block = workflow[marker:marker + 500]
        self.assertIn("timeout-minutes: 10", block)

    def test_ace_empty_result_fallback_attempt_wajah(self):
        payload = {"style": "hindi romantic", "lyrics": "ek line",
                   "duration": 60, "bpm": 84,
                   "vocal_language": "hi"}
        called = []
        def fake_submit(name, payload, token=None, timeout=None, env=None):
            called.append(name)
            return []
        with tempfile.TemporaryDirectory() as td:
            with patch("ace_spaces.call_space", side_effect=fake_submit):
                result = ace_spaces.submit_with_fallback(
                    payload, td, env={
                        "ACE_ENABLED": "true",
                        "HF_TOKEN": "test",
                        "ACE_FALLBACK_TIMEOUT": "1",
                    })
        self.assertEqual(result["status"], "error")
        self.assertEqual(len(called), 3)
        self.assertTrue(all(
            attempt["status"] == "error"
            for attempt in result["attempts"]))

    def test_muse_chain_order(self):
        names = vision_models.vision_chain_names({})
        # 18 Dec latest chain: Cloudflare emergency sabse aakhir
        self.assertEqual(names, [
            "gemini-3.5-flash-lite",
            "gemini-3.8-flash",
            "glm-4.6v-flash",
            "stepfun-ai/step-5-preview",
            "z-ai/glm-5.3-flash",
            "nvidia/nemotron-3.5-super-vl-120b-a12b",
            "nvidia/nemotron-3.5-super-vl:free",
            "google/gemma-4-31b-it:free",
            "@cf/meta/llama-3.2-11b-vision-instruct",
        ])


if __name__ == "__main__":
    unittest.main()
