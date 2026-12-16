"""Kaggle status/output RPC jad-fix tests (16 Dec 2026, network-zero).

Live haal: push versionNumber=8 success, phir GET
/kernels/status/<user>/<slug> par HTTP 404 HTML home page.
Asal raasta official SDK wala POST RPC hai. Ye test exact wahi
shape pakadta hai: RPC path, {userName,kernelSlug,versionLabel:"v8"}
body, enum status, ListKernelSessionOutput files[{fileName,url}],
signed URL bina Authorization ke.
Run: python3 -m pytest pipeline/tests/test_kaggle_status_rpc_16dec.py -q
"""
import io
import json
import os
import struct
import sys
import tempfile
import unittest
import urllib.error
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import kaggle_api as ka

ENV = {"KAGGLE_USERNAME": "rishabhmishraji", "KAGGLE_KEY": "testkey123"}


class MockResponse:
    def __init__(self, body):
        self._body = body

    def read(self, n=-1):
        return self._body if n is None or n < 0 else self._body[:n]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def make_wav():
    fmt = struct.pack("<HHIIHH", 1, 2, 44100, 44100 * 4, 4, 16)
    data = b"\x00" * (44100 * 4)
    riff = 4 + (8 + len(fmt)) + (8 + len(data))
    return (b"RIFF" + struct.pack("<I", riff) + b"WAVEfmt "
            + struct.pack("<I", len(fmt)) + fmt + b"data"
            + struct.pack("<I", len(data)) + data)


def ready_zip():
    wav = make_wav()
    manifest = {"jobs": [{"id": "ace-song", "status": "audio-ready",
                          "files": [{"file": "song.wav",
                                     "bytes": len(wav)}]}]}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("manifest.json", json.dumps(manifest))
        z.writestr("song.wav", wav)
    return buf.getvalue()


class TestStatusRpc(unittest.TestCase):
    def test_exact_live_shape_version8(self):
        calls = []

        def opener(req, **kw):
            calls.append(req)
            self.assertEqual(req.get_method(), "POST")
            self.assertTrue(req.full_url.endswith(
                "/api/v1/kernels.KernelsApiService/GetKernelSessionStatus"),
                req.full_url)
            body = json.loads(req.data.decode())
            self.assertEqual(body, {
                "userName": "rishabhmishraji",
                "kernelSlug": "channel-manager-ace-song",
                "versionLabel": "v8"})
            return MockResponse(b'{"status": "RUNNING"}')

        info = ka.kernel_status_detail(dict(ENV), opener=opener, version=8)
        self.assertEqual(info["status"], "running")
        self.assertEqual(len(calls), 1)

    def test_enum_int_status(self):
        def opener(req, **kw):
            return MockResponse(b'{"status": 2}')
        self.assertEqual(
            ka.kernel_status(dict(ENV), opener=opener, version=8),
            "complete")

    def test_www_404_par_api_host_fallback(self):
        urls = []

        def opener(req, **kw):
            urls.append(req.full_url)
            if "www.kaggle.com" in req.full_url:
                raise urllib.error.HTTPError(
                    req.full_url, 404, "Not Found", {},
                    io.BytesIO(b"<html>home page</html>"))
            return MockResponse(b'{"status": "COMPLETE"}')

        self.assertEqual(
            ka.kernel_status(dict(ENV), opener=opener, version=8),
            "complete")
        self.assertTrue(urls[1].startswith(
            "https://api.kaggle.com/v1/kernels.KernelsApiService/"))

    def test_proto3_omitted_zero_status_means_queued(self):
        # Live Kaggle proto3 JSON omits enum zero (QUEUED), and can
        # legitimately return {} immediately after a successful push.
        def opener(req, **kw):
            return MockResponse(b"{}")

        info = ka.kernel_status_detail(dict(ENV), opener=opener, version=9)
        self.assertEqual(info["status"], "queued")
        self.assertEqual(info["detail"], "")
        self.assertTrue(info["inferred_default"])

    def test_failure_message_without_status_is_not_queued(self):
        def opener(req, **kw):
            return MockResponse(json.dumps({
                "failureMessage": "GPU initialization failed"
            }).encode())

        info = ka.kernel_status_detail(dict(ENV), opener=opener, version=9)
        self.assertEqual(info["status"], "error")
        self.assertEqual(info["detail"], "GPU initialization failed")
        self.assertTrue(info["inferred_default"])

    def test_old_get_status_path_band(self):
        with self.assertRaises(RuntimeError):
            ka._call(dict(ENV), "GET",
                     "/kernels/status/rishabhmishraji/"
                     "channel-manager-ace-song",
                     opener=lambda *a, **k: MockResponse(b"{}"))


class TestOutputRpc(unittest.TestCase):
    def test_list_then_signed_download_bina_auth(self):
        seen = []

        def opener(req, **kw):
            seen.append(req)
            if "ListKernelSessionOutput" in req.full_url:
                body = json.loads(req.data.decode())
                self.assertEqual(body["versionLabel"], "v8")
                return MockResponse(json.dumps({"files": [
                    {"fileName": "ace_out.zip",
                     "url": "https://storage.googleapis.com/b/ace_out.zip?sig=x"},
                    {"fileName": "jobs.json",
                     "url": "https://storage.googleapis.com/b/jobs.json"},
                ], "log": "..."}).encode())
            self.assertIn("storage.googleapis.com", req.full_url)
            self.assertIsNone(req.get_header("Authorization"))
            return MockResponse(ready_zip())

        out = ka.download_output(dict(ENV), opener=opener, version=8)
        self.assertEqual(out, ready_zip())
        # jobs.json download nahi hua — sirf ace_out.zip
        self.assertEqual(len(seen), 2)

    def test_signed_url_evil_host_rejected(self):
        def opener(req, **kw):
            return MockResponse(json.dumps({"files": [{
                "fileName": "ace_out.zip",
                "url": "https://evil.example.com/ace_out.zip"}]}).encode())
        with self.assertRaises(RuntimeError):
            ka.download_output(dict(ENV), opener=opener)

    def test_empty_output_exposes_notebook_log_and_pins_version(self):
        state = {"output_i": 0}
        notebook_log = (
            "Cell In[5], line 12\\n"
            "RuntimeError: ACE model checkpoint download failed")
        def opener(req, **kw):
            url = req.full_url
            if url.endswith("/kernels/push"):
                return MockResponse(b'{"versionNumber": 12, "error": ""}')
            if "GetKernelSessionStatus" in url:
                body = json.loads(req.data.decode())
                self.assertEqual(body["versionLabel"], "v12")
                return MockResponse(b'{"status": "COMPLETE"}')
            if "ListKernelSessionOutput" in url:
                body = json.loads(req.data.decode())
                self.assertEqual(body["versionLabel"], "v12")
                state["output_i"] += 1
                return MockResponse(json.dumps({
                    "files": [], "log": notebook_log
                }).encode())
            raise AssertionError("unexpected request: " + url)

        with tempfile.TemporaryDirectory() as tmp:
            result = ka.run_song_job(
                {"id": "ace-song"}, os.path.join(tmp, "out"),
                env=dict(ENV), opener=opener, sleep=lambda s: None,
                poll_seconds=60, max_seconds=2400)
        self.assertEqual(result["status"], "error")
        self.assertIn("0 files scan", result["error"])
        self.assertIn("RuntimeError: ACE model checkpoint download failed",
                      result["error"])
        self.assertEqual(state["output_i"], 3)  # bounded read-only retry attempts only

    def test_run_song_job_poora_rpc_chakkar(self):
        # Push v8 -> status RUNNING -> COMPLETE -> output list ->
        # signed ace_out.zip -> audio-ready. Ek bhi GET status nahi.
        state = {"status_i": 0, "push": 0}
        statuses = [b'{"status": "RUNNING"}', b'{"status": "COMPLETE"}']

        def opener(req, **kw):
            url = req.full_url
            if url.endswith("/kernels/push"):
                state["push"] += 1
                return MockResponse(b'{"versionNumber": 8, "error": ""}')
            if "GetKernelSessionStatus" in url:
                body = json.loads(req.data.decode())
                self.assertEqual(body["versionLabel"], "v8")
                i = min(state["status_i"], 1)
                state["status_i"] += 1
                return MockResponse(statuses[i])
            if "ListKernelSessionOutput" in url:
                body = json.loads(req.data.decode())
                self.assertEqual(body["versionLabel"], "v8")
                return MockResponse(json.dumps({"files": [{
                    "fileName": "ace_out.zip",
                    "url": "https://storage.googleapis.com/b/ace_out.zip"}]}).encode())
            if "storage.googleapis.com" in url:
                return MockResponse(ready_zip())
            raise RuntimeError(f"unexpected {req.get_method()} {url}")

        with tempfile.TemporaryDirectory() as tmp:
            result = ka.run_song_job(
                {"id": "ace-song"}, os.path.join(tmp, "out"),
                env=dict(ENV), opener=opener, sleep=lambda s: None,
                poll_seconds=60, max_seconds=2400)
        self.assertEqual(result["status"], "audio-ready")
        self.assertEqual(result["kernel_version"], 8)
        self.assertEqual(state["push"], 1)


if __name__ == "__main__":
    unittest.main()
