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
    s = re.sub(r"\b\d{6,10}:[A-Za-z0-9_-]{20,}\b", "[SCRUBBED]", s)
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
    hook_present = hook_line is not None
    hook_ok = isinstance(hook_line, str) and bool(hook_line.strip())
    if hook_present and not hook_ok:
        add("title/hook", False, "hook_line khaali/whitespace hai")
    else:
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
    except (IsADirectoryError, PermissionError):
        # Windows par directory kholne se PermissionError aata hai
        print(f"error: directory hai ya permission nahi: {args.pack_json}", file=sys.stderr)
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
