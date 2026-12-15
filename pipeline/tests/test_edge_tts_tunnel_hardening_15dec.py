#!/usr/bin/env python3
"""Hardening tests for edge_tts_tunnel (15 Dec 2025).

Runs fully offline. Stubs all edge_tts / websockets imports before
importing the module under test.
"""

import asyncio
import os
import socket
import sys
import tempfile
import unittest
from pathlib import Path

# ---------------------------------------------------------------------------
# Stub external dependencies before importing the module under test.
# ---------------------------------------------------------------------------
import types

# Stub websockets
websockets_stub = types.ModuleType("websockets")
websockets_stub.connect = None  # real connect is not needed for validation tests
sys.modules["websockets"] = websockets_stub

# Stub edge_tts.constants
constants_stub = types.ModuleType("edge_tts.constants")
constants_stub.WSS_URL = "wss://speech.platform.bing.com/consumer/speech/synthesize/readaloud/edge/v1?TrustedClientToken=6A5AA1D4EAFF4E9FB37E23D68491D6F4"
constants_stub.WSS_HEADERS = {}
constants_stub.SEC_MS_GEC_VERSION = "1-2-3"
sys.modules["edge_tts.constants"] = constants_stub

# Stub edge_tts.drm
drm_stub = types.ModuleType("edge_tts.drm")


class _DRMStub:
    @staticmethod
    def generate_sec_ms_gec():
        return "test-gec"

    @staticmethod
    def headers_with_muid(headers):
        return dict(headers)


drm_stub.DRM = _DRMStub
sys.modules["edge_tts.drm"] = drm_stub

# Stub edge_tts.communicate
communicate_stub = types.ModuleType("edge_tts.communicate")
communicate_stub.connect_id = lambda: "test-connect-id"
sys.modules["edge_tts.communicate"] = communicate_stub

# Stub edge_tts.protocol
protocol_stub = types.ModuleType("edge_tts.protocol")
protocol_stub.mkssml = lambda cfg, text: f"<speak>{text}</speak>"
protocol_stub.ssml_headers_plus_data = lambda cid, ts, ssml: (
    f"X-Timestamp:{ts}\r\nContent-Type:application/ssml+xml\r\n"
    f"Path:ssml\r\n\r\n{ssml}"
)
protocol_stub.date_to_string = lambda: "Thu, 01 Jan 2025 00:00:00 GMT"
sys.modules["edge_tts.protocol"] = protocol_stub

# Stub edge_tts.config
config_stub = types.ModuleType("edge_tts.config")


class _TTSConfigStub:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


config_stub.TTSConfig = _TTSConfigStub
sys.modules["edge_tts.config"] = config_stub

# Insert pipeline dir into sys.path (relative to this test file).
TEST_DIR = Path(__file__).resolve().parent
PIPELINE_DIR = TEST_DIR.parent
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

import edge_tts_tunnel as mod  # noqa: E402


_PROXY_KEYS = ("https_proxy", "HTTPS_PROXY", "http_proxy", "HTTP_PROXY")


class _ProxyEnvMixin:
    """Ambient proxy hatao, test ke baad waisa-ka-waisa wapas rakho."""

    def setUp(self):
        self._saved_proxy = {k: os.environ.pop(k, None) for k in _PROXY_KEYS}

    def tearDown(self):
        for k in _PROXY_KEYS:
            os.environ.pop(k, None)
            if self._saved_proxy.get(k) is not None:
                os.environ[k] = self._saved_proxy[k]


class TestProxyUrl(_ProxyEnvMixin, unittest.TestCase):

    def test_clean_env_returns_none(self):
        self.assertIsNone(mod.proxy_url())

    def test_https_proxy_returned(self):
        os.environ["HTTPS_PROXY"] = "http://127.0.0.1:9"
        self.assertEqual(mod.proxy_url(), "http://127.0.0.1:9")

    def test_clean_proxy_rejects_path(self):
        with self.assertRaises(ValueError):
            mod._clean_proxy("http://127.0.0.1:8080/path")

    def test_clean_proxy_rejects_query(self):
        with self.assertRaises(ValueError):
            mod._clean_proxy("http://127.0.0.1:8080?q=1")

    def test_clean_proxy_rejects_fragment(self):
        with self.assertRaises(ValueError):
            mod._clean_proxy("http://127.0.0.1:8080#frag")

    def test_clean_proxy_rejects_userinfo(self):
        with self.assertRaises(ValueError):
            mod._clean_proxy("http://user:pass@127.0.0.1:8080")

    def test_clean_proxy_rejects_percent_host(self):
        with self.assertRaises(ValueError):
            mod._clean_proxy("http://%31%32%37.0.0.1:8080")

    def test_clean_proxy_rejects_ipv6_zone(self):
        with self.assertRaises(ValueError):
            mod._clean_proxy("http://[::1%25eth0]:8080")

    def test_clean_proxy_rejects_underscore_host(self):
        with self.assertRaises(ValueError):
            mod._clean_proxy("http://my_host:8080")

    def test_clean_proxy_rejects_control_char(self):
        with self.assertRaises(ValueError):
            mod._clean_proxy("http://127.0.0.1:8080\r\n")

    def test_clean_proxy_rejects_non_ascii(self):
        with self.assertRaises(ValueError):
            mod._clean_proxy("http://127.0.0.1:8080é")

    def test_clean_proxy_accepts_plain(self):
        self.assertEqual(
            mod._clean_proxy("http://127.0.0.1:8080"),
            "http://127.0.0.1:8080",
        )
        self.assertEqual(
            mod._clean_proxy("http://127.0.0.1:8080/"),
            "http://127.0.0.1:8080/",
        )

    def test_clean_proxy_accepts_ipv6_literal(self):
        # Valid IPv6 literal (bina zone) allow — draft break sudhaara gaya.
        for v in ("http://[::1]:8080", "http://[2001:db8::1]",
                  "http://[2001:db8::1]:3128/"):
            self.assertEqual(mod._clean_proxy(v), v)

    def test_clean_proxy_rejects_bad_ipv6(self):
        for v in ("http://[::g]:8080", "http://::1:8080",
                  "http://[127.0.0.1]:8080", "http://[::1",
                  "http://[::1%eth0]:8080"):
            with self.assertRaises(ValueError, msg=v):
                mod._clean_proxy(v)

    def test_clean_proxy_rejects_bad_port(self):
        with self.assertRaises(ValueError):
            mod._clean_proxy("http://127.0.0.1:0")
        with self.assertRaises(ValueError):
            mod._clean_proxy("http://127.0.0.1:65536")


class TestTunnel(_ProxyEnvMixin, unittest.TestCase):

    def _fake_socket(self, response_bytes):
        class FakeSocket:
            def __init__(self, resp):
                self.resp = resp
                self.sent = b""
                self.closed = False

            def sendall(self, data):
                self.sent += data

            def recv(self, bufsize):
                if not self.resp:
                    return b""
                chunk = self.resp[:bufsize]
                self.resp = self.resp[bufsize:]
                return chunk

            def close(self):
                self.closed = True

        return FakeSocket(response_bytes)

    def test_tunnel_accepts_valid_response(self):
        os.environ["HTTPS_PROXY"] = "http://127.0.0.1:9"
        fake = self._fake_socket(b"HTTP/1.1 200 OK\r\n\r\n")
        orig = socket.create_connection
        socket.create_connection = lambda *a, **kw: fake
        try:
            sock = mod.tunnel()
            self.assertIs(sock, fake)
            self.assertFalse(fake.closed)
        finally:
            socket.create_connection = orig

    def test_tunnel_rejects_trailing_bytes(self):
        os.environ["HTTPS_PROXY"] = "http://127.0.0.1:9"
        fake = self._fake_socket(b"HTTP/1.1 200 OK\r\n\r\nEXTRA")
        orig = socket.create_connection
        socket.create_connection = lambda *a, **kw: fake
        try:
            with self.assertRaises(ConnectionError):
                mod.tunnel()
            self.assertTrue(fake.closed)
        finally:
            socket.create_connection = orig

    def test_tunnel_rejects_garbage_status(self):
        os.environ["HTTPS_PROXY"] = "http://127.0.0.1:9"
        fake = self._fake_socket(b"GARBAGE 200 OK\r\n\r\n")
        orig = socket.create_connection
        socket.create_connection = lambda *a, **kw: fake
        try:
            with self.assertRaises(ConnectionError):
                mod.tunnel()
            self.assertTrue(fake.closed)
        finally:
            socket.create_connection = orig

    def test_tunnel_rejects_bad_version(self):
        os.environ["HTTPS_PROXY"] = "http://127.0.0.1:9"
        fake = self._fake_socket(b"HTTP/9.9 200 OK\r\n\r\n")
        orig = socket.create_connection
        socket.create_connection = lambda *a, **kw: fake
        try:
            with self.assertRaises(ConnectionError):
                mod.tunnel()
            self.assertTrue(fake.closed)
        finally:
            socket.create_connection = orig

    def test_tunnel_rejects_non_200(self):
        os.environ["HTTPS_PROXY"] = "http://127.0.0.1:9"
        fake = self._fake_socket(b"HTTP/1.1 407 Proxy Authentication Required\r\n\r\n")
        orig = socket.create_connection
        socket.create_connection = lambda *a, **kw: fake
        try:
            with self.assertRaises(ConnectionError):
                mod.tunnel()
            self.assertTrue(fake.closed)
        finally:
            socket.create_connection = orig


class TestSynthValidation(_ProxyEnvMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        # Validation pass hone par asal network kabhi na lage: connect
        # offline stub se turant fail, wahi validation-pass ka saboot hai.
        self._orig_connect = mod.websockets.connect

        def _offline_connect(*a, **kw):
            raise RuntimeError("offline-stub")

        mod.websockets.connect = _offline_connect

    def tearDown(self):
        mod.websockets.connect = self._orig_connect
        super().tearDown()

    def _run(self, **kwargs):
        kwargs.setdefault("text", "नमस्ते दुनिया")
        kwargs.setdefault("voice", "hi-IN-SwaraNeural")
        kwargs.setdefault("out", os.path.join(tempfile.gettempdir(), "test_out.mp3"))
        kwargs.setdefault("rate", "+0%")
        kwargs.setdefault("pitch", "+0Hz")
        return asyncio.run(mod.synth(**kwargs))

    def test_valid_hinglish_text_ok(self):
        # Validation pass -> offline stub tak pahuncha, network nahi laga.
        with self.assertRaises(RuntimeError) as ctx:
            self._run(text="नमस्ते दुनिया hello world")
        self.assertEqual(str(ctx.exception), "offline-stub")

    def test_hindi_conjunct_zwj_zwnj_ok(self):
        # Virama ke baad ZWJ (half-form) / ZWNJ (explicit halant) asal
        # Hindi shaping hai — band karne se sahi line fail hogi.
        for text in ("क्\u200dषत्रिय", "क्\u200cष", "द्\u200dवंद्व"):
            with self.assertRaises(RuntimeError, msg=repr(text)) as ctx:
                self._run(text=text)
            self.assertEqual(str(ctx.exception), "offline-stub")

    def test_zwj_zwnj_outside_devanagari_rejected(self):
        for text in ("hello\u200dworld", "hello\u200cworld", "\u200d"):
            with self.assertRaises(ValueError, msg=repr(text)):
                self._run(text=text)

    def test_voice_trailing_newline_rejected(self):
        with self.assertRaises(ValueError):
            self._run(voice="hi-IN-SwaraNeural\n")

    def test_rate_trailing_newline_rejected(self):
        with self.assertRaises(ValueError):
            self._run(rate="+0%\n")

    def test_pitch_trailing_newline_rejected(self):
        with self.assertRaises(ValueError):
            self._run(pitch="+0Hz\n")

    def test_text_del_rejected(self):
        with self.assertRaises(ValueError):
            self._run(text="hello\x7fworld")

    def test_text_bidi_rejected(self):
        with self.assertRaises(ValueError):
            self._run(text="hello\u202eworld")

    def test_text_zero_width_rejected(self):
        with self.assertRaises(ValueError):
            self._run(text="hello\u200bworld")

    def test_text_lone_surrogate_rejected(self):
        with self.assertRaises(ValueError):
            self._run(text="hello\ud800world")

    def test_text_c1_control_rejected(self):
        with self.assertRaises(ValueError):
            self._run(text="hello\x85world")

    def test_text_newline_tab_ok(self):
        with self.assertRaises(RuntimeError) as ctx:
            self._run(text="line1\nline2\tok")
        self.assertEqual(str(ctx.exception), "offline-stub")

    def test_rate_range(self):
        with self.assertRaises(ValueError):
            self._run(rate="-51%")
        with self.assertRaises(ValueError):
            self._run(rate="+101%")

    def test_pitch_range(self):
        with self.assertRaises(ValueError):
            self._run(pitch="-51Hz")
        with self.assertRaises(ValueError):
            self._run(pitch="+51Hz")

    def test_out_symlink_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            target = os.path.join(d, "target.mp3")
            link = os.path.join(d, "link.mp3")
            open(target, "w").close()
            os.symlink(target, link)
            with self.assertRaises(ValueError):
                self._run(out=link)


if __name__ == "__main__":
    unittest.main()
