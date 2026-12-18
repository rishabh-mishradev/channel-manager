"""Run #48 jad: vision probe/review request format asal provider
schema se mile, key strip ho, error body log mein dikhe, Cloudflare
license agree flow chale, Zhipu 429 par dusra endpoint na jale."""
import base64
import io
import json
import os
import sys
import unittest
import urllib.error
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import model_preflight
import reel_factory

VERDICT = json.dumps({
    "subject_match": True, "photorealistic": True, "detail_ok": True,
    "natural_appearance": True, "anatomy_ok": True, "text_free": True,
    "face_status": "uncropped", "reason": "test photo"})


def _payload(provider):
    if provider == "gemini":
        return {"candidates": [{"content": {"parts": [
            {"text": VERDICT}]}}]}
    if provider == "cloudflare":
        return {"success": True, "result": {"response": VERDICT}}
    return {"choices": [{"message": {"content": VERDICT}}]}


def _capture(provider, env):
    reqs = []

    def opener(req, timeout=None):
        reqs.append(req)
        return json.dumps(_payload(provider)).encode()

    model_preflight.reset_live_call_budget()
    log = io.StringIO()
    with redirect_stdout(log):
        out = model_preflight.live_probe_result(
            provider, "test-model", env, opener=opener)
    return out, reqs, log.getvalue()


def _body(req):
    return json.loads(req.data.decode())


class ProbeFormat48Tests(unittest.TestCase):
    def test_gemini_key_stripped_and_photo_not_tiny(self):
        out, reqs, _ = _capture(
            "gemini", {"GEMINI_API_KEY": "  nakli-key\n"})
        self.assertIsNotNone(out)
        self.assertEqual(reqs[0].get_header("X-goog-api-key"),
                         "nakli-key")
        part = _body(reqs[0])["contents"][0]["parts"][1]
        data = (part.get("inlineData") or part.get("inline_data"))["data"]
        raw = base64.b64decode(data)
        self.assertTrue(raw.startswith(b"\x89PNG"),
                        "probe photo valid PNG ho")
        self.assertGreaterEqual(
            int.from_bytes(raw[16:20], "big"), 256,
            "probe photo 256px se chhoti na ho")

    def test_openai_routes_image_first_and_key_stripped(self):
        cases = [
            ("zhipu", "ZHIPU_API_KEY"),
            ("nvidia", "NVIDIA_API_KEY"),
            ("openrouter", "OPENROUTER_API_KEY"),
        ]
        for provider, env_name in cases:
            # NVIDIA asal key nvapi- se shuru hoti hai (run #49)
            key = " nvapi-nakli\n" if provider == "nvidia" \
                else " nakli\n"
            out, reqs, _ = _capture(provider, {env_name: key})
            self.assertIsNotNone(out, provider)
            self.assertEqual(
                reqs[0].get_header("Authorization"),
                "Bearer " + key.strip(), provider)
            content = _body(reqs[0])["messages"][0]["content"]
            self.assertEqual(content[0]["type"], "image_url", provider)
            self.assertGreaterEqual(_body(reqs[0])["max_tokens"], 1024,
                                    provider)

    def test_zhipu_thinking_disabled(self):
        _out, reqs, _ = _capture("zhipu", {"ZHIPU_API_KEY": "x"})
        self.assertEqual(_body(reqs[0]).get("thinking"),
                         {"type": "disabled"})

    def test_nvidia_thinking_disabled(self):
        _out, reqs, _ = _capture("nvidia", {"NVIDIA_API_KEY": "nvapi-x"})
        self.assertEqual(
            _body(reqs[0]).get("chat_template_kwargs"),
            {"enable_thinking": False})

    def test_cloudflare_image_field_not_image_url(self):
        out, reqs, _ = _capture("cloudflare", {
            "CLOUDFLARE_ACCOUNT_ID": " acct\n",
            "CLOUDFLARE_API_TOKEN": " tok\n"})
        self.assertIsNotNone(out)
        self.assertIn("/accounts/acct/", reqs[0].full_url)
        self.assertEqual(reqs[0].get_header("Authorization"),
                         "Bearer tok")
        body = _body(reqs[0])
        # Run #49: probe photo PNG hai (PIL bina valid), jpeg nahi
        self.assertTrue(str(body.get("image") or "").startswith(
            "data:image/png;base64,"))
        self.assertNotIn("image_url", json.dumps(body["messages"]))

    def test_cloudflare_agree_flow_on_403_agreement(self):
        reqs = []

        def opener(req, timeout=None):
            reqs.append(req)
            if len(reqs) == 1:
                raise urllib.error.HTTPError(
                    req.full_url, 403, "Forbidden", {},
                    io.BytesIO(json.dumps({
                        "success": False, "errors": [{
                            "code": 5016,
                            "message": "Model agreement required"}]
                    }).encode()))
            if len(reqs) == 2:
                return json.dumps(
                    {"success": True, "result": {}}).encode()
            return json.dumps(_payload("cloudflare")).encode()

        model_preflight.reset_live_call_budget()
        with redirect_stdout(io.StringIO()):
            out = model_preflight.live_probe_result(
                "cloudflare", "test-model",
                {"CLOUDFLARE_ACCOUNT_ID": "a",
                 "CLOUDFLARE_API_TOKEN": "t"}, opener=opener)
        self.assertIsNotNone(out)
        self.assertEqual(len(reqs), 3)
        self.assertEqual(_body(reqs[1]), {"prompt": "agree"})

    def test_zhipu_429_second_endpoint_and_body_logged(self):
        urls = []

        def opener(req, timeout=None):
            urls.append(req.full_url)
            raise urllib.error.HTTPError(
                req.full_url, 429, "Too Many", {},
                io.BytesIO(b'{"error":{"code":"1113",'
                           b'"message":"no resource package"}}'))

        model_preflight.reset_live_call_budget()
        log = io.StringIO()
        with redirect_stdout(log):
            out = model_preflight.live_probe_result(
                "zhipu", "glm-4.6v-flash",
                {"ZHIPU_API_KEY": "x"}, opener=opener)
        self.assertIsNone(out)
        self.assertTrue(any("open.bigmodel.cn" in u for u in urls), urls)
        self.assertIn("1113", log.getvalue())

    def test_error_body_logged_scrubbed(self):
        def opener(req, timeout=None):
            raise urllib.error.HTTPError(
                req.full_url, 400, "Bad Request", {},
                io.BytesIO(b'{"error":{"message":'
                           b'"API key not valid XYZ123"}}'))

        model_preflight.reset_live_call_budget()
        log = io.StringIO()
        with redirect_stdout(log):
            out = model_preflight.live_probe_result(
                "gemini", "gemini-3.5-flash-lite",
                {"GEMINI_API_KEY": "x"}, opener=opener)
        self.assertIsNone(out)
        self.assertIn("XYZ123", log.getvalue())


class ReviewFormat48Tests(unittest.TestCase):
    def test_cloudflare_review_image_field_and_agree(self):
        reqs = []

        def opener(req, timeout=None):
            reqs.append(req)
            if len(reqs) == 1:
                raise urllib.error.HTTPError(
                    req.full_url, 403, "Forbidden", {},
                    io.BytesIO(b'{"errors":[{"code":5016,'
                               b'"message":"agreement"}]}'))
            if len(reqs) == 2:
                return {"success": True, "result": {}}
            return _payload("cloudflare")

        verdict, wajah = reel_factory._cloudflare_vision_review_one(
            "aGVsbG8=", "line", "snap",
            {"CLOUDFLARE_ACCOUNT_ID": "a",
             "CLOUDFLARE_API_TOKEN": "t"}, opener)
        self.assertIsNotNone(verdict, wajah)
        body = _body(reqs[0])
        self.assertTrue(str(body.get("image") or "").startswith(
            "data:image/jpeg;base64,"))
        self.assertEqual(_body(reqs[1]), {"prompt": "agree"})

    def test_song_qa_pass_line_exists(self):
        path = os.path.join(os.path.dirname(
            os.path.dirname(__file__)), "generation_jobs.py")
        with open(path, encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn("audio QA PASS", src)


if __name__ == "__main__":
    unittest.main()
