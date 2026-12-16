```python
def _run_reel(item, out_dir, env):
    import reel_factory as rf
    import song_video
    from media_probe import probe_media

    def _redact(s):
        try:
            s = str(s)
        except Exception:
            return ""
        s = re.sub(r'(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+', r'\1***', s)
        s = re.sub(r'(?i)(api_key\s*=\s*)[^&\s]+', r'\1***', s)
        s = re.sub(r'(?i)(token\s*=\s*)[^&\s]+', r'\1***', s)
        s = re.sub(r'(?i)(password\s*=\s*)[^&\s]+', r'\1***', s)
        s = re.sub(r'(?i)(secret\s*=\s*)[^&\s]+', r'\1***', s)
        return s[:300]

    def _safe_err(e):
        try:
            return _redact(str(e))
        except Exception:
            return "unknown error"

    def _safe_join(lst, fallback="unknown"):
        if lst is None:
            return fallback
        if not isinstance(lst, list):
            return _redact(str(lst))
        parts = []
        for x in lst:
            if x is None:
                continue
            if not isinstance(x, str):
                try:
                    x = str(x)
                except Exception:
                    x = ""
            if x.strip():
                parts.append(x.strip())
        return _redact("; ".join(parts)) if parts else fallback

    if not isinstance(item, dict):
        return _blocked("item dict nahi hai")

    channel = item.get("channel")
    if channel not in supabase_sync.CHANNEL_NAMES:
        return _blocked(f"channel galat/khaali: {channel!r} — snap fallback band")

    kind = str(item.get("reel_kind") or "").strip().lower()
    if str(item.get("generation_kind") or "").lower() in ("song_reel", "song_video", "gaana_video"):
        kind = "song"
    if kind not in _REEL_KINDS:
        kind = _CHANNEL_KIND[channel]

    lines = _lines(item)

    raw_id = item.get("id") or "queued-reel"
    if not isinstance(raw_id, str):
        raw_id = str(raw_id) if raw_id is not None else ""
    job_id = re.sub(r'[^A-Za-z0-9_-]', '_', raw_id)[:80] or "queued-reel"

    vh = item.get("variety_history")
    if not isinstance(vh, list):
        vh = []
    topic = item.get("topic") or item.get("title") or ""
    if not isinstance(topic, str):
        topic = ""

    job = {"id": job_id, "channel": channel, "kind": kind,
           "lines": lines or None, "topic": topic, "variety_history": vh}

    audio_path = None

    if kind == "song":
        try:
            song = _run_song(item, out_dir, env)
        except Exception as e:
            return _blocked("song runner crash: " + _safe_err(e))

        if not isinstance(song, dict) or "generation_status" not in song:
            return _blocked("song runner returned non-dict / no status")
        if song["generation_status"] != "done":
            return song

        f = song.get("file")
        if not isinstance(f, str) or not os.path.isfile(f) or os.path.getsize(f) == 0:
            return _blocked("song done par file missing/empty")
        audio_path = f

        if not lines:
            lines = _lines(item, limit=6)
        job["lines"] = lines

        try:
            meta = song_video.render_song_outputs(job, lines, out_dir, audio_path)
        except Exception as e:
            return _blocked("song_video render crash: " + _safe_err(e))

        if not isinstance(meta, dict):
            return _blocked("song_video returned non-dict")

        outs = meta.get("outputs")
        if not isinstance(outs, dict):
            return _blocked("song_video outputs missing/malformed")

        teaser = outs.get("teaser")
        long_ = outs.get("long")
        reasons = []

        if meta.get("status") != "preview-ready":
            reasons.append(f"status not preview-ready: {meta.get('status')!r}")

        for label, section in (("teaser", teaser), ("long", long_)):
            if not isinstance(section, dict):
                reasons.append(f"{label} output missing")
                continue
            path = section.get("file")
            if not isinstance(path, str) or not os.path.isfile(path) or os.path.getsize(path) == 0:
                reasons.append(f"{label} file absent/empty")
            probe = section.get("probe")
            if not isinstance(probe, dict):
                reasons.append(f"{label} probe non-dict")
            elif probe.get("ok") is not True:
                reasons.append(f"{label} probe ok not exactly True")
            sha = section.get("sha256")
            if not isinstance(sha, str) or not sha:
                reasons.append(f"{label} sha256 missing/empty")

        t_sha = teaser.get("sha256") if isinstance(teaser, dict) else None
        l_sha = long_.get("sha256") if isinstance(long_, dict) else None
        if isinstance(t_sha, str) and isinstance(l_sha, str) and t_sha == l_sha:
            reasons.append("sha256 same")

        if reasons:
            reason = _safe_join(reasons, fallback="gaana video gate fail")
            out = _blocked("gaana video gate fail: " + reason)
            if isinstance(teaser, dict):
                tf = teaser.get("file")
                if isinstance(tf, str) and tf:
                    out["file"] = tf
                    out["artifact"] = os.path.basename(tf)
            out["song_outputs"] = outs
            return out

        return _done(teaser["file"], teaser.get("artifact") or os.path.basename(teaser["file"]),
                     {"route": meta.get("background_source") or "",
                      "duration_sec": meta.get("duration_sec"),
                      "probe": teaser["probe"],
                      "song_outputs": outs,
                      "audio_sha256": meta.get("audio_sha256") or "",
                      "source": "channel-manager-generated",
                      "rights": "own-generated"})

    # non-song
    hook = None
    if isinstance(item.get("_hook"), dict):
        hook = item["_hook"]
    else:
        hook_line = item.get("hook_line")
        if isinstance(hook_line, str) and hook_line.strip():
            hook = {"hook_id": item.get("hook_id"), "hook_line": hook_line}

    if not lines:
        try:
            res = rf.script_lines(job, history=item.get("_prompt_history"), hook=hook)
        except Exception as e:
            return _blocked("script_lines crash: " + _safe_err(e))

        if not isinstance(res, (tuple, list)) or len(res) != 2:
            return _blocked("script_lines malformed return")
        lines, _src = res

    if isinstance(lines, list):
        lines = [ln.strip() for ln in lines if isinstance(ln, str) and ln.strip()]
    else:
        lines = []
    if not lines:
        return _blocked("script_lines empty/invalid lines")
    job["lines"] = lines

    try:
        meta = rf.render_with_meta(job, lines, out_dir, audio_path=audio_path)
    except Exception as e:
        return _blocked("render_with_meta crash: " + _safe_err(e))

    if not isinstance(meta, dict):
        return _blocked("render_with_meta non-dict")

    if meta.get("status") != "preview-ready":
        reasons = []
        q = meta.get("quality")
        if isinstance(q, dict):
            r = q.get("reasons")
            if isinstance(r, list):
                reasons.extend(str(x) for x in r if x is not None)
            elif r is not None:
                reasons.append(str(r))
        if not reasons:
            reasons.append(str(meta.get("status") or "quality gate fail"))
        reason = _safe_join(reasons, fallback="quality gate fail")
        out = _blocked("reel bani par quality gate par ruki: " + reason)
        f = meta.get("file")
        if isinstance(f, str) and f:
            out["file"] = f
            out["artifact"] = os.path.basename(f)
        return out

    f = meta.get("file")
    if not isinstance(f, str) or not f:
        return _blocked("render no file")

    try:
        probe = probe_media(f)
    except Exception as e:
        return _blocked("probe crash: " + _safe_err(e))

    if not isinstance(probe, dict):
        return _blocked("probe non-dict")

    if probe.get("ok") is not True:
        ptext = _safe_join(probe.get("problems"), fallback="probe ok not True")
        out = _blocked("MP4 ffprobe acceptance fail: " + ptext)
        out["file"] = f
        out["artifact"] = os.path.basename(f)
        out["probe"] = probe
        return out

    return _done(f, os.path.basename(f),
                 {"route": meta.get("background_source") or "",
                  "duration_sec": meta.get("duration_sec"),
                  "probe": probe, "variety": job.get("variety")})
```