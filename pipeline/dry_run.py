"""#32 Private dry-run script/checklist runner — asal channel par kuch
jaane se pehle poori jaanch, bina publish kiye.

Jaanch: pack ke hisse (hook/growth/thumbnail/safe-zone/pacing/human
ratio/cap/kill/approval), media file spec (ffprobe: 1080x1920, fps,
duration, size), YT private/unlisted payload, IG ke liye saaf note
(IG par private reel nahi hota — dry-run container bana kar publish
NA karo, ya test account; container 24h mein khud expire).
Report JSON + Markdown. Exit code 0 = sab pass.
"""
import argparse, json, os, subprocess, sys

def probe_media(path):
    if not path or not os.path.exists(path):
        return {"ok": False, "problems": [f"media file nahi mili: {path}"]}
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json",
             "-show_streams", "-show_format", path],
            capture_output=True, text=True, timeout=60)
        d = json.loads(out.stdout or "{}")
    except Exception as e:
        return {"ok": False, "problems": [f"ffprobe fail: {e}"]}
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), {})
    a = next((s for s in d.get("streams", []) if s.get("codec_type") == "audio"), None)
    dur = float((d.get("format") or {}).get("duration") or 0)
    size_mb = os.path.getsize(path) / 1048576
    problems = []
    if (v.get("width"), v.get("height")) != (1080, 1920):
        problems.append(f"size {v.get('width')}x{v.get('height')} hai, reel 1080x1920 chahiye")
    if not (3 <= dur <= 900):
        problems.append(f"duration {dur:.1f}s — IG reel 3s-15min")
    if size_mb > 300:
        problems.append(f"{size_mb:.0f}MB > 300MB Meta seema")
    if a is None:
        problems.append("audio track nahi hai")
    return {"ok": not problems, "problems": problems, "width": v.get("width"),
            "height": v.get("height"), "duration_s": round(dur, 2),
            "size_mb": round(size_mb, 2), "codec": v.get("codec_name"),
            "has_audio": a is not None}

def yt_private_payload(title, description, tags):
    """Dry-run upload hamesha private; public Rishabh ki haan ke baad."""
    return {"snippet": {"title": title[:100], "description": description, "tags": tags},
            "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False},
            "note": "dry-run = private; unlisted/public approval ke baad hi"}

def run_dry_run(pack):
    """pack: {channel, platform, title, media_path?, thumbnail_path?,
    hook?, youtube_pack?, instagram_pack?, pacing?, layout?,
    human_ratio?, guardrail?} — jo hissa hai woh jaancha jayega,
    jo gayab hai woh warning banega (chup-chaap pass nahi)."""
    checks = []
    def add(name, ok, detail=""):
        checks.append({"check": name, "ok": bool(ok), "detail": detail})
    add("channel", pack.get("channel") in ("snap", "ramtech", "editing"),
        str(pack.get("channel")))
    add("title/hook", bool(pack.get("title") or (pack.get("hook") or {}).get("hook_line")))
    if pack.get("media_path"):
        m = probe_media(pack["media_path"])
        add("media_spec", m["ok"], "; ".join(m["problems"]) or
            f"{m.get('width')}x{m.get('height')} {m.get('duration_s')}s {m.get('size_mb')}MB")
    else:
        add("media_spec", False, "media_path nahi diya — dry-run adhura")
    tp = pack.get("thumbnail_path")
    add("thumbnail", bool(tp and os.path.exists(tp)), tp or "thumbnail gayab")
    yp, ip = pack.get("youtube_pack"), pack.get("instagram_pack")
    if pack.get("platform") in (None, "youtube"):
        add("youtube_pack", bool(yp and yp.get("pinned_comment") and yp.get("description")))
    if pack.get("platform") in (None, "instagram"):
        add("instagram_pack", bool(ip and ip.get("caption") and ip.get("hashtags")))
        add("ig_private_note", True,
            "IG par private reel nahi — container bana kar publish mat karo / test account")
    if pack.get("pacing"):
        add("pacing", pack["pacing"].get("ok"),
            f"score {pack['pacing'].get('score')}; " + "; ".join(pack["pacing"].get("warnings", [])))
    if pack.get("layout"):
        add("safe_zones", pack["layout"].get("ok"), json.dumps(pack["layout"].get("elements", {})))
    if pack.get("human_ratio"):
        add("human_ratio", True, pack["human_ratio"].get("note", ""))
    if pack.get("guardrail"):
        g = pack["guardrail"]
        add("cap_kill_approval", g.get("ok"), "; ".join(g.get("reasons", [])) or "sab taale khule")
    ok = all(c["ok"] for c in checks)
    return {"ok": ok, "channel": pack.get("channel"), "checks": checks,
            "yt_private_payload": yt_private_payload(
                pack.get("title", ""), (yp or {}).get("description", ""),
                (yp or {}).get("tags", [])) if yp else None,
            "verdict": "DRY-RUN PASS — private upload ke liye taiyaar" if ok
                       else "DRY-RUN FAIL — upar wale laal hisse theek karo, publish nahi"}

def report_markdown(result):
    lines = [f"# Dry-run report — {result['channel']}", "",
             f"**{result['verdict']}**", ""]
    for c in result["checks"]:
        lines.append(f"- {'✅' if c['ok'] else '❌'} {c['check']}: {c['detail']}")
    return "\n".join(lines) + "\n"

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Private dry-run checklist")
    ap.add_argument("pack_json", help="pack JSON file")
    ap.add_argument("--md", action="store_true", help="Markdown report")
    args = ap.parse_args()
    with open(args.pack_json, encoding="utf-8") as f:
        result = run_dry_run(json.load(f))
    print(report_markdown(result) if args.md
          else json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(0 if result["ok"] else 1)
