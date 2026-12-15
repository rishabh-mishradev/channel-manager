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


def _clean_proxy(value):
    for ch in value:
        if ch <= " " or ord(ch) < 32:
            raise ValueError("invalid proxy URL")
    p = urlparse(value)
    if p.scheme != "http":
        raise ValueError("invalid proxy URL")
    if not p.hostname:
        raise ValueError("invalid proxy URL")
    if p.username is not None or p.password is not None:
        raise ValueError("invalid proxy URL")
    try:
        if p.port is not None and not 1 <= p.port <= 65535:
            raise ValueError
    except ValueError:
        raise ValueError("invalid proxy URL") from None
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
        status_part = buf[: buf.index(b"\r\n")].decode("latin-1", "replace")
        parts = status_part.split(" ")
        if len(parts) < 2 or parts[1] != "200":
            code = parts[1] if len(parts) >= 2 else "???"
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
        if ord(ch) < 32 and ch not in "\n\t":
            raise ValueError("text contains forbidden control characters")

    if not isinstance(voice, str) or not _voice_re.match(voice):
        raise ValueError("invalid voice format (expected ll-CC-NameNeural)")

    if not isinstance(rate, str) or not _rate_re.match(rate):
        raise ValueError("invalid rate format (expected e.g. +0%, -14%)")
    rate_val = int(rate[:-1])
    if not -50 <= rate_val <= 100:
        raise ValueError("rate out of range (-50%..+100%)")

    if not isinstance(pitch, str) or not _pitch_re.match(pitch):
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

    kwargs = {"ssl": ssl_context, "additional_headers": headers, "max_size": None}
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
                        if b"Path:audio" in header:
                            audio.extend(msg[2 + hlen :])
                            if len(audio) > 20 * 1024 * 1024:
                                raise ValueError("audio exceeds 20 MB")
                    else:
                        if "Path:turn.end" in msg:
                            break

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
