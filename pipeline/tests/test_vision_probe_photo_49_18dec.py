"""Run #49 jad: preflight Pillow install se PEHLE chalta hai, isliye
probe photo PIL bina bhi asal valid image honi chahiye (3-byte kachra
Gemini 400 'Unable to process input image' + OpenRouter 422 screening
fail deta tha). Saath: Gemini REST snake_case inline_data, Cloudflare
agree fresh headers (stale Content-length connection band karta tha),
Zhipu 429 overloaded par wahi endpoint retry, NVIDIA galat-format key
par saaf owner-step wajah bina call jalaaye."""
import base64
import io
import json
import os
import struct
import sys
import unittest
import urllib.error
import zlib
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


def _capture(provider, env, model="test-model"):
    reqs = []

    def opener(req, timeout=None):
        reqs.append(req)
        return json.dumps(_payload(provider)).encode()

    model_preflight.reset_live_call_budget()
    log = io.StringIO()
    with redirect_stdout(log):
        out = model_preflight.live_probe_result(
            provider, model, env, opener=opener)
    return out, reqs, log.getvalue()


def _body(req):
    return json.loads(req.data.decode())


def _assert_valid_png(test, raw):
    test.assertTrue(raw.startswith(b"\x89PNG\r\n\x1a\n"),
                    "probe photo valid PNG nahi hai")
    pos = 8
    idat = b""
    width = height = None
    while pos < len(raw):
        length = struct.unpack(">I", raw[pos:pos + 4])[0]
        ctype = raw[pos + 4:pos + 8]
        data = raw[pos + 8:pos + 8 + length]
        crc = struct.unpack(
            ">I", raw[pos + 8 + length:pos + 12 + length])[0]
        test.assertEqual(crc, zlib.crc32(ctype + data) & 0xFFFFFFFF,
                         f"PNG chunk {ctype} CRC galat")
        if ctype == b"IHDR":
            width, height = struct.unpack(">II", data[:8])
        if ctype == b"IDAT":
            idat += data
        pos += 12 + length
    test.assertGreaterEqual(width, 64)
    test.assertGreaterEqual(height, 64)
    pixels = zlib.decompress(idat)
    test.assertEqual(len(pixels), height * (1 + width * 3),
                     "PNG pixel data adhoora hai")


class ProbePhoto49Tests(unittest.TestCase):
    def test_probe_photo_valid_without_pil(self):
        old = model_preflight.Image
        model_preflight.Image = None
        try:
            raw = base64.b64decode(model_preflight._tiny_photo_b64())
        finally:
            model_preflight.Image = old
        _assert_valid_png(self, raw)

    def test_every_route_carries_valid_png(self):
        cases = [
            ("gemini", {"GEMINI_API_KEY": "x"}),
            ("zhipu", {"ZHIPU_API_KEY": "x"}),
            ("nvidia", {"NVIDIA_API_KEY": "nvapi-x"}),
            ("openrouter", {"OPENROUTER_API_KEY": "x"}),
            ("cloudflare", {"CLOUDFLARE_ACCOUNT_ID": "a",
                            "CLOUDFLARE_API_TOKEN": "t"}),
        ]
        for provider, env in cases:
            out, reqs, _ = _capture(provider, env)
            self.assertIsNotNone(out, provider)
            body = _body(reqs[0])
            if provider == "gemini":
                part = body["contents"][0]["parts"][1]
                inline = part.get("inline_data") or {}
                self.assertEqual(inline.get("mime_type"), "image/png",
                                 "Gemini REST snake_case inline_data")
                raw = base64.b64decode(inline["data"])
            elif provider == "cloudflare":
                self.assertTrue(body["image"].startswith(
                    "data:image/png;base64,"), provider)
                raw = base64.b64decode(body["image"].split(",", 1)[1])
            else:
                url = body["messages"][0]["content"][0][
                    "image_url"]["url"]
                self.assertTrue(url.startswith(
                    "data:image/png;base64,"), provider)
                raw = base64.b64decode(url.split(",", 1)[1])
            _assert_valid_png(self, raw)

    def test_gemini_review_snake_case(self):
        reqs = []

        def opener(req, timeout=None):
            reqs.append(req)
            return {"candidates": [{"finishReason": "STOP",
                                    "content": {"parts": [
                                        {"text": VERDICT}]}}]}

        verdict, wajah = reel_factory._gemini_review_one(
            "aGVsbG8=", "line", "snap",
            {"GEMINI_API_KEY": "x"}, opener)
        self.assertIsNotNone(verdict, wajah)
        body = _body(reqs[0])
        part = body["contents"][0]["parts"][1]
        self.assertIn("inline_data", part)
        self.assertEqual(part["inline_data"]["mime_type"], "image/jpeg")
        self.assertIn("generation_config", body)

    def test_cloudflare_agree_fresh_headers_no_stale_length(self):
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
                raise ConnectionResetError(
                    "Remote end closed connection without response")
            return json.dumps(_payload("cloudflare")).encode()

        model_preflight.reset_live_call_budget()
        with redirect_stdout(io.StringIO()):
            out = model_preflight.live_probe_result(
                "cloudflare", "test-model",
                {"CLOUDFLARE_ACCOUNT_ID": "a",
                 "CLOUDFLARE_API_TOKEN": "t"}, opener=opener)
        self.assertIsNotNone(out)
        agree = reqs[1]
        self.assertEqual(_body(agree), {"prompt": "agree"})
        declared = agree.get_header("Content-length")
        if declared is not None:
            self.assertEqual(int(declared), len(agree.data),
                             "agree par purana Content-length gaya")

    def test_zhipu_429_overloaded_retries_same_endpoint(self):
        urls = []

        def opener(req, timeout=None):
            urls.append(req.full_url)
            if len(urls) == 1:
                raise urllib.error.HTTPError(
                    req.full_url, 429, "Too Many", {},
                    io.BytesIO(b'{"error":{"code":"1305",'
                               b'"message":"service temporarily '
                               b'overloaded"}}'))
            return json.dumps(_payload("zhipu")).encode()

        model_preflight.reset_live_call_budget()
        with redirect_stdout(io.StringIO()):
            out = model_preflight.live_probe_result(
                "zhipu", "glm-4.6v-flash",
                {"ZHIPU_API_KEY": "x"}, opener=opener)
        self.assertIsNotNone(out)
        self.assertEqual(len(urls), 2)
        self.assertTrue(all("api.z.ai" in u for u in urls), urls)

    def test_nvidia_bad_key_format_owner_step_no_call(self):
        reqs = []

        def opener(req, timeout=None):
            reqs.append(req)
            return json.dumps(_payload("nvidia")).encode()

        model_preflight.reset_live_call_budget()
        log = io.StringIO()
        with redirect_stdout(log):
            out = model_preflight.live_probe_result(
                "nvidia", "nvidia/nemotron-3.5-super-vl-120b-a12b",
                {"NVIDIA_API_KEY": "galat-format-key"}, opener=opener)
        self.assertIsNone(out)
        self.assertEqual(reqs, [], "galat key par call nahi jalni chahiye")
        self.assertIn("nvapi-", log.getvalue())
        self.assertIn("NVIDIA_API_KEY", log.getvalue())


if __name__ == "__main__":
    unittest.main()
