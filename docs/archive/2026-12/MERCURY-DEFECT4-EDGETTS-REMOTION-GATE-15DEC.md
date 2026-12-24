# Mercury Defect-4 gate — edge_tts_tunnel.py + remotion_render.py (15 Dec 2026)

Status: **apply-ready draft, asal pipeline mein apply NAHI** (apply worker alag chal raha hai).
Mercury kul 17,526 token (15,472 + corrected micro 2,054).
Pehla draft probe 55/57 — https proxy accept (plaintext CONNECT se chal hi nahi sakta)
aur port 0 accept, dono chook. Corrected micro round Mercury ne `_clean_proxy` ka
return type tuple karke contract tod diya, isliye reject; Muse ki 2-line safai
(scheme sirf http, port 1..65535) ke baad **probe 57/57 PASS**.
Repo test draft copy par: test_edge_tts_runner PASS, test_backend_def Remotion
test_dry_run_taala_band OK. CLI galat args par usage + exit 2 (stub deps ke saath).
Note: VM par websockets/edge_tts installed nahi, isliye asal TTS network run nahi hua —
fake websocket se happy/garbage/tiny/malformed frame jaanche gaye.

## edge_tts_tunnel.py — kya band hua
- proxy_url: sirf http scheme, hostname lazmi, userinfo reject (credential echo nahi),
  port 1..65535, control/whitespace reject; runner bina proxy direct barkarar.
- tunnel: CONNECT jawab HTTP 200 lazmi (403 reject + socket band), header cap 16KB,
  proxy jawab print band.
- synth validation network se pehle: text non-blank/5000/control, voice ll-CC-NameNeural,
  rate -50..+100%, pitch -50..+50Hz, out symlink reject.
- Receive: 120s timeout, audio cap 20MB, malformed frame loud fail, sirf Path:audio header.
- Audio: <2000 "TTS khaali" barkarar + MP3 magic (ID3/frame-sync) lazmi, garbage reject;
  atomic temp+replace, fail par purani file barkarar, temp litter nahi.
- Source-test substrings barkarar: `sock = tunnel() if proxy_url() else None`, `TTS khaali`.

## remotion_render.py — kya band hua
- env mapping lazmi, enabled sirf exact "true"; composition/props/out/timeout strict.
- props: dict lazmi, allow_nan=False, 64KB cap, secret-looking key (nested bhi) reject
  kyunki props argv par jata hai.
- out .mp4 lazmi, symlink reject; render temp file par, ftyp+non-zero jaanch ke baad
  hi replace; fail/timeout par purani file barkarar, temp saaf.
- Subprocess env se secret-looking keys strip; stderr error scrubbed + capped;
  OSError par error dict. Dry-run zero subprocess, props command mein redacted barkarar.
- .bin/remotion symlink chalega par resolved target node_modules ke andar hi ho.

Apply note: dono poori file replacement hain, interface/dict shape purane jaise.
Agla gap: telegram_alert.py + telegram_chat_id.py, phir whisper_captions bacha hissa.
Kuch post/deploy/push nahi hua, posting taale band.

## pipeline/edge_tts_tunnel.py (poori replacement)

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
```

## pipeline/remotion_render.py (poori replacement)

```python
"""Remotion template wiring — hardened version.

Behaviour is unchanged except stricter validation, secret scrubbing,
atomic MP4 verification, and a clean error-dict return path.
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Mapping


ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "remotion")
COMPOSITIONS = ("HookCard", "WordCaption", "BeforeAfter")

_SECRET_WORDS = ("token", "secret", "password", "api_key", "apikey", "authorization")


def _normalize_env(env):
    if env is None:
        return dict(os.environ)
    if isinstance(env, Mapping):
        return dict(env)
    raise ValueError("env must be a mapping or None")


def _contains_secret_key(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(k, str):
                kl = k.lower().replace("-", "_")
                if any(word in kl for word in _SECRET_WORDS):
                    return True
            if _contains_secret_key(v):
                return True
    elif isinstance(obj, list):
        return any(_contains_secret_key(x) for x in obj)
    return False


def _scrub(text):
    if not text:
        return ""
    # Redact common secret-looking assignments, leave everything else.
    text = re.sub(
        r"(?i)\b(token|secret|password|api[_-]?key|authorization)\b[=:]\s*\S+",
        r"\1=[REDACTED]",
        text,
    )
    return text[-400:]


def status(env=None):
    env = _normalize_env(env)

    installed = False
    bin_path = os.path.join(ROOT, "node_modules", ".bin", "remotion")
    if os.path.exists(bin_path):
        if os.path.islink(bin_path):
            real = os.path.realpath(bin_path)
            nm_root = os.path.join(ROOT, "node_modules")
            installed = real.startswith(nm_root + os.sep)
        else:
            installed = os.path.isfile(bin_path)

    return {
        "project": os.path.isdir(os.path.join(ROOT, "src")),
        "node": bool(shutil.which("node")),
        "installed": installed,
        "enabled": env.get("REMOTION_ENABLED") == "true",
        "compositions": list(COMPOSITIONS),
        "note": (
            "taiyaar hai"
            if installed
            else "node_modules nahi hai — ek baar haath se: "
            "cd remotion && npm install (Chromium pehle render "
            "par download hoga)"
        ),
    }


def render(composition, props, out_mp4, env=None, timeout=900):
    """Render a Remotion composition.

    Returns error dict on any subprocess/validation failure that does not
    represent a caller mistake. Raises ValueError for invalid arguments.
    """
    if composition not in COMPOSITIONS:
        raise ValueError(f"composition {composition!r} nahi hai — {COMPOSITIONS} mein se chuno")

    env = _normalize_env(env)

    # props validation
    if props is None:
        props = {}
    if not isinstance(props, dict):
        raise ValueError("props must be a dict or None")
    if _contains_secret_key(props):
        raise ValueError("props contain secret-looking keys; these are not allowed on argv")
    try:
        props_json = json.dumps(props, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as e:
        raise ValueError("props must be JSON-serializable (allow_nan=False)") from e
    if len(props_json.encode("utf-8")) > 65536:
        raise ValueError("props serialized size exceeds 64KB")

    # out_mp4 validation
    if not isinstance(out_mp4, str) or not out_mp4.strip():
        raise ValueError("out_mp4 must be a non-blank string")
    if not out_mp4.lower().endswith(".mp4"):
        raise ValueError("out_mp4 must end with .mp4")
    if os.path.islink(out_mp4):
        raise ValueError("out_mp4 cannot be a symlink")

    # timeout validation
    if isinstance(timeout, bool) or not isinstance(timeout, int) or not 1 <= timeout <= 3600:
        raise ValueError("timeout must be an int in 1..3600")

    out_abs = os.path.abspath(out_mp4)
    out_dir = os.path.dirname(out_abs)

    # -- dry run / gate checks --
    st = status(env)
    if not st["enabled"]:
        return {
            "dry_run": True,
            "composition": composition,
            "command": " ".join(
                ["npx", "remotion", "render", "src/index.ts", composition, out_abs]
            ) + " --props=<json>",
            "note": "REMOTION_ENABLED=true nahi hai — dry-run, render nahi hua "
                    "(FFmpeg template roz ka raasta hai)",
        }
    if not st["installed"]:
        return {"error": "Remotion installed nahi hai — ek baar haath se "
                         "cd remotion && npm install karo; khud install nahi hoga "
                         "(bhaari download, GH minute)"}
    if not st["node"]:
        return {"error": "node is machine par nahi hai"}

    # -- subprocess environment: strip secrets from os.environ --
    proc_env = {}
    for k, v in os.environ.items():
        kl = k.lower().replace("-", "_")
        if any(word in kl for word in _SECRET_WORDS):
            continue
        proc_env[k] = v
    proc_env.setdefault("PATH", "/usr/bin:/bin")
    proc_env.setdefault("HOME", os.path.expanduser("~"))

    # -- temp output in same directory (atomic final replace) --
    os.makedirs(out_dir, exist_ok=True)
    fd, temp_path = tempfile.mkstemp(dir=out_dir, suffix=".mp4")
    os.close(fd)

    cmd = [
        "npx", "remotion", "render", "src/index.ts", composition,
        temp_path, "--props=" + props_json,
    ]

    try:
        r = subprocess.run(
            cmd, cwd=ROOT, env=proc_env,
            capture_output=True, text=True, timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        if os.path.exists(temp_path):
            os.unlink(temp_path)
        return {"error": f"Remotion render {timeout}s mein nahi hua"}
    except (subprocess.SubprocessError, OSError) as e:
        if os.path.exists(temp_path):
            os.unlink(temp_path)
        return {"error": f"Remotion subprocess error: {_scrub(str(e))}"}

    if r.returncode != 0:
        if os.path.exists(temp_path):
            os.unlink(temp_path)
        combined = _scrub((r.stderr or "") + (r.stdout or ""))
        return {"error": "Remotion render fail: " + combined}

    # Verify temp file is a real non-empty MP4
    if not os.path.isfile(temp_path) or os.path.getsize(temp_path) == 0:
        if os.path.exists(temp_path):
            os.unlink(temp_path)
        return {"error": "Remotion chala par file bani nahi"}

    try:
        with open(temp_path, "rb") as f:
            head = f.read(12)
        if len(head) < 8 or head[4:8] != b"ftyp":
            raise ValueError("not ftyp")
    except (OSError, ValueError):
        if os.path.exists(temp_path):
            os.unlink(temp_path)
        return {"error": "Output is not a valid MP4 file"}

    # Atomic replace of final output
    try:
        os.replace(temp_path, out_abs)
    except OSError:
        if os.path.exists(temp_path):
            os.unlink(temp_path)
        return {"error": "Could not replace output MP4"}

    return {
        "dry_run": False,
        "composition": composition,
        "file": out_abs,
        "bytes": os.path.getsize(out_abs),
    }
```
