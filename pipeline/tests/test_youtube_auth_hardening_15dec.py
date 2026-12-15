#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Standalone tests for hardened youtube_auth.py.
Run from repo root OR pipeline dir:
    python3 pipeline/tests/test_youtube_auth_hardening_15dec.py
    python3 tests/test_youtube_auth_hardening_15dec.py   (from pipeline/)
"""
import os
import sys
import unittest
from unittest import mock
import tempfile
import shutil
import json
import base64
import hashlib
import threading
import time
import urllib.request
import urllib.error
from pathlib import Path

# Ensure pipeline dir is on sys.path
_PIPELINE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PIPELINE_DIR not in sys.path:
    sys.path.insert(0, _PIPELINE_DIR)

import youtube_auth as ya


class TestValidation(unittest.TestCase):
    def test_refresh_token_rejects_control_and_bidi(self):
        for bad in ["abc\x00def", "\x1b[31m", "a\u202Eb", "café", "with space"]:
            with self.assertRaises(SystemExit):
                ya._validate_refresh_token(bad)

    def test_refresh_token_accepts_printable_ascii(self):
        ya._validate_refresh_token("AbC123-_~")

    def test_client_string_rejects_bad(self):
        for bad in ["", "a b", "a\tb", "a\x7f", "é"]:
            with self.assertRaises(SystemExit):
                ya._validate_client_string(bad, 100)

    def test_code_rejects_bad(self):
        for bad in ["", "a\nb", "a\u202e", "x" * 9000]:
            with self.assertRaises(SystemExit):
                ya._validate_code(bad)

    def test_state_rejects_bad(self):
        for bad in ["", "a b", "a\x00", "a" * 300]:
            with self.assertRaises(SystemExit):
                ya._validate_state(bad)

    def test_access_token_rejects_bad(self):
        for bad in ["", "a b", "a\x00", "a" * 5000]:
            with self.assertRaises(SystemExit):
                ya._validate_access_token(bad)

    def test_redirect_uri_port_validation(self):
        for bad in ["http://127.0.0.1:0/", "http://127.0.0.1:00080/",
                    "http://127.0.0.1:65536/", "http://127.0.0.1:abc/",
                    "http://localhost:8080/"]:
            with self.assertRaises(SystemExit):
                ya._validate_redirect_uri(bad)
        ya._validate_redirect_uri("http://127.0.0.1:8080/")

    def test_loopback_uri(self):
        self.assertTrue(ya._is_loopback_uri("http://127.0.0.1:8080/"))
        self.assertTrue(ya._is_loopback_uri("http://localhost:8080/callback"))
        self.assertTrue(ya._is_loopback_uri("http://127.0.0.1/"))
        self.assertFalse(ya._is_loopback_uri("http://evil.com/cb"))
        self.assertFalse(ya._is_loopback_uri("http://127.0.0.1:0/"))
        self.assertFalse(ya._is_loopback_uri("http://127.0.0.1:00080/"))


class TestPKCE(unittest.TestCase):
    def test_build_auth_url_includes_challenge(self):
        challenge = base64.urlsafe_b64encode(hashlib.sha256(b"verifier").digest()).rstrip(b'=').decode()
        url = ya.build_auth_url("client123", "http://127.0.0.1:8080/", "state", code_challenge=challenge)
        self.assertIn("code_challenge=" + challenge, url)
        self.assertIn("code_challenge_method=S256", url)

    def test_build_auth_url_no_challenge(self):
        url = ya.build_auth_url("client123", "http://127.0.0.1:8080/", "state")
        self.assertNotIn("code_challenge", url)

    def test_exchange_code_full_includes_verifier(self):
        with mock.patch.object(ya.urllib.request, 'build_opener') as mock_build:
            mock_opener = mock.MagicMock()
            mock_build.return_value = mock_opener
            mock_resp = mock.MagicMock()
            mock_resp.read.return_value = json.dumps({
                "refresh_token": "rt",
                "access_token": "at",
                "token_type": "Bearer",
                "expires_in": 3600,
                "scope": "scope1"
            }).encode()
            mock_opener.open.return_value.__enter__.return_value = mock_resp
            ya.exchange_code_full("cid", "csec", "code", "http://127.0.0.1:8080/",
                                  code_verifier="A" * 43)
            # Check that payload includes code_verifier
            call_args = mock_opener.open.call_args
            req = call_args[0][0]
            data = req.data.decode()
            self.assertIn("code_verifier=" + "A" * 43, data)

    def test_exchange_code_full_rejects_bad_verifier(self):
        with self.assertRaises(SystemExit):
            ya.exchange_code_full("cid", "csec", "code", "http://127.0.0.1:8080/",
                                  code_verifier="short")


class TestLoadClient(unittest.TestCase):
    def _write_json(self, path, data, encoding="utf-8"):
        with open(path, "w", encoding=encoding) as f:
            json.dump(data, f)

    def test_bom_accepted(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "client.json"
            content = b'\xef\xbb\xbf' + json.dumps({
                "installed": {"client_id": "id", "client_secret": "secret"}
            }).encode()
            p.write_bytes(content)
            cid, csec = ya.load_client(p)
            self.assertEqual(cid, "id")
            self.assertEqual(csec, "secret")

    def test_duplicate_keys_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "client.json"
            content = '{"installed": {"client_id": "good", "client_id": "evil", "client_secret": "secret"}}'
            p.write_text(content)
            with self.assertRaises(SystemExit):
                ya.load_client(p)

    def test_installed_empty_no_fallthrough(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "client.json"
            data = {"installed": {}, "web": {"client_id": "webid", "client_secret": "websecret",
                                             "redirect_uris": ["http://127.0.0.1:8080/"]}}
            self._write_json(p, data)
            with self.assertRaises(SystemExit):
                ya.load_client(p)

    def test_web_evil_redirect_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "client.json"
            data = {"web": {"client_id": "id", "client_secret": "secret",
                            "redirect_uris": ["https://evil.example/cb"]}}
            self._write_json(p, data)
            with self.assertRaises(SystemExit):
                ya.load_client(p)

    def test_web_loopback_accepted(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "client.json"
            data = {"web": {"client_id": "id", "client_secret": "secret",
                            "redirect_uris": ["http://127.0.0.1:8080/"]}}
            self._write_json(p, data)
            cid, csec = ya.load_client(p)
            self.assertEqual(cid, "id")

    def test_installed_localhost_accepted(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "client.json"
            data = {"installed": {"client_id": "id", "client_secret": "secret",
                                  "redirect_uris": ["http://localhost:8080/"]}}
            self._write_json(p, data)
            cid, csec = ya.load_client(p)
            self.assertEqual(cid, "id")


class TestCallback(unittest.TestCase):
    def _start_wait(self, state="state123", timeout=5):
        redirect_uri, server, thread = ya.wait_for_code(state, timeout=timeout)
        return redirect_uri, server, thread

    def _send_request(self, url, path="/", query=""):
        full = url.rstrip('/') + path + ("?" + query if query else "")
        req = urllib.request.Request(full)
        try:
            with urllib.request.urlopen(req, timeout=2) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def test_favicon_then_valid_succeeds(self):
        redirect_uri, server, thread = self._start_wait()
        # Send junk favicon request
        status, _ = self._send_request(redirect_uri, "/favicon.ico")
        self.assertEqual(status, 404)
        # Now send valid callback
        state = server.state.expected_state
        code = "authcode123"
        status, _ = self._send_request(redirect_uri, "/", f"state={state}&code={code}")
        self.assertEqual(status, 200)
        thread.join(timeout=3)
        self.assertFalse(thread.is_alive())
        self.assertEqual(server.state.result.get("code"), code)
        server.server_close()

    def test_wrong_state_junk_then_valid(self):
        redirect_uri, server, thread = self._start_wait()
        # wrong state
        status, _ = self._send_request(redirect_uri, "/", "state=wrong&code=x")
        self.assertEqual(status, 400)
        # junk path
        status, _ = self._send_request(redirect_uri, "/junk")
        self.assertEqual(status, 404)
        # valid
        state = server.state.expected_state
        status, _ = self._send_request(redirect_uri, "/", f"state={state}&code=good")
        self.assertEqual(status, 200)
        thread.join(timeout=3)
        self.assertEqual(server.state.result.get("code"), "good")
        server.server_close()

    def test_duplicate_param_rejected_then_valid(self):
        redirect_uri, server, thread = self._start_wait()
        state = server.state.expected_state
        # duplicate code param
        status, _ = self._send_request(redirect_uri, "/", f"state={state}&code=a&code=b")
        self.assertEqual(status, 400)
        # valid
        status, _ = self._send_request(redirect_uri, "/", f"state={state}&code=ok")
        self.assertEqual(status, 200)
        thread.join(timeout=3)
        self.assertEqual(server.state.result.get("code"), "ok")
        server.server_close()

    def test_timeout_returns_empty(self):
        redirect_uri, server, thread = self._start_wait(timeout=1)
        thread.join(timeout=3)
        self.assertFalse(thread.is_alive())
        self.assertIsNone(server.state.result)
        server.server_close()


class TestExchangeCodeFull(unittest.TestCase):
    def _mock_response(self, data):
        mock_resp = mock.MagicMock()
        mock_resp.read.return_value = json.dumps(data).encode()
        return mock_resp

    def test_global_opener_untouched(self):
        original_opener = urllib.request._opener
        with mock.patch.object(ya.urllib.request, 'build_opener') as mock_build:
            mock_opener = mock.MagicMock()
            mock_build.return_value = mock_opener
            mock_resp = self._mock_response({
                "refresh_token": "rt", "access_token": "at",
                "token_type": "Bearer", "expires_in": 3600, "scope": "s"
            })
            mock_opener.open.return_value.__enter__.return_value = mock_resp
            ya.exchange_code_full("cid", "csec", "code", "http://127.0.0.1:8080/")
        self.assertIs(urllib.request._opener, original_opener)

    def test_token_type_required(self):
        with mock.patch.object(ya.urllib.request, 'build_opener') as mock_build:
            mock_opener = mock.MagicMock()
            mock_build.return_value = mock_opener
            mock_resp = self._mock_response({
                "refresh_token": "rt", "access_token": "at", "scope": "s"
            })
            mock_opener.open.return_value.__enter__.return_value = mock_resp
            with self.assertRaises(SystemExit):
                ya.exchange_code_full("cid", "csec", "code", "http://127.0.0.1:8080/")

    def test_expires_in_positive_int(self):
        with mock.patch.object(ya.urllib.request, 'build_opener') as mock_build:
            mock_opener = mock.MagicMock()
            mock_build.return_value = mock_opener
            for bad in [0, -1, True, "3600"]:
                mock_resp = self._mock_response({
                    "refresh_token": "rt", "access_token": "at",
                    "token_type": "Bearer", "expires_in": bad, "scope": "s"
                })
                mock_opener.open.return_value.__enter__.return_value = mock_resp
                with self.assertRaises(SystemExit):
                    ya.exchange_code_full("cid", "csec", "code", "http://127.0.0.1:8080/")

    def test_no_secret_in_error(self):
        with mock.patch.object(ya.urllib.request, 'build_opener') as mock_build:
            mock_opener = mock.MagicMock()
            mock_build.return_value = mock_opener
            mock_opener.open.side_effect = urllib.error.HTTPError(
                "url", 400, "Bad Request", None, None)
            with self.assertRaises(SystemExit) as cm:
                ya.exchange_code_full("cid", "csec", "code", "http://127.0.0.1:8080/")
            self.assertNotIn("csec", str(cm.exception))


class TestStoreToken(unittest.TestCase):
    def test_hardlink_refused(self):
        with tempfile.TemporaryDirectory() as d:
            old_cwd = os.getcwd()
            os.chdir(d)
            try:
                # Create file with hardlink
                p = Path("yt_refresh_snap.txt")
                p.write_text("dummy")
                os.link(p, "hardlink")
                # gh maujood ho toh asal secret-set try hoga — mock zaroori
                with mock.patch.object(ya.shutil, 'which', return_value=None):
                    with self.assertRaises(SystemExit):
                        ya.store_token("snap", "valid_token")
            finally:
                os.chdir(old_cwd)

    def test_full_write_and_fsync(self):
        with tempfile.TemporaryDirectory() as d:
            old_cwd = os.getcwd()
            os.chdir(d)
            try:
                with mock.patch.object(ya.shutil, 'which', return_value=None):
                    token = "A" * 1000
                    ya.store_token("snap", token)
                    out = Path("yt_refresh_snap.txt")
                    self.assertTrue(out.exists())
                    self.assertEqual(out.read_text(), token)
                    # Check mode 0600 (POSIX only; Windows ACL alag hai)
                    if os.name != "nt":
                        mode = os.stat(out).st_mode & 0o777
                        self.assertEqual(mode, 0o600)
            finally:
                os.chdir(old_cwd)


class TestMain(unittest.TestCase):
    def test_expect_channel_id_invalid_exits_before_browser(self):
        with mock.patch.object(ya, 'find_client_json') as mock_find, \
             mock.patch.object(ya, 'load_client') as mock_load, \
             mock.patch.object(ya.webbrowser, 'open') as mock_open:
            mock_find.return_value = Path("dummy.json")
            mock_load.return_value = ("id", "secret")
            with self.assertRaises(SystemExit):
                ya.main(["snap", "--expect-channel-id", "bad"])
            mock_open.assert_not_called()

    def test_dry_run_uses_valid_port(self):
        with mock.patch.object(ya, 'find_client_json') as mock_find, \
             mock.patch.object(ya, 'load_client') as mock_load:
            mock_find.return_value = Path("dummy.json")
            mock_load.return_value = ("id", "secret")
            with mock.patch.object(ya, 'build_auth_url') as mock_build:
                ya.main(["snap", "--dry-run"])
                mock_build.assert_called_once_with("id", "http://127.0.0.1:8080/", "dry")


if __name__ == "__main__":
    unittest.main()
