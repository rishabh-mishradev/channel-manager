"""#32 Private dry-run script/checklist runner — asal channel par kuch
jaane se pehle poori jaanch, bina publish kiye.

Jaanch: pack ke hisse (hook/growth/thumbnail/safe-zone/pacing/human
ratio/cap/kill/approval), media file spec (ffprobe: 1080x1920, fps,
duration, size), YT private/unlisted payload, IG ke liye saaf note
(IG par private reel nahi hota — dry-run container bana kar publish
NA karo, ya test account; container 24h mein khud expire).
Report JSON + Markdown. Exit code 0 = sab pass.
"""
import argparse, json, os, re, subprocess, sys, unicodedata

def _scrub(s):
    """Secrets/tokens error messages mein nahi."""
    if not isinstance(s, str):
        s = str(s)
    s = re.sub(r"(access_token|access-token|oauth_token|client_secret|api_key|apikey)=[^&\s\"']+", r"\1=[SCRUBBED]", s, flags=re.I)
    s = re.sub(r"Bearer\s+[A-Za-z0-9._~+/=-]+", "Bearer [SCRUBBED]", s)
    s = re.sub(r"([?&](?:token|key|secret|sig)=)[^&\s\"']+", r"\1[SCRUBBED]", s, flags=re.I)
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
            return num / den
        return float(s)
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

def probe_media(path):
    if not isinstance(path, str) or not path or not os.path.isfile(path):
        return {"ok": False, "problems": ["file not found"], "has_audio": False,
                "max_volume_db": None, "mean_volume_db": None}

    # ffprobe structural properties
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json",
             "-show_format", "-show_streams", path],
            capture_output=True, text=True, timeout=15,
        )
        if r.returncode != 0:
            return {"ok": False, "problems": ["ffprobe failed"], "has_audio": False,
                    "max_volume_db": None, "mean_volume_db": None}
        info = json.loads(r.stdout)
    except Exception:
        return {"ok": False, "problems": ["ffprobe failed"], "has_audio": False,
                "max_volume_db": None, "mean_volume_db": None}

    streams = info.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    fmt = info.get("format", {})

    try:
        duration_s = float(fmt.get("duration", 0) or 0)
    except (ValueError, TypeError):
        duration_s = 0

    try:
        size_bytes = os.path.getsize(path)
    except Exception:
        return {"ok": False, "problems": ["file size unavailable"], "has_audio": False,
                "max_volume_db": None, "mean_volume_db": None}
    size_mb = size_bytes / (1024 * 1024)

    width = video.get("width") if video else None
    height = video.get("height") if video else None
    codec = video.get("codec_name") if video else None
    has_audio = audio is not None

    problems = []
    if not video:
        problems.append("no video stream")
    else:
        if width != 1080 or height != 1920:
            problems.append(f"wrong resolution {width}x{height}, expected 1080x1920")
        if not (3 <= duration_s <= 900):
            problems.append(f"duration {duration_s:.2f}s outside 3-900s")
        if size_mb > 300:
            problems.append(f"size {size_mb:.1f}MB exceeds 300MB")
    if not has_audio:
        problems.append("no audio track")
    if video:
        _fr = _parse_fraction(video.get("avg_frame_rate") or video.get("r_frame_rate"))
        if _fr is not None and (_fr < 24 or _fr > 60):
            problems.append(f"fps {_fr} — 24-60 chahiye")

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
            max_volume = float("-inf") if val == "-inf" else float(val)
        m = pattern_mean.search(line)
        if m:
            val = m.group(1)
            mean_volume = float("-inf") if val == "-inf" else float(val)

    if max_volume is None or mean_volume is None:
        return {
            "ok": False, "problems": ["volumedetect output missing"],
            "width": width, "height": height,
            "duration_s": duration_s, "size_mb": round(size_mb, 2),
            "codec": codec, "has_audio": has_audio,
            "max_volume_db": max_volume, "mean_volume_db": mean_volume,
        }

    if max_volume < -40.0:
        return {
            "ok": False,
            "problems": [f"audio too quiet: max volume {max_volume} dB < -40 dB"],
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
    tags = [t for t in tags if isinstance(t, str)][:25]
    return {"snippet": {"title": title[:100], "description": description, "tags": tags},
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

    add("channel", isinstance(channel, str) and channel in ("snap", "ramtech", "editing"),
        str(channel))

    title = pack.get("title")
    hook = pack.get("hook")
    if hook is not None and not isinstance(hook, dict):
        hook = {}
    title_ok = isinstance(title, str) and bool(title.strip())
    hook_ok = isinstance(hook, dict) and isinstance(hook.get("hook_line"), str) and bool(hook.get("hook_line"))
    add("title/hook", title_ok or hook_ok)

    media_path = pack.get("media_path")
    if isinstance(media_path, str) and media_path:
        m = probe_media(media_path)
        add("media_spec", m["ok"], "; ".join(map(str, m.get("problems", []))) or
            f"{m.get('width')}x{m.get('height')} {m.get('duration_s')}s {m.get('size_mb')}MB")
    else:
        add("media_spec", False, "media_path nahi diya — dry-run adhura")

    tp = pack.get("thumbnail_path")
    thumb_ok = False
    thumb_detail = tp if isinstance(tp, str) else "thumbnail gayab"
    if isinstance(tp, str) and tp:
        if os.path.exists(tp) and os.path.isfile(tp):
            if os.path.islink(tp) and os.path.isdir(os.path.realpath(tp)):
                thumb_detail = "thumbnail symlink-to-dir hai"
            else:
                sz = os.path.getsize(tp) / 1048576
                if 0 < sz <= 10:
                    thumb_ok = True
                    thumb_detail = f"{tp} ({sz:.1f}MB)"
                else:
                    thumb_detail = f"thumbnail size {sz:.1f}MB asangat"
        else:
            thumb_detail = f"thumbnail file nahi mili: {tp}"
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
            yp_ok = (isinstance(yp.get("pinned_comment"), str) and bool(yp.get("pinned_comment")) and
                     isinstance(yp.get("description"), str) and bool(yp.get("description")))
            add("youtube_pack", yp_ok)
        else:
            add("youtube_pack", False, "youtube_pack invalid/gayab")
    if platform in (None, "instagram"):
        if isinstance(ip, dict) and not ip.get("_invalid"):
            ip_ok = (isinstance(ip.get("caption"), str) and bool(ip.get("caption")) and
                     isinstance(ip.get("hashtags"), list) and bool(ip.get("hashtags")))
            add("instagram_pack", ip_ok)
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
            add("safe_zones", layout.get("ok") is True, json.dumps(layout.get("elements", {})))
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
                        ok = 0 <= fval <= 1
                        if ok:
                            break
            add("human_ratio", ok, note)
        else:
            add("human_ratio", False, "human_ratio dict nahi hai")

    guardrail = pack.get("guardrail")
    if guardrail is not None:
        if isinstance(guardrail, dict):
            add("cap_kill_approval", guardrail.get("ok") is True,
                "; ".join(map(str, guardrail.get("reasons", []))) or "sab taale khule")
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
    lines = [f"# Dry-run report — {_scrub(str(result.get('channel', '')))}", "",
             f"**{_scrub(str(result.get('verdict', '')))}**", ""]
    checks = result.get("checks")
    if not isinstance(checks, list):
        checks = []
    for c in checks:
        if not isinstance(c, dict):
            continue
        ok_mark = "✅" if c.get("ok") else "❌"
        name = _scrub(str(c.get("check", "")))
        detail = c.get("detail", "")
        if not isinstance(detail, str):
            detail = str(detail)
        detail = _scrub(detail).replace("\n", " ").replace("\r", " ")
        lines.append(f"- {ok_mark} {name}: {detail}")
    return "\n".join(lines) + "\n"

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Private dry-run checklist")
    ap.add_argument("pack_json", help="pack JSON file")
    ap.add_argument("--md", action="store_true", help="Markdown report")
    args = ap.parse_args()
    try:
        with open(args.pack_json, encoding="utf-8") as f:
            pack_data = json.load(f)
    except FileNotFoundError:
        print(f"error: file nahi mili: {args.pack_json}", file=sys.stderr)
        sys.exit(2)
    except json.JSONDecodeError as e:
        print(f"error: bad JSON: {e}", file=sys.stderr)
        sys.exit(2)
    result = run_dry_run(pack_data)
    print(report_markdown(result) if args.md
          else json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(0 if result.get("ok") else 1)
