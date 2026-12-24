# Mercury run_job gate draft (15 Dec 06:20 IST)

Mercury tokens: 10021. Function-only draft, asal pipeline mein apply NAHI.

```python
def run_job(item, out_dir, env=None, runners=None, uploader=None):
    kind = None
    if not isinstance(item, dict):
        r = _blocked("item dict nahi hai")
        r["kind"] = kind
        return r
    if env is not None and not isinstance(env, dict):
        r = _blocked("env dict/None hona chahiye")
        r["kind"] = kind
        return r
    if runners is not None and not isinstance(runners, dict):
        r = _blocked("runners dict/None hona chahiye")
        r["kind"] = kind
        return r
    if not isinstance(out_dir, str) or not out_dir.strip():
        r = _blocked("out_dir empty/non-string hai")
        r["kind"] = kind
        return r

    env = env if env is not None else os.environ
    runners = {**_DEFAULT_RUNNERS, **(runners or {})}
    kind = job_kind(item)

    if kind is None:
        wajah = (f"generation kind samajh nahi aaya: "
                 f"{item.get('generation_kind') or item.get('kind')!r}"
                 " — song/image/thumbnail/reel mein se do")
        r = _blocked(wajah)
        r["kind"] = kind
        return r

    runner = runners.get(kind)
    if not callable(runner):
        r = _blocked(f"runner for kind {kind!r} callable nahi hai")
        r["kind"] = kind
        return r

    try:
        os.makedirs(out_dir, exist_ok=True)
    except Exception as e:
        r = _blocked(supabase_sync.redact(f"out_dir bana nahi: {e}", env))
        r["kind"] = kind
        return r

    try:
        result = runner(item, out_dir, env)
    except Exception as e:
        result = _blocked(supabase_sync.redact(
            f"{kind} generation fail: {type(e).__name__}: {e}", env))

    if not isinstance(result, dict):
        result = _blocked(f"runner ne dict return nahi kiya: {type(result).__name__}")
    result.setdefault("kind", kind)
    result.setdefault("generation_error", "")
    result.setdefault("media_url", "")

    status = result.get("generation_status")
    allowed = {"done", "blocked", "rendered", "waiting"}
    if status not in allowed:
        r = _blocked(f"invalid generation_status: {status!r}")
        r["kind"] = kind
        return r

    if status != "done":
        return result

    # Verify the file is really there and non-empty.
    fpath = result.get("file")
    if not isinstance(fpath, str) or not fpath:
        r = _blocked("done par file missing/non-string")
        r["kind"] = kind
        return r
    try:
        file_ok = os.path.isfile(fpath) and os.path.getsize(fpath) > 0
    except OSError:
        file_ok = False
    if not file_ok:
        r = _blocked(f"file bani hi nahi / khaali hai: {fpath}")
        r["kind"] = kind
        return r

    # Telegram archive (backend e): only if enabled.
    try:
        from storage_archive import archive_file
        arch = archive_file(
            fpath,
            caption=f"{item.get('channel') or ''} "
                    f"{item.get('title') or item.get('id') or ''}".strip(),
            manifest_path=os.path.join(out_dir, "archive-manifest.json"),
            env=env)
        if not isinstance(arch, dict):
            arch = {"status": "archive file non-dict"}
        result["archive"] = arch
    except Exception as e:
        result["archive"] = {
            "status": supabase_sync.redact(f"archive jaanch fail: {e}", env)[:200]
        }

    # Primary upload.
    if uploader is not None:
        if not callable(uploader):
            result["generation_status"] = "rendered"
            result["upload_status"] = "failed"
            result["generation_error"] = "uploader callable nahi hai"
            result["media_note"] = "uploader galat hai"
        else:
            _raw_id = str(item.get('id') or 'job')
            _seg = (_raw_id if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", _raw_id)
                    else "job-" + hashlib.sha1(_raw_id.encode()).hexdigest()[:12])
            object_path = f"generation/{_seg}/{os.path.basename(fpath)}"
            result["media_bucket"] = ""
            result["media_path"] = object_path
            try:
                up = uploader(fpath, object_path)
            except Exception as e:
                up = {"error": supabase_sync.redact(str(e), env)}
            if not isinstance(up, dict):
                up = {"error": "uploader non-dict return"}

            url = up.get("url")
            if isinstance(url, str) and re.fullmatch(r'https://[^\s]+', url):
                result["media_url"] = url
                result["media_bucket"] = up.get("bucket") or ""
                result["media_path"] = up.get("object_path") or object_path
                result["media_expires_at"] = (
                    datetime.datetime.now(datetime.timezone.utc)
                    + datetime.timedelta(days=7)).isoformat()
                result["upload_status"] = "uploaded"
                field = {"thumbnail": "thumbnail_url", "song": "audio_url",
                         "reel": "video_url", "template": "video_url"}.get(kind)
                if field:
                    result[field] = url
                result["media_note"] = up.get("note") or ""
            else:
                err = up.get("error") or "unknown upload error"
                if not isinstance(err, str):
                    err = str(err)
                safe_err = supabase_sync.redact(err, env)[:300]
                result["generation_status"] = "rendered"
                result["upload_status"] = "failed"
                result["generation_error"] = (
                    "file bani (rendered) par upload fail: "
                    f"{safe_err} — agla nightly retry karega")
                result["media_note"] = (
                    f"public URL nahi bana ({safe_err}) — file "
                    "nightly artifact mein hai")

    # Song dual upload: teaser + long MP4.
    if (result.get("generation_status") == "done" and uploader is not None
            and callable(uploader)):
        _outs = result.get("song_outputs")
        if isinstance(_outs, dict) and _outs.get("long"):
            for _key in ("teaser", "long"):
                _orig = _outs.get(_key)
                if isinstance(_orig, dict):
                    _o = dict(_orig)
                else:
                    _o = {}
                    if _key == "long":
                        result["generation_status"] = "rendered"
                        result["upload_status"] = "failed"
                        result["generation_error"] = "gaana long MP4 me file nahi hai"
                        _outs[_key] = _o
                        continue
                if _key == "teaser" and result.get("media_url"):
                    _o["media_url"] = result["media_url"]
                    _o["media_path"] = result.get("media_path") or ""
                    _o["upload_status"] = "uploaded"
                else:
                    _f = _o.get("file")
                    if not isinstance(_f, str) or not _f:
                        if _key == "long":
                            result["generation_status"] = "rendered"
                            result["upload_status"] = "failed"
                            result["generation_error"] = "gaana long MP4 me file nahi hai"
                    else:
                        _path = f"generation/{_seg}/{os.path.basename(_f)}"
                        try:
                            _up = uploader(_f, _path)
                        except Exception as e:
                            _up = {"error": supabase_sync.redact(str(e), env)}
                        if not isinstance(_up, dict):
                            _up = {"error": "uploader non-dict return"}
                        _url = _up.get("url")
                        if isinstance(_url, str) and re.fullmatch(r'https://[^\s]+', _url):
                            _o["media_url"] = _url
                            _o["media_bucket"] = _up.get("bucket") or ""
                            _o["media_path"] = _up.get("object_path") or _path
                            _o["upload_status"] = "uploaded"
                        else:
                            _o["upload_status"] = "failed"
                            result["generation_status"] = "rendered"
                            result["upload_status"] = "failed"
                            _err = _up.get("error") or "unknown"
                            if not isinstance(_err, str):
                                _err = str(_err)
                            safe_err = supabase_sync.redact(_err, env)[:300]
                            result["generation_error"] = (
                                f"gaana {_key} MP4 bana par upload fail: "
                                f"{safe_err} — agla nightly retry karega")
                _outs[_key] = _o

    result.setdefault("kind", kind)
    result.setdefault("generation_status", result.get("generation_status", "blocked"))
    result.setdefault("generation_error", "")
    result.setdefault("media_url", "")
    return result

```
