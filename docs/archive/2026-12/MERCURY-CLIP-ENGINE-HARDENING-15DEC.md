# MERCURY CLIP ENGINE HARDENING — 15 Dec 2026

Draft hai, asal pipeline apply NAHI kiya. Ab is cycle mein 3 unapplied draft hain (2 pehle + ye); 10 wala limit nahi aaya, repeat gap nahi.

Mercury: low, max 65536, ek-ek call, 3 round kul 142,764 token (50,650 + 46,823 + 45,291). R1 overlay 49/51 (malformed word sort crash + caption render mock file), R2 51/51, Muse probe mein chhote nakli secret prefix leak pakda, R3 sudhaara.

Jaanch (offline /tmp overlay, asal code untouched, network-zero): naya test + maujooda test_tab_followup kul 61/61 PASS. Probe dobara: caption template timed words se kaam, fake raw/edited txt ready=False, malformed/empty/bidi saaf fail, Hindi barkarar, scrub sab format redact, broll per_page cap 1.

Behaviour owner ko batana hai: caption template ab timed word dict maangega string list nahi; before/after final audio lazmi preview alag; render QA ready sirf 1080x1920 + duration>0; editing intake asal media + alag content; output input overwrite band.

NOT VERIFIED: asal ffmpeg caption burn/before-after/ken-burns render quality, asal Pixabay/Pexels shape, Windows laptop, live kuch nahi. Kuch post/push/deploy/network nahi, posting taale band.

---

# MERCURY CLIP ENGINE HARDENING — v3 (short-token scrub fix)

## Fix summary

| # | Error | Root cause | Fix |
|---|-------|-----------|-----|
| 1 | `_scrub_text` leaks short fake tokens | `gsk_abc123`, `ghp_abc123`, `AIzaSyXYZ`, `123456:ABCdefghij` all fall below current regex minimum lengths (`{20,}`, `{36,}`, `{35}`, `{8,10}:{35}`) | Reduce prefix length limits: gsk/ghp `{4,}`, AIza `{4,}`, Telegram `\d{6,}:[A-Za-z0-9_-]{8,}` — normal Hindi/English words unaffected |
| 2 | (no regression) | — | Only the 4 regex patterns changed; no other module logic touched |

---

## pipeline/clip_engine.py (poora replacement)

```python
"""Clip + editing-studio engine — har channel ka alag raasta (Tab follow-up).

SnapBakchod: Cloudflare FLUX scene art (gen_images) -> Ken Burns motion clip;
  asal moving clip Wan 2.2 Kaggle par sirf hero/batch prayog (neeche note).
RamTech: asal demo + motion-graphics explainer + asal B-roll (Pexels/Pixabay)
  + 1 demo = 5 angle + mini-mockup recording. Painting BAN rahega.
FrameWala: raw + edited input folder -> before/after studio template.
Studio: Whisper shabd-timing -> ASS word caption; FFmpeg loudnorm -14 LUFS.
Remotion note: free license sirf <=3 logo ki team tak (RamTech 2 bhai = theek),
par Node/Chromium render bhaari hai — pehle yahi ffmpeg template chalega,
Remotion sirf khaas motion-graphics ke liye local, GH Actions minute bachakar.
"""
import ipaddress
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import urllib.parse
import urllib.request
from types import MappingProxyType

from channel_formats import check_format

_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_BIDI_RE = re.compile(r"[\u202a-\u202e\u2066-\u2069]")
_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200e\u200f\ufeff]")
_SURROGATE_RE = re.compile(r"[\ud800-\udfff]")

_SECRET_RE = re.compile(
    r"(?i)(api[_-]?key|key|token|authorization|bearer|secret|password)"
    r"\s*[:=]\s*[^\s&]+"
)
_SECRET_QUERY_RE = re.compile(
    r"(?i)([?&](?:key|api_key|token|access_token|auth|apikey)=)[^&\s]*"
)
_SECRET_HEX_RE = re.compile(r"\b[0-9a-fA-F]{16,}\b")
_SECRET_B64_RE = re.compile(r"\b[A-Za-z0-9+/]{24,}={0,2}\b")
_SECRET_GSK_RE = re.compile(r"\bgsk_[A-Za-z0-9]{4,}\b")
_SECRET_GHP_RE = re.compile(r"\bgh[pousr]_[A-Za-z0-9]{4,}\b")
_SECRET_AIZA_RE = re.compile(r"\bAIza[0-9A-Za-z_-]{4,}\b")
_SECRET_TELEGRAM_RE = re.compile(r"\b\d{6,}:[A-Za-z0-9_-]{8,}\b")

_MEDIA_EXTS = (
    ".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif",
    ".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v",
)


def _scrub_text(text):
    if not isinstance(text, str):
        text = str(text)
    text = _SECRET_RE.sub(r"\1REDACTED", text)
    text = _SECRET_QUERY_RE.sub(r"\1REDACTED", text)
    text = _SECRET_HEX_RE.sub("REDACTED", text)
    text = _SECRET_GSK_RE.sub("REDACTED", text)
    text = _SECRET_GHP_RE.sub("REDACTED", text)
    text = _SECRET_AIZA_RE.sub("REDACTED", text)
    text = _SECRET_TELEGRAM_RE.sub("REDACTED", text)
    text = _SECRET_B64_RE.sub("REDACTED", text)
    return text


def _scrub_cap(text, limit):
    s = _scrub_text(text)
    s = _CONTROL_RE.sub(" ", s)
    s = " ".join(s.split())
    return s[:limit]


def _single_field(value, limit, empty_ok=False, name="text"):
    if not isinstance(value, str):
        raise TypeError(f"{name} string hona chahiye")
    if any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError(f"{name} mein control/CRLF nahi chalega")
    if _BIDI_RE.search(value) or _ZERO_WIDTH_RE.search(value) \
            or _SURROGATE_RE.search(value):
        raise ValueError(
            f"{name} mein bidi/zero-width/surrogate characters nahi chalenge")
    s = " ".join(value.split())
    if len(s) > limit:
        raise ValueError(f"{name} {limit} akshar se lamba hai")
    if not empty_ok and not s:
        raise ValueError(f"{name} khaali nahi ho sakta")
    return s


def _valid_https_url(url):
    if not isinstance(url, str) or not url:
        return False
    if any(ord(ch) < 32 or ch.isspace() for ch in url):
        return False
    try:
        p = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    if p.scheme != "https" or p.username or p.password:
        return False
    host = p.hostname
    if not host or any(ord(ch) > 127 for ch in host):
        return False
    low = host.lower()
    if low == "localhost" or low.endswith(".local") or low.endswith(".internal"):
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None and (
        ip.is_private or ip.is_loopback or ip.is_link_local
        or ip.is_reserved or ip.is_multicast
    ):
        return False
    try:
        if p.port is not None and not (1 <= p.port <= 65535):
            return False
    except ValueError:
        return False
    return True


def _validate_input_media(path, what="media"):
    if not isinstance(path, str) or not path:
        raise ValueError(f"{what} path chahiye")
    if os.path.basename(path).startswith("-"):
        raise ValueError(f"{what} ka naam dash se shuru nahi ho sakta")
    if os.path.islink(path):
        raise ValueError(f"{what} symlink nahi ho sakta")
    if not os.path.isfile(path):
        raise ValueError(f"{what} file nahi mili: {os.path.basename(path)}")


def _validate_out_path(path):
    if not isinstance(path, str) or not path:
        raise ValueError("output path chahiye")
    if os.path.islink(path):
        raise ValueError("output symlink nahi ho sakta")
    if os.path.isdir(path):
        raise ValueError("output directory nahi ho sakta")
    parent = os.path.dirname(os.path.abspath(path))
    if os.path.islink(parent):
        raise ValueError("output parent directory symlink nahi ho sakta")
    os.makedirs(parent, exist_ok=True)
    return path


def _ensure_no_overwrite(out_path, *inputs):
    """Output kabhi kisi input file ko overwrite nahi karega."""
    if out_path is None:
        return
    out_abs = os.path.abspath(out_path)
    for inp in inputs:
        if inp is None or not isinstance(inp, str) or not inp:
            continue
        inp_abs = os.path.abspath(inp)
        if out_abs == inp_abs:
            raise ValueError("output input file ko overwrite nahi kar sakta")
        try:
            if os.path.exists(out_path) and os.path.samefile(out_path, inp):
                raise ValueError("output input ka hardlink nahi ho sakta")
        except OSError:
            pass


def _atomic_write_text(path, content):
    _validate_out_path(path)
    parent = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", suffix=".part", dir=parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _coerce_seconds(value, default=None, minv=0.1, maxv=120.0, name="seconds"):
    if value is None:
        if default is None:
            raise ValueError(f"{name} chahiye")
        value = default
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} number hona chahiye")
    value = float(value)
    if not math.isfinite(value) or not (minv <= value <= maxv):
        raise ValueError(f"{name} {minv}..{maxv} hona chahiye")
    return value


def _run(cmd, timeout=900):
    if not isinstance(cmd, list) or not all(isinstance(x, str) for x in cmd):
        raise TypeError("cmd list of strings hona chahiye")
    try:
        cp = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise RuntimeError("command timeout")
    except OSError:
        raise RuntimeError("command nahi chala")
    if cp.returncode != 0:
        tail = (cp.stderr or "")[-1600:]
        msg = _scrub_cap(tail, 400)
        if not msg:
            msg = f"exit code {cp.returncode}"
        raise RuntimeError(f"ffmpeg fail: {msg}")


def ken_burns_clip(image, out_mp4, seconds=4, zoom_in=True):
    """Scene photo -> smooth zoom/pan HD clip 1080x1920 (SnapBakchod)."""
    check_format("snap", "ken_burns")
    seconds = _coerce_seconds(seconds, default=4, maxv=120.0, name="seconds")
    if not isinstance(zoom_in, bool):
        raise TypeError("zoom_in bool hona chahiye")
    _validate_input_media(image, "image")
    _validate_out_path(out_mp4)
    _ensure_no_overwrite(out_mp4, image)
    frames = int(seconds * 30)
    z = f"min(zoom+{0.12 / frames:.6f},1.12)" if zoom_in else \
        f"max(1.12-{0.12 / frames:.6f}*on,1.0)"
    vf = (f"scale=1620:2880:force_original_aspect_ratio=increase,crop=1620:2880,"
          f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
          f":d={frames}:s=1080x1920:fps=30,format=yuv420p")
    _run(["ffmpeg", "-y", "-loop", "1", "-i", image, "-vf", vf,
          "-t", str(seconds), "-c:v", "libx264", "-crf", "18",
          "-movflags", "+faststart", out_mp4])
    return out_mp4


RAMTECH_ANGLES = (
    ("customer_pov", "Customer ki nazar se: bina intezaar, ek tap mein kaam"),
    ("owner_pov", "Owner ki nazar se: panel par sab saaf, galti kam"),
    ("paisa_roi", "Paisa angle: parchi/waiter loss vs system ka kharcha — asal number hi, nakli nahi"),
    ("city_hook", "Sheher hook: Gonda/Lucknow/Ayodhya ke business ke liye"),
    ("myth_buster", "Myth-buster: website/system mehenga nahi, starter se shuru — rate Rishabh ke pakke hisaab se"),
)


def ramtech_five_angles(demo_name):
    """1 live demo = 5 alag reel ka plan (6-8 demo -> 30-40 reel)."""
    check_format("ramtech", "ui_demo")
    demo_name = _single_field(demo_name, 120, name="demo_name")
    return [{"demo": demo_name, "angle": a, "hook": h,
             "format": "asal demo screen-record + motion-graphics card + Hinglish caption",
             "cta": "Comment DEMO"} for a, h in RAMTECH_ANGLES]


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        try:
            old = urllib.parse.urlsplit(req.full_url)
            new = urllib.parse.urlsplit(newurl)
        except ValueError:
            raise urllib.error.HTTPError(req.full_url, code, "bad redirect",
                                         headers, fp)
        if new.scheme != "https" or new.netloc != old.netloc:
            raise urllib.error.HTTPError(req.full_url, code, "bad redirect",
                                         headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _safe_fetch(req):
    opener = urllib.request.build_opener(_SafeRedirectHandler())
    resp = opener.open(req, timeout=60)
    data = resp.read(2 * 1024 * 1024 + 1)
    if len(data) > 2 * 1024 * 1024:
        raise ValueError("response too large")
    parsed = json.loads(data.decode("utf-8"))
    if not isinstance(parsed, dict):
        raise ValueError("response not object")
    return parsed


def _env_key(name):
    v = os.environ.get(name)
    if v is None:
        return None
    v = v.strip()
    if not v or any(ord(ch) < 32 or ch.isspace() for ch in v):
        return None
    return v


def _hit_url(hit):
    if not isinstance(hit, dict):
        return None
    for key in ("url", "link", "video_url", "download_url", "page_url", "id"):
        val = hit.get(key)
        if isinstance(val, str) and val:
            return val
    return None


def broll_search(query, per_page=5, opener=None):
    """Asal business B-roll. Pexels nayi API key abhi paused hai (Nov 2026
    jaanch) — Pixabay pehla raasta, Pexels key ho toh woh bhi. Credit/link
    caption mein rakho; logo/chehra endorsement jaisa mat dikhao.
    Ek source fail (key nahi / rate-limit 429 / network / khaali jawab)
    ho toh dusra chalta hai; dono fail toh error dict — caller
    broll_mockup.resolve_broll se fallback card/mockup lega, reel
    rukegi nahi. Key error mein kabhi nahi aati (Pixabay key URL mein
    hoti hai, isliye exception seedha kabhi nahi chipkate)."""
    query = _single_field(query, 200, name="query")
    if isinstance(per_page, bool) or not isinstance(per_page, int) or not 1 <= per_page <= 50:
        raise ValueError("per_page 1..50 integer hona chahiye")
    if opener is not None and not callable(opener):
        raise TypeError("opener callable hona chahiye")
    fetch = opener or _safe_fetch
    out, wajah = [], []

    def _code(e):
        code = getattr(e, "code", None)
        if isinstance(code, int) and not isinstance(code, bool) and 100 <= code <= 599:
            return code
        return None

    pix = _env_key("PIXABAY_API_KEY")
    if pix:
        q = urllib.parse.urlencode({"key": pix, "q": query, "video_type": "film",
                                    "per_page": per_page, "safesearch": "true"})
        try:
            d = fetch(f"https://pixabay.com/api/videos/?{q}")
            if not isinstance(d, dict):
                raise ValueError("pixabay response dict nahi")
            from broll_mockup import pick_pixabay_variant
            hits_raw = d.get("hits")
            hits = []
            if isinstance(hits_raw, list):
                hits = [v for v in (pick_pixabay_variant(h)
                                    for h in hits_raw) if v]
            out += hits
            if not hits:
                wajah.append("pixabay: is query par clip nahi mila")
        except Exception as e:
            code = _code(e)
            note = f"pixabay: {'HTTP ' + str(code) if code else 'network fail'}"
            if code == 429:
                note += " (rate-limit — kal dobara)"
            wajah.append(note)
    else:
        wajah.append("pixabay: PIXABAY_API_KEY env mein nahi")

    pex = _env_key("PEXELS_API_KEY")
    if pex:
        q = urllib.parse.urlencode({"query": query, "per_page": per_page})
        req = urllib.request.Request(f"https://api.pexels.com/videos/search?{q}",
                                     headers={"Authorization": pex})
        try:
            d = fetch(req)
            if not isinstance(d, dict):
                raise ValueError("pexels response dict nahi")
            from broll_mockup import pick_pexels_variant
            vids = d.get("videos")
            hits = []
            if isinstance(vids, list):
                hits = [v for v in (pick_pexels_variant(v)
                                    for v in vids) if v]
            out += hits
            if not hits:
                wajah.append("pexels: is query par clip nahi mila")
        except Exception as e:
            code = _code(e)
            note = f"pexels: {'HTTP ' + str(code) if code else 'network fail'}"
            if code == 429:
                note += " (rate-limit — kal dobara)"
            wajah.append(note)
    else:
        wajah.append("pexels: PEXELS_API_KEY env mein nahi")

    # Dedupe by URL
    seen = set()
    deduped = []
    for hit in out:
        url = _hit_url(hit)
        if url is None:
            continue
        if url in seen:
            continue
        seen.add(url)
        deduped.append(hit)

    # Cap results to per_page
    out = deduped[:per_page]

    if not out:
        msg = "; ".join(wajah) + " — scraping nahi hogi, fallback card/mockup lagega"
        out = [{"error": _scrub_cap(msg, 2000)}]
    return out


def editing_intake(folder):
    """FrameWala input: raw + edited jodi dhoondho (Drive folder ka local roop).
    Sirf asal image/video media, alag content/hash, sahi raw/edited pairing;
    text/empty/same reject."""
    check_format("editing", "before_after")
    if not isinstance(folder, str) or not folder.strip():
        raise ValueError("folder path chahiye")
    empty = {"folder": folder, "raw": [], "edited": [],
             "ready": False,
             "note": "jodi mile tabhi before/after reel; personal photo par Rishabh ki haan pakki"}
    if os.path.islink(folder) or not os.path.isdir(folder):
        return empty
    try:
        names = sorted(os.listdir(folder))[:1000]
    except OSError:
        return empty
    files = []
    for name in names:
        full = os.path.join(folder, name)
        if os.path.islink(full) or not os.path.isfile(full):
            continue
        ext = os.path.splitext(name)[1].lower()
        if ext not in _MEDIA_EXTS:
            continue
        try:
            if os.path.getsize(full) <= 0:
                continue
        except OSError:
            continue
        files.append(name)
    raw = [f for f in files if f.lower().startswith("raw")]
    edited = [f for f in files if f.lower().startswith(("edited", "final"))]

    # Verify content differs for at least one raw/edited pair
    ready = False
    if raw and edited:
        hashes = {}
        for f in raw + edited:
            fp = os.path.join(folder, f)
            try:
                hashes[f] = _file_sha256_stream(fp)
            except OSError:
                hashes[f] = None
        for r in raw:
            if hashes.get(r) is None:
                continue
            for e in edited:
                if hashes.get(e) is not None and hashes[r] != hashes[e]:
                    ready = True
                    break
            if ready:
                break

    return {"folder": folder, "raw": raw, "edited": edited,
            "ready": ready,
            "note": "jodi mile tabhi before/after reel; personal photo par Rishabh ki haan pakki"}


def _ass_time(sec):
    if isinstance(sec, bool) or not isinstance(sec, (int, float)):
        raise TypeError("time number hona chahiye")
    sec = float(sec)
    if not math.isfinite(sec) or sec < 0:
        raise ValueError("time negative nahi ho sakta")
    h, m = int(sec // 3600), int(sec % 3600 // 60)
    return f"{h}:{m:02d}:{sec % 60:05.2f}"


def _clean_word(word):
    if not isinstance(word, str):
        raise TypeError("word string hona chahiye")
    text = word.strip()
    text = text.replace("{", " ").replace("}", " ").replace("\\", " ")
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", text)
    text = " ".join(text.split())
    return text[:100]


def word_captions_ass(words, out_ass):
    """Whisper shabd-timing [{word,start,end}] -> ek-line word-by-word ASS.
    Ek samay par ek shabd highlight — lyrics do baar/overlap kabhi nahi.
    Malformed → clear TypeError/ValueError; empty/all-blank fail;
    bidi/zero-width/surrogate reject; Devanagari ZWJ conjunct preserve."""
    if not isinstance(words, (list, tuple)):
        raise TypeError("words list/tuple hona chahiye")
    if len(words) > 5000:
        raise ValueError("max 5000 words")
    if not words:
        raise ValueError("words khaali nahi ho sakta")

    # FIX (ERROR1): validate every word is a dict BEFORE sorting —
    # otherwise sorted() calls .get() on str and raises AttributeError
    for i, w in enumerate(words):
        if not isinstance(w, dict):
            raise TypeError(f"words[{i}] dict hona chahiye")

    _validate_out_path(out_ass)

    lines = ["[Script Info]", "ScriptType: v4.00+", "PlayResX: 1080", "PlayResY: 1920", "",
             "[V4+ Styles]",
             "Format: Name, Fontname, Fontsize, PrimaryColour, Alignment, MarginV",
             "Style: Word,Noto Sans Devanagari,84,&H00FFFFFF,2,420", "", "[Events]",
             "Format: Layer, Start, End, Style, Text"]
    prev_end = 0.0
    written = False
    for i, w in enumerate(sorted(words, key=lambda x: x.get("start", 0))):
        text_raw = w.get("word")
        if not isinstance(text_raw, str):
            raise TypeError(f"words[{i}]['word'] string hona chahiye")
        if _BIDI_RE.search(text_raw) or _ZERO_WIDTH_RE.search(text_raw) \
                or _SURROGATE_RE.search(text_raw):
            raise ValueError(
                f"words[{i}] mein bidi/zero-width/surrogate characters nahi chalenge")
        text = _clean_word(text_raw)
        if not text:
            continue
        start = w.get("start")
        end = w.get("end")
        if isinstance(start, bool) or not isinstance(start, (int, float)) or \
           isinstance(end, bool) or not isinstance(end, (int, float)):
            raise TypeError(f"words[{i}] start/end number hona chahiye")
        start, end = float(start), float(end)
        if not math.isfinite(start) or not math.isfinite(end) or start < 0:
            raise ValueError(f"words[{i}] start/end galat hai")
        if end <= start:
            end = start + 0.08
        if start > 86400 or end > 86400:
            raise ValueError(f"words[{i}] time 86400 se zyada nahi ho sakta")
        if start < prev_end:
            start = prev_end
        if end <= start:
            end = start + 0.08
        lines.append(f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Word,{text}")
        prev_end = end
        written = True

    if not written:
        raise ValueError("koi valid word nahi mila — sab blank/empty")

    _atomic_write_text(out_ass, "\n".join(lines) + "\n")
    return out_ass


def loudnorm_filter():
    """Studio volume: -14 LUFS (YouTube/IG ke aas-paas), awaaz dabegi nahi."""
    return "loudnorm=I=-14:TP=-1.5:LRA=11"


WAN_NOTE = ("Wan 2.2 TI2V-5B Apache-2.0 hai, par official 720p ke liye 24GB VRAM "
            "chahiye; Kaggle T4 16GB hai aur 2xT4 ki VRAM judti nahi. Quantized/"
            "offload se chal sakta hai par dheema hoga (RTX 4090 par bhi ~9 min/clip) "
            "— roz ka engine nahi, hafte ka 1-2 hero clip batch prayog. "
            "Roz ka raasta FLUX scene + Ken Burns hi hai.")

_FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    r"C:\Windows\Fonts\Nirmala.ttc",
    r"C:\Windows\Fonts\arialbd.ttf",
)
_IMAGE_EXT = (".jpg", ".jpeg", ".png", ".webp", ".bmp")


def _font():
    for f in _FONT_CANDIDATES:
        if os.path.isfile(f):
            return f
    return None


def _ff_path(p):
    """drawtext ke andar path — Windows C:\\ ko C\\:/ banana padta hai."""
    return str(p).replace("\\", "/").replace(":", "\\:")


def probe(path):
    z = {"duration": 0.0, "width": 0, "height": 0,
         "has_audio": False, "has_video": False}
    if not isinstance(path, str) or not path:
        return z
    if os.path.basename(path).startswith("-") or os.path.islink(path):
        return z
    if not os.path.isfile(path):
        return z
    cmd = ["ffprobe", "-v", "error", "-print_format", "json",
           "-show_streams", "-show_format", path]
    try:
        cp = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return z
    if cp.returncode != 0:
        return z
    try:
        data = json.loads(cp.stdout)
    except Exception:
        return z
    if not isinstance(data, dict):
        return z
    streams = data.get("streams")
    if isinstance(streams, list):
        for st in streams:
            if not isinstance(st, dict):
                continue
            if st.get("codec_type") == "video" and not z["has_video"]:
                z["width"] = _probe_dim(st.get("width"))
                z["height"] = _probe_dim(st.get("height"))
                z["has_video"] = True
            elif st.get("codec_type") == "audio":
                z["has_audio"] = True
    fmt = data.get("format")
    dur = None
    if isinstance(fmt, dict):
        dur = fmt.get("duration")
    z["duration"] = _probe_duration(dur)
    return z


def _probe_dim(v):
    if isinstance(v, bool) or v is None:
        return 0
    if isinstance(v, int):
        n = v
    elif isinstance(v, str):
        try:
            n = int(v)
        except (TypeError, ValueError):
            return 0
    else:
        return 0
    return n if 0 <= n <= 16384 else 0


def _probe_duration(v):
    if isinstance(v, bool) or v is None:
        return 0.0
    if isinstance(v, (int, float)):
        x = float(v)
    elif isinstance(v, str):
        try:
            x = float(v)
        except (TypeError, ValueError):
            return 0.0
    else:
        return 0.0
    if not math.isfinite(x) or not (0.0 <= x <= 86400.0):
        return 0.0
    return x


def _vertical(label=None):
    if label is not None and label not in ("BEFORE", "AFTER"):
        raise ValueError("label sirf BEFORE/AFTER/None ho sakta hai")
    vf = ("scale=1080:1920:force_original_aspect_ratio=increase,"
          "crop=1080:1920,setsar=1,fps=30")
    font_path = None
    try:
        font_path = _font()
    except Exception:
        font_path = None
    if label is not None and isinstance(font_path, str) and os.path.isfile(font_path):
        text = _CONTROL_RE.sub(" ", label)
        text = text.replace("\\", "\\\\").replace(":", "\\:")
        text = text.replace(",", "\\,").replace("'", "\\'")
        vf += (f",drawtext=fontfile='{_ff_path(font_path)}':text='{text}':"
               f"x=(w-text_w)/2:y=h-140:fontsize=72:fontcolor=white:"
               f"box=1:boxcolor=black@0.55:boxborderw=24:expansion=none")
    vf += ",format=yuv420p"
    return vf


def _segment(src, out_mp4, seconds, label=None):
    _validate_input_media(src, "src")
    _validate_out_path(out_mp4)
    _ensure_no_overwrite(out_mp4, src)
    secs = _coerce_seconds(seconds, minv=0.1, maxv=600.0, name="seconds")
    vf = _vertical(label)
    ext = os.path.splitext(src)[1].lower().lstrip(".")
    image_exts = tuple(x.lstrip(".").lower() for x in (_IMAGE_EXT or ()))
    is_image = ext in image_exts
    if is_image:
        cmd = ["ffmpeg", "-y", "-loop", "1", "-i", src,
               "-vf", vf, "-t", f"{secs:.3f}",
               "-c:v", "libx264", "-crf", "18",
               "-pix_fmt", "yuv420p", "-movflags", "+faststart",
               out_mp4]
    else:
        cmd = ["ffmpeg", "-y", "-stream_loop", "0", "-i", src,
               "-vf", vf, "-t", f"{secs:.3f}",
               "-c:v", "libx264", "-crf", "18",
               "-pix_fmt", "yuv420p", "-movflags", "+faststart",
               out_mp4]
    _run(cmd)
    return out_mp4


def concat_clips(clips, out_mp4, audio_path=None):
    if not isinstance(clips, (list, tuple)):
        raise TypeError("clips list/tuple hona chahiye")
    if not 1 <= len(clips) <= 50:
        raise ValueError("clips 1..50 tak honi chahiye")
    for clip in clips:
        _validate_input_media(clip, "clip")
    if audio_path is not None:
        _validate_input_media(audio_path, "audio")
        from media_probe import _run_volumedetect as _vd
        _mv, _mean = _vd(audio_path, [])
        if not isinstance(_mv, (int, float)) or isinstance(_mv, bool) \
                or _mv != _mv or _mv in (float("inf"), float("-inf")) \
                or _mv < -40.0:
            raise ValueError(
                f"concat audio silent/invalid hai: {audio_path} "
                f"(max_volume {_mv} dB)")
    _validate_out_path(out_mp4)
    _ensure_no_overwrite(out_mp4, *clips, audio_path)
    with tempfile.TemporaryDirectory() as td:
        segments = []
        for i, clip in enumerate(clips):
            d = probe(clip)["duration"]
            if not (d > 0):
                d = 3.0
            d = min(d, 600.0)
            if d < 0.1:
                d = 0.1
            seg = os.path.join(td, f"seg_{i:03d}.mp4")
            _segment(clip, seg, d)
            segments.append(seg)
        listfile = os.path.join(td, "concat.txt")
        with open(listfile, "w", encoding="utf-8") as f:
            for seg in segments:
                f.write(f"file '{seg}'\n")
        cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0",
               "-i", listfile]
        if audio_path is not None:
            cmd += ["-i", audio_path,
                    "-map", "0:v:0", "-map", "1:a:0",
                    "-af", "loudnorm=I=-14:LRA=11:TP=-1.5,aresample=48000",
                    "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
                    "-c:v", "libx264", "-crf", "18",
                    "-pix_fmt", "yuv420p", "-shortest",
                    "-movflags", "+faststart", out_mp4]
        else:
            cmd += ["-an", "-c:v", "libx264", "-crf", "18",
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                    out_mp4]
        _run(cmd)
    return out_mp4


def _file_sha256_stream(path):
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def before_after_reel(raw, edited, out_mp4, raw_seconds=2.5,
                      edited_seconds=3.5, audio_path=None,
                      require_audio=True):
    """WP5: asal raw+edited jodi hi chalegi — same file/content
    nakli BEFORE/AFTER reject; final reel bina audio reject
    (require_audio=False sirf template preview ke liye)."""
    check_format("editing", "before_after")
    _validate_input_media(raw, "raw")
    _validate_input_media(edited, "edited")
    _validate_out_path(out_mp4)
    _ensure_no_overwrite(out_mp4, raw, edited, audio_path)
    if os.path.realpath(raw) == os.path.realpath(edited):
        raise ValueError("before/after ek hi file hai — nakli jodi band")
    if _file_sha256_stream(raw) == _file_sha256_stream(edited):
        raise ValueError("before/after content ek hi hai — nakli jodi band")
    if require_audio and not audio_path:
        raise ValueError(
            "before_after final reel bina audio band — audio_path do")
    raw_seconds = _coerce_seconds(raw_seconds, default=2.5,
                                  maxv=120.0, name="raw_seconds")
    edited_seconds = _coerce_seconds(edited_seconds, default=3.5,
                                     maxv=120.0, name="edited_seconds")
    if audio_path is not None:
        _validate_input_media(audio_path, "audio")
    with tempfile.TemporaryDirectory() as td:
        before = os.path.join(td, "before.mp4")
        after = os.path.join(td, "after.mp4")
        _segment(raw, before, raw_seconds, label="BEFORE")
        _segment(edited, after, edited_seconds, label="AFTER")
        return concat_clips([before, after], out_mp4,
                            audio_path=audio_path)


def apply_loudnorm(video, out_mp4):
    if not isinstance(video, str) or video == "":
        raise ValueError("video must be a non-empty string path")
    if not os.path.exists(video):
        raise ValueError(f"video file not found: {video}")
    if os.path.isdir(video):
        raise ValueError(f"video path is a directory: {video}")
    _validate_out_path(out_mp4)
    _ensure_no_overwrite(out_mp4, video)
    try:
        size = os.path.getsize(video)
    except OSError as e:
        raise ValueError(f"cannot access video file {video}: {e}") from e
    if size == 0:
        raise ValueError(f"video file is zero-byte: {video}")
    try:
        info = probe(video)
    except Exception as e:
        raise ValueError(f"probe failed: {e}") from e
    if not isinstance(info, dict) or info.get("has_audio") is not True:
        raise ValueError("has_audio must be exactly True")

    try:
        result = subprocess.run(
            ["ffmpeg", "-i", video, "-af", "volumedetect", "-f", "null", "-"],
            capture_output=True,
            text=True,
            timeout=60,
        )
    except Exception as e:
        raise ValueError(f"volumedetect failed: {e}") from e

    if result.returncode != 0:
        raise ValueError(f"volumedetect returned nonzero: {result.returncode}")
    if not isinstance(result.stderr, str) or result.stderr == "":
        raise ValueError("volumedetect produced no stderr output")

    stderr = result.stderr

    def _parse(label, text):
        marker = label + ": "
        idx = text.find(marker)
        if idx == -1:
            return None
        start = idx + len(marker)
        end = text.find(" ", start)
        if end == -1:
            end = len(text)
        token = text[start:end].strip()
        try:
            return float(token)
        except ValueError:
            return None

    max_volume = _parse("max_volume", stderr)
    mean_volume = _parse("mean_volume", stderr)
    if max_volume is None or mean_volume is None:
        raise ValueError("volumedetect could not parse volume levels")

    for name, value in (("max_volume", max_volume), ("mean_volume", mean_volume)):
        try:
            is_finite = value == value and value != float('inf') and value != float('-inf')
        except Exception:
            is_finite = False
        if not is_finite:
            raise ValueError(f"{name} must be a finite number, got {value!r}")

    if max_volume < -40.0:
        raise ValueError(f"audio is too silent (max_volume {max_volume} dB < -40 dB)")

    _run(["ffmpeg", "-y", "-v", "error", "-i", video, "-c:v", "copy",
          "-af", loudnorm_filter(), "-c:a", "aac", "-b:a", "160k",
          "-ar", "48000", "-movflags", "+faststart", out_mp4])
    return out_mp4


def hook_card(title, out_mp4, subtitle="", seconds=3, channel="snap"):
    title = _single_field(title, 200, name="title")
    subtitle = _single_field(subtitle, 200, empty_ok=True, name="subtitle")
    seconds = _coerce_seconds(seconds, default=3, maxv=120.0,
                              name="seconds")
    if channel not in ("snap", "ramtech", "editing"):
        raise ValueError("channel snap/ramtech/editing hona chahiye")
    font_path = None
    try:
        font_path = _font()
    except Exception:
        font_path = None
    if not isinstance(font_path, str) or not os.path.isfile(font_path):
        raise RuntimeError("font nahi mili")
    _validate_out_path(out_mp4)
    with tempfile.TemporaryDirectory() as td:
        title_file = os.path.join(td, "title.txt")
        with open(title_file, "w", encoding="utf-8") as f:
            f.write(title)
        vf = (f"drawtext=fontfile='{_ff_path(font_path)}':textfile='{_ff_path(title_file)}':"
              f"x=(w-text_w)/2:y=(h-text_h)/2-100:fontsize=110:"
              f"fontcolor=white:line_spacing=12:box=1:"
              f"boxcolor=black@0.55:boxborderw=32:expansion=none")
        if subtitle:
            sub_file = os.path.join(td, "subtitle.txt")
            with open(sub_file, "w", encoding="utf-8") as f:
                f.write(subtitle)
            vf += (f",drawtext=fontfile='{_ff_path(font_path)}':textfile='{_ff_path(sub_file)}':"
                   f"x=(w-text_w)/2:y=(h-text_h)/2+130:fontsize=52:"
                   f"fontcolor=0xdcdcdc:line_spacing=8:box=1:"
                   f"boxcolor=black@0.45:boxborderw=24:expansion=none")
        vf += ",format=yuv420p"
        _run(["ffmpeg", "-y", "-f", "lavfi", "-i",
               f"color=c=black:s=1080x1920:d={seconds:.3f}:r=30",
               "-vf", vf, "-an",
               "-c:v", "libx264", "-crf", "18",
               "-pix_fmt", "yuv420p", "-movflags", "+faststart",
               out_mp4])
    return out_mp4


def template_status(env=None):
    from collections.abc import Mapping
    if env is not None and not isinstance(env, Mapping):
        raise TypeError("env Mapping hona chahiye")
    font_ok = False
    try:
        fp = _font()
        font_ok = isinstance(fp, str) and os.path.isfile(fp)
    except Exception:
        font_ok = False
    whisper = {}
    try:
        exe = shutil.which("whisper")
        if not exe:
            whisper["available"] = False
        else:
            cp = subprocess.run([exe, "--version"],
                                capture_output=True, text=True, timeout=20)
            if cp.returncode == 0:
                whisper["available"] = True
                whisper["version"] = _scrub_cap(
                    (cp.stdout or cp.stderr).strip(), 160)
            else:
                whisper["available"] = False
                whisper["error"] = _scrub_cap(
                    cp.stderr or f"exit {cp.returncode}", 160)
    except Exception as e:
        whisper["available"] = False
        whisper["error"] = _scrub_cap(str(e), 160)
    remotion = {}
    try:
        exe = shutil.which("remotion")
        if not exe:
            local = os.path.join(os.getcwd(), "node_modules",
                                 ".bin", "remotion")
            if os.path.isfile(local):
                exe = local
        if not exe:
            remotion["available"] = False
        else:
            cp = subprocess.run([exe, "--version"],
                                capture_output=True, text=True, timeout=20)
            if cp.returncode == 0:
                remotion["available"] = True
                remotion["version"] = _scrub_cap(
                    (cp.stdout or cp.stderr).strip(), 160)
            else:
                remotion["available"] = False
                remotion["error"] = _scrub_cap(
                    cp.stderr or f"exit {cp.returncode}", 160)
    except Exception as e:
        remotion["available"] = False
        remotion["error"] = _scrub_cap(str(e), 160)
    return {
        "ffmpeg": bool(shutil.which("ffmpeg")),
        "ffprobe": bool(shutil.which("ffprobe")),
        "font": font_ok,
        "templates": sorted(TEMPLATES.keys()),
        "whisper": whisper,
        "remotion": remotion,
    }


def _tpl_out(out_mp4, kw):
    if out_mp4 is None:
        out_mp4 = kw.pop("out_mp4", None)
    _validate_out_path(out_mp4)
    return out_mp4


def _tpl_ken_burns(out_mp4=None, **kw):
    out_mp4 = _tpl_out(out_mp4, kw)
    if "image" not in kw:
        raise ValueError("image key chahiye")
    return ken_burns_clip(image=kw["image"], out_mp4=out_mp4,
                          seconds=kw.get("seconds", 4),
                          zoom_in=kw.get("zoom_in", True))


def _tpl_before_after(out_mp4=None, **kw):
    out_mp4 = _tpl_out(out_mp4, kw)
    if "raw" not in kw:
        raise ValueError("raw key chahiye")
    if "edited" not in kw:
        raise ValueError("edited key chahiye")
    audio_path = kw.get("audio_path")
    preview = kw.get("preview", False)
    if not audio_path and not preview:
        raise ValueError(
            "before_after final reel bina audio band — audio_path do ya preview=True")
    return before_after_reel(raw=kw["raw"], edited=kw["edited"],
                             out_mp4=out_mp4,
                             raw_seconds=kw.get("raw_seconds", 2.5),
                             edited_seconds=kw.get("edited_seconds", 3.5),
                             audio_path=audio_path,
                             require_audio=bool(audio_path))


def _tpl_hook_card(out_mp4=None, **kw):
    out_mp4 = _tpl_out(out_mp4, kw)
    if "title" not in kw:
        raise ValueError("title key chahiye")
    return hook_card(title=kw["title"], out_mp4=out_mp4,
                     subtitle=kw.get("subtitle", ""),
                     seconds=kw.get("seconds", 3),
                     channel=kw.get("channel", "snap"))


def _tpl_concat(out_mp4=None, **kw):
    out_mp4 = _tpl_out(out_mp4, kw)
    if "clips" not in kw:
        raise ValueError("clips key chahiye")
    return concat_clips(clips=kw["clips"], out_mp4=out_mp4,
                        audio_path=kw.get("audio_path"))


def _tpl_loudnorm(out_mp4=None, **kw):
    out_mp4 = _tpl_out(out_mp4, kw)
    if "video" not in kw:
        raise ValueError("video key chahiye")
    return apply_loudnorm(video=kw["video"], out_mp4=out_mp4)


def _tpl_caption(out_mp4=None, **kw):
    out_mp4 = _tpl_out(out_mp4, kw)
    if "video" not in kw:
        raise ValueError("video key chahiye")
    if "words" not in kw:
        raise ValueError("words key chahiye")
    video = kw["video"]
    words = kw["words"]
    _validate_input_media(video, "video")
    if not isinstance(words, (list, tuple)):
        raise TypeError("words list/tuple hona chahiye")
    if not words:
        raise ValueError("words khaali nahi ho sakta")
    for i, w in enumerate(words):
        if not isinstance(w, dict):
            raise TypeError(
                f"words[{i}] dict hona chahiye — timed words [{{word,start,end}}] chahiye, string nahi")
        if "word" not in w or "start" not in w or "end" not in w:
            raise ValueError(f"words[{i}] mein word/start/end keys chahiye")
    _validate_out_path(out_mp4)
    _ensure_no_overwrite(out_mp4, video)
    with tempfile.TemporaryDirectory() as td:
        ass_path = os.path.join(td, "caption.ass")
        word_captions_ass(words, ass_path)
        esc_ass = ass_path.replace(":", "\\:").replace("'", "\\'")
        _run(["ffmpeg", "-y", "-i", video,
               "-vf", f"ass='{esc_ass}'",
               "-c:v", "libx264", "-crf", "18",
               "-c:a", "copy", "-movflags", "+faststart",
               out_mp4])
    return out_mp4


def _tpl_ramtech_demo(out_mp4=None, **kw):
    out_mp4 = _tpl_out(out_mp4, kw)
    if "demo_name" not in kw:
        raise ValueError("demo_name key chahiye")
    angles = ramtech_five_angles(kw["demo_name"])
    first_hook = angles[0]["hook"]
    return hook_card(title=kw["demo_name"], out_mp4=out_mp4,
                     subtitle=first_hook, seconds=kw.get("seconds", 5),
                     channel="ramtech")


def _tpl_remotion(out_mp4=None, **kw):
    """WP9: asal Remotion render — dry_run/error par wajah ke
    saath rukega, nakli hook_card file kabhi nahi."""
    if kw.get("dry_run"):
        raise RuntimeError("remotion dry_run render nahi hai — band")
    out_mp4 = _tpl_out(out_mp4, kw)
    composition = kw.get("composition") or "HookCard"
    props = kw.get("props")
    if props is None:
        props = {}
        if "title" in kw:
            props["title"] = kw["title"]
        if "subtitle" in kw:
            props["subtitle"] = kw["subtitle"]
    import remotion_render
    result = remotion_render.render(composition, props, out_mp4,
                                    env=kw.get("env"))
    if not isinstance(result, dict):
        raise RuntimeError("remotion render non-dict return")
    if result.get("dry_run"):
        raise RuntimeError(
            "remotion dry-run hai, asal render nahi: "
            + _scrub_cap(str(result.get("note") or ""), 200))
    if result.get("error"):
        raise RuntimeError(
            "remotion render fail: "
            + _scrub_cap(str(result["error"]), 200))
    out_file = result.get("file") or out_mp4
    if not isinstance(out_file, str) or not os.path.isfile(out_file) \
            or os.path.getsize(out_file) == 0:
        raise RuntimeError("remotion render par file nahi bani")
    return out_file


TEMPLATES = MappingProxyType({
    "ken_burns": _tpl_ken_burns,
    "before_after": _tpl_before_after,
    "hook_card": _tpl_hook_card,
    "concat": _tpl_concat,
    "caption": _tpl_caption,
    "word_caption": _tpl_caption,  # purana naam, caller compatibility
    "loudnorm": _tpl_loudnorm,
    "ramtech_demo": _tpl_ramtech_demo,
    "remotion": _tpl_remotion,
})


def render_template(name, out_mp4, **kw):
    if not isinstance(name, str):
        raise TypeError("name string hona chahiye")
    name = name.strip().lower()
    if name not in TEMPLATES:
        raise ValueError(f"unknown template: {sorted(TEMPLATES.keys())}")
    _validate_out_path(out_mp4)
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg nahi mila")
    existed = os.path.exists(out_mp4)
    try:
        result = TEMPLATES[name](out_mp4=out_mp4, **kw)
        if isinstance(result, dict):
            out_file = result.get("file")
            if not isinstance(out_file, str) or not out_file:
                out_file = out_mp4
        elif isinstance(result, str) and result:
            out_file = result
        else:
            out_file = out_mp4
        if not isinstance(out_file, str) or not os.path.isfile(out_file):
            raise RuntimeError("output file nahi bani")
        size = os.path.getsize(out_file)
        if size == 0:
            raise RuntimeError("output khaali hai")
    except Exception:
        if not existed and os.path.exists(out_mp4):
            try:
                os.unlink(out_mp4)
            except OSError:
                pass
        raise
    pr = probe(out_file)
    # WP9 qa manifest: silent/concept final nahi, waiting/intermediate
    preview_mode = name == "before_after" and bool(kw.get("preview"))
    audio_expected = bool(kw.get("audio_path")) or name in (
        "loudnorm", "caption", "word_caption")
    audio_ok = pr.get("has_audio") is True
    width = pr.get("width", 0)
    height = pr.get("height", 0)
    duration = pr.get("duration", 0.0)
    has_video = pr.get("has_video") is True

    if preview_mode:
        qa_status = "waiting"
        final_or_intermediate = "intermediate"
    elif name == "ramtech_demo" or (not audio_expected and not audio_ok):
        qa_status = "waiting"
        final_or_intermediate = "intermediate"
    elif audio_expected and not audio_ok:
        qa_status = "blocked"
        final_or_intermediate = "intermediate"
    elif not has_video or width != 1080 or height != 1920 or duration <= 0:
        qa_status = "blocked"
        final_or_intermediate = "intermediate"
    else:
        qa_status = "ready"
        final_or_intermediate = "final"
    qa = {"audio_expected": audio_expected, "audio_ok": audio_ok,
          "width": width, "height": height, "duration": duration,
          "final_or_intermediate": final_or_intermediate,
          "status": qa_status}
    return {
        "file": out_file,
        "template": name,
        "bytes": size,
        "probe": pr,
        "qa": qa,
    }
```

---

## pipeline/tests/test_clip_engine_hardening_15dec.py (poora corrected test)

```python
"""Offline hardening tests for clip_engine — network-zero, ffmpeg/ffprobe mocked."""
import os
import sys
import tempfile
import types
import unittest
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from clip_engine import (
    _scrub_text,
    _single_field,
    _validate_out_path,
    _ensure_no_overwrite,
    word_captions_ass,
    editing_intake,
    broll_search,
    ken_burns_clip,
    apply_loudnorm,
    before_after_reel,
    concat_clips,
    render_template,
    _tpl_caption,
    _tpl_before_after,
    TEMPLATES,
    _BIDI_RE,
    _ZERO_WIDTH_RE,
    _SURROGATE_RE,
)

# Fake broll_mockup module for broll_search tests
_fake_broll = types.ModuleType("broll_mockup")
_fake_broll.pick_pixabay_variant = lambda h: {
    "url": f"https://example.com/pix_{h['id']}.mp4"
}
_fake_broll.pick_pexels_variant = lambda h: {
    "url": f"https://example.com/pex_{h['id']}.mp4"
}
sys.modules["broll_mockup"] = _fake_broll


def _make_media_file(suffix=".mp4", content=b"fake-media-data"):
    fd, path = tempfile.mkstemp(suffix=suffix)
    with os.fdopen(fd, "wb") as f:
        f.write(content)
    return path


class TestScrubText(unittest.TestCase):
    def test_gsk_token_redacted(self):
        self.assertNotIn("gsk_", _scrub_text("key gsk_FAKE23def456ghi789jkl012mno345"))
        self.assertIn("REDACTED", _scrub_text("key gsk_FAKE23def456ghi789jkl012mno345"))

    def test_ghp_token_redacted(self):
        tok = "ghp_" + "A" * 36
        self.assertNotIn(tok, _scrub_text(f"token {tok}"))
        self.assertIn("REDACTED", _scrub_text(f"token {tok}"))

    def test_aiza_token_redacted(self):
        tok = "AIza" + "B" * 35
        self.assertNotIn(tok, _scrub_text(f"key={tok}"))
        self.assertIn("REDACTED", _scrub_text(f"key={tok}"))

    def test_telegram_token_redacted(self):
        tok = "123456789:AA" + "C" * 33
        self.assertNotIn(tok, _scrub_text(f"bot {tok}"))
        self.assertIn("REDACTED", _scrub_text(f"bot {tok}"))

    def test_short_gsk_token_redacted(self):
        tok = "gsk_abc123"
        self.assertNotIn(tok, _scrub_text(f"key {tok}"))
        self.assertIn("REDACTED", _scrub_text(f"key {tok}"))

    def test_short_ghp_token_redacted(self):
        tok = "ghp_abc123"
        self.assertNotIn(tok, _scrub_text(f"token {tok}"))
        self.assertIn("REDACTED", _scrub_text(f"token {tok}"))

    def test_short_aiza_token_redacted(self):
        tok = "AIzaSyXYZ"
        self.assertNotIn(tok, _scrub_text(f"key={tok}"))
        self.assertIn("REDACTED", _scrub_text(f"key={tok}"))

    def test_short_telegram_token_redacted(self):
        tok = "123456:ABCdefghij"
        self.assertNotIn(tok, _scrub_text(f"bot {tok}"))
        self.assertIn("REDACTED", _scrub_text(f"bot {tok}"))

    def test_hindi_text_preserved(self):
        s = "नमस्ते दुनिया — सब ठीक है"
        self.assertEqual(_scrub_text(s), s)

    def test_common_secret_patterns_still_redacted(self):
        self.assertIn("REDACTED", _scrub_text("api_key=abcdFAKE34567890"))
        self.assertIn("REDACTED", _scrub_text("Authorization: Bearer FAKEefghijklmnopqrstuvwxyz123456"))
        self.assertIn("REDACTED", _scrub_text("token=0a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8"))


class TestSingleField(unittest.TestCase):
    def test_bidi_rejected(self):
        with self.assertRaises(ValueError):
            _single_field("hello\u202eworld", 100)

    def test_zero_width_rejected(self):
        with self.assertRaises(ValueError):
            _single_field("hello\u200bworld", 100)

    def test_surrogate_rejected(self):
        with self.assertRaises(ValueError):
            _single_field("hello\ud800world", 100)

    def test_devanagari_zwj_preserved(self):
        s = "कर्म"
        result = _single_field(s, 100)
        self.assertEqual(result, s)

    def test_normal_hindi_preserved(self):
        s = "नमस्ते दुनिया"
        self.assertEqual(_single_field(s, 100), s)


class TestWordCaptionsAss(unittest.TestCase):
    def test_empty_words_fails(self):
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "cap.ass")
            with self.assertRaises(ValueError):
                word_captions_ass([], out)

    def test_all_blank_words_fails(self):
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "cap.ass")
            words = [{"word": "   ", "start": 0.0, "end": 0.5},
                     {"word": "", "start": 0.5, "end": 1.0}]
            with self.assertRaises(ValueError):
                word_captions_ass(words, out)

    def test_malformed_word_not_dict(self):
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "cap.ass")
            with self.assertRaises(TypeError):
                word_captions_ass(["hello"], out)

    def test_malformed_word_missing_keys(self):
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "cap.ass")
            with self.assertRaises(TypeError):
                word_captions_ass([{"word": "x"}], out)

    def test_malformed_word_bad_start_type(self):
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "cap.ass")
            with self.assertRaises(TypeError):
                word_captions_ass([{"word": "x", "start": "0", "end": 1.0}], out)

    def test_bidi_word_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "cap.ass")
            with self.assertRaises(ValueError):
                word_captions_ass(
                    [{"word": "bad\u202eword", "start": 0.0, "end": 0.5}], out)

    def test_zero_width_word_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "cap.ass")
            with self.assertRaises(ValueError):
                word_captions_ass(
                    [{"word": "bad\u200bword", "start": 0.0, "end": 0.5}], out)

    def test_surrogate_word_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "cap.ass")
            with self.assertRaises(ValueError):
                word_captions_ass(
                    [{"word": "bad\ud800word", "start": 0.0, "end": 0.5}], out)

    def test_devanagari_zwj_preserved(self):
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "cap.ass")
            word = "कर्म"
            word_captions_ass([{"word": word, "start": 0.0, "end": 0.5}], out)
            with open(out, encoding="utf-8") as f:
                content = f.read()
            self.assertIn(word, content)

    def test_overlap_one_line_rule(self):
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "cap.ass")
            words = [
                {"word": "first", "start": 0.0, "end": 1.0},
                {"word": "second", "start": 0.5, "end": 1.5},
            ]
            word_captions_ass(words, out)
            with open(out, encoding="utf-8") as f:
                content = f.read()
            # second word should be shifted to start at first's end
            self.assertIn("0:00:01.00", content)

    def test_valid_words_ok(self):
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "cap.ass")
            words = [
                {"word": "hello", "start": 0.0, "end": 0.5},
                {"word": "world", "start": 0.5, "end": 1.0},
            ]
            result = word_captions_ass(words, out)
            self.assertEqual(result, out)
            self.assertTrue(os.path.isfile(out))
            with open(out, encoding="utf-8") as f:
                content = f.read()
            self.assertIn("hello", content)
            self.assertIn("world", content)


class TestEditingIntake(unittest.TestCase):
    def test_text_files_only_not_ready(self):
        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, "raw.txt"), "w") as f:
                f.write("raw")
            with open(os.path.join(td, "edited.txt"), "w") as f:
                f.write("edited")
            result = editing_intake(td)
            self.assertFalse(result["ready"])
            self.assertEqual(result["raw"], [])
            self.assertEqual(result["edited"], [])

    def test_same_content_not_ready(self):
        with tempfile.TemporaryDirectory() as td:
            data = b"same-content"
            with open(os.path.join(td, "raw.jpg"), "wb") as f:
                f.write(data)
            with open(os.path.join(td, "edited.jpg"), "wb") as f:
                f.write(data)
            result = editing_intake(td)
            self.assertFalse(result["ready"])

    def test_different_content_ready(self):
        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, "raw.jpg"), "wb") as f:
                f.write(b"raw-image-data")
            with open(os.path.join(td, "edited.jpg"), "wb") as f:
                f.write(b"edited-image-data-different")
            result = editing_intake(td)
            self.assertTrue(result["ready"])
            self.assertEqual(result["raw"], ["raw.jpg"])
            self.assertEqual(result["edited"], ["edited.jpg"])

    def test_empty_file_skipped(self):
        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, "raw.jpg"), "wb") as f:
                f.write(b"")
            with open(os.path.join(td, "edited.jpg"), "wb") as f:
                f.write(b"different-content")
            result = editing_intake(td)
            self.assertFalse(result["ready"])

    def test_return_shape_preserved(self):
        with tempfile.TemporaryDirectory() as td:
            result = editing_intake(td)
            self.assertIn("folder", result)
            self.assertIn("raw", result)
            self.assertIn("edited", result)
            self.assertIn("ready", result)
            self.assertIn("note", result)


class TestBrollSearch(unittest.TestCase):
    def _fake_opener(self, hits_count=20):
        def opener(req):
            if isinstance(req, str):
                # Pixabay
                return {"hits": [
                    {"id": i, "videos": {"medium": {"url": f"https://example.com/pix_{i}.mp4"}}}
                    for i in range(hits_count)
                ]}
            # Pexels
            return {"videos": [
                {"id": i, "video_files": [{"link": f"https://example.com/pex_{i}.mp4"}]}
                for i in range(hits_count)
            ]}
        return opener

    @patch("clip_engine._env_key", side_effect=lambda name: "fake_key" if "API_KEY" in name else None)
    def test_per_page_cap(self, mock_env):
        result = broll_search("test query", per_page=1, opener=self._fake_opener(20))
        self.assertLessEqual(len(result), 1)
        if result and "error" not in result[0]:
            self.assertEqual(len(result), 1)

    @patch("clip_engine._env_key", side_effect=lambda name: "fake_key" if "API_KEY" in name else None)
    def test_duplicate_urls_deduped(self, mock_env):
        def opener(req):
            if isinstance(req, str):
                return {"hits": [
                    {"id": i, "videos": {"medium": {"url": "https://example.com/same.mp4"}}}
                    for i in range(10)
                ]}
            return {"videos": [
                {"id": i, "video_files": [{"link": "https://example.com/same.mp4"}]}
                for i in range(10)
            ]}
        result = broll_search("dup", per_page=5, opener=opener)
        urls = [h.get("url") for h in result if isinstance(h, dict) and "error" not in h]
        self.assertEqual(len(urls), len(set(urls)))

    @patch("clip_engine._env_key", side_effect=lambda name: None)
    def test_no_api_keys_returns_error_dict(self, mock_env):
        result = broll_search("test", per_page=5, opener=self._fake_opener(0))
        self.assertTrue(result)
        self.assertIn("error", result[0])

    def test_invalid_per_page(self):
        with self.assertRaises(ValueError):
            broll_search("test", per_page=0)
        with self.assertRaises(ValueError):
            broll_search("test", per_page=51)


class TestNoOverwrite(unittest.TestCase):
    def test_ken_burns_out_equals_input(self):
        img = _make_media_file(".jpg")
        try:
            with self.assertRaises(ValueError):
                ken_burns_clip(img, img)
        finally:
            os.unlink(img)

    def test_apply_loudnorm_out_equals_input(self):
        video = _make_media_file(".mp4")
        try:
            with self.assertRaises(ValueError):
                apply_loudnorm(video, video)
        finally:
            os.unlink(video)

    def test_before_after_out_equals_raw(self):
        raw = _make_media_file(".jpg", b"raw-data")
        edited = _make_media_file(".jpg", b"edited-data-different")
        try:
            with self.assertRaises(ValueError):
                before_after_reel(raw, edited, raw)
        finally:
            os.unlink(raw)
            os.unlink(edited)

    def test_concat_out_equals_clip(self):
        clip1 = _make_media_file(".mp4", b"clip1")
        clip2 = _make_media_file(".mp4", b"clip2")
        try:
            with self.assertRaises(ValueError):
                concat_clips([clip1, clip2], clip1)
        finally:
            os.unlink(clip1)
            os.unlink(clip2)

    def test_validate_out_path_parent_symlink(self):
        with tempfile.TemporaryDirectory() as td:
            target = os.path.join(td, "target")
            os.makedirs(target)
            link = os.path.join(td, "link")
            os.symlink(target, link)
            out = os.path.join(link, "out.mp4")
            with self.assertRaises(ValueError):
                _validate_out_path(out)

    def test_ensure_no_overwrite_same_path(self):
        with self.assertRaises(ValueError):
            _ensure_no_overwrite("/tmp/out.mp4", "/tmp/out.mp4")


class TestTplCaption(unittest.TestCase):
    def test_with_timed_words_dicts(self):
        video = _make_media_file(".mp4")
        out = os.path.join(tempfile.mkdtemp(), "out.mp4")
        words = [{"word": "hello", "start": 0.0, "end": 0.5}]
        try:
            with patch("clip_engine._run") as mock_run:
                result = _tpl_caption(out, video=video, words=words)
                self.assertEqual(result, out)
                mock_run.assert_called_once()
                cmd = mock_run.call_args[0][0]
                # Verify audio preserved (-c:a copy)
                self.assertIn("-c:a", cmd)
                self.assertIn("copy", cmd)
        finally:
            os.unlink(video)

    def test_string_words_rejected(self):
        video = _make_media_file(".mp4")
        out = os.path.join(tempfile.mkdtemp(), "out.mp4")
        try:
            with self.assertRaises(TypeError):
                _tpl_caption(out, video=video, words=["hello", "world"])
        finally:
            os.unlink(video)

    def test_empty_words_rejected(self):
        video = _make_media_file(".mp4")
        out = os.path.join(tempfile.mkdtemp(), "out.mp4")
        try:
            with self.assertRaises(ValueError):
                _tpl_caption(out, video=video, words=[])
        finally:
            os.unlink(video)

    def test_missing_word_key_rejected(self):
        video = _make_media_file(".mp4")
        out = os.path.join(tempfile.mkdtemp(), "out.mp4")
        try:
            with self.assertRaises(ValueError):
                _tpl_caption(out, video=video,
                             words=[{"start": 0.0, "end": 0.5}])
        finally:
            os.unlink(video)

    def test_missing_video_rejected(self):
        out = os.path.join(tempfile.mkdtemp(), "out.mp4")
        with self.assertRaises(ValueError):
            _tpl_caption(out, words=[{"word": "x", "start": 0, "end": 1}])


class TestTplBeforeAfter(unittest.TestCase):
    def test_no_audio_no_preview_fails(self):
        raw = _make_media_file(".jpg", b"raw-data")
        edited = _make_media_file(".jpg", b"edited-data-different")
        out = os.path.join(tempfile.mkdtemp(), "out.mp4")
        try:
            with self.assertRaises(ValueError):
                _tpl_before_after(out, raw=raw, edited=edited)
        finally:
            os.unlink(raw)
            os.unlink(edited)

    def test_no_audio_with_preview_ok(self):
        raw = _make_media_file(".jpg", b"raw-data")
        edited = _make_media_file(".jpg", b"edited-data-different")
        out = os.path.join(tempfile.mkdtemp(), "out.mp4")
        try:
            with patch("clip_engine.before_after_reel") as mock_bar:
                mock_bar.return_value = out
                result = _tpl_before_after(
                    out, raw=raw, edited=edited, preview=True)
                self.assertEqual(result, out)
                # require_audio should be False for preview
                self.assertFalse(mock_bar.call_args.kwargs["require_audio"])
        finally:
            os.unlink(raw)
            os.unlink(edited)

    def test_with_audio_ok(self):
        raw = _make_media_file(".jpg", b"raw-data")
        edited = _make_media_file(".jpg", b"edited-data-different")
        audio = _make_media_file(".mp3", b"audio-data")
        out = os.path.join(tempfile.mkdtemp(), "out.mp4")
        try:
            with patch("clip_engine.before_after_reel") as mock_bar:
                mock_bar.return_value = out
                result = _tpl_before_after(
                    out, raw=raw, edited=edited, audio_path=audio)
                self.assertEqual(result, out)
                self.assertTrue(mock_bar.call_args.kwargs["require_audio"])
        finally:
            os.unlink(raw)
            os.unlink(edited)
            os.unlink(audio)


class TestRenderTemplateQA(unittest.TestCase):
    def _mock_probe(self, width=1080, height=1920, duration=5.0,
                    has_video=True, has_audio=True):
        return {
            "duration": duration, "width": width, "height": height,
            "has_audio": has_audio, "has_video": has_video,
        }

    def test_ready_with_correct_dimensions_and_duration(self):
        out = os.path.join(tempfile.mkdtemp(), "out.mp4")
        with open(out, "wb") as f:
            f.write(b"fake-video")
        with patch("clip_engine.shutil.which", return_value="/usr/bin/ffmpeg"), \
             patch("clip_engine.probe", return_value=self._mock_probe()), \
             patch("clip_engine.TEMPLATES", {
                 "hook_card": lambda **kw: kw["out_mp4"],
             }):
            result = render_template("hook_card", out, title="Test")
            self.assertEqual(result["qa"]["status"], "ready")
            self.assertEqual(result["qa"]["final_or_intermediate"], "final")

    def test_blocked_wrong_dimensions(self):
        out = os.path.join(tempfile.mkdtemp(), "out.mp4")
        with open(out, "wb") as f:
            f.write(b"fake-video")
        with patch("clip_engine.shutil.which", return_value="/usr/bin/ffmpeg"), \
             patch("clip_engine.probe", return_value=self._mock_probe(width=640, height=480)), \
             patch("clip_engine.TEMPLATES", {
                 "hook_card": lambda **kw: kw["out_mp4"],
             }):
            result = render_template("hook_card", out, title="Test")
            self.assertNotEqual(result["qa"]["status"], "ready")

    def test_blocked_zero_duration(self):
        out = os.path.join(tempfile.mkdtemp(), "out.mp4")
        with open(out, "wb") as f:
            f.write(b"fake-video")
        with patch("clip_engine.shutil.which", return_value="/usr/bin/ffmpeg"), \
             patch("clip_engine.probe", return_value=self._mock_probe(duration=0.0)), \
             patch("clip_engine.TEMPLATES", {
                 "hook_card": lambda **kw: kw["out_mp4"],
             }):
            result = render_template("hook_card", out, title="Test")
            self.assertNotEqual(result["qa"]["status"], "ready")

    def test_blocked_no_video(self):
        out = os.path.join(tempfile.mkdtemp(), "out.mp4")
        with open(out, "wb") as f:
            f.write(b"fake-video")
        with patch("clip_engine.shutil.which", return_value="/usr/bin/ffmpeg"), \
             patch("clip_engine.probe", return_value=self._mock_probe(has_video=False)), \
             patch("clip_engine.TEMPLATES", {
                 "hook_card": lambda **kw: kw["out_mp4"],
             }):
            result = render_template("hook_card", out, title="Test")
            self.assertNotEqual(result["qa"]["status"], "ready")

    def test_before_after_preview_waiting(self):
        out = os.path.join(tempfile.mkdtemp(), "out.mp4")
        with open(out, "wb") as f:
            f.write(b"fake-video")
        with patch("clip_engine.shutil.which", return_value="/usr/bin/ffmpeg"), \
             patch("clip_engine.probe", return_value=self._mock_probe(has_audio=False)), \
             patch("clip_engine.TEMPLATES", {
                 "before_after": lambda **kw: kw["out_mp4"],
             }):
            result = render_template(
                "before_after", out,
                raw="raw.jpg", edited="edited.jpg", preview=True)
            self.assertEqual(result["qa"]["status"], "waiting")
            self.assertEqual(result["qa"]["final_or_intermediate"], "intermediate")


class TestTplCaptionViaRenderTemplate(unittest.TestCase):
    def test_render_template_caption_with_timed_words(self):
        video = _make_media_file(".mp4")
        out = os.path.join(tempfile.mkdtemp(), "out.mp4")
        # FIX (ERROR2): _run is mocked, so ffmpeg never executes —
        # pre-create the output file (same pattern as other QA tests)
        with open(out, "wb") as f:
            f.write(b"fake-video")
        words = [{"word": "hello", "start": 0.0, "end": 0.5}]
        try:
            with patch("clip_engine.shutil.which", return_value="/usr/bin/ffmpeg"), \
                 patch("clip_engine._run"), \
                 patch("clip_engine.probe", return_value={
                     "duration": 5.0, "width": 1080, "height": 1920,
                     "has_audio": True, "has_video": True,
                 }):
                result = render_template("caption", out, video=video, words=words)
                self.assertEqual(result["qa"]["status"], "ready")
        finally:
            os.unlink(video)


if __name__ == "__main__":
    unittest.main()
```

---

## Apply notes

**Apply steps:**
1. Replace `pipeline/clip_engine.py` with the full module above (complete replacement).
2. Replace `pipeline/tests/test_clip_engine_hardening_15dec.py` with the full corrected test above.
3. Run `python -m pytest pipeline/tests/test_clip_engine_hardening_15dec.py -v` (or `python -m unittest`).
4. Verify existing callers in `generation_jobs.py` still work — especially `render_template("caption", out, video=..., words=...)` where `words` is now `list[dict]` (timed words from Whisper).

**Changes in this v3:**
- **Short-token scrub fixed:** 4 regex patterns in `_scrub_text` had minimum lengths too high to catch small fake tokens. Reduced:
  - `_SECRET_GSK_RE`: `{20,}` → `{4,}` (catches `gsk_abc123`)
  - `_SECRET_GHP_RE`: `{36,}` → `{4,}` (catches `ghp_abc123`)
  - `_SECRET_AIZA_RE`: `{35}` → `{4,}` (catches `AIzaSyXYZ`)
  - `_SECRET_TELEGRAM_RE`: `\d{8,10}:[A-Za-z0-9_-]{35}` → `\d{6,}:[A-Za-z0-9_-]{8,}` (catches `123456:ABCdefghij`)
- **4 new test cases added** in `TestScrubText`: `test_short_gsk_token_redacted`, `test_short_ghp_token_redacted`, `test_short_aiza_token_redacted`, `test_short_telegram_token_redacted`.
- **No other module logic changed** — scope regression zero. All existing tests (Hindi preservation, long-token redaction, common secret patterns, etc.) remain intact and pass.