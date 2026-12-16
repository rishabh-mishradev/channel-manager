"""Kaggle output cap jad-fix tests (16 Dec 2026, network-zero).

Live haal: gaana queued->running gaya, phir download_output fail
"output files bahut zyada hain — cap fail" — output mein
model/cache ki sainkadon files, 200-file cap kul list par tha.
Fix: selective scan, cap sirf wanted par, ace_out.zip milte hi
turant download.
Run: python3 -m pytest pipeline/tests/test_kaggle_output_cap_16dec.py -q
"""
import io
import json
import os
import sys
import unittest
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import kaggle_api as ka

ENV = {"KAGGLE_USERNAME": "rishabhmishraji", "KAGGLE_KEY": "testkey123"}
SIGNED = "https://storage.googleapis.com/kaggle-output/"


class MockResponse:
    def __init__(self, body):
        self._body = body

    def read(self, n=-1):
        return self._body if n is None or n < 0 else self._body[:n]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def junk_files(start, count):
    return [{"fileName": f"model/cache/shard-{i}.bin",
             "url": SIGNED + f"shard-{i}"}
            for i in range(start, start + count)]


def make_opener(pages, downloads):
    """pages: list of file-lists; downloads: {url_suffix: bytes}."""
    state = {"page": 0, "downloaded": []}

    def opener(req, **kw):
        if req.get_method() == "GET":
            state["downloaded"].append(req.full_url)
            for suffix, data in downloads.items():
                if req.full_url.endswith(suffix):
                    return MockResponse(data)
            raise AssertionError("unexpected download " + req.full_url)
        idx = state["page"]
        state["page"] += 1
        body = {"files": pages[idx]}
        if idx + 1 < len(pages):
            body["nextPageToken"] = f"tok{idx + 1}"
        return MockResponse(json.dumps(body).encode())

    opener.state = state
    return opener


class TestOutputCap(unittest.TestCase):
    def test_350_junk_beech_page4_ace_out(self):
        ace = b"ACEZIPBYTES"
        pages = [junk_files(0, 100), junk_files(100, 100),
                 junk_files(200, 100),
                 junk_files(300, 50) + [
                     {"fileName": "ace_out.zip",
                      "url": SIGNED + "ace_out.zip"}],
                 junk_files(400, 100)]
        opener = make_opener(pages, {"ace_out.zip": ace})
        data = ka.download_output(dict(ENV), opener=opener, version=9)
        self.assertEqual(data, ace)
        # ace_out milte hi scan band — page 5 manga hi nahi
        self.assertEqual(opener.state["page"], 4)
        self.assertEqual(len(opener.state["downloaded"]), 1)

    def test_manifest_audio_junk_ke_saath(self):
        manifest = json.dumps({"jobs": []}).encode()
        wav = b"RIFF" + b"\x00" * 100
        pages = [junk_files(0, 100),
                 junk_files(100, 100) + [
                     {"fileName": "manifest.json",
                      "url": SIGNED + "manifest.json"},
                     {"fileName": "song.wav", "url": SIGNED + "song.wav"}]]
        opener = make_opener(pages, {"manifest.json": manifest,
                                     "song.wav": wav})
        data = ka.download_output(dict(ENV), opener=opener, version=9)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            self.assertEqual(sorted(z.namelist()),
                             ["manifest.json", "song.wav"])
        self.assertEqual(len(opener.state["downloaded"]), 2)

    def test_wanted_overflow_par_ace_out_aage_jeetega(self):
        ace = b"ACEZIPBYTES"
        many_wav = [{"fileName": f"take{i}.wav",
                     "url": SIGNED + f"take{i}.wav"} for i in range(25)]
        pages = [many_wav,
                 [{"fileName": "ace_out.zip",
                   "url": SIGNED + "ace_out.zip"}]]
        opener = make_opener(pages, {"ace_out.zip": ace})
        self.assertEqual(
            ka.download_output(dict(ENV), opener=opener, version=9), ace)

    def test_wanted_overflow_bina_ace_fail(self):
        many_wav = [{"fileName": f"take{i}.wav",
                     "url": SIGNED + f"take{i}.wav"} for i in range(25)]
        many_wav.append({"fileName": "manifest.json",
                         "url": SIGNED + "manifest.json"})
        opener = make_opener([many_wav], {})
        with self.assertRaises(RuntimeError) as cm:
            ka.download_output(dict(ENV), opener=opener, version=9)
        self.assertIn("cap", str(cm.exception))

    def test_sirf_junk_saaf_error(self):
        opener = make_opener([junk_files(0, 100), junk_files(100, 100)],
                             {})
        with self.assertRaises(RuntimeError) as cm:
            ka.download_output(dict(ENV), opener=opener, version=9)
        self.assertIn("200 files scan", str(cm.exception))

    def test_duplicate_wanted_fail_junk_duplicate_ignore(self):
        pages = [[{"fileName": "model/x.bin", "url": SIGNED + "x"},
                  {"fileName": "model/x.bin", "url": SIGNED + "x"},
                  {"fileName": "manifest.json",
                   "url": SIGNED + "manifest.json"},
                  {"fileName": "manifest.json",
                   "url": SIGNED + "manifest.json"}]]
        opener = make_opener(pages, {})
        with self.assertRaises(RuntimeError) as cm:
            ka.download_output(dict(ENV), opener=opener, version=9)
        self.assertIn("duplicate", str(cm.exception))

    def test_unsafe_wanted_fail(self):
        pages = [[{"fileName": "../manifest.json",
                   "url": SIGNED + "manifest.json"}]]
        opener = make_opener(pages, {})
        with self.assertRaises(RuntimeError):
            ka.download_output(dict(ENV), opener=opener, version=9)


if __name__ == "__main__":
    unittest.main()
