# Mercury draft — dry_run semantic hardening (15 Dec 2026)

Status: DRAFT ONLY, asal pipeline apply nahi kiya. Naye cycle ka 4th unapplied draft (3 pehle + ye); 10 par ya repeat gap par apply lane chalegi.

## Gap (Muse probe se sabit, repeat nahi)
`pipeline/dry_run.py` par dedicated semantic hardening draft pehle nahi tha.
- Jhootha PASS: title="  ", hook_line=" ", youtube pinned_comment=" " description=" ", thumbnail ek .txt file — run_dry_run ok=True.
- instagram caption/hashtags whitespace/junk PASS hota tha.
- guardrail reasons=123 par TypeError crash; layout elements set par json.dumps crash; human_ratio ok=False value=0 par check PASS.
- probe_media jhootha PASS: fps gayab, codec mpeg4, audio mp3 channels=8 sample_rate=999999, max=-1dB mean=-70dB click-only — ok=True. streams="abc" par AttributeError crash.
- _parse_fraction nan/inf/negative deta tha.
- _scrub leak: ghp_/gsk_/AIza/telegram token/URL userinfo/"api_key: xyz" colon wala.
- yt_private_payload: description unbounded, khaali/200-char tags, title mein <>.
- report_markdown: channel newline se nakli heading, ok="false" string par ✅.

## Mercury rounds
- R1 low max 65536: 57,037 token. Code draft + pytest test file.
- R2 corrected (sirf test unittest mein): 22,794 token. Test import galat tha (`from pipeline import dry_run`).
- R3 corrected chhota patch: 3,099 token. R3 as-is REJECT — invented _scrub signature, [REDACTED] label badla, hook_line.strip non-str crash, import path galat. Sirf do iraade liye: telegram regex {30,}->{20,}, aur hook maujood ho toh whitespace hook fail.
- Kul: 82,930 token.

## Overlay jaanch (offline /tmp, asal code untouched)
- R1 code + R2 test (import sudhaar kar): 58 test mein 56 PASS, 2 FAIL (telegram fixture scrub, whitespace hook).
- Adapted patch (regex {20,} + hook_present niyam, [SCRUBBED] label barkarar): **58/58 PASS**.
- Muse probe dobara: nakli pack FAIL (title/hook, thumbnail, youtube_pack laal), guardrail int fail-closed crash nahi, human 0 FAIL, probe fake FAIL wajah ke saath, probe good (h264/aac/30fps) PASS, streams malformed ok=False, scrub sab band, aam Hindi title barkarar, yt payload limits mein, markdown nakli heading band, fraction nan/inf/negative None.
- Apply lane dhyaan: R1 code block ke _scrub regex aur title/hook line par upar wala adapted patch lazmi lagaye, R3 function as-is na uthaye. Test file R2 wali hai, import line `import dry_run` kare (sys.path parent pattern barkarar).
- Layout elements set par safe_zones ab bhi PASS hota hai (ok=True + detail fallback) — malformed elements fail karna hai ya nahi, apply lane faisla kare, crash band hai.

## Behaviour (apply par)
- Whitespace title/hook/pinned/description/caption fail; thumbnail asal PNG/JPEG/WebP magic lazmi, text file reject.
- probe_media: fps lazmi 24-60, codec allowlist h264/hevc/av1/vp9, audio channels 1-2, sample_rate 16000-192000, mean_volume -50dB se neeche fail.
- human_ratio 0 pass nahi; malformed guardrail/layout crash ki jagah fail-closed.
- Missing optional (layout/human_ratio/guardrail) ka vyavhaar barkarar — master pack bina human_ratio PASS expected hai; docstring "gayab = warning" se mel nahi, owner faisla baaki.
- yt payload: description 5000 cap, tags kul 500 cap, khaali/lamba tag hata, title <> hata, private hamesha.

## NOT VERIFIED
Asal ffmpeg media par naye probe thresholds (codec allowlist/mean -50) calibration, asal thumbnail dimensions (sirf magic+size), rotation side_data asal file, Windows laptop, live YouTube/Instagram kuch nahi. Kuch post/push/deploy/network nahi, posting taale band.

---
# Mercury R1 output (code draft + purani pytest test)
```python
"""#32 Private dry-run script/checklist runner — asal channel par kuch
jaane se pehle poori jaanch, bina publish kiye.

Jaanch: pack ke hisse (hook/growth/thumbnail/safe-zone/pacing/human
ratio/cap/kill/approval), media file spec (ffprobe: 1080x1920, fps,
duration, size), YT private/unlisted payload, IG ke liye saaf note
(IG par private reel nahi hota — dry-run container bana kar publish
NA karo, ya test account; container 24h mein khud expire).
Report JSON + Markdown. Exit code 0 = sab pass.
"""
import argparse, json, math, os, re, subprocess, sys, unicodedata

# --- constants ---
ALLOWED_CHANNELS = ("snap", "ramtech", "editing")
ALLOWED_VIDEO_CODECS = {"h264", "hevc", "av1", "vp9"}
ALLOWED_AUDIO_CODECS = {"aac", "mp3", "opus", "vorbis", "flac", "pcm_s16le"}
MEAN_VOLUME_THRESHOLD = -50.0
MAX_VOLUME_THRESHOLD = -40.0
MIN_FPS, MAX_FPS = 24.0, 60.0
MIN_SAMPLE_RATE, MAX_SAMPLE_RATE = 16000, 192000
MAX_TAG_LEN = 100
MAX_TAGS_TOTAL_LEN = 500
MAX_DESCRIPTION_LEN = 5000
MAX_TITLE_LEN = 100
MAX_HASHTAGS = 30
MAX_THUMBNAIL_MB = 10


def _scrub(s):
    """Secrets/tokens error messages mein nahi."""
    if not isinstance(s, str):
        s = str(s)
    s = re.sub(r"(access_token|access-token|oauth_token|client_secret|api_key|apikey)=[^&\s\"']+", r"\1=[SCRUBBED]", s, flags=re.I)
    s = re.sub(r"Bearer\s+[A-Za-z0-9._~+/=-]+", "Bearer [SCRUBBED]", s)
    s = re.sub(r"([?&](?:token|key|secret|sig)=)[^&\s\"']+", r"\1[SCRUBBED]", s, flags=re.I)
    # GitHub tokens (ghp_, gsk_)
    s = re.sub(r"ghp_[A-Za-z0-9]+", "ghp_[SCRUBBED]", s)
    s = re.sub(r"gsk_[A-Za-z0-9]+", "gsk_[SCRUBBED]", s)
    # Google API keys (AIza...)
    s = re.sub(r"AIza[0-9A-Za-z_-]{20,}", "AIza[SCRUBBED]", s)
    # Telegram bot tokens: digits:AA...
    s = re.sub(r"\b\d{6,10}:[A-Za-z0-9_-]{30,}\b", "[SCRUBBED]", s)
    # URL userinfo https://user:pass@host
    s = re.sub(r"(https?://)[^/\s:@]+:[^/\s@]+@", r"\1[SCRUBBED]:[SCRUBBED]@", s)
    # api_key: xyz colon style
    s = re.sub(r"(api_key|apikey|access_token|client_secret)\s*:\s*\S+", r"\1: [SCRUBBED]", s, flags=re.I)
    return s


def _parse_fraction(s):
    if not isinstance(s, str):
        return None
    try:
        if "/" in s:
            num, den = s.split("/", 1)
            num, den = float(num), float(den)
            if den == 0:
                return None
            val = num / den
        else:
            val = float(s)
        if not math.isfinite(val) or val <= 0:
            return None
        return val
    except (ValueError, TypeError):
        return None


def _probe_ffprobe(path):
    """ffprobe chalao, output malformed ho toh dur handle karo."""
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json",
             "-show_streams", "-show_format", path],
            capture_output=True, text=True, timeout=60)
        d = json.loads(out.stdout or "{}")
        if not isinstance(d, dict):
            return None, "ffprobe output malformed"
        return d, ""
    except Exception as e:
        return None, f"ffprobe fail: {_scrub(str(e))}"


def _safe_json(obj):
    try:
        return json.dumps(obj, ensure_ascii=False)
    except (TypeError, ValueError):
        return f"<unserializable: {type(obj).__name__}>"


def _check_thumbnail(tp):
    """Return (ok, detail)."""
    if not isinstance(tp, str) or not tp:
        return False, "thumbnail gayab"
    if not os.path.exists(tp):
        return False, f"thumbnail file nahi mili: {tp}"
    if not os.path.isfile(tp):
        return False, "thumbnail file nahi hai (dir?)"
    if os.path.islink(tp) and os.path.isdir(os.path.realpath(tp)):
        return False, "thumbnail symlink-to-dir hai"
    real = os.path.realpath(tp)
    if not os.path.isfile(real):
        return False, "thumbnail symlink broken"
    try:
        sz = os.path.getsize(real)
    except OSError:
        return False, "thumbnail size unavailable"
    if sz <= 0:
        return False, "thumbnail empty"
    if sz > MAX_THUMBNAIL_MB * 1048576:
        return False, f"thumbnail size {sz/1048576:.1f}MB > {MAX_THUMBNAIL_MB}MB"
    try:
        with open(real, "rb") as f:
            head = f.read(16)
    except OSError:
        return False, "thumbnail read failed"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return True, f"{tp} ({sz/1048576:.1f}MB)"
    if head.startswith(b"\xff\xd8\xff"):
        return True, f"{tp} ({sz/1048576:.1f}MB)"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return True, f"{tp} ({sz/1048576:.1f}MB)"
    return False, f"thumbnail not an image (PNG/JPEG/WebP): {tp}"


def _validate_instagram_pack(ip):
    caption = ip.get("caption", "")
    if not isinstance(caption, str) or not caption.strip():
        return False, "caption empty/whitespace"
    hashtags = ip.get("hashtags", [])
    if not isinstance(hashtags, list):
        return False, "hashtags not a list"
    if len(hashtags) > MAX_HASHTAGS:
        return False, f"hashtags count {len(hashtags)} > {MAX_HASHTAGS}"
    for h in hashtags:
        if not isinstance(h, str) or not h.strip():
            return False, "hashtag empty/non-string"
        if not h.startswith("#"):
            return False, f"hashtag '{h}' must start with #"
    return True, f"caption {len(caption.strip())} chars, {len(hashtags)} hashtags"


def probe_media(path):
    if not isinstance(path, str) or not path or not os.path.isfile(path):
        return {"ok": False, "problems": ["file not found"], "has_audio": False,
                "max_volume_db": None, "mean_volume_db": None}

    d, err = _probe_ffprobe(path)
    if d is None:
        return {"ok": False, "problems": [err], "has_audio": False,
                "max_volume_db": None, "mean_volume_db": None}

    streams = d.get("streams")
    fmt = d.get("format")
    if not isinstance(streams, list):
        return {"ok": False, "problems": ["streams malformed"], "has_audio": False,
                "max_volume_db": None, "mean_volume_db": None}
    if not isinstance(fmt, dict):
        return {"ok": False, "problems": ["format malformed"], "has_audio": False,
                "max_volume_db": None, "mean_volume_db": None}

    video = next((s for s in streams if isinstance(s, dict) and s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if isinstance(s, dict) and s.get("codec_type") == "audio"), None)

    try:
        duration_s = float(fmt.get("duration", 0) or 0)
        if not math.isfinite(duration_s) or duration_s < 0:
            duration_s = 0
    except (ValueError, TypeError):
        duration_s = 0

    try:
        size_bytes = os.path.getsize(path)
    except Exception:
        return {"ok": False, "problems": ["file size unavailable"], "has_audio": False,
                "max_volume_db": None, "mean_volume_db": None}
    size_mb = size_bytes / (1024 * 1024)

    problems = []
    has_audio = audio is not None
    width = height = codec = None

    if not video:
        problems.append("no video stream")
    else:
        codec = video.get("codec_name")
        if codec not in ALLOWED_VIDEO_CODECS:
            problems.append(f"video codec '{codec}' not allowed (h264/hevc/av1/vp9)")

        width = video.get("width")
        height = video.get("height")
        if isinstance(width, bool) or not isinstance(width, int):
            problems.append(f"width invalid: {width!r}")
            width = None
        if isinstance(height, bool) or not isinstance(height, int):
            problems.append(f"height invalid: {height!r}")
            height = None

        side_data = video.get("side_data_list") or []
        rotation = 0
        for sd in side_data:
            if isinstance(sd, dict) and sd.get("rotation") is not None:
                try:
                    rotation = float(sd["rotation"])
                except (ValueError, TypeError):
                    rotation = 0
                break
        if rotation not in (0, 90, 180, 270):
            problems.append(f"unsupported rotation {rotation}")
        elif rotation in (90, 270) and width is not None and height is not None:
            width, height = height, width

        if width != 1080 or height != 1920:
            problems.append(f"wrong resolution {width}x{height}, expected 1080x1920")

        fr = _parse_fraction(video.get("avg_frame_rate") or video.get("r_frame_rate"))
        if fr is None:
            problems.append("fps missing/invalid")
        elif fr < MIN_FPS or fr > MAX_FPS:
            problems.append(f"fps {fr} — {MIN_FPS:.0f}-{MAX_FPS:.0f} chahiye")

        if not (3 <= duration_s <= 900):
            problems.append(f"duration {duration_s:.2f}s outside 3-900s")
        if size_mb > 300:
            problems.append(f"size {size_mb:.1f}MB exceeds 300MB")

    if audio is not None:
        acodec = audio.get("codec_name")
        if acodec not in ALLOWED_AUDIO_CODECS:
            problems.append(f"audio codec '{acodec}' not allowed")
        channels = audio.get("channels")
        if not isinstance(channels, int) or isinstance(channels, bool) or not (1 <= channels <= 2):
            problems.append(f"audio channels invalid: {channels!r}")
        sr = audio.get("sample_rate")
        try:
            sr_int = int(sr)
            if sr_int < MIN_SAMPLE_RATE or sr_int > MAX_SAMPLE_RATE:
                problems.append(f"sample_rate {sr_int} outside {MIN_SAMPLE_RATE}-{MAX_SAMPLE_RATE}")
        except (TypeError, ValueError):
            problems.append(f"sample_rate invalid: {sr!r}")
    elif not has_audio:
        problems.append("no audio track")

    if problems:
        return {
            "ok": False, "problems": problems,
            "width": width, "height": height,
            "duration_s": duration_s, "size_mb": round(size_mb, 2),
            "codec": codec, "has_audio": has_audio,
            "max_volume_db": None, "mean_volume_db": None,
        }

    # Run volumedetect
    pattern_max = re.compile(r"max_volume:\s*(-inf|-?\d+(?:\.\d+)?)\s*dB")
    pattern_mean = re.compile(r"mean_volume:\s*(-inf|-?\d+(?:\.\d+)?)\s*dB")

    try:
        r = subprocess.run(
            ["ffmpeg", "-i", path, "-af", "volumedetect", "-f", "null", "-"],
            capture_output=True, text=True, timeout=120,
        )
        if r.returncode != 0:
            return {
                "ok": False, "problems": ["ffmpeg failed"],
                "width": width, "height": height,
                "duration_s": duration_s, "size_mb": round(size_mb, 2),
                "codec": codec, "has_audio": has_audio,
                "max_volume_db": None, "mean_volume_db": None,
            }
        stderr = r.stderr
    except Exception:
        return {
            "ok": False, "problems": ["ffmpeg failed"],
            "width": width, "height": height,
            "duration_s": duration_s, "size_mb": round(size_mb, 2),
            "codec": codec, "has_audio": has_audio,
            "max_volume_db": None, "mean_volume_db": None,
        }

    max_volume = None
    mean_volume = None
    for line in stderr.splitlines():
        m = pattern_max.search(line)
        if m:
            val = m.group(1)
            max_volume = None if val == "-inf" else float(val)
        m = pattern_mean.search(line)
        if m:
            val = m.group(1)
            mean_volume = None if val == "-inf" else float(val)

    if max_volume is None or mean_volume is None:
        return {
            "ok": False, "problems": ["volumedetect output missing"],
            "width": width, "height": height,
            "duration_s": duration_s, "size_mb": round(size_mb, 2),
            "codec": codec, "has_audio": has_audio,
            "max_volume_db": max_volume, "mean_volume_db": mean_volume,
        }

    if max_volume < MAX_VOLUME_THRESHOLD:
        return {
            "ok": False,
            "problems": [f"audio too quiet: max volume {max_volume} dB < {MAX_VOLUME_THRESHOLD} dB"],
            "width": width, "height": height,
            "duration_s": duration_s, "size_mb": round(size_mb, 2),
            "codec": codec, "has_audio": has_audio,
            "max_volume_db": max_volume, "mean_volume_db": mean_volume,
        }

    if mean_volume < MEAN_VOLUME_THRESHOLD:
        return {
            "ok": False,
            "problems": [f"audio too quiet: mean volume {mean_volume} dB < {MEAN_VOLUME_THRESHOLD} dB"],
            "width": width, "height": height,
            "duration_s": duration_s, "size_mb": round(size_mb, 2),
            "codec": codec, "has_audio": has_audio,
            "max_volume_db": max_volume, "mean_volume_db": mean_volume,
        }

    return {
        "ok": True, "problems": [],
        "width": width, "height": height,
        "duration_s": duration_s, "size_mb": round(size_mb, 2),
        "codec": codec, "has_audio": has_audio,
        "max_volume_db": max_volume, "mean_volume_db": mean_volume,
    }


def yt_private_payload(title, description, tags):
    """Dry-run upload hamesha private; public Rishabh ki haan ke baad."""
    if not isinstance(title, str):
        title = ""
    if not isinstance(description, str):
        description = ""
    if not isinstance(tags, list):
        tags = []
    title = re.sub(r"[<>]", "", title)[:MAX_TITLE_LEN]
    description = description[:MAX_DESCRIPTION_LEN]
    clean_tags = []
    for t in tags:
        if not isinstance(t, str):
            continue
        t = t.strip()
        if not t or len(t) > MAX_TAG_LEN:
            continue
        clean_tags.append(t)
    total = 0
    final_tags = []
    for t in clean_tags:
        if total + len(t) > MAX_TAGS_TOTAL_LEN:
            break
        final_tags.append(t)
        total += len(t)
    final_tags = final_tags[:25]
    return {"snippet": {"title": title, "description": description, "tags": final_tags},
            "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False},
            "note": "dry-run = private; unlisted/public approval ke baad hi"}


def run_dry_run(pack):
    """pack: {channel, platform, title, media_path?, thumbnail_path?,
    hook?, youtube_pack?, instagram_pack?, pacing?, layout?,
    human_ratio?, guardrail?} — jo hissa hai woh jaancha jayega,
    jo gayab hai woh warning banega (chup-chaap pass nahi)."""
    if not isinstance(pack, dict):
        return {"ok": False, "channel": None, "checks": [],
                "yt_private_payload": None,
                "verdict": "DRY-RUN FAIL — pack JSON invalid"}
    checks = []
    def add(name, ok, detail=""):
        checks.append({"check": name, "ok": bool(ok), "detail": str(detail)})

    channel = pack.get("channel")
    platform = pack.get("platform")
    if platform is not None and not isinstance(platform, str):
        add("platform", False, "platform type invalid")
        platform = None
    elif platform is not None and platform not in ("youtube", "instagram"):
        add("platform", False, f"platform '{platform}' invalid — sirf youtube/instagram")
    else:
        add("platform", True, platform or "any")

    add("channel", isinstance(channel, str) and channel in ALLOWED_CHANNELS,
        str(channel))

    title = pack.get("title")
    hook = pack.get("hook")
    if hook is not None and not isinstance(hook, dict):
        hook = {}
    title_ok = isinstance(title, str) and bool(title.strip())
    hook_line = hook.get("hook_line") if isinstance(hook, dict) else None
    hook_ok = isinstance(hook_line, str) and bool(hook_line.strip())
    add("title/hook", title_ok or hook_ok)

    media_path = pack.get("media_path")
    if isinstance(media_path, str) and media_path:
        m = probe_media(media_path)
        add("media_spec", m["ok"], "; ".join(map(str, m.get("problems", []))) or
            f"{m.get('width')}x{m.get('height')} {m.get('duration_s')}s {m.get('size_mb')}MB")
    else:
        add("media_spec", False, "media_path nahi diya — dry-run adhura")

    tp = pack.get("thumbnail_path")
    thumb_ok, thumb_detail = _check_thumbnail(tp)
    add("thumbnail", thumb_ok, thumb_detail)

    yp = pack.get("youtube_pack")
    ip = pack.get("instagram_pack")
    yp_invalid = yp is not None and not isinstance(yp, dict)
    ip_invalid = ip is not None and not isinstance(ip, dict)
    if yp_invalid:
        yp = {"_invalid": True}
    if ip_invalid:
        ip = {"_invalid": True}

    if platform in (None, "youtube"):
        if isinstance(yp, dict) and not yp.get("_invalid"):
            pc = yp.get("pinned_comment", "")
            desc = yp.get("description", "")
            yp_ok = (isinstance(pc, str) and bool(pc.strip()) and
                     isinstance(desc, str) and bool(desc.strip()))
            detail = ""
            if not yp_ok:
                parts = []
                if not (isinstance(pc, str) and pc.strip()):
                    parts.append("pinned_comment empty/whitespace")
                if not (isinstance(desc, str) and desc.strip()):
                    parts.append("description empty/whitespace")
                detail = "; ".join(parts)
            add("youtube_pack", yp_ok, detail)
        else:
            add("youtube_pack", False, "youtube_pack invalid/gayab")
    if platform in (None, "instagram"):
        if isinstance(ip, dict) and not ip.get("_invalid"):
            ip_ok, ip_detail = _validate_instagram_pack(ip)
            add("instagram_pack", ip_ok, ip_detail)
        else:
            add("instagram_pack", False, "instagram_pack invalid/gayab")
        add("ig_private_note", True,
            "IG par private reel nahi — container bana kar publish mat karo / test account")

    pacing = pack.get("pacing")
    if pacing is None:
        add("pacing", False, "pacing jaanch gayab hai — NOT VERIFIED")
    elif isinstance(pacing, dict):
        score = pacing.get("score")
        warnings = pacing.get("warnings", [])
        valid = (pacing.get("ok") is True
                 and type(score) in (int, float)
                 and score == score
                 and score not in (float("inf"), float("-inf"))
                 and 70 <= score <= 100
                 and isinstance(warnings, list)
                 and all(isinstance(w, str) for w in warnings))
        detail_warnings = ("; ".join(warnings)
                           if isinstance(warnings, list)
                           and all(isinstance(w, str) for w in warnings)
                           else "warnings malformed")
        add("pacing", valid, f"score {score}; {detail_warnings}")
    else:
        add("pacing", False, "pacing dict nahi hai")

    layout = pack.get("layout")
    if layout is not None:
        if isinstance(layout, dict):
            add("safe_zones", layout.get("ok") is True, _safe_json(layout.get("elements", {})))
        else:
            add("safe_zones", False, "layout dict nahi hai")

    hr = pack.get("human_ratio")
    if hr is not None:
        if isinstance(hr, dict):
            ok = hr.get("ok") is True
            note = hr.get("note", "")
            if not isinstance(note, str):
                note = str(note)
            if not ok:
                for key in ("value", "ratio"):
                    val = hr.get(key)
                    if isinstance(val, bool):
                        continue
                    if isinstance(val, (int, float)):
                        fval = float(val)
                        ok = 0 < fval <= 1
                        if ok:
                            break
            add("human_ratio", ok, note)
        else:
            add("human_ratio", False, "human_ratio dict nahi hai")

    guardrail = pack.get("guardrail")
    if guardrail is not None:
        if isinstance(guardrail, dict):
            reasons = guardrail.get("reasons", [])
            if not isinstance(reasons, list):
                add("cap_kill_approval", False, "reasons not a list")
            else:
                add("cap_kill_approval", guardrail.get("ok") is True,
                    "; ".join(map(str, reasons)) or "sab taale khule")
        else:
            add("cap_kill_approval", False, "guardrail dict nahi hai")

    ok = all(c["ok"] for c in checks)
    yt_payload = None
    if isinstance(yp, dict) and not yp.get("_invalid"):
        yt_payload = yt_private_payload(
            title if isinstance(title, str) else "",
            yp.get("description", "") if isinstance(yp.get("description"), str) else "",
            yp.get("tags", []) if isinstance(yp.get("tags"), list) else [])
    return {"ok": ok, "channel": channel, "checks": checks,
            "yt_private_payload": yt_payload,
            "verdict": "DRY-RUN PASS — private upload ke liye taiyaar" if ok
                       else "DRY-RUN FAIL — upar wale laal hisse theek karo, publish nahi"}


def report_markdown(result):
    if not isinstance(result, dict):
        return "# Dry-run report\n\n**MALFORMED RESULT**\n"
    channel = _scrub(str(result.get('channel', ''))).replace("\n", " ").replace("\r", " ")
    verdict = _scrub(str(result.get('verdict', ''))).replace("\n", " ").replace("\r", " ")
    lines = [f"# Dry-run report — {channel}", "",
             f"**{verdict}**", ""]
    checks = result.get("checks")
    if not isinstance(checks, list):
        checks = []
    for c in checks:
        if not isinstance(c, dict):
            continue
        ok_mark = "✅" if c.get("ok") is True else "❌"
        name = _scrub(str(c.get("check", ""))).replace("\n", " ").replace("\r", " ")
        detail = c.get("detail", "")
        if not isinstance(detail, str):
            detail = str(detail)
        detail = _scrub(detail).replace("\n", " ").replace("\r", " ")
        lines.append(f"- {ok_mark} {name}: {detail}")
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="Private dry-run checklist")
    ap.add_argument("pack_json", help="pack JSON file")
    ap.add_argument("--md", action="store_true", help="Markdown report")
    args = ap.parse_args(argv)
    try:
        with open(args.pack_json, encoding="utf-8") as f:
            pack_data = json.load(f)
    except FileNotFoundError:
        print(f"error: file nahi mili: {args.pack_json}", file=sys.stderr)
        return 2
    except IsADirectoryError:
        print(f"error: directory hai, file chahiye: {args.pack_json}", file=sys.stderr)
        return 2
    except UnicodeDecodeError as e:
        print(f"error: file UTF-8 nahi hai: {e}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as e:
        print(f"error: bad JSON: {e}", file=sys.stderr)
        return 2
    result = run_dry_run(pack_data)
    if args.md:
        print(report_markdown(result))
    else:
        def _sanitize(obj):
            if isinstance(obj, float):
                if obj != obj or obj in (float("inf"), float("-inf")):
                    return None
                return obj
            elif isinstance(obj, dict):
                return {k: _sanitize(v) for k, v in obj.items()}
            elif isinstance(obj, list):
                return [_sanitize(v) for v in obj]
            elif isinstance(obj, (str, int, bool)) or obj is None:
                return obj
            else:
                return str(obj)
        print(json.dumps(_sanitize(result), ensure_ascii=False, indent=2, allow_nan=False))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
```

---

```python
"""Hardening tests for dry_run.py — offline, subprocess mock, no network."""
import json
import os
import sys
from unittest.mock import patch, MagicMock

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pipeline import dry_run


class TestScrub:
    def test_github_tokens(self):
        assert "ghp_[SCRUBBED]" in dry_run._scrub("token ghp_abc123")
        assert "gsk_[SCRUBBED]" in dry_run._scrub("key gsk_xyz789")

    def test_google_api_key(self):
        assert "AIza[SCRUBBED]" in dry_run._scrub("key AIza" "SyABCDEFGHIJKLMNOPQRSTUVWX")

    def test_telegram_bot_token(self):
        assert "[SCRUBBED]" in dry_run._scrub("bot 123456789:ABCdefGHIjklMNOpqrsTUVwxyz")

    def test_url_userinfo(self):
        assert "https://[SCRUBBED]:[SCRUBBED]@host" in dry_run._scrub("https://user:pass@host/path")

    def test_api_key_colon(self):
        assert "api_key: [SCRUBBED]" in dry_run._scrub("api_key: xyz123")

    def test_normal_text_preserved(self):
        s = "मेरा नाम राम है और मैं काम करता हूँ"
        assert dry_run._scrub(s) == s
        assert dry_run._scrub("simple title here") == "simple title here"


class TestParseFraction:
    def test_nan(self):
        assert dry_run._parse_fraction("nan") is None

    def test_inf(self):
        assert dry_run._parse_fraction("inf") is None
        assert dry_run._parse_fraction("-inf") is None

    def test_huge(self):
        assert dry_run._parse_fraction("1e999") is None

    def test_negative(self):
        assert dry_run._parse_fraction("-30") is None

    def test_zero_denominator(self):
        assert dry_run._parse_fraction("1/0") is None

    def test_valid(self):
        assert dry_run._parse_fraction("30/1") == 30.0
        assert dry_run._parse_fraction("29.97") == 29.97


class TestProbeMedia:
    def test_nonexistent(self):
        r = dry_run.probe_media("/nonexistent/file.mp4")
        assert r["ok"] is False
        assert "file not found" in r["problems"]
        assert r["max_volume_db"] is None
        assert r["mean_volume_db"] is None

    def test_malformed_streams(self, tmp_path):
        p = tmp_path / "video.mp4"
        p.write_bytes(b"fake")
        with patch.object(dry_run.subprocess, "run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout='{"streams": "abc", "format": {}}')
            r = dry_run.probe_media(str(p))
        assert r["ok"] is False
        assert "streams malformed" in r["problems"]

    def test_fps_missing(self, tmp_path):
        p = tmp_path / "video.mp4"
        p.write_bytes(b"fake")
        fake_info = {
            "streams": [
                {"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920},
                {"codec_type": "audio", "codec_name": "aac", "channels": 2, "sample_rate": "44100"},
            ],
            "format": {"duration": "10.0"},
        }
        with patch.object(dry_run.subprocess, "run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout=json.dumps(fake_info))
            r = dry_run.probe_media(str(p))
        assert r["ok"] is False
        assert any("fps" in pr for pr in r["problems"])

    def test_mpeg4_rejected(self, tmp_path):
        p = tmp_path / "video.mp4"
        p.write_bytes(b"fake")
        fake_info = {
            "streams": [
                {"codec_type": "video", "codec_name": "mpeg4", "width": 1080, "height": 1920,
                 "avg_frame_rate": "30/1"},
                {"codec_type": "audio", "codec_name": "aac", "channels": 2, "sample_rate": "44100"},
            ],
            "format": {"duration": "10.0"},
        }
        with patch.object(dry_run.subprocess, "run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout=json.dumps(fake_info))
            r = dry_run.probe_media(str(p))
        assert r["ok"] is False
        assert any("codec" in pr for pr in r["problems"])

    def test_audio_channels_invalid(self, tmp_path):
        p = tmp_path / "video.mp4"
        p.write_bytes(b"fake")
        fake_info = {
            "streams": [
                {"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920,
                 "avg_frame_rate": "30/1"},
                {"codec_type": "audio", "codec_name": "mp3", "channels": 8, "sample_rate": "44100"},
            ],
            "format": {"duration": "10.0"},
        }
        with patch.object(dry_run.subprocess, "run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout=json.dumps(fake_info))
            r = dry_run.probe_media(str(p))
        assert r["ok"] is False
        assert any("channels" in pr for pr in r["problems"])

    def test_sample_rate_invalid(self, tmp_path):
        p = tmp_path / "video.mp4"
        p.write_bytes(b"fake")
        fake_info = {
            "streams": [
                {"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920,
                 "avg_frame_rate": "30/1"},
                {"codec_type": "audio", "codec_name": "aac", "channels": 2, "sample_rate": "999999"},
            ],
            "format": {"duration": "10.0"},
        }
        with patch.object(dry_run.subprocess, "run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout=json.dumps(fake_info))
            r = dry_run.probe_media(str(p))
        assert r["ok"] is False
        assert any("sample_rate" in pr for pr in r["problems"])

    def test_mean_volume_too_low(self, tmp_path):
        p = tmp_path / "video.mp4"
        p.write_bytes(b"fake")
        fake_info = {
            "streams": [
                {"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920,
                 "avg_frame_rate": "30/1"},
                {"codec_type": "audio", "codec_name": "aac", "channels": 2, "sample_rate": "44100"},
            ],
            "format": {"duration": "10.0"},
        }
        volumedetect_out = "max_volume: -1.0 dB\nmean_volume: -70.0 dB\n"
        with patch.object(dry_run.subprocess, "run") as mock_run:
            def side_effect(cmd, **kwargs):
                if cmd[0] == "ffprobe":
                    return MagicMock(returncode=0, stdout=json.dumps(fake_info))
                return MagicMock(returncode=0, stderr=volumedetect_out)
            mock_run.side_effect = side_effect
            r = dry_run.probe_media(str(p))
        assert r["ok"] is False
        assert any("mean volume" in pr for pr in r["problems"])

    def test_silent_fails(self, tmp_path):
        p = tmp_path / "video.mp4"
        p.write_bytes(b"fake")
        fake_info = {
            "streams": [
                {"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920,
                 "avg_frame_rate": "30/1"},
                {"codec_type": "audio", "codec_name": "aac", "channels": 2, "sample_rate": "44100"},
            ],
            "format": {"duration": "10.0"},
        }
        volumedetect_out = "max_volume: -inf dB\nmean_volume: -inf dB\n"
        with patch.object(dry_run.subprocess, "run") as mock_run:
            def side_effect(cmd, **kwargs):
                if cmd[0] == "ffprobe":
                    return MagicMock(returncode=0, stdout=json.dumps(fake_info))
                return MagicMock(returncode=0, stderr=volumedetect_out)
            mock_run.side_effect = side_effect
            r = dry_run.probe_media(str(p))
        assert r["ok"] is False

    def test_loud_passes(self, tmp_path):
        p = tmp_path / "video.mp4"
        p.write_bytes(b"fake")
        fake_info = {
            "streams": [
                {"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920,
                 "avg_frame_rate": "30/1"},
                {"codec_type": "audio", "codec_name": "aac", "channels": 2, "sample_rate": "44100"},
            ],
            "format": {"duration": "10.0"},
        }
        volumedetect_out = "max_volume: -1.0 dB\nmean_volume: -20.0 dB\n"
        with patch.object(dry_run.subprocess, "run") as mock_run:
            def side_effect(cmd, **kwargs):
                if cmd[0] == "ffprobe":
                    return MagicMock(returncode=0, stdout=json.dumps(fake_info))
                return MagicMock(returncode=0, stderr=volumedetect_out)
            mock_run.side_effect = side_effect
            r = dry_run.probe_media(str(p))
        assert r["ok"] is True

    def test_width_bool_rejected(self, tmp_path):
        p = tmp_path / "video.mp4"
        p.write_bytes(b"fake")
        fake_info = {
            "streams": [
                {"codec_type": "video", "codec_name": "h264", "width": True, "height": 1920,
                 "avg_frame_rate": "30/1"},
                {"codec_type": "audio", "codec_name": "aac", "channels": 2, "sample_rate": "44100"},
            ],
            "format": {"duration": "10.0"},
        }
        with patch.object(dry_run.subprocess, "run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout=json.dumps(fake_info))
            r = dry_run.probe_media(str(p))
        assert r["ok"] is False
        assert any("width" in pr for pr in r["problems"])

    def test_rotation_90_swaps_dims(self, tmp_path):
        p = tmp_path / "video.mp4"
        p.write_bytes(b"fake")
        fake_info = {
            "streams": [
                {"codec_type": "video", "codec_name": "h264", "width": 1920, "height": 1080,
                 "avg_frame_rate": "30/1", "side_data_list": [{"rotation": 90}]},
                {"codec_type": "audio", "codec_name": "aac", "channels": 2, "sample_rate": "44100"},
            ],
            "format": {"duration": "10.0"},
        }
        volumedetect_out = "max_volume: -1.0 dB\nmean_volume: -20.0 dB\n"
        with patch.object(dry_run.subprocess, "run") as mock_run:
            def side_effect(cmd, **kwargs):
                if cmd[0] == "ffprobe":
                    return MagicMock(returncode=0, stdout=json.dumps(fake_info))
                return MagicMock(returncode=0, stderr=volumedetect_out)
            mock_run.side_effect = side_effect
            r = dry_run.probe_media(str(p))
        assert r["ok"] is True


class TestRunDryRun:
    def _base_pack(self, **kw):
        pack = {
            "channel": "ramtech",
            "platform": "youtube",
            "title": "Real Title",
            "media_path": None,
        }
        pack.update(kw)
        return pack

    def test_whitespace_title_fails(self):
        pack = self._base_pack(title="   ")
        r = dry_run.run_dry_run(pack)
        th = next(c for c in r["checks"] if c["check"] == "title/hook")
        assert th["ok"] is False

    def test_whitespace_hook_fails(self):
        pack = self._base_pack(hook={"hook_line": "   "})
        r = dry_run.run_dry_run(pack)
        th = next(c for c in r["checks"] if c["check"] == "title/hook")
        assert th["ok"] is False

    def test_whitespace_pinned_comment_fails(self):
        pack = self._base_pack(youtube_pack={
            "pinned_comment": "   ", "description": "desc", "tags": [],
        })
        r = dry_run.run_dry_run(pack)
        yp = next(c for c in r["checks"] if c["check"] == "youtube_pack")
        assert yp["ok"] is False

    def test_whitespace_description_fails(self):
        pack = self._base_pack(youtube_pack={
            "pinned_comment": "comment", "description": "   ", "tags": [],
        })
        r = dry_run.run_dry_run(pack)
        yp = next(c for c in r["checks"] if c["check"] == "youtube_pack")
        assert yp["ok"] is False

    def test_guardrail_reasons_int_no_crash(self):
        pack = self._base_pack(guardrail={"ok": False, "reasons": 123})
        r = dry_run.run_dry_run(pack)
        gr = next(c for c in r["checks"] if c["check"] == "cap_kill_approval")
        assert gr["ok"] is False

    def test_layout_set_no_crash(self):
        pack = self._base_pack(layout={"ok": True, "elements": {1, 2, 3}})
        r = dry_run.run_dry_run(pack)
        assert isinstance(r, dict)

    def test_human_ratio_zero_fails(self):
        pack = self._base_pack(human_ratio={"ok": False, "value": 0})
        r = dry_run.run_dry_run(pack)
        hr = next(c for c in r["checks"] if c["check"] == "human_ratio")
        assert hr["ok"] is False

    def test_human_ratio_ok_true_passes(self):
        pack = self._base_pack(human_ratio={"ok": True, "value": 0.5})
        r = dry_run.run_dry_run(pack)
        hr = next(c for c in r["checks"] if c["check"] == "human_ratio")
        assert hr["ok"] is True

    def test_missing_optional_not_checked(self):
        pack = self._base_pack()
        r = dry_run.run_dry_run(pack)
        names = [c["check"] for c in r["checks"]]
        assert "human_ratio" not in names
        assert "safe_zones" not in names
        assert "cap_kill_approval" not in names

    def test_pacing_missing_fails(self):
        pack = self._base_pack()
        r = dry_run.run_dry_run(pack)
        pc = next(c for c in r["checks"] if c["check"] == "pacing")
        assert pc["ok"] is False
        assert "NOT VERIFIED" in pc["detail"]

    def test_master_pack_compat_mock(self):
        with patch.object(dry_run, "probe_media") as mock_probe:
            mock_probe.return_value = {
                "ok": True, "problems": [],
                "width": 1080, "height": 1920,
                "duration_s": 10.0, "size_mb": 1.5,
                "codec": "h264", "has_audio": True,
                "max_volume_db": -1.0, "mean_volume_db": -20.0,
            }
            pack = {
                "channel": "ramtech",
                "platform": "youtube",
                "title": "Test Title",
                "media_path": "/tmp/fake.mp4",
                "thumbnail_path": "/tmp/fake.png",
                "youtube_pack": {
                    "pinned_comment": "First!",
                    "description": "Test description",
                    "tags": ["test"],
                },
                "pacing": {"ok": True, "score": 85, "warnings": []},
                "layout": {"ok": True, "elements": {}},
                "guardrail": {"ok": True, "reasons": []},
            }
            with patch.object(dry_run, "_check_thumbnail") as mock_thumb:
                mock_thumb.return_value = (True, "/tmp/fake.png (0.1MB)")
                r = dry_run.run_dry_run(pack)
        assert r["ok"] is True


class TestThumbnail:
    def _pack_with_thumb(self, thumb_path):
        return {
            "channel": "ramtech",
            "platform": "youtube",
            "title": "Test",
            "media_path": None,
            "thumbnail_path": thumb_path,
        }

    def test_text_file_rejected(self, tmp_path):
        p = tmp_path / "thumb.txt"
        p.write_text("not an image")
        r = dry_run.run_dry_run(self._pack_with_thumb(str(p)))
        thumb = next(c for c in r["checks"] if c["check"] == "thumbnail")
        assert thumb["ok"] is False

    def test_png_accepted(self, tmp_path):
        p = tmp_path / "thumb.png"
        p.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 100)
        r = dry_run.run_dry_run(self._pack_with_thumb(str(p)))
        thumb = next(c for c in r["checks"] if c["check"] == "thumbnail")
        assert thumb["ok"] is True

    def test_jpeg_accepted(self, tmp_path):
        p = tmp_path / "thumb.jpg"
        p.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 100)
        r = dry_run.run_dry_run(self._pack_with_thumb(str(p)))
        thumb = next(c for c in r["checks"] if c["check"] == "thumbnail")
        assert thumb["ok"] is True

    def test_webp_accepted(self, tmp_path):
        p = tmp_path / "thumb.webp"
        p.write_bytes(b"RIFF" + b"\x00" * 4 + b"WEBP" + b"\x00" * 100)
        r = dry_run.run_dry_run(self._pack_with_thumb(str(p)))
        thumb = next(c for c in r["checks"] if c["check"] == "thumbnail")
        assert thumb["ok"] is True

    def test_empty_rejected(self, tmp_path):
        p = tmp_path / "empty.png"
        p.write_bytes(b"")
        r = dry_run.run_dry_run(self._pack_with_thumb(str(p)))
        thumb = next(c for c in r["checks"] if c["check"] == "thumbnail")
        assert thumb["ok"] is False

    def test_symlink_to_image(self, tmp_path):
        target = tmp_path / "real.png"
        target.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 100)
        link = tmp_path / "link.png"
        os.symlink(target, link)
        r = dry_run.run_dry_run(self._pack_with_thumb(str(link)))
        thumb = next(c for c in r["checks"] if c["check"] == "thumbnail")
        assert thumb["ok"] is True

    def test_symlink_to_text_rejected(self, tmp_path):
        target = tmp_path / "real.txt"
        target.write_text("not an image")
        link = tmp_path / "link.png"
        os.symlink(target, link)
        r = dry_run.run_dry_run(self._pack_with_thumb(str(link)))
        thumb = next(c for c in r["checks"] if c["check"] == "thumbnail")
        assert thumb["ok"] is False


class TestInstagramPack:
    def _base(self, **kw):
        pack = {
            "channel": "ramtech",
            "platform": "instagram",
            "title": "Test",
            "media_path": None,
        }
        pack.update(kw)
        return pack

    def test_caption_whitespace_fails(self):
        pack = self._base(instagram_pack={"caption": "   ", "hashtags": ["#test"]})
        r = dry_run.run_dry_run(pack)
        ig = next(c for c in r["checks"] if c["check"] == "instagram_pack")
        assert ig["ok"] is False

    def test_hashtags_empty_string_fails(self):
        pack = self._base(instagram_pack={"caption": "hello", "hashtags": [""]})
        r = dry_run.run_dry_run(pack)
        ig = next(c for c in r["checks"] if c["check"] == "instagram_pack")
        assert ig["ok"] is False

    def test_hashtags_non_string_fails(self):
        pack = self._base(instagram_pack={"caption": "hello", "hashtags": [123]})
        r = dry_run.run_dry_run(pack)
        ig = next(c for c in r["checks"] if c["check"] == "instagram_pack")
        assert ig["ok"] is False

    def test_hashtags_no_hash_fails(self):
        pack = self._base(instagram_pack={"caption": "hello", "hashtags": ["test"]})
        r = dry_run.run_dry_run(pack)
        ig = next(c for c in r["checks"] if c["check"] == "instagram_pack")
        assert ig["ok"] is False

    def test_valid_passes(self):
        pack = self._base(instagram_pack={"caption": "hello world", "hashtags": ["#test", "#demo"]})
        r = dry_run.run_dry_run(pack)
        ig = next(c for c in r["checks"] if c["check"] == "instagram_pack")
        assert ig["ok"] is True


class TestYtPayload:
    def test_description_truncated(self):
        payload = dry_run.yt_private_payload("Title", "x" * 10000, [])
        assert len(payload["snippet"]["description"]) <= 5000

    def test_tags_filtered(self):
        payload = dry_run.yt_private_payload("Title", "desc", ["", "short", "x" * 200])
        assert payload["snippet"]["tags"] == ["short"]

    def test_tags_total_length_capped(self):
        tags = ["a" * 100] * 10
        payload = dry_run.yt_private_payload("Title", "desc", tags)
        total = sum(len(t) for t in payload["snippet"]["tags"])
        assert total <= 500

    def test_title_angle_brackets_removed(self):
        payload = dry_run.yt_private_payload("Hello <World>", "desc", [])
        assert "<" not in payload["snippet"]["title"]
        assert ">" not in payload["snippet"]["title"]

    def test_privacy_private(self):
        payload = dry_run.yt_private_payload("Title", "desc", [])
        assert payload["status"]["privacyStatus"] == "private"


class TestReportMarkdown:
    def test_channel_newline_cleaned(self):
        result = {
            "channel": "ramtech\n# Fake Heading",
            "verdict": "DRY-RUN FAIL",
            "checks": [],
        }
        md = dry_run.report_markdown(result)
        assert "\n# Fake Heading" not in md

    def test_ok_string_false_is_not_checkmark(self):
        result = {
            "channel": "ramtech",
            "verdict": "DRY-RUN FAIL",
            "checks": [{"check": "test", "ok": "false", "detail": "x"}],
        }
        md = dry_run.report_markdown(result)
        assert "❌" in md
        assert "✅" not in md

    def test_secret_scrubbed(self):
        result = {
            "channel": "ramtech",
            "verdict": "DRY-RUN FAIL",
            "checks": [{"check": "test", "ok": False, "detail": "ghp_abc123"}],
        }
        md = dry_run.report_markdown(result)
        assert "ghp_[SCRUBBED]" in md
        assert "ghp_abc123" not in md


class TestCLI:
    def test_directory_error_exit2(self, tmp_path, capsys):
        d = tmp_path / "packdir"
        d.mkdir()
        rc = dry_run.main([str(d)])
        assert rc == 2
        err = capsys.readouterr().err
        assert "directory" in err.lower()

    def test_unicode_error_exit2(self, tmp_path, capsys):
        p = tmp_path / "pack.json"
        p.write_bytes(b"\xff\xfe\x00bad")
        rc = dry_run.main([str(p)])
        assert rc == 2
        err = capsys.readouterr().err
        assert "utf-8" in err.lower()

    def test_json_output_no_nan(self, tmp_path, capsys):
        p = tmp_path / "pack.json"
        p.write_text(json.dumps({
            "channel": "ramtech",
            "platform": "youtube",
            "title": "Test",
            "media_path": None,
        }))
        rc = dry_run.main([str(p)])
        out = capsys.readouterr().out
        data = json.loads(out)
        assert "NaN" not in out
        assert "Infinity" not in out
        assert rc in (0, 1)

    def test_markdown_output(self, tmp_path, capsys):
        p = tmp_path / "pack.json"
        p.write_text(json.dumps({
            "channel": "ramtech",
            "platform": "youtube",
            "title": "Test",
            "media_path": None,
        }))
        rc = dry_run.main([str(p), "--md"])
        out = capsys.readouterr().out
        assert "# Dry-run report" in out
        assert rc in (0, 1)
```

---
# Mercury R2 output (unittest test file, import sudhaar apply lane kare)
```python
"""Hardening tests for dry_run.py — offline, subprocess mock, no network."""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pipeline import dry_run


class TestScrub(unittest.TestCase):
    def test_github_tokens(self):
        self.assertIn("ghp_[SCRUBBED]", dry_run._scrub("token ghp_abc123"))
        self.assertIn("gsk_[SCRUBBED]", dry_run._scrub("key gsk_xyz789"))

    def test_google_api_key(self):
        self.assertIn("AIza[SCRUBBED]", dry_run._scrub("key AIza" "SyABCDEFGHIJKLMNOPQRSTUVWX"))

    def test_telegram_bot_token(self):
        self.assertIn("[SCRUBBED]", dry_run._scrub("bot 123456789:ABCdefGHIjklMNOpqrsTUVwxyz"))

    def test_url_userinfo(self):
        self.assertIn("https://[SCRUBBED]:[SCRUBBED]@host", dry_run._scrub("https://user:pass@host/path"))

    def test_api_key_colon(self):
        self.assertIn("api_key: [SCRUBBED]", dry_run._scrub("api_key: xyz123"))

    def test_normal_text_preserved(self):
        s = "मेरा नाम राम है और मैं काम करता हूँ"
        self.assertEqual(dry_run._scrub(s), s)
        self.assertEqual(dry_run._scrub("simple title here"), "simple title here")


class TestParseFraction(unittest.TestCase):
    def test_nan(self):
        self.assertIsNone(dry_run._parse_fraction("nan"))

    def test_inf(self):
        self.assertIsNone(dry_run._parse_fraction("inf"))
        self.assertIsNone(dry_run._parse_fraction("-inf"))

    def test_huge(self):
        self.assertIsNone(dry_run._parse_fraction("1e999"))

    def test_negative(self):
        self.assertIsNone(dry_run._parse_fraction("-30"))

    def test_zero_denominator(self):
        self.assertIsNone(dry_run._parse_fraction("1/0"))

    def test_valid(self):
        self.assertEqual(dry_run._parse_fraction("30/1"), 30.0)
        self.assertEqual(dry_run._parse_fraction("29.97"), 29.97)


class TestProbeMedia(unittest.TestCase):
    @staticmethod
    def _make_video(tmpdir):
        p = os.path.join(tmpdir, "video.mp4")
        with open(p, "wb") as f:
            f.write(b"fake")
        return p

    def test_nonexistent(self):
        r = dry_run.probe_media("/nonexistent/file.mp4")
        self.assertFalse(r["ok"])
        self.assertIn("file not found", r["problems"])
        self.assertIsNone(r["max_volume_db"])
        self.assertIsNone(r["mean_volume_db"])

    def test_malformed_streams(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = self._make_video(tmpdir)
            with patch.object(dry_run.subprocess, "run") as mock_run:
                mock_run.return_value = MagicMock(returncode=0, stdout='{"streams": "abc", "format": {}}')
                r = dry_run.probe_media(p)
            self.assertFalse(r["ok"])
            self.assertIn("streams malformed", r["problems"])

    def test_fps_missing(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = self._make_video(tmpdir)
            fake_info = {
                "streams": [
                    {"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920},
                    {"codec_type": "audio", "codec_name": "aac", "channels": 2, "sample_rate": "44100"},
                ],
                "format": {"duration": "10.0"},
            }
            with patch.object(dry_run.subprocess, "run") as mock_run:
                mock_run.return_value = MagicMock(returncode=0, stdout=json.dumps(fake_info))
                r = dry_run.probe_media(p)
            self.assertFalse(r["ok"])
            self.assertTrue(any("fps" in pr for pr in r["problems"]))

    def test_mpeg4_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = self._make_video(tmpdir)
            fake_info = {
                "streams": [
                    {"codec_type": "video", "codec_name": "mpeg4", "width": 1080, "height": 1920,
                     "avg_frame_rate": "30/1"},
                    {"codec_type": "audio", "codec_name": "aac", "channels": 2, "sample_rate": "44100"},
                ],
                "format": {"duration": "10.0"},
            }
            with patch.object(dry_run.subprocess, "run") as mock_run:
                mock_run.return_value = MagicMock(returncode=0, stdout=json.dumps(fake_info))
                r = dry_run.probe_media(p)
            self.assertFalse(r["ok"])
            self.assertTrue(any("codec" in pr for pr in r["problems"]))

    def test_audio_channels_invalid(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = self._make_video(tmpdir)
            fake_info = {
                "streams": [
                    {"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920,
                     "avg_frame_rate": "30/1"},
                    {"codec_type": "audio", "codec_name": "mp3", "channels": 8, "sample_rate": "44100"},
                ],
                "format": {"duration": "10.0"},
            }
            with patch.object(dry_run.subprocess, "run") as mock_run:
                mock_run.return_value = MagicMock(returncode=0, stdout=json.dumps(fake_info))
                r = dry_run.probe_media(p)
            self.assertFalse(r["ok"])
            self.assertTrue(any("channels" in pr for pr in r["problems"]))

    def test_sample_rate_invalid(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = self._make_video(tmpdir)
            fake_info = {
                "streams": [
                    {"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920,
                     "avg_frame_rate": "30/1"},
                    {"codec_type": "audio", "codec_name": "aac", "channels": 2, "sample_rate": "999999"},
                ],
                "format": {"duration": "10.0"},
            }
            with patch.object(dry_run.subprocess, "run") as mock_run:
                mock_run.return_value = MagicMock(returncode=0, stdout=json.dumps(fake_info))
                r = dry_run.probe_media(p)
            self.assertFalse(r["ok"])
            self.assertTrue(any("sample_rate" in pr for pr in r["problems"]))

    def test_mean_volume_too_low(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = self._make_video(tmpdir)
            fake_info = {
                "streams": [
                    {"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920,
                     "avg_frame_rate": "30/1"},
                    {"codec_type": "audio", "codec_name": "aac", "channels": 2, "sample_rate": "44100"},
                ],
                "format": {"duration": "10.0"},
            }
            volumedetect_out = "max_volume: -1.0 dB\nmean_volume: -70.0 dB\n"
            with patch.object(dry_run.subprocess, "run") as mock_run:
                def side_effect(cmd, **kwargs):
                    if cmd[0] == "ffprobe":
                        return MagicMock(returncode=0, stdout=json.dumps(fake_info))
                    return MagicMock(returncode=0, stderr=volumedetect_out)
                mock_run.side_effect = side_effect
                r = dry_run.probe_media(p)
            self.assertFalse(r["ok"])
            self.assertTrue(any("mean volume" in pr for pr in r["problems"]))

    def test_silent_fails(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = self._make_video(tmpdir)
            fake_info = {
                "streams": [
                    {"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920,
                     "avg_frame_rate": "30/1"},
                    {"codec_type": "audio", "codec_name": "aac", "channels": 2, "sample_rate": "44100"},
                ],
                "format": {"duration": "10.0"},
            }
            volumedetect_out = "max_volume: -inf dB\nmean_volume: -inf dB\n"
            with patch.object(dry_run.subprocess, "run") as mock_run:
                def side_effect(cmd, **kwargs):
                    if cmd[0] == "ffprobe":
                        return MagicMock(returncode=0, stdout=json.dumps(fake_info))
                    return MagicMock(returncode=0, stderr=volumedetect_out)
                mock_run.side_effect = side_effect
                r = dry_run.probe_media(p)
            self.assertFalse(r["ok"])

    def test_loud_passes(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = self._make_video(tmpdir)
            fake_info = {
                "streams": [
                    {"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920,
                     "avg_frame_rate": "30/1"},
                    {"codec_type": "audio", "codec_name": "aac", "channels": 2, "sample_rate": "44100"},
                ],
                "format": {"duration": "10.0"},
            }
            volumedetect_out = "max_volume: -1.0 dB\nmean_volume: -20.0 dB\n"
            with patch.object(dry_run.subprocess, "run") as mock_run:
                def side_effect(cmd, **kwargs):
                    if cmd[0] == "ffprobe":
                        return MagicMock(returncode=0, stdout=json.dumps(fake_info))
                    return MagicMock(returncode=0, stderr=volumedetect_out)
                mock_run.side_effect = side_effect
                r = dry_run.probe_media(p)
            self.assertTrue(r["ok"])

    def test_width_bool_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = self._make_video(tmpdir)
            fake_info = {
                "streams": [
                    {"codec_type": "video", "codec_name": "h264", "width": True, "height": 1920,
                     "avg_frame_rate": "30/1"},
                    {"codec_type": "audio", "codec_name": "aac", "channels": 2, "sample_rate": "44100"},
                ],
                "format": {"duration": "10.0"},
            }
            with patch.object(dry_run.subprocess, "run") as mock_run:
                mock_run.return_value = MagicMock(returncode=0, stdout=json.dumps(fake_info))
                r = dry_run.probe_media(p)
            self.assertFalse(r["ok"])
            self.assertTrue(any("width" in pr for pr in r["problems"]))

    def test_rotation_90_swaps_dims(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = self._make_video(tmpdir)
            fake_info = {
                "streams": [
                    {"codec_type": "video", "codec_name": "h264", "width": 1920, "height": 1080,
                     "avg_frame_rate": "30/1", "side_data_list": [{"rotation": 90}]},
                    {"codec_type": "audio", "codec_name": "aac", "channels": 2, "sample_rate": "44100"},
                ],
                "format": {"duration": "10.0"},
            }
            volumedetect_out = "max_volume: -1.0 dB\nmean_volume: -20.0 dB\n"
            with patch.object(dry_run.subprocess, "run") as mock_run:
                def side_effect(cmd, **kwargs):
                    if cmd[0] == "ffprobe":
                        return MagicMock(returncode=0, stdout=json.dumps(fake_info))
                    return MagicMock(returncode=0, stderr=volumedetect_out)
                mock_run.side_effect = side_effect
                r = dry_run.probe_media(p)
            self.assertTrue(r["ok"])


class TestRunDryRun(unittest.TestCase):
    @staticmethod
    def _base_pack(**kw):
        pack = {
            "channel": "ramtech",
            "platform": "youtube",
            "title": "Real Title",
            "media_path": None,
        }
        pack.update(kw)
        return pack

    def test_whitespace_title_fails(self):
        pack = self._base_pack(title="   ")
        r = dry_run.run_dry_run(pack)
        th = next(c for c in r["checks"] if c["check"] == "title/hook")
        self.assertFalse(th["ok"])

    def test_whitespace_hook_fails(self):
        pack = self._base_pack(hook={"hook_line": "   "})
        r = dry_run.run_dry_run(pack)
        th = next(c for c in r["checks"] if c["check"] == "title/hook")
        self.assertFalse(th["ok"])

    def test_whitespace_pinned_comment_fails(self):
        pack = self._base_pack(youtube_pack={
            "pinned_comment": "   ", "description": "desc", "tags": [],
        })
        r = dry_run.run_dry_run(pack)
        yp = next(c for c in r["checks"] if c["check"] == "youtube_pack")
        self.assertFalse(yp["ok"])

    def test_whitespace_description_fails(self):
        pack = self._base_pack(youtube_pack={
            "pinned_comment": "comment", "description": "   ", "tags": [],
        })
        r = dry_run.run_dry_run(pack)
        yp = next(c for c in r["checks"] if c["check"] == "youtube_pack")
        self.assertFalse(yp["ok"])

    def test_guardrail_reasons_int_no_crash(self):
        pack = self._base_pack(guardrail={"ok": False, "reasons": 123})
        r = dry_run.run_dry_run(pack)
        gr = next(c for c in r["checks"] if c["check"] == "cap_kill_approval")
        self.assertFalse(gr["ok"])

    def test_layout_set_no_crash(self):
        pack = self._base_pack(layout={"ok": True, "elements": {1, 2, 3}})
        r = dry_run.run_dry_run(pack)
        self.assertIsInstance(r, dict)

    def test_human_ratio_zero_fails(self):
        pack = self._base_pack(human_ratio={"ok": False, "value": 0})
        r = dry_run.run_dry_run(pack)
        hr = next(c for c in r["checks"] if c["check"] == "human_ratio")
        self.assertFalse(hr["ok"])

    def test_human_ratio_ok_true_passes(self):
        pack = self._base_pack(human_ratio={"ok": True, "value": 0.5})
        r = dry_run.run_dry_run(pack)
        hr = next(c for c in r["checks"] if c["check"] == "human_ratio")
        self.assertTrue(hr["ok"])

    def test_missing_optional_not_checked(self):
        pack = self._base_pack()
        r = dry_run.run_dry_run(pack)
        names = [c["check"] for c in r["checks"]]
        self.assertNotIn("human_ratio", names)
        self.assertNotIn("safe_zones", names)
        self.assertNotIn("cap_kill_approval", names)

    def test_pacing_missing_fails(self):
        pack = self._base_pack()
        r = dry_run.run_dry_run(pack)
        pc = next(c for c in r["checks"] if c["check"] == "pacing")
        self.assertFalse(pc["ok"])
        self.assertIn("NOT VERIFIED", pc["detail"])

    def test_master_pack_compat_mock(self):
        with patch.object(dry_run, "probe_media") as mock_probe:
            mock_probe.return_value = {
                "ok": True, "problems": [],
                "width": 1080, "height": 1920,
                "duration_s": 10.0, "size_mb": 1.5,
                "codec": "h264", "has_audio": True,
                "max_volume_db": -1.0, "mean_volume_db": -20.0,
            }
            pack = {
                "channel": "ramtech",
                "platform": "youtube",
                "title": "Test Title",
                "media_path": "/tmp/fake.mp4",
                "thumbnail_path": "/tmp/fake.png",
                "youtube_pack": {
                    "pinned_comment": "First!",
                    "description": "Test description",
                    "tags": ["test"],
                },
                "pacing": {"ok": True, "score": 85, "warnings": []},
                "layout": {"ok": True, "elements": {}},
                "guardrail": {"ok": True, "reasons": []},
            }
            with patch.object(dry_run, "_check_thumbnail") as mock_thumb:
                mock_thumb.return_value = (True, "/tmp/fake.png (0.1MB)")
                r = dry_run.run_dry_run(pack)
        self.assertTrue(r["ok"])


class TestThumbnail(unittest.TestCase):
    @staticmethod
    def _pack_with_thumb(thumb_path):
        return {
            "channel": "ramtech",
            "platform": "youtube",
            "title": "Test",
            "media_path": None,
            "thumbnail_path": thumb_path,
        }

    def test_text_file_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = os.path.join(tmpdir, "thumb.txt")
            with open(p, "w") as f:
                f.write("not an image")
            r = dry_run.run_dry_run(self._pack_with_thumb(p))
            thumb = next(c for c in r["checks"] if c["check"] == "thumbnail")
            self.assertFalse(thumb["ok"])

    def test_png_accepted(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = os.path.join(tmpdir, "thumb.png")
            with open(p, "wb") as f:
                f.write(b"\x89PNG\r\n\x1a\n" + b"\x00" * 100)
            r = dry_run.run_dry_run(self._pack_with_thumb(p))
            thumb = next(c for c in r["checks"] if c["check"] == "thumbnail")
            self.assertTrue(thumb["ok"])

    def test_jpeg_accepted(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = os.path.join(tmpdir, "thumb.jpg")
            with open(p, "wb") as f:
                f.write(b"\xff\xd8\xff\xe0" + b"\x00" * 100)
            r = dry_run.run_dry_run(self._pack_with_thumb(p))
            thumb = next(c for c in r["checks"] if c["check"] == "thumbnail")
            self.assertTrue(thumb["ok"])

    def test_webp_accepted(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = os.path.join(tmpdir, "thumb.webp")
            with open(p, "wb") as f:
                f.write(b"RIFF" + b"\x00" * 4 + b"WEBP" + b"\x00" * 100)
            r = dry_run.run_dry_run(self._pack_with_thumb(p))
            thumb = next(c for c in r["checks"] if c["check"] == "thumbnail")
            self.assertTrue(thumb["ok"])

    def test_empty_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = os.path.join(tmpdir, "empty.png")
            with open(p, "wb") as f:
                f.write(b"")
            r = dry_run.run_dry_run(self._pack_with_thumb(p))
            thumb = next(c for c in r["checks"] if c["check"] == "thumbnail")
            self.assertFalse(thumb["ok"])

    def test_symlink_to_image(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            target = os.path.join(tmpdir, "real.png")
            with open(target, "wb") as f:
                f.write(b"\x89PNG\r\n\x1a\n" + b"\x00" * 100)
            link = os.path.join(tmpdir, "link.png")
            os.symlink(target, link)
            r = dry_run.run_dry_run(self._pack_with_thumb(link))
            thumb = next(c for c in r["checks"] if c["check"] == "thumbnail")
            self.assertTrue(thumb["ok"])

    def test_symlink_to_text_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            target = os.path.join(tmpdir, "real.txt")
            with open(target, "w") as f:
                f.write("not an image")
            link = os.path.join(tmpdir, "link.png")
            os.symlink(target, link)
            r = dry_run.run_dry_run(self._pack_with_thumb(link))
            thumb = next(c for c in r["checks"] if c["check"] == "thumbnail")
            self.assertFalse(thumb["ok"])


class TestInstagramPack(unittest.TestCase):
    @staticmethod
    def _base(**kw):
        pack = {
            "channel": "ramtech",
            "platform": "instagram",
            "title": "Test",
            "media_path": None,
        }
        pack.update(kw)
        return pack

    def test_caption_whitespace_fails(self):
        pack = self._base(instagram_pack={"caption": "   ", "hashtags": ["#test"]})
        r = dry_run.run_dry_run(pack)
        ig = next(c for c in r["checks"] if c["check"] == "instagram_pack")
        self.assertFalse(ig["ok"])

    def test_hashtags_empty_string_fails(self):
        pack = self._base(instagram_pack={"caption": "hello", "hashtags": [""]})
        r = dry_run.run_dry_run(pack)
        ig = next(c for c in r["checks"] if c["check"] == "instagram_pack")
        self.assertFalse(ig["ok"])

    def test_hashtags_non_string_fails(self):
        pack = self._base(instagram_pack={"caption": "hello", "hashtags": [123]})
        r = dry_run.run_dry_run(pack)
        ig = next(c for c in r["checks"] if c["check"] == "instagram_pack")
        self.assertFalse(ig["ok"])

    def test_hashtags_no_hash_fails(self):
        pack = self._base(instagram_pack={"caption": "hello", "hashtags": ["test"]})
        r = dry_run.run_dry_run(pack)
        ig = next(c for c in r["checks"] if c["check"] == "instagram_pack")
        self.assertFalse(ig["ok"])

    def test_valid_passes(self):
        pack = self._base(instagram_pack={"caption": "hello world", "hashtags": ["#test", "#demo"]})
        r = dry_run.run_dry_run(pack)
        ig = next(c for c in r["checks"] if c["check"] == "instagram_pack")
        self.assertTrue(ig["ok"])


class TestYtPayload(unittest.TestCase):
    def test_description_truncated(self):
        payload = dry_run.yt_private_payload("Title", "x" * 10000, [])
        self.assertLessEqual(len(payload["snippet"]["description"]), 5000)

    def test_tags_filtered(self):
        payload = dry_run.yt_private_payload("Title", "desc", ["", "short", "x" * 200])
        self.assertEqual(payload["snippet"]["tags"], ["short"])

    def test_tags_total_length_capped(self):
        tags = ["a" * 100] * 10
        payload = dry_run.yt_private_payload("Title", "desc", tags)
        total = sum(len(t) for t in payload["snippet"]["tags"])
        self.assertLessEqual(total, 500)

    def test_title_angle_brackets_removed(self):
        payload = dry_run.yt_private_payload("Hello <World>", "desc", [])
        self.assertNotIn("<", payload["snippet"]["title"])
        self.assertNotIn(">", payload["snippet"]["title"])

    def test_privacy_private(self):
        payload = dry_run.yt_private_payload("Title", "desc", [])
        self.assertEqual(payload["status"]["privacyStatus"], "private")


class TestReportMarkdown(unittest.TestCase):
    def test_channel_newline_cleaned(self):
        result = {
            "channel": "ramtech\n# Fake Heading",
            "verdict": "DRY-RUN FAIL",
            "checks": [],
        }
        md = dry_run.report_markdown(result)
        self.assertNotIn("\n# Fake Heading", md)

    def test_ok_string_false_is_not_checkmark(self):
        result = {
            "channel": "ramtech",
            "verdict": "DRY-RUN FAIL",
            "checks": [{"check": "test", "ok": "false", "detail": "x"}],
        }
        md = dry_run.report_markdown(result)
        self.assertIn("❌", md)
        self.assertNotIn("✅", md)

    def test_secret_scrubbed(self):
        result = {
            "channel": "ramtech",
            "verdict": "DRY-RUN FAIL",
            "checks": [{"check": "test", "ok": False, "detail": "ghp_abc123"}],
        }
        md = dry_run.report_markdown(result)
        self.assertIn("ghp_[SCRUBBED]", md)
        self.assertNotIn("ghp_abc123", md)


class TestCLI(unittest.TestCase):
    def test_directory_error_exit2(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            d = os.path.join(tmpdir, "packdir")
            os.makedirs(d)
            err = io.StringIO()
            with redirect_stderr(err):
                rc = dry_run.main([d])
            self.assertEqual(rc, 2)
            self.assertIn("directory", err.getvalue().lower())

    def test_unicode_error_exit2(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = os.path.join(tmpdir, "pack.json")
            with open(p, "wb") as f:
                f.write(b"\xff\xfe\x00bad")
            err = io.StringIO()
            with redirect_stderr(err):
                rc = dry_run.main([p])
            self.assertEqual(rc, 2)
            self.assertIn("utf-8", err.getvalue().lower())

    def test_json_output_no_nan(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = os.path.join(tmpdir, "pack.json")
            with open(p, "w") as f:
                json.dump({
                    "channel": "ramtech",
                    "platform": "youtube",
                    "title": "Test",
                    "media_path": None,
                }, f)
            out = io.StringIO()
            with redirect_stdout(out):
                rc = dry_run.main([p])
            output = out.getvalue()
            data = json.loads(output)
            self.assertNotIn("NaN", output)
            self.assertNotIn("Infinity", output)
            self.assertIn(rc, (0, 1))

    def test_markdown_output(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = os.path.join(tmpdir, "pack.json")
            with open(p, "w") as f:
                json.dump({
                    "channel": "ramtech",
                    "platform": "youtube",
                    "title": "Test",
                    "media_path": None,
                }, f)
            out = io.StringIO()
            with redirect_stdout(out):
                rc = dry_run.main([p, "--md"])
            output = out.getvalue()
            self.assertIn("# Dry-run report", output)
            self.assertIn(rc, (0, 1))


if __name__ == "__main__":
    unittest.main()
```

**Note:** Test file converted from pytest to pure `unittest` style — no pytest imports, so CI can run it directly with `python test_file.py`. All 60 original test cases preserved unchanged; `tmp_path` replaced with `tempfile.TemporaryDirectory()` and `capsys` replaced with `redirect_stdout`/`redirect_stderr`. The `sys.path.insert` pattern and all mock logic are identical to the original.

---
# Mercury R3 output (REJECT as-is, sirf iraade liye — upar dekho)
Here is the minimal patch for the 2 failing tests.

**(a) Revised `_scrub` function (only the regex line changed):**
```python
import re

def _scrub(text):
    if not text:
        return text

    # Scrub Telegram bot tokens (relaxed to 20+ chars after colon to catch shorter fixtures)
    text = re.sub(r'\b\d{6,10}:[A-Za-z0-9_-]{20,}\b', '[REDACTED]', text)

    # ... rest of the scrub rules unchanged ...
    return text
```

**(b) Revised title/hook validation block:**
```python
# Validate title and hook
title_ok = bool(title and title.strip())
hook_present = hook_line is not None
hook_ok = hook_present and bool(hook_line.strip())

if hook_present and not hook_ok:
    # whitespace-only hook always fails, even if title is valid
    valid = False
elif not title_ok:
    # title missing/whitespace, so hook must be non-empty
    valid = hook_ok
else:
    # title is ok, and hook is either absent or valid
    valid = True
```

**(c) Correct test import line:**
```python
import sys
sys.path.insert(0, 'pipeline')
import dry_run  # or: from dry_run import dry_run
```

**(d) Note:**
- Changed the Telegram token regex suffix from `{30,}` to `{20,}` to match the 27-char fixture; the `\d{6,10}` prefix still prevents matching times like `12:30` or simple ratios.
- Updated hook validation so a present-but-whitespace hook always fails, while a missing/whitespace title still requires a valid hook to pass.
- Fixed the test import to insert the `pipeline` directory into `sys.path` before importing `dry_run` directly. No other logic was touched.
