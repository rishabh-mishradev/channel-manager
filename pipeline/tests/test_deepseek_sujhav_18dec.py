"""18 Dec DeepSeek sujhav parkh: alive backup route, retry backoff,
Cloudflare agree. Har sujhav asal code se parkha gaya -- jo pehle se
tha uska saboot test, jo kami thi (backoff) uska fix + test."""
import io
import json
import os
import sys
import unittest
import urllib.error
from contextlib import redirect_stdout
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import model_preflight
import vision_models

VERDICT = {"choices": [{"message": {"content":
    '{"subject_match":true,"photorealistic":true}'}}]}


class DeepseekSujhavTests(unittest.TestCase):
    def setUp(self):
        model_preflight.reset_live_call_budget()

    def test_dono_zinda_route_chain_mein(self):
        # Run #50: Gemini + Cloudflare dono alive the, par active
        # sirf pehla milta tha -- backup kabhi try nahi hota tha.
        routes = vision_models.active_vision_routes(
            {}, preflight_results=[
                {"provider": "gemini",
                 "model": "gemini-3.5-flash-lite", "status": "alive"},
                {"provider": "cloudflare",
                 "model": vision_models.CLOUDFLARE_VISION_MODEL_DEFAULT,
                 "status": "alive"}])
        # Run68: alive pehle, rescue baad mein
        self.assertEqual(routes[:2], ["gemini", "cloudflare-vision"])

    def test_429_retry_se_pehle_backoff(self):
        calls = {"n": 0}

        def opener(req, timeout=None):
            calls["n"] += 1
            if calls["n"] == 1:
                raise urllib.error.HTTPError(
                    req.full_url, 429, "rate", {},
                    io.BytesIO(b'{"error":"rate limited"}'))
            return json.dumps(VERDICT).encode()

        with patch("model_preflight.time.sleep") as fake_sleep:
            with redirect_stdout(io.StringIO()):
                result = model_preflight.live_probe_result(
                    "nvidia", "nvidia/test-model",
                    {"NVIDIA_API_KEY": "nvapi-test",
                     "VISION_RETRY_BACKOFF_SECONDS": "7"},
                    opener=opener)
        self.assertEqual(result["status"], "alive")
        fake_sleep.assert_called_once_with(7.0)

    def test_cloudflare_agree_phir_asal_call(self):
        calls = {"n": 0}
        bodies = []

        def opener(req, timeout=None):
            calls["n"] += 1
            bodies.append(json.loads(req.data.decode()))
            if calls["n"] == 1:
                raise urllib.error.HTTPError(
                    req.full_url, 403, "agreement", {},
                    io.BytesIO(
                        b'{"errors":[{"code":5016,'
                        b'"message":"agreement required"}]}'))
            if calls["n"] == 2:
                return b'{"success":true}'
            return json.dumps({"result": {"response":
                '{"subject_match":true,"photorealistic":true}'}}
            ).encode()

        with redirect_stdout(io.StringIO()):
            result = model_preflight.live_probe_result(
                "cloudflare",
                vision_models.CLOUDFLARE_VISION_MODEL_DEFAULT,
                {"CLOUDFLARE_API_TOKEN": "test-token",
                 "CLOUDFLARE_ACCOUNT_ID": "test-account"},
                opener=opener)
        self.assertEqual(result["status"], "alive")
        self.assertEqual(bodies[1], {"prompt": "agree"})


if __name__ == "__main__":
    unittest.main()
