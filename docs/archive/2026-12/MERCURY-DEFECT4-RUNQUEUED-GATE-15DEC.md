## Gap list
- 1–4, 10–12 fixed: type guards, fail-closed limits, per-entry isolation, duplicate blocking, dispatch-only quota counting, sanitized summary
- 5 fixed: id regex-sanitized, path cannot escape
- 6–8 fixed: strict `ok is True` gates, allowed statuses only, run/apply errors isolated to a blocked row
- 9, 13 kept: best-effort `on_status`, redacted URLs/secrets

```python
def run_queued_jobs(state, out_dir, env=None, runners=None, uploader=None,
                    limit=None, on_status=None):
    import re as _re
    if not isinstance(env, dict):
        env = os.environ
    ALLOWED = {"done", "blocked", "queued", "waiting", "failed"}

    def _safe_url(u):
        if not isinstance(u, str):
            return ""
        s = u.strip()
        if not s.startswith("https://") or "@" in s:
            return ""
        return s

    def _redact(s):
        try:
            txt = s if isinstance(s, str) else ("" if s is None else str(s))
            txt = _re.sub(r"(sk-[A-Za-z0-9_-]{8,})", "[REDACTED]", txt)
            txt = _re.sub(r"(Bearer\s+\S+)", "[REDACTED]", txt)
            txt = _re.sub(r"(api_key[=:]\s*\S+)", "api_key=[REDACTED]", txt)
            txt = _re.sub(r"(token[=:]\s*\S+)", "token=[REDACTED]", txt)
            txt = _re.sub(r"(password[=:]\s*\S+)", "password=[REDACTED]", txt)
            txt = _re.sub(r"(secret[=:]\s*\S+)", "secret=[REDACTED]", txt)
            return txt
        except Exception:
            return ""

    def _safe_artifact(a):
        return "" if a is None else os.path.basename(str(a))

    def _song_summary(so):
        out = {}
        if not isinstance(so, dict):
            return out
        for k, v in so.items():
            if not isinstance(v, dict) or not v.get("artifact"):
                continue
            inner = {}
            for kk in ("platform", "kind", "aspect", "width", "height",
                       "artifact", "bytes", "duration_sec", "sha256",
                       "asset_id", "media_url", "upload_status", "ok"):
                val = v.get(kk)
                if kk == "media_url":
                    val = _safe_url(val)
                if kk == "artifact":
                    val = _safe_artifact(val)
                inner[kk] = val
            out[k] = inner
        return out

    def _row(cid, container, kind, status, error="", channel=None,
             media_url="", thumb_url="", artifact="", route="",
             media_note="", song_outputs=None, note="", lifecycle=None):
        if song_outputs is None:
            song_outputs = {}
        if lifecycle is None:
            lifecycle = "blocked" if status == "blocked" else status
        return {
            "id": cid, "container": container, "channel": channel,
            "kind": kind, "generation_status": status,
            "generation_lifecycle": lifecycle,
            "media_url": _safe_url(media_url),
            "thumbnail_url": _safe_url(thumb_url),
            "artifact": _safe_artifact(artifact),
            "route": route or "",
            "error": _redact(error or ""),
            "media_note": _redact(media_note or ""),
            "song_outputs": song_outputs,
            "note": _redact(note or ""),
        }

    try:
        import snap_engine
        _limits = snap_engine.nightly_limits(env)
    except Exception:
        _limits = {}
    if not isinstance(_limits, dict):
        _limits = {}

    def _clamp_int(v, default, lo, hi):
        try:
            if isinstance(v, bool) or v is None:
                return default
            n = int(float(v))
            if n < lo:
                return default
            if n > hi:
                return hi
            return n
        except Exception:
            return default

    total_def = _clamp_int(_limits.get("total"), 3, 0, 10000)
    pc_def = 2
    per_channel = {}
    pc_raw = _limits.get("per_channel")
    if isinstance(pc_raw, dict):
        for k, v in pc_raw.items():
            per_channel[k] = _clamp_int(v, 2, 0, 1000)
    total_limit = (_clamp_int(limit, total_def, 0, 10000)
                   if limit is not None else total_def)

    try:
        _raw = env.get("ACE_SONGS_PER_NIGHT")
        if isinstance(_raw, bool):
            raise ValueError
        song_cap = int(float(_raw)) if _raw is not None else 1
        if song_cap < 0:
            song_cap = 1
        elif song_cap > 3:
            song_cap = 3
    except Exception:
        song_cap = 1

    try:
        queued = supabase_sync.find_queued_jobs(state)
    except Exception:
        queued = []
    if not isinstance(queued, list):
        queued = []

    def _prio(e):
        try:
            if not isinstance(e, dict) or not isinstance(e.get("item"), dict):
                return 3
            i = str(e["item"].get("id") or "")
            if i.startswith("song-reel-"):
                return 0
            if i.startswith("test-reel-"):
                return 1
            return 2
        except Exception:
            return 3
    queued.sort(key=_prio)

    try:
        prompt_history, hook_history = supabase_sync.extract_histories(state)
    except Exception:
        prompt_history, hook_history = {}, {}
    if not isinstance(prompt_history, (list, dict)):
        prompt_history = []
    if not isinstance(hook_history, dict):
        hook_history = {}
    for hh in (prompt_history, hook_history):
        if isinstance(hh, dict):
            for k in hh:
                if not isinstance(hh[k], list):
                    hh[k] = []

    seen = set()
    summary = []
    _total_run = 0
    _ch_run = {}
    _songs_run = 0

    for entry in queued:
        try:
            if not isinstance(entry, dict):
                summary.append(_row("", "", None, "blocked",
                                    "malformed queue entry"))
                continue
            item = entry.get("item")
            container = entry.get("container")
            if not isinstance(item, dict):
                summary.append(_row("", container, None, "blocked",
                                    "missing item dict"))
                continue
            cid = str(item.get("id") or "")
            if cid in seen:
                summary.append(_row(cid, container, None, "blocked",
                                    "duplicate job id"))
                continue
            seen.add(cid)
            try:
                kind = job_kind(item)
            except Exception:
                kind = None
            if kind is None:
                summary.append(_row(cid, container, None, "blocked",
                                    "ajnabee generation kind — blocked"))
                continue
            ch = item.get("channel")
            if ch not in supabase_sync.CHANNEL_NAMES:
                summary.append(_row(cid, container, kind, "blocked",
                                    f"channel galat/khaali: {ch!r} — "
                                    "snap fallback band, blocked",
                                    channel=ch))
                continue

            is_song = kind == "song" or (
                kind == "reel" and (
                    str(item.get("reel_kind") or "").lower() == "song"
                    or str(item.get("generation_kind") or "").lower() in
                    ("song_reel", "song_video", "gaana_video")))

            _ch_lim = per_channel.get(ch, pc_def)
            if total_limit == 0 or (_total_run >= total_limit) or \
               (_ch_run.get(ch, 0) >= _ch_lim) or \
               (is_song and _songs_run >= song_cap):
                if is_song and _songs_run >= song_cap:
                    _why = (f"ek raat mein {song_cap} gaana ki seema "
                            "(ACE_SONGS_PER_NIGHT, HF ZeroGPU quota) — "
                            "agle nightly mein chalega")
                else:
                    _why = (f"raat ki seema (kul {total_limit}, "
                            f"{ch} {_ch_lim}) — agle nightly mein chalega")
                summary.append(_row(cid, container, kind, "queued",
                                    _why, channel=ch))
                continue

            try:
                import channel_manifest as _cm
                _lyr = item.get("lyrics") or item.get("lines") or ""
                if isinstance(_lyr, (list, tuple)):
                    _lyr = " ".join(str(x) for x in _lyr)
                _vis = (item.get("visual_prompt") or item.get("image_prompt")
                        or item.get("visual_source") or item.get("style")
                        or item.get("recipe") or item.get("thumbnail_title")
                        or "")
                if isinstance(_vis, (dict, list)):
                    _vis = json.dumps(_vis, sort_keys=True,
                                      ensure_ascii=False)
                _aud = (item.get("audio_prompt") or item.get("musicSource")
                        or item.get("music_source") or item.get("voice")
                        or "")
                if isinstance(_aud, (dict, list)):
                    _aud = json.dumps(_aud, sort_keys=True,
                                      ensure_ascii=False)
                _nov_cand = {
                    "script": str(item.get("script") or _lyr
                                  or item.get("topic") or ""),
                    "visual": str(_vis),
                    "audio": str(_aud),
                    "hook": str(item.get("hook_line")
                                or item.get("title") or ""),
                }
                _nov = _cm.novelty_gate(state, ch, **_nov_cand)
                if not (isinstance(_nov, dict) and _nov.get("ok") is True):
                    _nov_why = _nov.get("wajah") if isinstance(
                        _nov, dict) else "novelty gate fail/closed"
                    summary.append(_row(cid, container, kind, "blocked",
                                        str(_nov_why), channel=ch))
                    continue
            except Exception as _nov_e:
                summary.append(_row(cid, container, kind, "blocked",
                                    f"novelty gate error: {_nov_e}",
                                    channel=ch))
                continue

            if ch == "ramtech":
                try:
                    import ramtech_p0 as _rp
                    _g = _rp.gate(item)
                    if not (isinstance(_g, dict)
                            and _g.get("ok") is True):
                        _g_why = _g.get("wajah") if isinstance(
                            _g, dict) else "ramtech P0 gate blocked"
                        _g_res = {"generation_status": "blocked",
                                   "kind": kind,
                                   "generation_error": str(_g_why),
                                   "generation_note": "HOLD concept"
                                   if isinstance(_g, dict) and _g.get(
                                       "status") == "hold" else "gate"}
                        try:
                            supabase_sync.apply_job_result(
                                state, cid, _g_res)
                        except Exception:
                            pass
                        summary.append(_row(
                            cid, container, kind, "blocked",
                            str(_g_why), channel=ch,
                            note=_g_res["generation_note"],
                            lifecycle="blocked"))
                        continue
                except Exception as _g_e:
                    summary.append(_row(cid, container, kind, "blocked",
                                        f"ramtech P0 gate error: {_g_e}",
                                        channel=ch))
                    continue

            safe = _re.sub(r"[^A-Za-z0-9_-]", "_", cid) if cid else ""
            if not safe:
                safe = "job"
            job_dir = os.path.join(out_dir, safe)

            run_item = dict(item)
            run_item["_prompt_history"] = prompt_history
            _vh = state.get("framewalaHistory")
            if not isinstance(_vh, list):
                _vh = []
            run_item["variety_history"] = list(_vh)
            _sh = state.get("snapHistory")
            if not isinstance(_sh, list):
                _sh = []
            run_item["snap_history"] = list(_sh)

            suffix = f" | {supabase_sync.CHANNEL_NAMES.get(ch, '')}"
            title = str(item.get("title") or "")
            if not run_item.get("hook_line") and title.endswith(suffix) \
                    and len(title) > len(suffix):
                run_item["_hook"] = {"hook_line": title[:-len(suffix)]}
            elif not run_item.get("hook_line"):
                _hh = hook_history.get(ch)
                if isinstance(_hh, list):
                    try:
                        from hook_rotation import next_hook
                        run_item["_hook"] = next_hook(
                            ch, item.get("topic") or item.get("title")
                            or "reel", history=_hh,
                            seed=f"job:{cid}")
                    except Exception:
                        pass

            try:
                supabase_sync.mark_job_running(state, cid)
            except Exception:
                pass
            if on_status:
                try:
                    on_status(state)
                except Exception:
                    pass

            _total_run += 1
            _ch_run[ch] = _ch_run.get(ch, 0) + 1
            if is_song:
                _songs_run += 1

            try:
                result = run_job(run_item, job_dir, env=env,
                                 runners=runners, uploader=uploader)
            except Exception as _je:
                result = {"generation_status": "blocked",
                          "generation_error": f"run_job fail: {_je}"}
            if not isinstance(result, dict):
                result = {"generation_status": "blocked",
                          "generation_error": "run_job returned non-dict"}
            st = result.get("generation_status")
            if st not in ALLOWED:
                st = "blocked"
            result["generation_status"] = st

            try:
                supabase_sync.apply_job_result(state, cid, result)
            except Exception:
                result = {"generation_status": "blocked",
                          "generation_error": "apply_job_result failed"}

            try:
                snap_plan = result.get("snap_plan") or run_item.get(
                    "snap_plan") or {}
                if isinstance(snap_plan, dict) and snap_plan.get(
                        "combo_key") and st == "done":
                    import snap_engine as _se
                    _se.append_history(state, snap_plan)
            except Exception:
                pass
            try:
                variety = result.get("variety") or run_item.get(
                    "variety") or {}
                if isinstance(variety, dict) and variety.get(
                        "recipe") and st == "done":
                    import effect_recipe
                    effect_recipe.append_history(state, variety["recipe"])
                    _posts = state.get("posts") or []
                    if not isinstance(_posts, list):
                        _posts = []
                    post = next((p for p in _posts
                                 if isinstance(p, dict) and p.get("id")
                                 in (cid, item.get("post_id"))), {})
                    effect_recipe.record_snapshot(
                        state, variety["recipe"], {
                            "views": post.get("views") if isinstance(
                                post, dict) else None,
                            "likes": post.get("likes") if isinstance(
                                post, dict) else None,
                            "shares": post.get("shares") if isinstance(
                                post, dict) else None,
                            "retention": post.get("retention") if isinstance(
                                post, dict) else None})
            except Exception:
                pass

            if st == "done":
                try:
                    import asset_registry as _reg
                    _sha = _reg.sha_of_file(result.get("file") or "")
                    if not _sha:
                        _ar = {"ok": False, "wajah":
                               "exact file nahi mili — URL/id hash par "
                               "asset register band"}
                    else:
                        _ar = _reg.register(
                            state, _sha, ch, cid,
                            content_type=str(
                                "song_teaser" if (result.get(
                                    "song_outputs") or {}).get("long")
                                else kind or ""),
                            source=str(result.get("source") or
                                       item.get("source") or
                                       "channel-manager-generated"),
                            rights=str(result.get("rights") or
                                       item.get("rights") or
                                       "own-generated"),
                            media_ref=str(result.get("media_url") or ""),
                            thumbnail_sha=str(
                                result.get("thumbnail_sha256") or
                                item.get("thumbnail_sha256") or ""),
                            audio_sha=str(result.get("audio_sha256") or
                                          item.get("audio_sha256") or ""))
                    _outs2 = result.get("song_outputs") or {}
                    if not isinstance(_outs2, dict):
                        _outs2 = {}
                    if _ar["ok"] and (_outs2.get("long") or {}).get(
                            "file"):
                        _lsha = _reg.sha_of_file(
                            _outs2["long"]["file"])
                        if _lsha:
                            _lar = _reg.register(
                                state, _lsha, ch, cid,
                                content_type="song_long",
                                source=str(result.get("source") or
                                           "channel-manager-generated"),
                                rights=str(result.get("rights") or
                                           "own-generated"),
                                media_ref=str(_outs2["long"].get(
                                    "media_url") or ""),
                                audio_sha=str(result.get(
                                    "audio_sha256") or ""))
                        else:
                            _lar = {"ok": False, "wajah":
                                     "long MP4 exact file nahi mili — "
                                     "asset register band"}
                        if _lar["ok"]:
                            _outs2["long"]["asset_id"] = (
                                _lar.get("entry") or {}).get(
                                "asset_id", "")
                            _outs2["teaser"]["asset_id"] = (
                                _ar.get("entry") or {}).get(
                                "asset_id", "")
                        else:
                            _ar = _lar
                    if _ar["ok"]:
                        _posts_all = state.get("posts") or []
                        if not isinstance(_posts_all, list):
                            _posts_all = []
                        for _p in _posts_all:
                            if isinstance(_p, dict) and _p.get(
                                    "id") in (cid, item.get("post_id")):
                                _p["asset_sha256"] = _sha
                        _so = result.get("song_outputs") or {}
                        if isinstance(_so, dict) and _so.get("long"):
                            for _c in ("posts", "generation_jobs"):
                                _items = state.get(_c) or []
                                if not isinstance(_items, list):
                                    _items = []
                                for _it in _items:
                                    if isinstance(_it, dict) and _it.get(
                                            "id") in (cid, item.get(
                                                "post_id")) and isinstance(
                                                _it.get("song_outputs"),
                                                dict):
                                        for _k in ("long", "teaser"):
                                            if _k in _it["song_outputs"]:
                                                _it["song_outputs"][_k][
                                                    "asset_id"] = _so[
                                                    _k].get("asset_id", "")
                    else:
                        result["generation_status"] = "blocked"
                        result["generation_error"] = _ar["wajah"]
                        try:
                            supabase_sync.apply_job_result(
                                state, cid, result)
                        except Exception:
                            pass
                except Exception as _re_e:
                    result["generation_status"] = "blocked"
                    result["generation_error"] = (
                        f"asset registry fail: {_re_e}")
                    try:
                        supabase_sync.apply_job_result(state, cid, result)
                    except Exception:
                        pass
                try:
                    import p0_amal
                    if result.get("generation_status") == "done":
                        p0_amal.novelty_record(
                            state, ch, job_id=str(cid),
                            **_nov_cand)
                    if (item.get("channel") or "") == "ramtech":
                        import ramtech_p0 as _rp2
                        _rp2.ledger_record(
                            state,
                            topic=str(item.get("topic") or item.get(
                                "title") or ""),
                            hook=str(item.get("hook_line") or item.get(
                                "title") or ""),
                            demo=str(item.get("visual_source") or "real"),
                            cta=str(item.get("cta") or ""),
                            job_id=str(cid))
                    if kind in ("song", "song_reel") and not result.get(
                            "song_outputs"):
                        result["song_outputs"] = p0_amal.song_outputs()
                except Exception:
                    pass

            if on_status:
                try:
                    on_status(state)
                except Exception:
                    pass

            st_final = result.get("generation_status")
            if st_final not in ALLOWED:
                st_final = "blocked"
            _life = "blocked" if st_final == "blocked" else st_final
            try:
                _posts_final = state.get("posts") or []
                if not isinstance(_posts_final, list):
                    _posts_final = []
                _pfin = next((p for p in _posts_final
                              if isinstance(p, dict) and p.get("id") in (
                                  cid, item.get("post_id"))), None)
                if _pfin is not None:
                    _life = supabase_sync.lifecycle_of(st_final, _pfin)
            except Exception:
                pass
            summary.append(_row(
                cid, container, result.get("kind") or kind, st_final,
                error=result.get("generation_error"),
                channel=ch,
                media_url=result.get("media_url"),
                thumb_url=result.get("thumbnail_url"),
                artifact=result.get("artifact"),
                route=result.get("route"),
                media_note=result.get("media_note"),
                song_outputs=_song_summary(result.get("song_outputs")),
                note=result.get("generation_note"),
                lifecycle=_life))
        except Exception as _outer_e:
            summary.append(_row("", "", None, "blocked",
                                f"queue orchestrator entry fail: {_outer_e}"))
    return summary
```