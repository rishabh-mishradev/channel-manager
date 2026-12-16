"""Kaggle push parser jad tests (16 Dec 2026, network-zero).

Asal jad: push safal tha — Kaggle ne {"versionNumber": 7,
"error": ""} diya, kernel version 7 ban gaya — par parser sirf
id/version dhoondhta tha, na milne par fail maan liya. Gaana wahi
ruk gaya, run Kaggle par chalta raha, output kabhi check nahi hua.

Fix: versionNumber positive int = success saboot, khaali error
success hai (akela saboot nahi), aur bina naya push kiye maujooda
kernel output check ka raasta (check_existing_kernel_output +
opt-in KAGGLE_CHECK_EXISTING_FIRST=1) taaki version 7 jaisa output
quota dobara jalaye bina uth jaye.
Run: python -m pytest pipeline/tests/test_kaggle_push_parser_16dec.py -q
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

ENV = {"KAGGLE_USERNAME": "testuser", "KAGGLE_KEY": "testkey123"}


def make_wav_bytes(duration=2.0, sample_rate=44100, channels=2, bits=16):
    data_size = int(duration * sample_rate * channels * (bits // 8))
    fmt_chunk = struct.pack("<HHIIHH", 1, channels, sample_rate,
                            sample_rate * channels * (bits // 8),
                            channels * (bits // 8), bits)
    riff_size = 4 + (8 + len(fmt_chunk)) + (8 + data_size)
    header = b"RIFF" + struct.pack("<I", riff_size) + b"WAVE"
    header += b"fmt " + struct.pack("<I", len(fmt_chunk)) + fmt_chunk
    header += b"data" + struct.pack("<I", data_size)
    return header + b"\x00" * data_size


def make_zip(entries):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in entries:
            z.writestr(name, data)
    return buf.getvalue()


class MockResponse:
    def __init__(self, body):
        self._body = body

    def read(self, n=-1):
        return self._body if n < 0 else self._body[:n]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class KagglePushParser(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        nb = {"cells": [{"cell_type": "code", "metadata": {},
                         "source": ["%%writefile jobs.json\n", "{}"],
                         "outputs": [], "execution_count": None}],
              "metadata": {}, "nbformat": 4, "nbformat_minor": 5}
        self.nb_path = os.path.join(self.tmpdir, "test.ipynb")
        with open(self.nb_path, "w", encoding="utf-8") as f:
            json.dump(nb, f)
        self.orig_notebook = ka.NOTEBOOK
        ka.NOTEBOOK = self.nb_path
        self.wav = make_wav_bytes()

    def tearDown(self):
        ka.NOTEBOOK = self.orig_notebook
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _out(self):
        return os.path.join(self.tmpdir, "out")

    def _push_opener(self, body):
        def opener(req, **kwargs):
            assert req.get_method() == "POST"
            return MockResponse(body)
        return opener

    def _ready_zip(self, job_id="ace-song", wav=None):
        wav = self.wav if wav is None else wav
        manifest = {"jobs": [{"id": job_id, "status": "audio-ready",
                              "files": [{"file": "song.wav",
                                         "bytes": len(wav)}]}]}
        return make_zip([("manifest.json", json.dumps(manifest).encode()),
                         ("song.wav", wav)])

    # --- exact live response ---
    def test_exact_live_response_version7_success(self):
        # 16 Dec live: yahi response aaya tha, code ne fail mana tha.
        opener = self._push_opener(b'{"versionNumber": 7, "error": ""}')
        out = ka.push_kernel(dict(ENV), {"id": "ace-song"}, opener=opener)
        self.assertEqual(ka.push_version(out), 7)

    def test_version_number_string_success(self):
        opener = self._push_opener(b'{"versionNumber": "7", "error": ""}')
        out = ka.push_kernel(dict(ENV), {"id": "ace-song"}, opener=opener)
        self.assertEqual(ka.push_version(out), 7)

    def test_purana_id_version_shape_ab_bhi_chale(self):
        opener = self._push_opener(b'{"id": 123, "version": 2}')
        out = ka.push_kernel(dict(ENV), {"id": "ace-song"}, opener=opener)
        self.assertEqual(out["id"], 123)
        self.assertEqual(ka.push_version(out), 2)

    def test_khaali_error_akela_saboot_nahi(self):
        opener = self._push_opener(b'{"error": ""}')
        with self.assertRaises(RuntimeError):
            ka.push_kernel(dict(ENV), {"id": "ace-song"}, opener=opener)

    def test_version_number_zero_float_bool_fail(self):
        for body in (b'{"versionNumber": 0, "error": ""}',
                     b'{"versionNumber": -1, "error": ""}',
                     b'{"versionNumber": 0.5, "error": ""}',
                     b'{"versionNumber": true, "error": ""}'):
            with self.assertRaises(RuntimeError, msg=body):
                ka.push_kernel(dict(ENV), {"id": "ace-song"},
                               opener=self._push_opener(body))

    def test_nonempty_error_version_ke_saath_bhi_fail(self):
        opener = self._push_opener(
            b'{"versionNumber": 7, "error": "GPU quota exhausted"}')
        with self.assertRaises(RuntimeError) as ctx:
            ka.push_kernel(dict(ENV), {"id": "ace-song"}, opener=opener)
        self.assertIn("GPU quota exhausted", str(ctx.exception))

    # --- version 7 output check, bina naya push ---
    def _existing_opener(self, statuses, zips, push_body=None):
        state = {"push": 0, "status_i": 0, "output_i": 0}

        def opener(req, **kwargs):
            method = req.get_method()
            path = req.full_url.replace(ka.API, "")
            if method == "POST" and "/kernels/push" in path:
                state["push"] += 1
                return MockResponse(
                    push_body or b'{"versionNumber": 8, "error": ""}')
            if method == "POST" and "GetKernelSessionStatus" in path:
                i = min(state["status_i"], len(statuses) - 1)
                state["status_i"] += 1
                return MockResponse(json.dumps(statuses[i]).encode())
            if method == "POST" and "ListKernelSessionOutput" in path:
                return MockResponse(json.dumps({"files": [{
                    "fileName": "ace_out.zip",
                    "url": "https://storage.googleapis.com/x/ace_out.zip"}]}).encode())
            if method == "GET" and "storage.googleapis.com" in req.full_url:
                i = min(state["output_i"], len(zips) - 1)
                state["output_i"] += 1
                return MockResponse(zips[i])
            raise RuntimeError(f"unexpected {method} {path}")

        return opener, state

    def test_existing_output_bina_push_mile(self):
        opener, state = self._existing_opener(
            [{"status": "running"}, {"status": "complete"}],
            [self._ready_zip()])
        result = ka.check_existing_kernel_output(
            "ace-song", self._out(), env=dict(ENV), opener=opener,
            sleep=lambda s: None, poll_seconds=60, max_seconds=2400,
            expected_version=7)
        self.assertEqual(result["status"], "audio-ready")
        self.assertTrue(result["reused_existing"])
        self.assertEqual(result["kernel_version"], 7)
        self.assertEqual(state["push"], 0)

    def test_existing_first_matching_output_zero_push(self):
        opener, state = self._existing_opener(
            [{"status": "complete"}], [self._ready_zip()])
        result = ka.run_song_job(
            {"id": "ace-song"}, self._out(),
            env=dict(ENV, KAGGLE_CHECK_EXISTING_FIRST="1"),
            opener=opener, sleep=lambda s: None,
            poll_seconds=60, max_seconds=2400)
        self.assertEqual(result["status"], "audio-ready")
        self.assertEqual(state["push"], 0)

    def test_existing_mismatch_par_push_fallthrough(self):
        # Existing output kisi aur job ka hai — galat gaana ready
        # nahi hoga, naya push chalega aur sahi gaana aayega.
        opener, state = self._existing_opener(
            [{"status": "complete"}, {"status": "complete"}],
            [self._ready_zip(job_id="purana-gaana"), self._ready_zip()])
        result = ka.run_song_job(
            {"id": "ace-song"}, self._out(),
            env=dict(ENV, KAGGLE_CHECK_EXISTING_FIRST="1"),
            opener=opener, sleep=lambda s: None,
            poll_seconds=60, max_seconds=2400)
        self.assertEqual(result["status"], "audio-ready")
        self.assertEqual(state["push"], 1)
        self.assertEqual(result["kernel_version"], 8)

    def test_existing_corrupt_audio_par_push_fallthrough(self):
        corrupt = self._ready_zip(wav=b"RIFF" + b"\x00" * 20000)
        opener, state = self._existing_opener(
            [{"status": "complete"}, {"status": "complete"}],
            [corrupt, self._ready_zip()])
        result = ka.run_song_job(
            {"id": "ace-song"}, self._out(),
            env=dict(ENV, KAGGLE_CHECK_EXISTING_FIRST="1"),
            opener=opener, sleep=lambda s: None,
            poll_seconds=60, max_seconds=2400)
        self.assertEqual(result["status"], "audio-ready")
        self.assertEqual(state["push"], 1)

    def test_existing_running_timeout_par_dusra_push_nahi(self):
        opener, state = self._existing_opener(
            [{"status": "running"}], [self._ready_zip()])
        result = ka.run_song_job(
            {"id": "ace-song"}, self._out(),
            env=dict(ENV, KAGGLE_CHECK_EXISTING_FIRST="1"),
            opener=opener, sleep=lambda s: None,
            poll_seconds=60, max_seconds=120)
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["existing_state"], "running_timeout")
        self.assertEqual(state["push"], 0)

    def test_default_existing_check_band_push_chale(self):
        # Opt-in na ho toh purana raasta: seedha push (versionNumber
        # shape), phir complete, gaana ready, kernel_version saath.
        opener, state = self._existing_opener(
            [{"status": "complete"}], [self._ready_zip()],
            push_body=b'{"versionNumber": 7, "error": ""}')
        result = ka.run_song_job(
            {"id": "ace-song"}, self._out(), env=dict(ENV),
            opener=opener, sleep=lambda s: None,
            poll_seconds=60, max_seconds=2400)
        self.assertEqual(result["status"], "audio-ready")
        self.assertEqual(state["push"], 1)
        self.assertEqual(result["kernel_version"], 7)


if __name__ == "__main__":
    unittest.main()
