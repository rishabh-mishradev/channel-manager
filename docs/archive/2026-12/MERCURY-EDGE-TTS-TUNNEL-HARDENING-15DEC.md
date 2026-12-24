# Mercury draft — edge_tts_tunnel semantic hardening (15 Dec 2026)

Draft hai, asal pipeline apply NAHI kiya. Apply lane splice kare.

## Gap (probe se sabit, repeat nahi)
`pipeline/edge_tts_tunnel.py` par dedicated semantic draft pehle nahi tha (sirf defect4 gate).
- `_clean_proxy` path/query/fragment, percent-encoded host, IPv6 zone, underscore host accept karta tha.
- `tunnel()` CONNECT header ke baad ke extra bytes chup-chaap gira deta tha (TLS stream kharab), aur `GARBAGE 200 OK` / `HTTP/9.9 200 OK` status line bhi accept.
- Voice/rate/pitch regex `$` — trailing newline (`hi-IN-SwaraNeural\n`, `+0%\n`, `+0Hz\n`) pass.
- Text mein DEL/bidi/zero-width/lone surrogate pass.
- recv_loop substring `Path:audio` / `Path:turn.end` (spoof/early-end), websockets `max_size=None` (giant frame memory mein 20MB cap se pehle).

## Mercury rounds
Low, max 65536, ek-ek call, kul 26,347 token (R1 9,742 + R2 10,270 test typo fix + R3 6,335 ambient-proxy setUp fix).

## Jaanch (offline /tmp overlay, network-zero, asal code untouched)
- Naya test **31/31 PASS**.
- Probe dobara: saare galat proxy reject, `http://127.0.0.1:9` aur trailing `/` pass; trailing-newline voice/rate/pitch fullmatch fail; extra-bytes/GARBAGE/HTTP-9.9 CONNECT reject + socket band, sahi 200 pass.
- Source assert barkarar: `proxy_url()`, `sock = tunnel() if proxy_url() else None`, `TTS khaali`.

## Apply lane dhyaan / behaviour
- **IPv6 literal proxy ab reject hota hai** (host chars mein `:` nahi) — prompt mein sirf zone reject tha; apply lane ya toh valid IPv6 bina zone allow kare ya ye break owner ko bata kar rakhe.
- **ZWNJ/ZWJ (U+200C/U+200D) text mein banned** — Hindi conjunct mein ZWJ aa sakta hai; apply lane jaanche ki asal script lines mein ye aata hai ya nahi, zaroorat ho toh sirf ye do allow kare.
- Proxy sirf `http://host[:port]` (+ optional `/`); userinfo wala ambient proxy pehle se reject tha, barkarar.
- CONNECT extra bytes = fail-closed; frame `max_size` 4MB; exact Path line parse.
- NOT VERIFIED: asal Edge TTS network/awaaz, Windows laptop, parent-dir symlink (jaan-bujh kar nahi chhua), bade frame asal service se.

## Replacement file — pipeline/edge_tts_tunnel.py
```python
import asyncio
import os
import re
import ssl
import socket
import sys
import tempfile
from urllib.parse import urlparse

import websockets

from edge_tts.constants import WSS_URL, WSS_HEADERS, SEC_MS_GEC_VERSION
from edge_tts.drm import DRM
from edge_tts.communicate import connect_id
from edge_tts.protocol import mkssml, ssml_headers_plus_data, date_to_string
from edge_tts.config import TTSConfig


_voice_re = re.compile(r"^[a-z]{2}-[A-Z]{2}-[A-Za-z]+Neural$")
_rate_re = re.compile(r"^[+-]\d+%$")
_pitch_re = re.compile(r"^[+-]\d+Hz$")

# Characters that are never allowed in text: C0 controls except \n\t,
# C1 controls, DEL, bidi controls, zero-width format chars, lone surrogates.
_FORBIDDEN_TEXT_RANGES = (
    (0x00, 0x08),   # \x00-\x08
    (0x0B, 0x0C),   # \x0b-\x0c
    (0x0E, 0x1F),   # \x0e-\x1f
    (0x7F, 0x9F),   # DEL + C1 controls
    (0x200B, 0x200F),  # zero-width space..right-to-left mark
    (0x202A, 0x202E),  # bidi embeddings/overrides
    (0x2060, 0x206F),  # word joiner, invisible operators
    (0xFEFF, 0xFEFF),  # BOM / zero-width no-break space
    (0xD800, 0xDFFF),  # lone surrogates
)


def _contains_forbidden_char(ch):
    cp = ord(ch)
    if 0xD800 <= cp <= 0xDFFF:
        return True
    for lo, hi in _FORBIDDEN_TEXT_RANGES:
        if lo <= cp <= hi:
            return True
    return False


def _clean_proxy(value):
    if not isinstance(value, str):
        raise ValueError("invalid proxy URL")
    # Reject any control/space chars and non-ASCII early.
    for ch in value:
        if ord(ch) < 32 or ord(ch) == 127 or ord(ch) > 126:
            raise ValueError("invalid proxy URL")
    p = urlparse(value)
    if p.scheme != "http":
        raise ValueError("invalid proxy URL")
    if p.username is not None or p.password is not None:
        raise ValueError("invalid proxy URL")
    if p.path not in ("", "/"):
        raise ValueError("invalid proxy URL")
    if p.query or p.fragment:
        raise ValueError("invalid proxy URL")
    if p.params:
        raise ValueError("invalid proxy URL")
    host = p.hostname
    if not host:
        raise ValueError("invalid proxy URL")
    # Reject percent-encoding, IPv6 zone, underscores, non-ascii.
    if "%" in host or "[" in host or "]" in host or "_" in host:
        raise ValueError("invalid proxy URL")
    for ch in host:
        o = ord(ch)
        if not (
            (48 <= o <= 57) or (65 <= o <= 90) or (97 <= o <= 122)
            or ch in ".-"
        ):
            raise ValueError("invalid proxy URL")
    try:
        if p.port is not None and not 1 <= p.port <= 65535:
            raise ValueError
    except ValueError:
        raise ValueError("invalid proxy URL") from None
    # Reject trailing junk like "http://host:8080/" is fine, but
    # "http://host:8080//" is not.
    if p.path == "/":
        # urlparse('http://host/') -> path '/'
        # urlparse('http://host//') -> path '//'
        if value.rstrip("/") != value[:-1] and value.count("/") > 2:
            raise ValueError("invalid proxy URL")
    return value


def proxy_url():
    """Return validated proxy URL or None. Never echoes credentials."""
    for k in ("https_proxy", "HTTPS_PROXY", "http_proxy", "HTTP_PROXY"):
        v = (os.environ.get(k) or "").strip()
        if v:
            return _clean_proxy(v)
    return None


def tunnel():
    """Establish CONNECT tunnel to speech.platform.bing.com:443.

    Raises RuntimeError/ConnectionError on failure. Socket closed on error.
    """
    proxy = proxy_url()
    if proxy is None:
        raise RuntimeError("no proxy configured")
    p = urlparse(proxy)
    host = p.hostname
    port = p.port or (80 if p.scheme == "http" else 443)
    sock = None
    try:
        sock = socket.create_connection((host, port), timeout=20)
        request = (
            "CONNECT speech.platform.bing.com:443 HTTP/1.1\r\n"
            "Host: speech.platform.bing.com:443\r\n"
            "\r\n"
        )
        sock.sendall(request.encode())

        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = sock.recv(4096)
            if not chunk:
                raise RuntimeError("proxy closed connection during CONNECT")
            buf += chunk
            if len(buf) > 16384:
                raise RuntimeError("proxy CONNECT response headers too large")

        header_end = buf.index(b"\r\n\r\n")
        # Fail closed: any bytes after header terminator are rejected.
        if len(buf) > header_end + 4:
            raise ConnectionError("proxy CONNECT response contains trailing data")

        status_part = buf[: buf.index(b"\r\n")].decode("latin-1", "replace")
        parts = status_part.split(" ")
        if len(parts) < 3:
            raise ConnectionError("proxy CONNECT failed (malformed status line)")
        version, code = parts[0], parts[1]
        if version not in ("HTTP/1.0", "HTTP/1.1"):
            raise ConnectionError("proxy CONNECT failed (unsupported HTTP version)")
        if code != "200":
            raise ConnectionError(f"proxy CONNECT failed (HTTP {code})")
        return sock
    except Exception:
        if sock is not None:
            sock.close()
        raise


async def synth(text, voice, out, rate="+0%", pitch="+0Hz"):
    # ---------- input validation (before any network) ----------
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-blank string")
    if len(text) > 5000:
        raise ValueError("text exceeds 5000 characters")
    for ch in text:
        if _contains_forbidden_char(ch):
            raise ValueError("text contains forbidden characters")

    if not isinstance(voice, str) or not _voice_re.fullmatch(voice):
        raise ValueError("invalid voice format (expected ll-CC-NameNeural)")

    if not isinstance(rate, str) or not _rate_re.fullmatch(rate):
        raise ValueError("invalid rate format (expected e.g. +0%, -14%)")
    rate_val = int(rate[:-1])
    if not -50 <= rate_val <= 100:
        raise ValueError("rate out of range (-50%..+100%)")

    if not isinstance(pitch, str) or not _pitch_re.fullmatch(pitch):
        raise ValueError("invalid pitch format (expected e.g. +0Hz, -2Hz)")
    pitch_val = int(pitch[:-2])
    if not -50 <= pitch_val <= 50:
        raise ValueError("pitch out of range (-50Hz..+50Hz)")

    if not isinstance(out, str) or not out.strip():
        raise ValueError("out path must be a non-blank string")
    if os.path.islink(out):
        raise ValueError("out path cannot be a symlink")

    # ---------- network setup ----------
    sock = tunnel() if proxy_url() else None
    url = (
        f"{WSS_URL}&ConnectionId={connect_id()}"
        f"&Sec-MS-GEC={DRM.generate_sec_ms_gec()}"
        f"&Sec-MS-GEC-Version={SEC_MS_GEC_VERSION}"
    )
    headers = DRM.headers_with_muid(WSS_HEADERS)
    headers.pop("Sec-WebSocket-Version", None)
    headers["Accept-Encoding"] = "gzip, deflate"

    ca_file = os.environ.get("SSL_CERT_FILE")
    ssl_context = ssl.create_default_context(
        cafile=ca_file if ca_file and os.path.isfile(ca_file) else None
    )

    kwargs = {"ssl": ssl_context, "additional_headers": headers, "max_size": 4 * 1024 * 1024}
    if sock is not None:
        kwargs.update(sock=sock, server_hostname="speech.platform.bing.com")

    audio = bytearray()
    try:
        async with websockets.connect(url, **kwargs) as ws:
            await ws.send(
                "X-Timestamp:" + date_to_string()
                + "\r\nContent-Type:application/json; charset=utf-8\r\n"
                + "Path:speech.config\r\n\r\n"
                + '{"context":{"synthesis":{"audio":{"metadataoptions":'
                + '{"sentenceBoundaryEnabled":"false","wordBoundaryEnabled":"true"},'
                + '"outputFormat":"audio-24khz-48kbitrate-mono-mp3"}}}}'
            )
            cfg = TTSConfig(
                voice=voice, rate=rate, volume="+0%", pitch=pitch,
                boundary="WordBoundary"
            )
            ssml = mkssml(cfg, text)
            await ws.send(ssml_headers_plus_data(connect_id(), date_to_string(), ssml))

            async def recv_loop():
                nonlocal audio
                async for msg in ws:
                    if isinstance(msg, bytes):
                        if len(msg) < 2:
                            raise ValueError("malformed binary frame")
                        hlen = int.from_bytes(msg[:2], "big")
                        if 2 + hlen > len(msg):
                            raise ValueError("malformed binary frame")
                        header = msg[2 : 2 + hlen]
                        # Parse header lines exactly.
                        try:
                            header_text = header.decode("utf-8", "strict")
                        except UnicodeDecodeError:
                            raise ValueError("malformed binary frame header")
                        lines = header_text.split("\r\n")
                        is_audio = False
                        for line in lines:
                            if line == "Path:audio":
                                is_audio = True
                                break
                        if is_audio:
                            audio.extend(msg[2 + hlen :])
                            if len(audio) > 20 * 1024 * 1024:
                                raise ValueError("audio exceeds 20 MB")
                    else:
                        # Exact Path line check.
                        if isinstance(msg, str):
                            for line in msg.split("\r\n"):
                                if line == "Path:turn.end":
                                    return

            await asyncio.wait_for(recv_loop(), timeout=120)
    finally:
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass

    # ---------- audio validation ----------
    if len(audio) < 2000:
        raise RuntimeError("TTS khaali/chhoti audio")
    if not (audio.startswith(b"ID3") or (
        len(audio) >= 2 and audio[0] == 0xFF and (audio[1] & 0xE0) == 0xE0
    )):
        raise RuntimeError("received data is not MP3 audio")

    # ---------- atomic write ----------
    out_abs = os.path.abspath(out)
    out_dir = os.path.dirname(out_abs)
    os.makedirs(out_dir, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=out_dir, suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(bytes(audio))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, out_abs)
    except Exception:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise

    print(out_abs, len(audio))


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) not in (3, 4, 5):
        print(
            "usage: edge_tts_tunnel.py TEXT VOICE OUT [RATE] [PITCH]",
            file=sys.stderr,
        )
        sys.exit(2)
    text, voice, out = args[0], args[1], args[2]
    rate = args[3] if len(args) >= 4 else "+0%"
    pitch = args[4] if len(args) >= 5 else "+0Hz"
    try:
        asyncio.run(synth(text, voice, out, rate, pitch))
    except Exception as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(1)
```

## New test — pipeline/tests/test_edge_tts_tunnel_hardening_15dec.py
```python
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


class TestProxyUrl(unittest.TestCase):
    def setUp(self):
        for k in ("https_proxy", "HTTPS_PROXY", "http_proxy", "HTTP_PROXY"):
            os.environ.pop(k, None)

    def tearDown(self):
        for k in ("https_proxy", "HTTPS_PROXY", "http_proxy", "HTTP_PROXY"):
            os.environ.pop(k, None)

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

    def test_clean_proxy_rejects_bad_port(self):
        with self.assertRaises(ValueError):
            mod._clean_proxy("http://127.0.0.1:0")
        with self.assertRaises(ValueError):
            mod._clean_proxy("http://127.0.0.1:65536")


class TestTunnel(unittest.TestCase):
    def tearDown(self):
        for k in ("https_proxy", "HTTPS_PROXY", "http_proxy", "HTTP_PROXY"):
            os.environ.pop(k, None)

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


class TestSynthValidation(unittest.TestCase):
    def _run(self, **kwargs):
        kwargs.setdefault("text", "नमस्ते दुनिया")
        kwargs.setdefault("voice", "hi-IN-SwaraNeural")
        kwargs.setdefault("out", os.path.join(tempfile.gettempdir(), "test_out.mp3"))
        kwargs.setdefault("rate", "+0%")
        kwargs.setdefault("pitch", "+0Hz")
        return asyncio.run(mod.synth(**kwargs))

    def test_valid_hinglish_text_ok(self):
        # Should raise only because network is unavailable; but validation
        # must pass first, so we expect a network error, not a validation error.
        with self.assertRaises(Exception) as ctx:
            self._run(text="नमस्ते दुनिया hello world")
        self.assertNotIn("forbidden", str(ctx.exception))
        self.assertNotIn("invalid", str(ctx.exception).lower())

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
        with self.assertRaises(Exception) as ctx:
            self._run(text="line1\nline2\tok")
        self.assertNotIn("forbidden", str(ctx.exception))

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
```
