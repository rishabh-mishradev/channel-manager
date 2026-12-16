"""Kaggle zip member path mismatch jad-fix tests (16 Dec 2026 raat,
network-zero).

Live haal: gaana complete, ace_out.zip download hua, par MP4 nahi
bana. Jad: manifest jobs[].files[].file mein Kaggle absolute path
(/kaggle/working/ace_out/<job>/x.wav), zip member chhota path —
exact match fail. Fix: generator relative path likhega, aur
extract_audio unique fallback chain se zip ke andar jo wav mile
use uthayega; ambiguous par hard fail.
Run: python3 -m pytest pipeline/tests/test_kaggle_zip_member_16dec.py -q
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

JOB = "snap-song-2026-W51"
ABS = f"/kaggle/working/ace_out/{JOB}/take1.wav"


def _valid_wav(size=20044):
    data = size - 44
    fmt = struct.pack("<HHIIHH", 1, 1, 8000, 8000, 1, 8)
    return (b"RIFF" + struct.pack("<I", size - 8) + b"WAVE"
            + b"fmt " + struct.pack("<I", 16) + fmt
            + b"data" + struct.pack("<I", data) + b"\x80" * data)


def _zip(members, manifest_file=ABS, hint=None):
    wav = _valid_wav()
    manifest = {"jobs": [{"id": JOB, "status": "audio-ready",
                          "files": [{"file": manifest_file,
                                     "bytes": len(wav) if hint is None
                                     else hint}]}]}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("manifest.json", json.dumps(manifest))
        for name, data in members:
            z.writestr(name, data)
    return buf.getvalue(), wav


class TestZipMemberMismatch(unittest.TestCase):
    def _extract(self, blob):
        out = tempfile.mkdtemp()
        return ka.extract_audio(blob, out, job_id=JOB), out

    def test_absolute_manifest_job_folder_member(self):
        # Exact live shape: manifest absolute, member <job>/take1.wav
        blob, wav = _zip([(f"{JOB}/take1.wav", _valid_wav())])
        result, _ = self._extract(blob)
        self.assertEqual(result["status"], "audio-ready")
        with open(result["audio_file"], "rb") as f:
            self.assertEqual(f.read(), wav)

    def test_absolute_manifest_ace_out_member(self):
        blob, _ = _zip([(f"ace_out/{JOB}/take1.wav", _valid_wav())])
        result, _ = self._extract(blob)
        self.assertEqual(result["status"], "audio-ready")

    def test_absolute_manifest_bare_member(self):
        blob, _ = _zip([("take1.wav", _valid_wav())])
        result, _ = self._extract(blob)
        self.assertEqual(result["status"], "audio-ready")

    def test_relative_manifest_still_exact(self):
        blob, _ = _zip([(f"{JOB}/take1.wav", _valid_wav())],
                       manifest_file=f"{JOB}/take1.wav")
        result, _ = self._extract(blob)
        self.assertEqual(result["status"], "audio-ready")

    def test_ek_hi_wav_naam_alag_phir_bhi_uthaya(self):
        # ACE apna naam rakhe (batch_0.wav) — zip mein ek hi wav
        # hai toh wahi gaana hai.
        blob, wav = _zip([(f"{JOB}/batch_0.wav", _valid_wav())])
        result, _ = self._extract(blob)
        self.assertEqual(os.path.basename(result["audio_file"]),
                         "batch_0.wav")
        with open(result["audio_file"], "rb") as f:
            self.assertEqual(f.read(), wav)

    def test_ambiguous_kai_wav_hard_fail(self):
        # Do alag take, manifest naam kisi se pakka match nahi —
        # galat take uthane se behtar hard fail, error mein list.
        blob, _ = _zip([("a/take1.wav", _valid_wav()),
                        ("b/take1.wav", _valid_wav())],
                       manifest_file="/kaggle/working/ace_out/x/take9.wav")
        with self.assertRaises(RuntimeError) as ctx:
            self._extract(blob)
        self.assertIn("a/take1.wav", str(ctx.exception))

    def test_bytes_hint_se_disambiguation(self):
        small = _valid_wav(12044)
        blob, _ = _zip([("a/take1.wav", small),
                        ("b/take1.wav", _valid_wav())],
                       manifest_file="/kaggle/working/ace_out/x/take1.wav",
                       hint=len(small))
        result, _ = self._extract(blob)
        self.assertEqual(os.path.getsize(result["audio_file"]),
                         len(small))

    def test_bytes_hint_mismatch_hard_fail(self):
        blob, _ = _zip([(f"{JOB}/take1.wav", _valid_wav())], hint=999)
        with self.assertRaises(RuntimeError):
            self._extract(blob)

    def test_generator_relative_path_likhta_hai(self):
        here = os.path.dirname(os.path.abspath(__file__))
        src = open(os.path.join(
            here, "..", "ace_kaggle", "ace_kaggle_generate.py"),
            encoding="utf-8").read()
        self.assertIn("os.path.relpath(p, out_dir)", src)
        nb = open(os.path.join(
            here, "..", "ace_kaggle", "ace_kaggle.ipynb"),
            encoding="utf-8").read()
        self.assertIn("relpath(p, out_dir)", nb)


if __name__ == "__main__":
    unittest.main()
