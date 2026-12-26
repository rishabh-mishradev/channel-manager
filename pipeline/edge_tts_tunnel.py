import asyncio
import ipaddress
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
# ZWNJ/ZWJ (U+200C/U+200D) is list mein nahi: Hindi conjunct mein virama
# ke baad ye asal shaping control hain (ZWJ = half-form/ligature roop,
# ZWNJ = explicit halant, ligature rok) — inhe band karne se sahi Hindi
# line TTS par fail ho jayegi. Isliye ye sirf Devanagari ke bilkul paas
# allow hain; Latin/standalone mein forbidden hi rahenge.
_FORBIDDEN_TEXT_RANGES = (
    (0x00, 0x08),   # \x00-\x08
    (0x0B, 0x0C),   # \x0b-\x0c
    (0x0E, 0x1F),   # \x0e-\x1f
    (0x7F, 0x9F),   # DEL + C1 controls
    (0x200B, 0x200B),  # zero-width space
    (0x200E, 0x200F),  # left-to-right / right-to-left mark
    (0x202A, 0x202E),  # bidi embeddings/overrides
    (0x2060, 0x206F),  # word joiner, invisible operators
    (0xFEFF, 0xFEFF),  # BOM / zero-width no-break space
    (0xD800, 0xDFFF),  # lone surrogates
)
_DEVANAGARI_RANGES = ((0x0900, 0x097F), (0xA8E0, 0xA8FF), (0x1CD0, 0x1CFF))

# Channel pace profile (Batch26 lane E, 15 Dec 2026). Naam asal code
# wale hain: snap (=SnapBakchod), ramtech (=RamTech Labs),
# editing (=FrameWala). Shayari snap par hai, editing/FrameWala par
# NAHI — draft ki woh galti yahan sudhri hai, aur shayari/bakchodi
# kind editing/ramtech par maangna ValueError hai taaki galti chup-
# chaap dusre channel ki pace na ban jaye.
# Rate/pitch asal chalte profile se liye hain (reel_factory
# VOICE_PROFILES): shayari -8%/+2Hz, bakchodi -4%/+0Hz. Draft ke
# anumaanit +15% comedy / -10% FrameWala-shayari reject — asal
# comedy dheemi hi chalti hai, tez karne se sar-sar badhega.
# RamTech/FrameWala par abhi voiceover profile hai hi nahi (bed
# chalta hai), isliye wahan neutral default (+0%/+0Hz) hai, koi
# invented pace nahi. Sar-sar kam karne ka asal jod shayari mein
# har misre ke baad thahraav hai (prepare_pace_text), sirf rate nahi.
CHANNEL_PACE_PROFILES = {
    "snap": {
        "shayari": {"rate": "-8%", "pitch": "+2Hz", "pause_lines": True},
        "bakchodi": {"rate": "-4%", "pitch": "+0Hz", "pause_lines": False},
    },
    "ramtech": {
        "ramtech": {"rate": "+0%", "pitch": "+0Hz", "pause_lines": False},
    },
    "editing": {
        "editing": {"rate": "+0%", "pitch": "+0Hz", "pause_lines": False},
    },
}
# Asal code mein snap comedy ko bakchodi bhi kehte hain
# (channel_manifest weekly mein "comedy", reel_factory mein
# "bakchodi") — dono ek hi profile par jayein.
_KIND_ALIASES = {"comedy": "bakchodi"}
_DEFAULT_KIND = {"snap": "shayari", "ramtech": "ramtech",
                 "editing": "editing"}


def channel_pace_profile(channel, kind=None):
    """(channel, kind) ka pace profile copy mein do.

    snap bina kind ke shayari pace par jata hai (dheema = sar-sar
    surakshit); bakchodi ke liye kind spasht dena hoga. Ajnabi
    channel/kind par ValueError — silent default invented channel
    ki galti chhupa deta."""
    if not isinstance(channel, str) or channel not in CHANNEL_PACE_PROFILES:
        raise ValueError(f"unknown channel: {channel!r} "
                         "(snap/ramtech/editing)")
    if kind is None:
        kind = _DEFAULT_KIND[channel]
    if not isinstance(kind, str):
        raise ValueError(f"unknown kind: {kind!r}")
    kind = _KIND_ALIASES.get(kind.strip().lower(), kind.strip().lower())
    prof = CHANNEL_PACE_PROFILES[channel].get(kind)
    if prof is None:
        raise ValueError(f"kind {kind!r} channel {channel!r} par nahi hai")
    return {"channel": channel, "kind": kind, **prof}


# Line ke aakhir mein ye ho toh thahraav pehle se hai, danda dobara nahi.
_LINE_END_PUNCT = "।.!?…,:;"


def prepare_pace_text(text, channel, kind=None):
    """Shayari (sirf snap) mein har misre ke baad thahraav jodo.

    Jo line terminal punctuation par khatm nahi hoti, uske aakhir
    mein danda (।) lagta hai taaki Edge TTS misron ko ek saans mein
    sar-sar na bole. Baaki channel/kind par text jaise-ka-taisa.
    Devanagari ZWJ/ZWNJ ko haath nahi lagta — koi strip/normalize
    nahi, aur jo line ZWJ/ZWNJ par khatm ho (adhoora conjunct) us
    par danda nahi lagta warna shaping tootegi. Forbidden char
    yahan saaf NAHI hote; synth ki jaanch unhe waise hi rokegi.
    Idempotent hai: dobara chalane par dusra danda nahi lagta."""
    prof = channel_pace_profile(channel, kind)
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    if not prof["pause_lines"]:
        return text
    out_lines = []
    for line in text.split("\n"):
        core = line.rstrip(" \t\r")
        tail = line[len(core):]
        if (not core or core[-1] in _LINE_END_PUNCT
                or ord(core[-1]) in (0x200C, 0x200D)):
            out_lines.append(line)
        else:
            out_lines.append(core + "।" + tail)
    return "\n".join(out_lines)


def _is_devanagari(ch):
    return bool(ch) and any(lo <= ord(ch) <= hi
                            for lo, hi in _DEVANAGARI_RANGES)


def _contains_forbidden_char(ch, prev="", nxt=""):
    cp = ord(ch)
    if cp in (0x200C, 0x200D):  # ZWNJ/ZWJ: sirf Hindi conjunct context
        return not (_is_devanagari(prev) or _is_devanagari(nxt))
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
        if ord(ch) <= 32 or ord(ch) == 127 or ord(ch) > 126:
            raise ValueError("invalid proxy URL")
    if "?" in value or "#" in value:
        raise ValueError("invalid proxy URL")
    try:
        p = urlparse(value)
        host = p.hostname
    except ValueError:
        raise ValueError("invalid proxy URL") from None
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
    if not host:
        raise ValueError("invalid proxy URL")
    if ":" in host:
        # Valid bracketed IPv6 literal allow (bina zone ke); zone
        # (%25eth0), bina bracket, ya galat literal reject.
        if ("%" in value or not p.netloc.startswith("[")
                or "]" not in p.netloc):
            raise ValueError("invalid proxy URL")
        try:
            ipaddress.IPv6Address(host)
        except ValueError:
            raise ValueError("invalid proxy URL") from None
    else:
        # Reject percent-encoding, brackets (IPv4 literal bracket mein
        # nahi), underscores, non-ascii.
        if ("%" in host or "[" in p.netloc or "]" in p.netloc
                or "_" in host):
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


async def synth(text, voice, out, rate="+0%", pitch="+0Hz",
                channel=None, kind=None):
    # Channel diya ho toh pace profile lagega: jo rate/pitch caller
    # ne default par chhoda hai woh profile se bharega, spasht diya
    # hua (non-default) rate/pitch profile ko override karega.
    # Neutral (+0%/+0Hz) zabardasti chahiye toh channel mat do.
    # Channel na ho toh purana vyavhaar bilkul waisa hi hai —
    # reel_factory jaise caller apna rate/pitch khud dete hain.
    if channel is not None or kind is not None:
        prof = channel_pace_profile(channel, kind)
        if rate == "+0%":
            rate = prof["rate"]
        if pitch == "+0Hz":
            pitch = prof["pitch"]
        if isinstance(text, str):
            text = prepare_pace_text(text, channel, kind)
    # ---------- input validation (before any network) ----------
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-blank string")
    if len(text) > 5000:
        raise ValueError("text exceeds 5000 characters")
    for i, ch in enumerate(text):
        prev = text[i - 1] if i else ""
        nxt = text[i + 1] if i + 1 < len(text) else ""
        if _contains_forbidden_char(ch, prev, nxt):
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
    # WordBoundary metadata: caption ki asal timing yahin se aati hai
    # (27 Dec jad — pehle ye phenk diya jata tha, caption andaze par
    # chalta tha). Metadata gadbad ho toh awaaz phir bhi bachegi.
    boundary_words = []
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
                            head, _, body = msg.partition("\r\n\r\n")
                            for line in head.split("\r\n"):
                                if line == "Path:turn.end":
                                    return
                                if line == "Path:audio.metadata" and body:
                                    try:
                                        from caption_timing import (
                                            parse_boundary_payload)
                                        boundary_words.extend(
                                            parse_boundary_payload(body))
                                    except Exception as _bexc:
                                        print("word-boundary parse fail: "
                                              + type(_bexc).__name__,
                                              file=sys.stderr)

            await asyncio.wait_for(recv_loop(), timeout=120)
    finally:
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass  # C49:CLEANUP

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

    # Asal word timing sidecar (caption_timing.load_sidecar padhta
    # hai). Likhnna fail ho toh awaaz phir bhi safal — caption
    # estimate par jayega aur source mein woh saaf dikhega.
    if boundary_words:
        try:
            import json as _json
            _side = out_abs + ".words.json"
            _fd, _tmp = tempfile.mkstemp(dir=out_dir, suffix=".tmp")
            try:
                with os.fdopen(_fd, "w", encoding="utf-8") as _f:
                    _json.dump({"source": "edge-word-boundary",
                                "words": boundary_words[:200]}, _f,
                               ensure_ascii=False)
                os.replace(_tmp, _side)
            except Exception:
                if os.path.exists(_tmp):
                    os.unlink(_tmp)
                raise
        except Exception as _sexc:
            print("word-boundary sidecar fail: "
                  + type(_sexc).__name__, file=sys.stderr)

    print(out_abs, len(audio))


def _parse_cli_args(args):
    """TEXT VOICE OUT [RATE] [PITCH] [--channel CH] [--kind KIND].

    Purana positional roop bilkul waisa hi chalta hai; channel/kind
    flag subprocess caller ko pace profile tak pahunchata hai.
    Ajnabi ya dohra flag ValueError — chup-chaap ignore nahi."""
    positional, channel, kind = [], None, None
    i = 0
    while i < len(args):
        arg = args[i]
        if arg in ("--channel", "--kind"):
            if i + 1 >= len(args):
                raise ValueError(f"{arg} ke baad value chahiye")
            if arg == "--channel":
                if channel is not None:
                    raise ValueError("--channel do baar diya")
                channel = args[i + 1]
            else:
                if kind is not None:
                    raise ValueError("--kind do baar diya")
                kind = args[i + 1]
            i += 2
        elif arg.startswith("--"):
            raise ValueError(f"unknown flag: {arg}")
        else:
            positional.append(arg)
            i += 1
    if len(positional) not in (3, 4, 5):
        raise ValueError(
            "usage: edge_tts_tunnel.py TEXT VOICE OUT [RATE] [PITCH] "
            "[--channel snap|ramtech|editing] [--kind KIND]")
    return {
        "text": positional[0], "voice": positional[1],
        "out": positional[2],
        "rate": positional[3] if len(positional) >= 4 else "+0%",
        "pitch": positional[4] if len(positional) >= 5 else "+0Hz",
        "channel": channel, "kind": kind,
    }


if __name__ == "__main__":
    try:
        cli = _parse_cli_args(sys.argv[1:])
    except ValueError as e:
        print(str(e), file=sys.stderr)
        sys.exit(2)
    try:
        asyncio.run(synth(cli["text"], cli["voice"], cli["out"],
                          cli["rate"], cli["pitch"],
                          channel=cli["channel"], kind=cli["kind"]))
    except Exception as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(1)
