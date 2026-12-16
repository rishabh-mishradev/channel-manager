"""Kaggle ACE bharosa tests (16 Dec 2026, network-zero).

Jad: nightly #26 kul 92s — "kaggle: error", asal wajah kahin nahi.
(1) push ke turant baad purane version ka status race, (2) error
detail attempts mein phenk di jaati thi, (3) HTTP body phenk di
jaati thi, (4) notebook timeout 3000 > poll budget 2400,
(5) init fail par manifest hi nahi banta tha.
Run: python -m pytest pipeline/tests/test_kaggle_reliability_16dec.py -q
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
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", "ace_kaggle"))

import kaggle_api as ka

ENV = {"KAGGLE_USERNAME": "testuser", "KAGGLE_KEY": "testkey123"}


def make_wav_bytes(duration=2.0, sample_rate=44100, channels=2, bits=16):
    bytes_per_sample = bits // 8
    data_size = int(duration * sample_rate * channels * bytes_per_sample)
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


class KaggleReliability(unittest.TestCase):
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

    def _opener(self, statuses, output_zip=None, push_body=None,
                status_failures=0):
        state = {"status_i": 0, "push": 0, "output": 0,
                 "status_failures": status_failures}

        def opener(req, **kwargs):
            method = req.get_method()
            path = req.full_url.replace(ka.API, "")
            if method == "POST" and "/kernels/push" in path:
                state["push"] += 1
                return MockResponse(push_body or b'{"id": 1, "version": 2}')
            if method == "POST" and "GetKernelSessionStatus" in path:
                if state["status_failures"] > 0:
                    state["status_failures"] -= 1
                    raise OSError("connection reset")
                i = min(state["status_i"], len(statuses) - 1)
                state["status_i"] += 1
                return MockResponse(json.dumps(statuses[i]).encode())
            if method == "POST" and "ListKernelSessionOutput" in path:
                state["output"] += 1
                return MockResponse(json.dumps({"files": [{
                    "fileName": "ace_out.zip",
                    "url": "https://storage.googleapis.com/x/ace_out.zip"}]}).encode())
            if method == "GET" and "storage.googleapis.com" in req.full_url:
                return MockResponse(output_zip or b"")
            raise RuntimeError(f"unexpected {method} {path}")

        return opener, state

    def _ready_zip(self):
        manifest = {"jobs": [{"id": "ace-song", "status": "audio-ready",
                              "files": [{"file": "song.wav",
                                         "bytes": len(self.wav)}]}]}
        return make_zip([("manifest.json", json.dumps(manifest).encode()),
                         ("song.wav", self.wav)])

    def test_purana_error_race_grace_mein_complete(self):
        # Live haal: push ke turant baad purana error, phir running,
        # phir complete — gaana milna chahiye, turant fail nahi.
        opener, state = self._opener(
            [{"status": "error", "failureMessage": "purana run fail"},
             {"status": "running"}, {"status": "complete"}],
            output_zip=self._ready_zip())
        result = ka.run_song_job({"id": "ace-song"}, self._out(),
                                 env=dict(ENV), opener=opener,
                                 sleep=lambda s: None,
                                 poll_seconds=60, max_seconds=2400)
        self.assertEqual(result["status"], "audio-ready")
        self.assertEqual(state["push"], 1)

    def test_grace_ke_baad_error_manifest_wajah(self):
        manifest = {"status": "error",
                    "error": "RuntimeError: DiT initialize fail",
                    "jobs": [{"id": "ace-song", "status": "error",
                              "error": "RuntimeError: DiT initialize fail"}]}
        z = make_zip([("manifest.json", json.dumps(manifest).encode())])
        opener, state = self._opener(
            [{"status": "error"}], output_zip=z)
        result = ka.run_song_job(
            {"id": "ace-song"}, self._out(),
            env=dict(ENV, KAGGLE_STATUS_GRACE_SECONDS="0"),
            opener=opener, sleep=lambda s: None,
            poll_seconds=60, max_seconds=2400)
        self.assertEqual(result["status"], "error")
        self.assertIn("DiT initialize fail", result["error"])
        self.assertEqual(state["push"], 1)  # push retry kabhi nahi

    def test_http_error_body_wajah_dikhe_secret_nahi(self):
        def opener(req, **kwargs):
            raise urllib.error.HTTPError(
                req.full_url, 403, "Forbidden", {},
                io.BytesIO(b'{"message":"GPU quota exhausted '
                           b'testkey123"}'))
        result = ka.run_song_job({"id": "ace-song"}, self._out(),
                                 env=dict(ENV), opener=opener,
                                 sleep=lambda s: None)
        self.assertEqual(result["status"], "error")
        self.assertIn("403", result["error"])
        self.assertIn("GPU quota exhausted", result["error"])
        self.assertNotIn("testkey123", result["error"])

    def test_status_network_hiccup_retry(self):
        opener, state = self._opener(
            [{"status": "complete"}], output_zip=self._ready_zip(),
            status_failures=2)
        result = ka.run_song_job({"id": "ace-song"}, self._out(),
                                 env=dict(ENV), opener=opener,
                                 sleep=lambda s: None,
                                 poll_seconds=60, max_seconds=2400)
        self.assertEqual(result["status"], "audio-ready")
        self.assertEqual(state["push"], 1)

    def test_grace_galat_value_saaf_error(self):
        opener, _ = self._opener([{"status": "complete"}])
        result = ka.run_song_job(
            {"id": "ace-song"}, self._out(),
            env=dict(ENV, KAGGLE_STATUS_GRACE_SECONDS="abc"),
            opener=opener, sleep=lambda s: None)
        self.assertEqual(result["status"], "error")
        self.assertIn("KAGGLE_STATUS_GRACE_SECONDS", result["error"])

    def test_attempts_mein_kaggle_wajah(self):
        # generation_jobs._try_kaggle error phenkta tha — source par
        # pakka karo ki wajah attempts mein jaati hai.
        src = open(os.path.join(os.path.dirname(__file__), "..",
                                "generation_jobs.py"),
                   encoding="utf-8").read()
        self.assertTrue(
            "kres['error']" in src
            or 'kres["error"]' in src
            or "kres.get(\"error\")" in src
            or "kres.get('error')" in src)


class ManifestInitFail(unittest.TestCase):
    def test_init_fail_par_manifest_wajah(self):
        import ace_kaggle_generate as gen
        out = tempfile.mkdtemp()
        orig = gen.check_env
        gen.check_env = lambda: {"gpu": None, "note": "GPU nahi"}
        try:
            with self.assertRaises(RuntimeError):
                gen.generate([{"id": "ace-song", "lyrics": "x"}],
                             out, os.path.join(out, "repo"))
        finally:
            gen.check_env = orig
        manifest = json.load(open(os.path.join(out, "manifest.json"),
                                  encoding="utf-8"))
        self.assertEqual(manifest["status"], "error")
        self.assertIn("GPU nahi mila", manifest["error"])
        self.assertEqual(manifest["jobs"][0]["status"], "error")


class NotebookBudget(unittest.TestCase):
    def test_notebook_timeout_poll_budget_ke_andar(self):
        nb_path = os.path.join(os.path.dirname(__file__), "..",
                               "ace_kaggle", "ace_kaggle.ipynb")
        nb = json.load(open(nb_path, encoding="utf-8"))
        cells = ["".join(c.get("source", [])) for c in nb["cells"]]
        gen_cell = [c for c in cells if "ace_kaggle_generate.py --jobs" in c
                    and "--dry-run" not in c][0]
        self.assertIn("timeout 2250", gen_cell)
        self.assertIn("--max-seconds 2100", gen_cell)
        # embedded script asal file jaisa hi ho
        embedded = [c for c in cells
                    if c.startswith("%%writefile ace_kaggle_generate.py")][0]
        script = open(os.path.join(os.path.dirname(__file__), "..",
                                   "ace_kaggle",
                                   "ace_kaggle_generate.py"),
                      encoding="utf-8").read()
        self.assertEqual(embedded.split("\n", 1)[1].strip(),
                         script.strip())
        # auto-band batch mein turant, interactive mein 60s
        band = [c for c in cells if "AUTO-BAND" in c][0]
        self.assertIn("KAGGLE_KERNEL_RUN_TYPE", band)
        self.assertIn("time.sleep(60)", band)


if __name__ == "__main__":
    unittest.main()
