"""Mercury kaggle_api hardening tests (15 Dec 2026, network-zero).
Run: python -m pytest pipeline/tests/test_kaggle_api_hardening_15dec.py -q
"""
import base64
import io
import json
import math
import os
import struct
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import kaggle_api as ka


def make_wav_bytes(duration=2.0, sample_rate=44100, channels=2,
                   bits=16, data_bytes=None):
    """Create a valid WAV file in memory."""
    if data_bytes is None:
        bytes_per_sample = bits // 8
        data_size = int(duration * sample_rate * channels * bytes_per_sample)
        data_bytes = b"\x00" * data_size
    else:
        data_size = len(data_bytes)
    fmt_chunk = struct.pack("<HHIIHH", 1, channels, sample_rate,
                            sample_rate * channels * (bits // 8),
                            channels * (bits // 8), bits)
    riff_size = 4 + (8 + len(fmt_chunk)) + (8 + data_size)
    header = b"RIFF" + struct.pack("<I", riff_size) + b"WAVE"
    header += b"fmt " + struct.pack("<I", len(fmt_chunk)) + fmt_chunk
    header += b"data" + struct.pack("<I", data_size)
    return header + data_bytes


def make_mp3_bytes(duration=2.0, sample_rate=44100, bitrate=128000):
    """Create a minimal valid MP3 file (ID3 + one valid frame header)."""
    # ID3v2 tag (10 bytes header + padding)
    id3_size = 100
    id3 = b"ID3" + b"\x03\x00" + b"\x00" + bytes([
        (id3_size >> 21) & 0x7F,
        (id3_size >> 14) & 0x7F,
        (id3_size >> 7) & 0x7F,
        id3_size & 0x7F,
    ]) + b"\x00" * id3_size
    # MPEG1 Layer3 frame header
    bitrate_idx = {128000: 9, 192000: 11, 256000: 13, 320000: 14}[bitrate]
    sample_rate_idx = {44100: 0, 48000: 1, 32000: 2}[sample_rate]
    b1 = 0xFF
    b2 = 0xE0 | (3 << 3) | (1 << 1) | 1  # MPEG1, Layer3, no protection
    b3 = (bitrate_idx << 4) | (sample_rate_idx << 2) | 0  # no padding
    b4 = 0x00  # channel mode stereo
    frame_header = bytes([b1, b2, b3, b4])
    frame_size = int(144 * bitrate / sample_rate) + 1
    frame = frame_header + b"\x00" * (frame_size - 4)
    # Repeat frames to fill duration
    frames = frame * int(duration * sample_rate / frame_size)
    return id3 + frames


def make_zip(entries, nested=False):
    """Create zip in memory from list of (name, data) tuples."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in entries:
            z.writestr(name, data)
    return buf.getvalue()


def make_manifest(jobs=None, takes=None):
    m = {}
    if jobs is not None:
        m["jobs"] = jobs
    if takes is not None:
        m["takes"] = takes
    return m


def make_env(username="testuser", key="testkey123"):
    return {"KAGGLE_USERNAME": username, "KAGGLE_KEY": key}


def _make_zip_with_encrypted_entry(entries, target_name):
    """Create a zip where target_name has the encryption flag (0x1) set.
    Python's zipfile cannot write encrypted entries, so we patch the
    flag bits in the raw zip bytes after writing."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in entries:
            z.writestr(name, data)
    raw = bytearray(buf.getvalue())

    # Patch local file header
    pos = 0
    found_local = False
    while pos < len(raw) - 4:
        if raw[pos:pos+4] == b"PK\x03\x04":
            name_len = int.from_bytes(raw[pos+26:pos+28], "little")
            extra_len = int.from_bytes(raw[pos+28:pos+30], "little")
            name_start = pos + 30
            name = raw[name_start:name_start+name_len].decode(errors="replace")
            if name == target_name:
                flags = int.from_bytes(raw[pos+6:pos+8], "little")
                flags |= 0x1
                raw[pos+6:pos+8] = flags.to_bytes(2, "little")
                found_local = True
                break
            pos = name_start + name_len + extra_len
        else:
            pos += 1
    if not found_local:
        raise AssertionError(f"{target_name} not found in local headers")

    # Patch central directory
    pos = 0
    found_cd = False
    while pos < len(raw) - 4:
        if raw[pos:pos+4] == b"PK\x01\x02":
            name_len = int.from_bytes(raw[pos+28:pos+30], "little")
            extra_len = int.from_bytes(raw[pos+30:pos+32], "little")
            comment_len = int.from_bytes(raw[pos+32:pos+34], "little")
            name_start = pos + 46
            name = raw[name_start:name_start+name_len].decode(errors="replace")
            if name == target_name:
                flags = int.from_bytes(raw[pos+8:pos+10], "little")
                flags |= 0x1
                raw[pos+8:pos+10] = flags.to_bytes(2, "little")
                found_cd = True
                break
            pos = name_start + name_len + extra_len + comment_len
        else:
            pos += 1
    if not found_cd:
        raise AssertionError(f"{target_name} not found in central directory")

    return bytes(raw)


class MockResponse:
    def __init__(self, body, status=200):
        self._body = body
        self.status = status
    def read(self, n=-1):
        if n < 0:
            return self._body
        return self._body[:n]
    def __enter__(self):
        return self
    def __exit__(self, *a):
        return False


class MockOpener:
    """Mock urlopen. Routes based on method + path."""
    def __init__(self, responses=None):
        # responses: list of (method, path_substring, body_or_callable)
        self.responses = responses or []
        self.calls = []
    def __call__(self, req, timeout=None, **kwargs):
        method = req.get_method()
        path = req.full_url.replace(ka.API, "")
        self.calls.append((method, path, req))
        for m, substr, body in self.responses:
            if m == method and substr in path:
                if callable(body):
                    body = body(req)
                return MockResponse(body)
        raise RuntimeError(f"no mock for {method} {path}")


class TestConfigured(unittest.TestCase):
    def test_valid_credentials(self):
        self.assertTrue(ka.configured(make_env()))

    def test_unicode_username_rejected(self):
        self.assertFalse(ka.configured(make_env(username="évil")))

    def test_key_with_space_null_rejected(self):
        self.assertFalse(ka.configured(make_env(key="a b\x00c")))

    def test_key_with_newline_rejected(self):
        self.assertFalse(ka.configured(make_env(key="key\nvalue")))

    def test_env_get_raises_returns_false(self):
        class BadEnv(dict):
            def get(self, k, default=None):
                raise RuntimeError("boom")
        self.assertFalse(ka.configured(BadEnv()))

    def test_non_mapping_env_false(self):
        self.assertFalse(ka.configured("not a dict"))

    def test_missing_credentials_false(self):
        self.assertFalse(ka.configured({}))


class TestSaneJob(unittest.TestCase):
    def test_nan_rejected(self):
        with self.assertRaises(ValueError):
            ka._sane_job({"lyrics": float("nan")})

    def test_infinity_rejected(self):
        with self.assertRaises(ValueError):
            ka._sane_job({"x": float("inf")})

    def test_lone_surrogate_rejected(self):
        with self.assertRaises(ValueError):
            ka._sane_job({"lyrics": "\ud800"})

    def test_deep_nesting_rejected(self):
        deep = {}
        cur = deep
        for _ in range(30):
            cur["next"] = {}
            cur = cur["next"]
        with self.assertRaises(ValueError):
            ka._sane_job(deep)

    def test_devanagari_lyrics_pass(self):
        job = {"id": 1, "lyrics": "मैं हूँ बादल", "status": "audio-ready"}
        self.assertTrue(ka._sane_job(job))

    def test_non_dict_rejected(self):
        with self.assertRaises(ValueError):
            ka._sane_job("not a dict")


class TestBuildNotebook(unittest.TestCase):
    def setUp(self):
        self.orig_notebook = ka.NOTEBOOK
        # Create a temp notebook
        self.tmpdir = tempfile.mkdtemp()
        nb = {
            "cells": [
                {"cell_type": "code",
                 "source": ["%%writefile jobs.json\n", "{}"],
                 "outputs": [], "execution_count": None},
                {"cell_type": "code",
                 "source": ["print('hello')"],
                 "outputs": [], "execution_count": None},
            ],
            "metadata": {},
            "nbformat": 4,
            "nbformat_minor": 5,
        }
        self.nb_path = os.path.join(self.tmpdir, "test.ipynb")
        with open(self.nb_path, "w", encoding="utf-8") as f:
            json.dump(nb, f)
        ka.NOTEBOOK = self.nb_path

    def tearDown(self):
        ka.NOTEBOOK = self.orig_notebook
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_build_notebook_replaces_jobs(self):
        job = {"id": 1, "lyrics": "test"}
        out = ka.build_notebook(job)
        nb = json.loads(out)
        src = "".join(nb["cells"][0]["source"])
        self.assertIn("%%writefile jobs.json", src)
        self.assertIn("test", src)
        self.assertIn("1", src)

    def test_build_notebook_mounts_configured_model_cache(self):
        out = ka.build_notebook(
            {"id": "song", "lyrics": "test"},
            env={"ACE_MODEL_DATASET_SLUG": "rishabh/ace-model-cache"})
        nb = json.loads(out)
        sources = ["".join(cell["source"]) for cell in nb["cells"]]
        cache_cell = next(src for src in sources
                          if "ACE_MODEL_CACHE_DIR" in src)
        self.assertIn("/kaggle/input/ace-model-cache", cache_cell)
        self.assertIn("refusing 9-10GB redownload", cache_cell)

    def test_build_notebook_enforces_cache_when_dataset_unset(self):
        out = ka.build_notebook(
            {"id": "song", "lyrics": "test"},
            env={"ACE_REQUIRE_MODEL_CACHE": "true"})
        nb = json.loads(out)
        sources = ["".join(cell["source"]) for cell in nb["cells"]]
        cache_cell = next(src for src in sources
                          if "ACE_REQUIRE_MODEL_CACHE" in src)
        self.assertIn("os.environ['ACE_REQUIRE_MODEL_CACHE'] = 'true'",
                      cache_cell)


class TestCall(unittest.TestCase):
    def test_path_traversal_rejected(self):
        env = make_env()
        with self.assertRaises(RuntimeError):
            ka._call(env, "GET", "/../etc/passwd")

    def test_path_double_slash_rejected(self):
        env = make_env()
        with self.assertRaises(RuntimeError):
            ka._call(env, "GET", "//kernels/status")

    def test_path_query_rejected(self):
        env = make_env()
        with self.assertRaises(RuntimeError):
            ka._call(env, "GET", "/kernels/status?x=1")

    def test_path_crlf_rejected(self):
        env = make_env()
        with self.assertRaises(RuntimeError):
            ka._call(env, "GET", "/kernels/status\r\nX")

    def test_payload_nan_rejected(self):
        env = make_env()
        opener = MockOpener([("POST", "/kernels/push", b"{}")])
        with self.assertRaises(RuntimeError):
            ka._call(env, "POST", "/kernels/push",
                     payload={"x": float("nan")}, opener=opener)

    def test_opener_non_callable_rejected(self):
        env = make_env()
        with self.assertRaises(RuntimeError):
            ka._call(env, "POST", "/kernels/push", opener="not callable")

    def test_old_get_output_path_rejected(self):
        # Purana GET /kernels/output?... asal API mein nahi hai
        # (live 404 HTML) — allowlist se bahar.
        env = make_env()
        with self.assertRaises(RuntimeError):
            ka._call(env, "GET",
                     "/kernels/output?user_name=testuser"
                     "&kernel_slug=channel-manager-ace-song",
                     opener=MockOpener([]), raw=True)

    def test_old_get_status_path_rejected(self):
        env = make_env()
        with self.assertRaises(RuntimeError):
            ka._call(env, "GET",
                     "/kernels/status/testuser/channel-manager-ace-song",
                     opener=MockOpener([]))

    def test_download_output_rpc_real_path(self):
        env = make_env()
        opener = MockOpener([
            ("POST", ka.OUTPUT_RPC_PATH, json.dumps({"files": [{
                "fileName": "ace_out.zip",
                "url": "https://storage.googleapis.com/x/ace_out.zip"}]}).encode()),
            ("GET", "https://storage.googleapis.com/x/ace_out.zip",
             b"zip-bytes"),
        ])
        result = ka.download_output(env, opener=opener)
        self.assertEqual(result, b"zip-bytes")
        method, path, req = opener.calls[0]
        self.assertEqual((method, path), ("POST", ka.OUTPUT_RPC_PATH))
        body = json.loads(req.data.decode())
        self.assertEqual(body["userName"], "testuser")
        self.assertEqual(body["kernelSlug"], "channel-manager-ace-song")
        # Signed URL par Authorization nahi jaana chahiye
        signed_req = opener.calls[1][2]
        self.assertIsNone(signed_req.get_header("Authorization"))

    def test_rpc_query_param_rejected(self):
        env = make_env()
        with self.assertRaises(RuntimeError):
            ka._call(env, "POST", ka.STATUS_RPC_PATH + "?x=1",
                     payload={}, opener=MockOpener([]))


class TestPushKernel(unittest.TestCase):
    def test_empty_response_rejected(self):
        env = make_env()
        opener = MockOpener([("POST", "/kernels/push", b"{}")])
        with self.assertRaises(RuntimeError):
            ka.push_kernel(env, {"id": 1}, opener=opener)

    def test_success_requires_id_or_version(self):
        env = make_env()
        opener = MockOpener([("POST", "/kernels/push",
                              b'{"id": 123, "version": 1}')])
        out = ka.push_kernel(env, {"id": 1}, opener=opener)
        self.assertEqual(out["id"], 123)

    def test_success_accepts_live_version_number_nullable_shape(self):
        env = make_env()
        payload = {
            "versionNumberNullable": 7,
            "ref": "/code/testuser/channel-manager-ace-song",
            "url": "https://www.kaggle.com/code/testuser/channel-manager-ace-song",
            "versionNumber": 7,
            "hasVersionNumber": True,
            "error": "",
        }
        opener = MockOpener([("POST", "/kernels/push",
                              json.dumps(payload).encode())])
        out = ka.push_kernel(env, {"id": 1}, opener=opener)
        self.assertEqual(out["versionNumberNullable"], 7)
        self.assertEqual(out["versionNumber"], 7)

    def test_invalid_zero_version_number_still_rejected(self):
        env = make_env()
        opener = MockOpener([("POST", "/kernels/push",
                              b'{"versionNumberNullable": 0, "error": ""}')])
        with self.assertRaises(RuntimeError):
            ka.push_kernel(env, {"id": 1}, opener=opener)

    def test_error_redacts_base64_auth(self):
        env = make_env(username="testuser", key="supersecret")
        raw = f"testuser:supersecret".encode()
        b64 = base64.b64encode(raw).decode()
        # Error text contains base64 of credentials
        err_body = json.dumps({"error": f"auth failed: {b64}"}).encode()
        opener = MockOpener([("POST", "/kernels/push", err_body)])
        with self.assertRaises(RuntimeError) as ctx:
            ka.push_kernel(env, {"id": 1}, opener=opener)
        self.assertNotIn(b64, str(ctx.exception))
        self.assertNotIn("supersecret", str(ctx.exception))
        self.assertIn("[REDACTED]", str(ctx.exception))


class TestKernelStatus(unittest.TestCase):
    def test_status_stripped_lowercased(self):
        env = make_env()
        opener = MockOpener([("POST", ka.STATUS_RPC_PATH,
                              b'{"status": " Complete "}')])
        self.assertEqual(ka.kernel_status(env, opener=opener), "complete")

    def test_unknown_status_raises(self):
        env = make_env()
        opener = MockOpener([("POST", ka.STATUS_RPC_PATH,
                              b'{"status": "weird_state"}')])
        with self.assertRaises(RuntimeError):
            ka.kernel_status(env, opener=opener)

    def test_empty_status_queued_proto_default(self):
        # 16 Dec live: push v9 ke baad status response khaali {}
        # aaya — proto3 default QUEUED=0 gayab ho jata hai.
        # Khaali status fail nahi, queued hai.
        env = make_env()
        opener = MockOpener([("POST", ka.STATUS_RPC_PATH, b'{"status": ""}')])
        self.assertEqual(ka.kernel_status(env, opener=opener), "queued")


class TestExtractAudio(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.wav = make_wav_bytes()
        self.mp3 = make_mp3_bytes()

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _out(self):
        return os.path.join(self.tmpdir, "out")

    def test_valid_wav_extracts(self):
        manifest = make_manifest(jobs=[
            {"id": 1, "status": "audio-ready",
             "files": [{"file": "audio/song.wav", "bytes": len(self.wav)}]}
        ])
        z = make_zip([
            ("manifest.json", json.dumps(manifest).encode()),
            ("audio/song.wav", self.wav),
        ])
        result = ka.extract_audio(z, self._out(), job_id=1)
        self.assertEqual(result["status"], "audio-ready")
        self.assertTrue(os.path.exists(result["audio_file"]))
        self.assertEqual(len(result["paths"]), 1)

    def test_fake_mp3_rejected(self):
        # "NOT AUDIO" text 11000 bytes
        fake = b"NOT AUDIO " * 1100
        manifest = make_manifest(jobs=[
            {"id": 1, "status": "audio-ready",
             "files": [{"file": "song.mp3", "bytes": len(fake)}]}
        ])
        z = make_zip([
            ("manifest.json", json.dumps(manifest).encode()),
            ("song.mp3", fake),
        ])
        with self.assertRaises(RuntimeError):
            ka.extract_audio(z, self._out(), job_id=1)
        # out_dir should NOT exist (nothing written)
        self.assertFalse(os.path.exists(self._out()))

    def test_fake_wav_rejected(self):
        fake = b"RIFF" + struct.pack("<I", 11000 + 36) + b"WAVE" + \
               b"\x00" * 11000
        manifest = make_manifest(jobs=[
            {"id": 1, "status": "audio-ready",
             "files": [{"file": "song.wav", "bytes": len(fake)}]}
        ])
        z = make_zip([
            ("manifest.json", json.dumps(manifest).encode()),
            ("song.wav", fake),
        ])
        with self.assertRaises(RuntimeError):
            ka.extract_audio(z, self._out(), job_id=1)
        self.assertFalse(os.path.exists(self._out()))

    def test_wav_missing_data_chunk_rejected(self):
        # RIFF/WAVE header but no fmt/data chunks
        fake = b"RIFF" + struct.pack("<I", 11000 + 36) + b"WAVE" + \
               b"\x00" * 11000
        manifest = make_manifest(jobs=[
            {"id": 1, "status": "audio-ready",
             "files": [{"file": "song.wav", "bytes": len(fake)}]}
        ])
        z = make_zip([
            ("manifest.json", json.dumps(manifest).encode()),
            ("song.wav", fake),
        ])
        with self.assertRaises(RuntimeError):
            ka.extract_audio(z, self._out(), job_id=1)

    def test_wav_bad_sample_rate_rejected(self):
        # fmt chunk with sample_rate=100 (too low)
        fmt = struct.pack("<HHIIHH", 1, 1, 100, 100, 2, 16)
        data_size = 16000
        riff_size = 4 + 8 + len(fmt) + 8 + data_size
        fake = b"RIFF" + struct.pack("<I", riff_size) + b"WAVE"
        fake += b"fmt " + struct.pack("<I", len(fmt)) + fmt
        fake += b"data" + struct.pack("<I", data_size) + b"\x00" * data_size
        manifest = make_manifest(jobs=[
            {"id": 1, "status": "audio-ready",
             "files": [{"file": "song.wav", "bytes": len(fake)}]}
        ])
        z = make_zip([
            ("manifest.json", json.dumps(manifest).encode()),
            ("song.wav", fake),
        ])
        with self.assertRaises(RuntimeError):
            ka.extract_audio(z, self._out(), job_id=1)

    def test_duplicate_manifest_rejected(self):
        m1 = make_manifest(jobs=[
            {"id": "evil", "status": "audio-ready",
             "files": [{"file": "a.mp3", "bytes": len(self.mp3)}]}
        ])
        m2 = make_manifest(jobs=[
            {"id": "j1", "status": "audio-ready",
             "files": [{"file": "b.mp3", "bytes": len(self.mp3)}]}
        ])
        z = make_zip([
            ("manifest.json", json.dumps(m1).encode()),
            ("x/manifest.json", json.dumps(m2).encode()),
            ("a.mp3", self.mp3),
            ("x/b.mp3", self.mp3),
        ])
        with self.assertRaises(RuntimeError):
            ka.extract_audio(z, self._out(), job_id="j1")

    def test_duplicate_audio_member_rejected(self):
        manifest = make_manifest(jobs=[
            {"id": 1, "status": "audio-ready",
             "files": [{"file": "song.wav", "bytes": len(self.wav)}]}
        ])
        z = make_zip([
            ("manifest.json", json.dumps(manifest).encode()),
            ("song.wav", self.wav),
            ("song.wav", self.wav),  # duplicate
        ])
        with self.assertRaises(RuntimeError):
            ka.extract_audio(z, self._out(), job_id=1)

    def test_partial_leftover_rollback(self):
        # Two files: one valid, one invalid. Nothing should be written.
        manifest = make_manifest(jobs=[
            {"id": 1, "status": "audio-ready",
             "files": [
                 {"file": "a.mp3", "bytes": len(self.mp3)},
                 {"file": "missing.mp3", "bytes": 11000},
             ]}
        ])
        fake = b"NOT AUDIO " * 1100
        z = make_zip([
            ("manifest.json", json.dumps(manifest).encode()),
            ("a.mp3", self.mp3),
            ("missing.mp3", fake),
        ])
        with self.assertRaises(RuntimeError):
            ka.extract_audio(z, self._out(), job_id=1)
        self.assertFalse(os.path.exists(self._out()))

    def test_artifact_path_traversal_rejected(self):
        manifest = make_manifest(jobs=[
            {"id": 1, "status": "audio-ready",
             "files": [{"file": "/etc/passwd.wav", "bytes": len(self.wav)}]}
        ])
        z = make_zip([
            ("manifest.json", json.dumps(manifest).encode()),
            ("passwd.wav", self.wav),
        ])
        with self.assertRaises(RuntimeError):
            ka.extract_audio(z, self._out(), job_id=1)

    def test_artifact_exact_match_required(self):
        # Basename matches but path doesn't — should fail
        manifest = make_manifest(jobs=[
            {"id": 1, "status": "audio-ready",
             "files": [{"file": "audio/song.wav", "bytes": len(self.wav)}]}
        ])
        z = make_zip([
            ("manifest.json", json.dumps(manifest).encode()),
            ("other/song.wav", self.wav),  # wrong dir
        ])
        with self.assertRaises(RuntimeError):
            ka.extract_audio(z, self._out(), job_id=1)

    def test_legacy_takes_without_filenames_single_wav(self):
        manifest = make_manifest(takes=[
            {"status": "audio-ready"}
        ])
        z = make_zip([
            ("manifest.json", json.dumps(manifest).encode()),
            ("song.wav", self.wav),
        ])
        result = ka.extract_audio(z, self._out())
        self.assertTrue(result["used_legacy_takes"])
        self.assertEqual(len(result["paths"]), 1)

    def test_legacy_takes_without_filenames_multiple_wav_rejected(self):
        manifest = make_manifest(takes=[
            {"status": "audio-ready"}
        ])
        wav2 = make_wav_bytes(duration=1.0)
        z = make_zip([
            ("manifest.json", json.dumps(manifest).encode()),
            ("a.wav", self.wav),
            ("b.wav", wav2),
        ])
        with self.assertRaises(RuntimeError):
            ka.extract_audio(z, self._out())

    def test_job_id_type_matching_strict(self):
        manifest = make_manifest(jobs=[
            {"id": 1, "status": "audio-ready",
             "files": [{"file": "song.wav", "bytes": len(self.wav)}]}
        ])
        z = make_zip([
            ("manifest.json", json.dumps(manifest).encode()),
            ("song.wav", self.wav),
        ])
        # String "1" should NOT match int 1
        with self.assertRaises(RuntimeError):
            ka.extract_audio(z, self._out(), job_id="1")
        # Bool True should NOT match
        with self.assertRaises(RuntimeError):
            ka.extract_audio(z, self._out(), job_id=True)
        # Int 1 should match
        result = ka.extract_audio(z, self._out(), job_id=1)
        self.assertEqual(result["job_id"], 1)

    def test_bytes_hint_validation(self):
        manifest = make_manifest(jobs=[
            {"id": 1, "status": "audio-ready",
             "files": [{"file": "song.wav", "bytes": "not_int"}]}
        ])
        z = make_zip([
            ("manifest.json", json.dumps(manifest).encode()),
            ("song.wav", self.wav),
        ])
        with self.assertRaises(RuntimeError):
            ka.extract_audio(z, self._out(), job_id=1)

    def test_encrypted_zip_entry_rejected(self):
        manifest = make_manifest(jobs=[
            {"id": 1, "status": "audio-ready",
             "files": [{"file": "secret.wav", "bytes": len(self.wav)}]}
        ])
        z = _make_zip_with_encrypted_entry([
            ("manifest.json", json.dumps(manifest).encode()),
            ("secret.wav", self.wav),
        ], "secret.wav")
        with self.assertRaises(RuntimeError):
            ka.extract_audio(z, self._out(), job_id=1)

    def test_nested_zip_duplicate_conflict(self):
        # Outer has manifest + inner ace_out.zip with audio
        manifest = make_manifest(jobs=[
            {"id": 1, "status": "audio-ready",
             "files": [{"file": "song.wav", "bytes": len(self.wav)}]}
        ])
        inner = make_zip([
            ("song.wav", self.wav),
        ])
        z = make_zip([
            ("manifest.json", json.dumps(manifest).encode()),
            ("ace_out.zip", inner),
        ])
        result = ka.extract_audio(z, self._out(), job_id=1)
        self.assertEqual(result["status"], "audio-ready")

    def test_nested_zip_conflict_with_outer(self):
        # Same filename in outer and inner → conflict
        manifest = make_manifest(jobs=[
            {"id": 1, "status": "audio-ready",
             "files": [{"file": "song.wav", "bytes": len(self.wav)}]}
        ])
        inner = make_zip([
            ("song.wav", self.wav),
        ])
        z = make_zip([
            ("manifest.json", json.dumps(manifest).encode()),
            ("song.wav", self.wav),
            ("ace_out.zip", inner),
        ])
        with self.assertRaises(RuntimeError):
            ka.extract_audio(z, self._out(), job_id=1)

    def test_out_dir_not_created_on_failure(self):
        manifest = make_manifest(jobs=[
            {"id": 1, "status": "audio-ready",
             "files": [{"file": "song.mp3", "bytes": 11000}]}
        ])
        fake = b"NOT AUDIO " * 1100
        z = make_zip([
            ("manifest.json", json.dumps(manifest).encode()),
            ("song.mp3", fake),
        ])
        with self.assertRaises(RuntimeError):
            ka.extract_audio(z, self._out(), job_id=1)
        self.assertFalse(os.path.exists(self._out()))


class TestRunSongJob(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.wav = make_wav_bytes()
        self.env = make_env()
        # Monkeypatch NOTEBOOK to a temp notebook so tests run anywhere
        nb = {
            "cells": [
                {"cell_type": "code",
                 "source": ["%%writefile jobs.json\n", "{}"],
                 "outputs": [], "execution_count": None},
            ],
            "metadata": {},
            "nbformat": 4,
            "nbformat_minor": 5,
        }
        self.nb_path = os.path.join(self.tmpdir, "test.ipynb")
        with open(self.nb_path, "w", encoding="utf-8") as f:
            json.dump(nb, f)
        self.orig_notebook = ka.NOTEBOOK
        ka.NOTEBOOK = self.nb_path

    def tearDown(self):
        ka.NOTEBOOK = self.orig_notebook
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _out(self):
        return os.path.join(self.tmpdir, "out")

    def test_waiting_when_no_credentials(self):
        result = ka.run_song_job({"id": 1}, self._out(), env={})
        self.assertEqual(result["status"], "waiting")

    def test_poll_seconds_capped(self):
        # poll_seconds=10**9 should be capped to max_seconds
        manifest = make_manifest(jobs=[
            {"id": 1, "status": "audio-ready",
             "files": [{"file": "song.wav", "bytes": len(self.wav)}]}
        ])
        z = make_zip([
            ("manifest.json", json.dumps(manifest).encode()),
            ("song.wav", self.wav),
        ])
        calls = {"n": 0}
        def opener(req, **kwargs):
            method = req.get_method()
            path = req.full_url.replace(ka.API, "")
            calls["n"] += 1
            if method == "POST" and "/kernels/push" in path:
                return MockResponse(b'{"id": 1, "version": 1}')
            if method == "POST" and "GetKernelSessionStatus" in path:
                return MockResponse(b'{"status": "complete"}')
            if method == "POST" and "ListKernelSessionOutput" in path:
                return MockResponse(json.dumps({"files": [{
                    "fileName": "ace_out.zip",
                    "url": "https://storage.googleapis.com/x/ace_out.zip"}]}).encode())
            if method == "GET" and "storage.googleapis.com" in req.full_url:
                return MockResponse(z)
            raise RuntimeError(f"unexpected {method} {path}")
        slept = []
        def fake_sleep(secs):
            slept.append(secs)
        result = ka.run_song_job(
            {"id": 1}, self._out(), env=self.env, opener=opener,
            sleep=fake_sleep, poll_seconds=10**9, max_seconds=10**18)
        self.assertEqual(result["status"], "audio-ready")
        # Should not have slept at all since status was immediately complete
        self.assertEqual(slept, [])

    def test_unknown_status_immediate_error(self):
        def opener(req, **kwargs):
            method = req.get_method()
            path = req.full_url.replace(ka.API, "")
            if method == "POST" and "/kernels/push" in path:
                return MockResponse(b'{"id": 1, "version": 1}')
            if method == "POST" and "GetKernelSessionStatus" in path:
                return MockResponse(b'{"status": "mystery"}')
            raise RuntimeError(f"unexpected {method} {path}")
        result = ka.run_song_job(
            {"id": 1}, self._out(), env=self.env, opener=opener,
            sleep=lambda s: None)
        self.assertEqual(result["status"], "error")
        self.assertIn("mystery", result["error"])

    def test_max_seconds_respected(self):
        def opener(req, **kwargs):
            method = req.get_method()
            path = req.full_url.replace(ka.API, "")
            if method == "POST" and "/kernels/push" in path:
                return MockResponse(b'{"id": 1, "version": 1}')
            if method == "POST" and "GetKernelSessionStatus" in path:
                return MockResponse(b'{"status": "running"}')
            raise RuntimeError(f"unexpected {method} {path}")
        slept = []
        def fake_sleep(secs):
            slept.append(secs)
        result = ka.run_song_job(
            {"id": 1}, self._out(), env=self.env, opener=opener,
            sleep=fake_sleep, poll_seconds=60, max_seconds=120)
        self.assertEqual(result["status"], "error")
        self.assertIn("max_seconds=120", result["error"])
        # Should have slept at most 120 seconds total
        self.assertLessEqual(sum(slept), 120)

    def test_error_redacts_base64(self):
        raw = f"testuser:testkey123".encode()
        b64 = base64.b64encode(raw).decode()
        def opener(req, **kwargs):
            method = req.get_method()
            path = req.full_url.replace(ka.API, "")
            if method == "POST" and "/kernels/push" in path:
                return MockResponse(json.dumps({"error": f"boom {b64}"}).encode())
            raise RuntimeError(f"unexpected {method} {path}")
        result = ka.run_song_job(
            {"id": 1}, self._out(), env=self.env, opener=opener,
            sleep=lambda s: None)
        self.assertEqual(result["status"], "error")
        self.assertNotIn(b64, result["error"])
        self.assertNotIn("testkey123", result["error"])

    def test_nan_job_rejected_early(self):
        result = ka.run_song_job(
            {"id": float("nan")}, self._out(), env=self.env,
            sleep=lambda s: None)
        self.assertEqual(result["status"], "error")

    def test_invalid_poll_seconds_rejected(self):
        result = ka.run_song_job(
            {"id": 1}, self._out(), env=self.env,
            poll_seconds=-1, sleep=lambda s: None)
        self.assertEqual(result["status"], "error")



class TestApplyAdded(unittest.TestCase):
    """Apply samay verify par jude (draft mein nahi the)."""
    def test_deep_nesting_5000_value_error_not_recursion(self):
        deep, cur = {}, None
        cur = deep
        for _ in range(5000):
            cur["n"] = {}
            cur = cur["n"]
        with self.assertRaises(ValueError):
            ka._sane_job(deep)

    def test_wav_extra_chunk_before_data_ok(self):
        wav = make_wav_bytes()
        # fmt ke baad LIST chunk ghusao, RIFF size sudharo
        list_chunk = b"LIST" + struct.pack("<I", 4) + b"INFO"
        patched = wav[:36] + list_chunk + wav[36:]
        patched = patched[:4] + struct.pack("<I", len(patched) - 8) + patched[8:]
        manifest = make_manifest(jobs=[
            {"id": 1, "status": "audio-ready",
             "files": [{"file": "song.wav", "bytes": len(patched)}]}])
        z = make_zip([("manifest.json", json.dumps(manifest).encode()),
                      ("song.wav", patched)])
        with tempfile.TemporaryDirectory() as td:
            r = ka.extract_audio(z, os.path.join(td, "out"), job_id=1)
            self.assertEqual(r["status"], "audio-ready")


if __name__ == "__main__":
    unittest.main()
