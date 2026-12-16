"""Kaggle khaali status response jad-fix tests (16 Dec 2026).

Live haal: push versionNumber=9 success, phir
GetKernelSessionStatus response khaali {} — code ne
"Kaggle status response khaali hai" fail maan liya, gaana ruk gaya.
Jad: proto3 JSON default value gayab kar deta hai. KernelWorkerStatus
QUEUED=0 (kagglesdk 0.1.40 source se pakka) aur failureMessage=""
ho toh poora response {} aata hai. Khaali status = QUEUED hai,
fail nahi. failureMessage akela aaye toh asal error hai.
Run: python3 -m pytest pipeline/tests/test_kaggle_status_empty_16dec.py -q
"""
import io
import json
import os
import struct
import sys
import tempfile
import unittest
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


class TestEmptyStatus(unittest.TestCase):
    def test_khaali_response_queued_v9(self):
        def opener(req, **kw):
            body = json.loads(req.data.decode())
            self.assertEqual(body["versionLabel"], "v9")
            return MockResponse(b"{}")
        info = ka.kernel_status_detail(dict(ENV), opener=opener, version=9)
        self.assertEqual(info["status"], "queued")
        self.assertTrue(info["inferred_default"])
        self.assertEqual(info["detail"], "")

    def test_khaali_body_bhi_queued(self):
        info = ka.kernel_status_detail(
            dict(ENV), opener=lambda *a, **k: MockResponse(b""),
            version=9)
        self.assertEqual(info["status"], "queued")

    def test_status_missing_failure_message_error(self):
        def opener(req, **kw):
            return MockResponse(
                b'{"failureMessage": "GPU quota khatm"}')
        info = ka.kernel_status_detail(dict(ENV), opener=opener, version=9)
        self.assertEqual(info["status"], "error")
        self.assertEqual(info["detail"], "GPU quota khatm")

    def test_no_failure_message_generic_fields_are_still_queued(self):
        # Wrapper message/error without the Kaggle failureMessage field
        # is not proof of a terminal kernel failure: keep polling.
        info = ka.kernel_status_detail(
            dict(ENV),
            opener=lambda *a, **k: MockResponse(
                b'{"message":"status not ready","error":"not final"}'),
            version=9)
        self.assertEqual(info["status"], "queued")
        self.assertTrue(info["inferred_default"])
        self.assertEqual(info["detail"], "")

    def test_explicit_status_unchanged(self):
        for raw, want in [(b'{"status": "QUEUED"}', "queued"),
                          (b'{"status": 0}', "queued"),
                          (b'{"status": "RUNNING"}', "running"),
                          (b'{"status": 2}', "complete")]:
            info = ka.kernel_status_detail(
                dict(ENV),
                opener=lambda *a, _r=raw, **k: MockResponse(_r),
                version=9)
            self.assertEqual(info["status"], want)
            self.assertFalse(info["inferred_default"])

    def test_unknown_status_ab_bhi_fail(self):
        with self.assertRaises(RuntimeError):
            ka.kernel_status_detail(
                dict(ENV),
                opener=lambda *a, **k: MockResponse(
                    b'{"status": "BOGUS"}'),
                version=9)

    def test_run_song_job_v9_khaali_status_chakkar(self):
        # Exact live haal: push v9 -> status {} (QUEUED proto
        # default) -> {} phir -> RUNNING -> COMPLETE -> output
        # -> audio-ready. Push ek hi baar, gaana rukna nahi chahiye.
        state = {"status_i": 0, "push": 0}
        statuses = [
            b"{}",
            b'{"message":"status not ready","error":"not final"}',
            b'{"status": "RUNNING"}',
            b'{"status": "COMPLETE"}',
        ]

        def opener(req, **kw):
            url = req.full_url
            if url.endswith("/kernels/push"):
                state["push"] += 1
                return MockResponse(b'{"versionNumber": 9, "error": ""}')
            if "GetKernelSessionStatus" in url:
                body = json.loads(req.data.decode())
                self.assertEqual(body["versionLabel"], "v9")
                i = min(state["status_i"], len(statuses) - 1)
                state["status_i"] += 1
                return MockResponse(statuses[i])
            if "ListKernelSessionOutput" in url:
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
        self.assertEqual(result["kernel_version"], 9)
        self.assertEqual(state["push"], 1)
        self.assertEqual(state["status_i"], 4)


if __name__ == "__main__":
    unittest.main()
