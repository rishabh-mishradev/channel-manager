"""Generation jobs — app queue ke 'queued' item asal pipeline se chalao.

Nightly (nightly_run.py) state se generation_status == 'queued' wale
item uthata hai aur yahan bhejta hai:
  kind song   -> ACE-Step asal raasta: official HF Space, fail ho toh
                 fallback Spaces (ACE_ROUTE=auto pakka; quota khatm
                 par fallback nahi — quota caller-wise ek hi hai).
                 Lyrics job mein na hon toh blocked — purana gaana
                 chup-chaap dobara nahi gayega. Ek raat mein ek hi
                 gaana (ACE_SONGS_PER_NIGHT, ZeroGPU quota).
  kind image  -> gen_images router, SIRF photo-quality route
                 (Cloudflare/Zhipu — painting wale Pollinations/OVH
                 draft route yahan kabhi nahi, Rishabh ka niyam)
  kind thumbnail -> FLUX (Cloudflare/Zhipu, 1280x720) background +
                 thumbnail_engine Pillow text A/B/C variant. FLUX bg
                 sirf Snap par (RamTech/Editing par AI visual BAN —
                 wahan asal screenshot/before-after bg_path se aayega,
                 warna brand-rang Pillow variant, note mein saaf).
  kind reel/video (default) -> reel_factory.render_with_meta
                 (andar gen_images per-line photo + quality gate)

Jo asal mein nahi chal sakta (key nahi, quota, quality gate fail,
kind samajh nahi aaya) uska status 'blocked' + saaf wajah — jhootha
'done' kabhi nahi. Done matlab file asal mein bani aur size > 0 hai.

Auto-post: posting_plans() READY/APPROVED post ke liye posting.py
chalata hai — dono taale (POSTING_ENABLED + POSTING_NOT_BEFORE)
posting.py ke andar hi hain; taala band ho toh dry-run payload,
network bilkul nahi. Taale khule hon tab bhi media bytes runner par
na hon toh post nahi, 'blocked' wajah milegi.

Runners inject ho sakte hain (tests ke liye) — default asal module.
"""
import datetime
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import supabase_sync

_KIND_ALIASES = {
    "song": "song", "gaana": "song", "audio": "song", "ace": "song",
    "image": "image", "photo": "image", "tasveer": "image",
    "thumbnail": "thumbnail", "thumb": "thumbnail",
    "reel": "reel", "video": "reel", "short": "reel",
    "song_reel": "reel", "song_video": "reel", "gaana_video": "reel",
    # backend d: FFmpeg/Whisper/Remotion template asal queue se
    "template": "template", "before_after": "template",
    "caption": "template", "word_caption": "template",
    "hook_card": "template", "ken_burns": "template",
    "remotion": "template",
}
_CHANNEL_KIND = {"snap": "shayari", "ramtech": "ramtech",
                 "editing": "editing"}
_REEL_KINDS = ("song", "shayari", "bakchodi", "ramtech", "editing")


def job_kind(item):
    raw = str(item.get("generation_kind") or item.get("kind")
              or item.get("type") or "").strip().lower()
    if raw in _KIND_ALIASES:
        return _KIND_ALIASES[raw]
    if raw:
        return None                      # ajnabee kind — blocked hoga
    text = " ".join(str(item.get(k) or "") for k in
                    ("title", "topic", "script")).lower()
    if "gaana" in text or "lyrics" in text or "song" in text:
        return "song"
    return "reel"


def _lines(item, limit=6):
    raw = item.get("lines") or item.get("lyrics") or item.get("script") or ""
    if isinstance(raw, list):
        lines = [str(x).strip() for x in raw if str(x).strip()]
    else:
        lines = [ln.strip(" -*#") for ln in str(raw).splitlines()
                 if ln.strip()]
    return lines[:limit] if limit else lines


def _blocked(wajah):
    return {"generation_status": "blocked", "generation_error": wajah,
            "media_url": ""}


def _waiting(status, wajah):
    # Quota khatm = WAIT state persist hogi, blocked/done nahi;
    # agla nightly dobara uthayega, paid fallback kabhi nahi.
    return {"generation_status": status, "generation_error": wajah,
            "media_url": ""}


def _done(path, artifact, extra=None):
    if not path or not os.path.isfile(path) or os.path.getsize(path) == 0:
        return _blocked(f"file bani hi nahi / khaali hai: {path}")
    out = {"generation_status": "done", "generation_error": "",
           "media_url": "", "file": path, "artifact": artifact,
           "bytes": os.path.getsize(path)}
    out.update(extra or {})
    return out


# ---------------- asal runners (default) ----------------

def _ace_official(payload, out_dir, env):
    import reel_factory as rf
    return rf.ace_submit(payload, out_dir, env=env)


def _ace_fallback(payload, out_dir, env):
    # ace_kaggle folder pipeline ke andar hai — path jod kar import.
    import sys as _sys
    _dir = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "ace_kaggle")
    if _dir not in _sys.path:
        _sys.path.insert(0, _dir)
    import ace_spaces
    return ace_spaces.submit_with_fallback(payload, out_dir, env=env)


# Tests inhe badal kar bina network/quota poora raasta jaanchte hain.
ACE_SUBMITTERS = {"official": _ace_official, "fallback": _ace_fallback}


def _quota_error(text):
    t = str(text or "").lower()
    return "quota" in t or "exceeded" in t or "zero gpu" in t \
        or "zerogpu" in t or "402" in t \
        or "payment required" in t


def _kaggle_jobs_file(item, payload, out_dir):
    """HF quota/route fail ho toh Kaggle ke liye taiyaar jobs.json
    artifact mein rakho (ace_kaggle/load_jobs wala shape). Kaggle par
    notebook chalana ab bhi haath ka kaam hai — account/GPU wahan hai,
    yahan se asal mein nahi chal sakta, isliye file + wajah hi sach hai."""
    import json as _json
    job = {"id": str(item.get("id") or "ace-song"),
           "lyrics": payload["lyrics"], "style": payload["style"],
           "bpm": payload["bpm"], "duration": payload["duration"],
           "vocal_language": payload.get("vocal_language", "hi"),
           "seed": -1}
    path = os.path.join(out_dir, "ace-kaggle-jobs.json")
    try:
        os.makedirs(out_dir, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            _json.dump({"jobs": [job],
                        # Auto-band ka pakka bandobast notebook mein
                        # hai; ye usi ka likha hua contract hai taaki
                        # koi raasta insaan ke band karne par na tike.
                        "kaggle_auto_stop": {
                            "generation_timeout_seconds": 2700,
                            "final_cell_stops_session": True,
                            "zip_before_stop": "ace_out.zip",
                            "quota_hours_per_week": 30}},
                       f, ensure_ascii=False, indent=2)
        return path
    except OSError:
        return ""


def _run_song(item, out_dir, env):
    # Manual-dependency audit (14 Dec): ACE_ENABLED haath se kholna
    # khatm — queue mein gaana job hona hi kaafi hai (ek raat ek
    # gaana seema run_queued_jobs mein hai). Sirf explicit
    # ACE_ENABLED=false kill-switch hai.
    if str(env.get("ACE_ENABLED") or "").strip().lower() == "false":
        return _blocked("ACE_ENABLED=false kill-switch laga hai — "
                        "gaana band")
    hf_ok = bool(env.get("HF_TOKEN")) or \
        env.get("ACE_ANONYMOUS") == "true"
    # Lyrics gate: job ke apne lyrics/lines, ya ACE_LYRICS env.
    # Kuch na ho toh purana pakka gaana chup-chaap dobara NAHI gayega
    # (pehle current_lyrics() fallback yahi karta tha).
    lines = _lines(item, limit=40)
    if not lines and (env.get("ACE_LYRICS") or "").strip():
        import reel_factory as rf
        lines = rf.current_lyrics(env=env)
    if not lines:
        return _blocked("gaane ke lyrics job mein nahi hain — lyrics/"
                        "lines/script mein apne shabd do; purana gaana "
                        "dobara nahi gaya jayega")
    import reel_factory as rf
    payload = rf.ace_payload(
        lines, bpm=item.get("bpm"), duration=item.get("duration"),
        style=item.get("style") or item.get("ace_style"), env=env)
    route = str(env.get("ACE_ROUTE") or item.get("ace_route")
                or "auto").strip().lower()
    if route not in ("auto", "official", "fallback"):
        return _blocked(f"ACE_ROUTE samajh nahi aaya: {route!r} — "
                        "auto/official/fallback mein se do")
    attempts = []
    quota_hit = False
    order = ((["official", "fallback"] if route == "auto" else [route])
             if hf_ok else [])
    if not hf_ok:
        attempts.append("HF_TOKEN nahi — seedha Kaggle")
    for name in order:
        job = ACE_SUBMITTERS[name](payload, out_dir, env)
        attempts.append(f"{name}: {job.get('status')}")
        if job.get("status") == "audio-ready" and \
                rf.is_audio_file(job.get("audio_file") or ""):
            # ffprobe acceptance — naam/size par gaana pass nahi.
            from media_probe import probe_audio
            probe = probe_audio(job["audio_file"])
            if not probe["ok"]:
                attempts[-1] += " (ffprobe fail: " + \
                    "; ".join(probe["problems"])[:160] + ")"
                continue
            return _done(job["audio_file"],
                         os.path.basename(job["audio_file"]),
                         {"route": f"ace-step-{name}",
                          "generation_note":
                              f"ACE {name} route, {len(lines)} line lyrics"})
        err = job.get("error") or job.get("status") or "anjaan fail"
        attempts[-1] += f" ({str(err)[:160]})"
        if _quota_error(err):
            quota_hit = True
            # ZeroGPU quota caller-wise hai — doosra Space wahi quota
            # hai, aur try karke waqt/quota mat jalao.
            attempts.append("quota khatm — fallback nahi chalaya")
            break
    # Kaggle ab system khud chalata hai (kaggle_api) — notebook
    # haath se import/Run/download khatm. Secret na ho toh waiting.
    import kaggle_api
    kjob = {"id": str(item.get("id") or "ace-song"),
            "lyrics": payload["lyrics"], "style": payload["style"],
            "bpm": payload["bpm"], "duration": payload["duration"],
            "vocal_language": payload.get("vocal_language", "hi"),
            "seed": -1}
    kres = kaggle_api.run_song_job(kjob, out_dir, env=env)
    attempts.append(f"kaggle: {kres.get('status')}")
    if kres.get("status") == "audio-ready" and \
            rf.is_audio_file(kres.get("audio_file") or ""):
        from media_probe import probe_audio
        probe = probe_audio(kres["audio_file"])
        if probe["ok"]:
            return _done(kres["audio_file"],
                         os.path.basename(kres["audio_file"]),
                         {"route": "ace-step-kaggle-api",
                          "generation_note":
                              f"Kaggle API gaana, {len(lines)} line"})
        attempts.append("kaggle ffprobe fail: "
                        + "; ".join(probe["problems"])[:160])
    kaggle = _kaggle_jobs_file(item, payload, out_dir)
    out = _waiting("WAITING_FOR_FREE_QUOTA" if quota_hit else "WAITING_FOR_FREE_GPU",
                   "ACE-Step fail: " + " | ".join(attempts)
                   + " — " + str(kres.get("error") or "")[:200]
                   + ("; jobs file artifact mein surakshit hai"
                      if kaggle else ""))
    if kaggle:
        out["artifact"] = os.path.basename(kaggle)
        out["file"] = kaggle
    out["route"] = "ace-step-" + route
    return out


def _run_image(item, out_dir, env):
    # Painting niyam: sirf Cloudflare/Zhipu photo-quality route.
    has_cf = bool((env.get("CLOUDFLARE_ACCOUNT_ID")
                   or env.get("CF_ACCOUNT_ID"))
                  and (env.get("CLOUDFLARE_API_TOKEN")
                       or env.get("CF_API_TOKEN")))
    has_zhipu = bool(env.get("ZHIPU_API_KEY"))
    if not (has_cf or has_zhipu):
        return _blocked("photo-quality image key nahi hai "
                        "(CLOUDFLARE_API_TOKEN+ACCOUNT_ID ya "
                        "ZHIPU_API_KEY GitHub Secret chahiye) — "
                        "painting-jaisi draft route (Pollinations/OVH) "
                        "niyam se band hai, isliye image nahi bani")
    import gen_images
    prompt = (item.get("image_prompt") or item.get("prompt")
              or item.get("topic") or item.get("title") or "")
    if not str(prompt).strip():
        return _blocked("image prompt khaali hai — title/topic/prompt do")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"{item.get('id') or 'image'}.jpg")
    errors = []
    for name, fn in gen_images.ROUTES:
        if name not in gen_images.PHOTO_QUALITY_ROUTES:
            continue
        try:
            data = fn(gen_images.scene_prompt(str(prompt)),
                      w=int(item.get("width") or 768),
                      h=int(item.get("height") or 1344), seed=42)
            if len(data) < 5000 or not gen_images._is_image(data):
                raise RuntimeError(f"image nahi aayi ({len(data)} bytes)")
            with open(path, "wb") as f:
                f.write(data)
            return _done(path, os.path.basename(path), {"route": name})
        except Exception as e:  # noqa: BLE001
            errors.append(f"{name}: {e}")
    return _blocked("photo route fail: " + " | ".join(errors))



# ---------------- thumbnail: FLUX bg + Pillow text ----------------

def _flux_bg(prompt, out_dir, env, seed=42):
    """1280x720 asal-photo background, sirf photo-quality route
    (Cloudflare FLUX / Zhipu). Painting draft route yahan bhi band.
    Wapas (path, route) ya (None, wajah)."""
    has_cf = bool((env.get("CLOUDFLARE_ACCOUNT_ID")
                   or env.get("CF_ACCOUNT_ID"))
                  and (env.get("CLOUDFLARE_API_TOKEN")
                       or env.get("CF_API_TOKEN")))
    has_zhipu = bool(env.get("ZHIPU_API_KEY"))
    if not (has_cf or has_zhipu):
        return None, ("FLUX key nahi hai (CLOUDFLARE_API_TOKEN+"
                      "ACCOUNT_ID ya ZHIPU_API_KEY GitHub Secret)")
    import gen_images
    errors = []
    for name, fn in gen_images.ROUTES:
        if name not in gen_images.PHOTO_QUALITY_ROUTES:
            continue
        if name == "cloudflare" and not has_cf:
            continue
        if name == "zhipu" and not has_zhipu:
            continue
        try:
            data = fn(gen_images.scene_prompt(str(prompt)),
                      w=1280, h=720, seed=seed)
            if len(data) < 5000 or not gen_images._is_image(data):
                raise RuntimeError(f"image nahi aayi ({len(data)} bytes)")
            path = os.path.join(out_dir, "thumb-bg.jpg")
            with open(path, "wb") as f:
                f.write(data)
            return path, name
        except Exception as e:  # noqa: BLE001
            errors.append(f"{name}: {e}")
    return None, "FLUX route fail: " + " | ".join(errors)


def _run_thumbnail(item, out_dir, env):
    """Thumbnail asal mein: title text Pillow se crisp, background
    Snap par FLUX asal photo (variant C), RamTech/Editing par AI bg
    BAN hai isliye asal screenshot (bg_path) ya brand-rang variant.
    FLUX na mile toh A/B variant phir bhi banta hai par route/note
    mein saaf likhta hai ki FLUX nahi chala — jhootha FLUX daava nahi.
    item.require_flux=true ho toh FLUX bina blocked."""
    channel = item.get("channel")
    if channel not in supabase_sync.CHANNEL_NAMES:
        return _blocked(f"channel galat/khaali: {channel!r} — snap fallback band")
    title = str(item.get("thumbnail_title") or item.get("hook_line")
                or item.get("title") or item.get("topic") or "").strip()
    # Nightly IDEA title ke peeche channel naam hota hai — thumbnail
    # par woh dohra nahi chahiye.
    suffix = f" | {supabase_sync.CHANNEL_NAMES[channel]}"
    if title.endswith(suffix):
        title = title[:-len(suffix)].strip()
    if not title:
        return _blocked("thumbnail title khaali hai — thumbnail_title/"
                        "hook_line/title do")
    os.makedirs(out_dir, exist_ok=True)
    bg_path, bg_route, bg_note = None, "", ""
    given_bg = item.get("bg_path") or item.get("background_path")
    if given_bg and os.path.isfile(str(given_bg)):
        bg_path, bg_route = str(given_bg), "asal-screenshot"
    elif channel == "snap":
        scene = (item.get("image_prompt") or item.get("topic")
                 or title)
        bg_path, bg_route_or_err = _flux_bg(scene, out_dir, env)
        if bg_path:
            bg_route = f"{bg_route_or_err}-flux"
        else:
            bg_note = bg_route_or_err
    else:
        bg_note = (f"{supabase_sync.CHANNEL_NAMES[channel]} par FLUX/AI "
                   "background niyam se band hai (asal demo/before-after "
                   "chahiye) — bg_path mein asal screenshot do toh "
                   "variant C usi par banega")
    if not bg_path and item.get("require_flux"):
        return _blocked("FLUX thumbnail maanga tha par bg nahi bana: "
                        + bg_note)
    import thumbnail_engine
    variants = thumbnail_engine.ab_variants(title, channel, out_dir,
                                            bg_image=bg_path)
    if not variants:
        return _blocked("thumbnail variant ek bhi nahi bana")
    main = next((v for v in variants if v["variant"] == "C"),
                variants[0])
    route = (f"{bg_route}+thumbnail-engine" if bg_path
             else "pillow-thumbnail-engine (FLUX nahi chala)")
    note = (f"thumbnail {main['variant']} variant, kul "
            f"{len(variants)} A/B/C artifact mein"
            + (f"; {bg_note}" if bg_note else ""))
    return _done(main["path"], os.path.basename(main["path"]),
                 {"route": route, "generation_note": note,
                  "thumbnail_variants": [
                      {"variant": v["variant"],
                       "artifact": os.path.basename(v["path"]),
                       "bytes": v["bytes"],
                       "contrast": v["contrast_text_bg"]}
                      for v in variants]})


def make_prompt_thumbnail(prompt, out_dir, env=None, uploader=None):
    """Nightly prompt ke liye thumbnail (queue job ke bina bhi asal
    wiring): wahi _run_thumbnail, phir uploader mile toh signed URL.
    Wapas {thumbnail_url, route, note, artifact} — URL na bane toh
    khaali + wajah, jhootha URL nahi."""
    env = env if env is not None else os.environ
    item = {"id": f"nightly-thumb-{prompt.get('channel') or 'snap'}",
            "channel": prompt.get("channel"),
            "thumbnail_title": prompt.get("hook_line")
            or prompt.get("topic") or "",
            "topic": prompt.get("topic") or "",
            "image_prompt": prompt.get("image_prompt")
            or prompt.get("topic") or ""}
    result = _run_thumbnail(item, out_dir, env)
    out = {"channel": item["channel"],
           "generation_status": result["generation_status"],
           "route": result.get("route") or "",
           "note": result.get("generation_note")
           or result.get("generation_error") or "",
           "artifact": result.get("artifact") or "",
           "thumbnail_url": ""}
    if result["generation_status"] == "done" and uploader \
            and result.get("file"):
        object_path = (f"thumbnails/{item['channel']}/"
                       f"{os.path.basename(result['file'])}")
        try:
            up = uploader(result["file"], object_path)
        except Exception as e:  # noqa: BLE001
            up = {"error": supabase_sync.redact(str(e), env)}
        if up.get("url"):
            out["thumbnail_url"] = up["url"]
        else:
            out["note"] += (f"; URL nahi bana ({up.get('error')}) — "
                            "file artifact mein hai")
    return out


def _run_reel(item, out_dir, env):
    import reel_factory as rf
    channel = item.get("channel")
    if channel not in supabase_sync.CHANNEL_NAMES:
        return _blocked(f"channel galat/khaali: {channel!r} — snap fallback band")
    kind = str(item.get("reel_kind") or "").strip().lower()
    if str(item.get("generation_kind") or "").lower() in (
            "song_reel", "song_video", "gaana_video"):
        kind = "song"
    if kind not in _REEL_KINDS:
        kind = _CHANNEL_KIND[channel]
    lines = _lines(item)
    job = {"id": str(item.get("id") or "queued-reel"), "channel": channel,
           "kind": kind, "lines": lines or None,
           "topic": item.get("topic") or item.get("title") or "",
           "variety_history": item.get("variety_history") or []}
    audio_path = None
    if kind == "song":
        # Gaana pehle: lyrics/gate fail ho toh script par LLM quota
        # jalana bekaar hai (pehle script banti thi, phir gaana rukta).
        song = _run_song(item, out_dir, env)
        if song["generation_status"] != "done":
            return song          # gaana nahi toh song-reel bhi nahi
        audio_path = song["file"]
        if not lines:
            lines = _lines(item, limit=6)
        # Gaana = DO alag MP4 (Gate 6): full 16:9 YouTube +
        # teaser 9:16 <=30s Instagram, dono ffprobe jaanch ke saath.
        # Ek 9:16 poora-gaana render purana raasta tha — woh na
        # teaser tha na long, isliye band.
        import song_video
        job["lines"] = lines
        meta = song_video.render_song_outputs(
            job, lines, out_dir, audio_path)
        outs = meta["outputs"]
        if meta.get("status") != "preview-ready":
            out = _blocked("gaana video quality/ffprobe gate par "
                           "ruka: " + "; ".join(meta.get("reasons")
                                                 or ["gate fail"]))
            out["file"] = outs["teaser"]["file"]
            out["artifact"] = outs["teaser"]["artifact"]
            out["song_outputs"] = outs
            return out
        # Primary file teaser (app player 9:16); long alag upload
        # hoga run_job mein, dono asset registry mein alag jayenge.
        return _done(outs["teaser"]["file"], outs["teaser"]["artifact"],
                     {"route": meta.get("background_source") or "",
                      "duration_sec": meta.get("duration_sec"),
                      "probe": outs["teaser"]["probe"],
                      "song_outputs": outs,
                      "audio_sha256": meta.get("audio_sha256") or "",
                      "source": "channel-manager-generated",
                      "rights": "own-generated"})
    if not lines:
        # Dedupe + hook rotation queue tak: history/hook item mein
        # run_queued_jobs state se bhar kar deta hai (_prompt_history).
        hook = item.get("_hook") or (
            {"hook_id": item.get("hook_id"),
             "hook_line": item.get("hook_line")}
            if item.get("hook_line") else None)
        lines, _src = rf.script_lines(
            job, history=item.get("_prompt_history"), hook=hook)
    meta = rf.render_with_meta(job, lines, out_dir, audio_path=audio_path)
    if meta.get("status") != "preview-ready":
        reasons = "; ".join((meta.get("quality") or {}).get("reasons")
                            or [meta.get("status") or "quality gate fail"])
        out = _blocked(f"reel bani par quality gate par ruki: {reasons}")
        out["file"] = meta.get("file")     # artifact mein phir bhi jaye
        out["artifact"] = os.path.basename(meta.get("file") or "")
        return out
    # Sakht ffprobe acceptance: 1080x1920 h264/aac yuv420p na ho toh
    # done nahi, blocked + wajah (file artifact mein phir bhi jayegi)
    from media_probe import probe_media
    probe = probe_media(meta.get("file"))
    if not probe["ok"]:
        out = _blocked("MP4 ffprobe acceptance fail: "
                       + "; ".join(probe["problems"]))
        out["file"] = meta.get("file")
        out["artifact"] = os.path.basename(meta.get("file") or "")
        out["probe"] = probe
        return out
    return _done(meta.get("file"),
                 os.path.basename(meta.get("file") or "reel.mp4"),
                 {"route": meta.get("background_source") or "",
                  "duration_sec": meta.get("duration_sec"),
                  "probe": probe, "variety": job.get("variety")})


def _run_template(item, out_dir, env):
    """kind=template: clip_engine registry (FFmpeg) / Whisper caption /
    Remotion. Item fields: template (naam), image/raw/edited/video/
    audio_path/clips/screenshots/title/words/composition/props —
    runner-local path hone chahiye (state mein file path tabhi kaam
    karega jab file usi runner par ho; na ho toh blocked + wajah)."""
    import clip_engine
    name = str(item.get("template") or item.get("generation_kind")
               or item.get("kind") or "").strip().lower()
    if name in ("caption", "word_caption"):
        name = "word_caption"
    if name not in clip_engine.TEMPLATES:
        return _blocked(
            f"template {name!r} nahi hai — "
            f"{sorted(clip_engine.TEMPLATES)} mein se do")
    kw = {}
    for field in ("image", "raw", "edited", "video", "audio_path",
                  "clips", "screenshots", "title", "subtitle", "words",
                  "composition", "props", "seconds"):
        if item.get(field) not in (None, ""):
            kw[field] = item[field]
    # file wale field asal mein hain ya nahi — pehle saaf jaanch
    for field in ("image", "raw", "edited", "video"):
        if field in kw and not os.path.isfile(str(kw[field])):
            return _blocked(
                f"template {name}: {field} file runner par nahi mili "
                f"({kw[field]}) — file pehle generation/artifact se "
                "yahan lao, state mein sirf path likhne se file nahi aati")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, f"{item.get('id') or 'template'}.mp4")
    try:
        r = clip_engine.render_template(name, out, **kw)
    except Exception as e:  # noqa: BLE001
        return _blocked(f"template {name} fail: {e}"[:300])
    return _done(r["file"], os.path.basename(out),
                 {"route": f"template:{name}",
                  "duration_sec": r["probe"]["duration"]})


_DEFAULT_RUNNERS = {"song": _run_song, "image": _run_image,
                    "thumbnail": _run_thumbnail,
                    "reel": _run_reel, "template": _run_template}


def run_job(item, out_dir, env=None, runners=None, uploader=None):
    """Ek queued item chalao. uploader(path, object_path)->{url|error}
    mile toh done file ka media_url banta hai; na mile/fail ho toh
    artifact naam rehta hai, media_url khaali — jhootha URL nahi."""
    env = env if env is not None else os.environ
    runners = {**_DEFAULT_RUNNERS, **(runners or {})}
    kind = job_kind(item)
    if kind is None:
        return _blocked(f"generation kind samajh nahi aaya: "
                        f"{item.get('generation_kind') or item.get('kind')!r}"
                        " — song/image/thumbnail/reel mein se do")
    os.makedirs(out_dir, exist_ok=True)
    try:
        result = runners[kind](item, out_dir, env)
    except Exception as e:  # noqa: BLE001 — wajah state mein jayegi
        result = _blocked(supabase_sync.redact(
            f"{kind} generation fail: {type(e).__name__}: {e}", env))
    result["kind"] = kind
    if result.get("generation_status") == "done" and result.get("file"):
        # Telegram archive (backend e): ARCHIVE_ENABLED=true ho tabhi
        # bhejta hai, warna sirf route/manifest hisaab — network nahi.
        try:
            from storage_archive import archive_file
            result["archive"] = archive_file(
                result["file"],
                caption=f"{item.get('channel') or ''} "
                        f"{item.get('title') or item.get('id') or ''}".strip(),
                manifest_path=os.path.join(out_dir, "archive-manifest.json"),
                env=env)
        except Exception as e:  # noqa: BLE001 — archive main kaam na roke
            result["archive"] = {"status": f"archive jaanch fail: {e}"[:200]}
    if (result.get("generation_status") == "done" and uploader
            and result.get("file")):
        _raw_id = str(item.get('id') or 'job')
        _seg = _raw_id if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", _raw_id) \
            else "job-" + hashlib.sha1(_raw_id.encode()).hexdigest()[:12]
        object_path = f"generation/{_seg}/{os.path.basename(result['file'])}"
        result["media_bucket"] = ""
        result["media_path"] = object_path
        try:
            up = uploader(result["file"], object_path)
        except Exception as e:  # noqa: BLE001
            up = {"error": supabase_sync.redact(str(e), env)}
        if up.get("url"):
            result["media_url"] = up["url"]
            result["media_bucket"] = up.get("bucket") or ""
            result["media_path"] = up.get("object_path") or object_path
            result["media_expires_at"] = (
                datetime.datetime.now(datetime.timezone.utc)
                + datetime.timedelta(days=7)).isoformat()
            result["upload_status"] = "uploaded"
            # App player field kind ke hisaab se (thumbnail poster,
            # gaana audio, reel video) — apply_job_result inhe state
            # mein likhta hai.
            field = {"thumbnail": "thumbnail_url", "song": "audio_url",
                     "reel": "video_url",
                     "template": "video_url"}.get(kind)
            if field:
                result[field] = up["url"]
            result["media_note"] = up.get("note") or ""
        else:
            # Rendered != Uploaded != READY (ChatGPT P0): file bani par
            # cloud par nahi gayi toh 'done' jhooth hai. Status
            # 'rendered' — agla nightly retry karega (retry_count<3),
            # post READY nahi hoga, wajah saaf rahegi.
            result["generation_status"] = "rendered"
            result["upload_status"] = "failed"
            result["generation_error"] = (
                "file bani (rendered) par upload fail: "
                f"{up.get('error')} — agla nightly retry karega")
            result["media_note"] = ("public URL nahi bana "
                                    f"({up.get('error')}) — file "
                                    "nightly artifact mein hai")
    # Gaana do MP4: teaser primary upload ho gaya, long (16:9) bhi
    # alag upload — ek ka URL dusre ka saboot nahi. Long fail toh
    # poora job rendered (retry), done jhooth nahi.
    _outs = result.get("song_outputs") or {}
    if (result.get("generation_status") == "done" and uploader
            and isinstance(_outs, dict) and _outs.get("long")):
        _raw_id = str(item.get('id') or 'job')
        _seg = _raw_id if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", _raw_id) \
            else "job-" + hashlib.sha1(_raw_id.encode()).hexdigest()[:12]
        for _key in ("teaser", "long"):
            _o = _outs.get(_key) or {}
            if _key == "teaser" and result.get("media_url"):
                _o["media_url"] = result["media_url"]
                _o["media_path"] = result.get("media_path") or ""
                _o["upload_status"] = "uploaded"
                continue
            if not _o.get("file"):
                continue
            _path = f"generation/{_seg}/{os.path.basename(_o['file'])}"
            try:
                _up = uploader(_o["file"], _path)
            except Exception as e:  # noqa: BLE001
                _up = {"error": supabase_sync.redact(str(e), env)}
            if _up.get("url"):
                _o["media_url"] = _up["url"]
                _o["media_bucket"] = _up.get("bucket") or ""
                _o["media_path"] = _up.get("object_path") or _path
                _o["upload_status"] = "uploaded"
            else:
                _o["upload_status"] = "failed"
                result["generation_status"] = "rendered"
                result["upload_status"] = "failed"
                result["generation_error"] = (
                    f"gaana {_key} MP4 bana par upload fail: "
                    f"{_up.get('error')} — agla nightly retry karega")
    return result


def run_queued_jobs(state, out_dir, env=None, runners=None, uploader=None,
                    limit=None, on_status=None):
    """State ke saare queued job chalao, nateeja state mein likho.
    Wapas summary list (secret kabhi nahi, file path sirf naam)."""
    env = env if env is not None else os.environ
    # Nightly limit redesign (14 Dec): channel-quota based —
    # Snap 3/raat (20 reel/week), Editing/RamTech 2-2, kul seema
    # env se badli ja sakti hai. Purana flat 3 khatm.
    import snap_engine
    _limits = snap_engine.nightly_limits(env)
    if limit is None:
        limit = _limits["total"]
    _per_channel = _limits["per_channel"]
    _channel_run = {}
    queued = supabase_sync.find_queued_jobs(state)
    # Dispatch test-reel sabse pehle — purani queue limit kha kar
    # asal MP4 saboot rok nahi sakti (run #3 jad, 14 Dec).
    def _prio(e):
        i = str(e["item"].get("id") or "")
        if i.startswith("song-reel-"):
            return 0            # gaana video sabse pehle (ACE quota)
        if i.startswith("test-reel-"):
            return 1
        return 2
    queued.sort(key=_prio)
    # Dedupe/hook history state se har job tak (reel script ke liye).
    prompt_history, hook_history = supabase_sync.extract_histories(state)
    try:
        song_cap = int(env.get("ACE_SONGS_PER_NIGHT") or 1)
    except ValueError:
        song_cap = 1
    songs_run = 0
    summary = []
    for idx, entry in enumerate(queued):
        item = entry["item"]
        kind = job_kind(item)
        is_song = kind == "song" or (
            kind == "reel" and (
                str(item.get("reel_kind") or "").lower() == "song"
                or str(item.get("generation_kind") or "").lower() in
                ("song_reel", "song_video", "gaana_video")))
        _ch = item.get("channel")
        if idx >= max(0, limit) or _channel_run.get(_ch, 0) >= \
                _per_channel.get(_ch, 2):
            summary.append({
                "id": item.get("id"), "container": entry["container"],
                "kind": kind, "generation_status": "queued",
                "media_url": "", "artifact": "", "route": "",
                "error": f"raat ki seema (kul {limit}, "
                         f"{_ch} {_per_channel.get(_ch, 2)}) — agle "
                         "nightly mein chalega",
                "media_note": ""})
            continue
        if is_song and songs_run >= max(0, song_cap):
            # ZeroGPU ~5 min/roz: dusra gaana quota par hi marega aur
            # nightly timeout mein state sync bhi atka sakta hai.
            summary.append({
                "id": item.get("id"), "container": entry["container"],
                "kind": kind, "generation_status": "queued",
                "media_url": "", "artifact": "", "route": "",
                "error": f"ek raat mein {song_cap} gaana ki seema "
                         "(ACE_SONGS_PER_NIGHT, HF ZeroGPU quota) — "
                         "agle nightly mein chalega",
                "media_note": ""})
            continue
        if kind is None:
            summary.append({"id": item.get("id"), "container": entry["container"],
                            "kind": kind, "generation_status": "blocked",
                            "media_url": "", "artifact": "", "route": "",
                            "error": "ajnabee generation kind — blocked",
                            "media_note": ""})
            continue
        if _ch not in supabase_sync.CHANNEL_NAMES:
            summary.append({"id": item.get("id"), "container": entry["container"],
                            "kind": kind, "generation_status": "blocked",
                            "media_url": "", "artifact": "", "route": "",
                            "error": f"channel galat/khaali: {_ch!r} — "
                                     "snap fallback band, blocked",
                            "media_note": ""})
            continue
        # Novelty gate (Phase1): last-60 repeat script/hook = blocked,
        # generation quota barbaad nahi hoga.
        import channel_manifest as _cm
        _lyr = item.get("lyrics") or item.get("lines") or ""
        if isinstance(_lyr, (list, tuple)):
            _lyr = " ".join(str(x) for x in _lyr)
        _vis = item.get("visual_prompt") or item.get("image_prompt") \
            or item.get("visual_source") or item.get("style") \
            or item.get("recipe") or item.get("thumbnail_title") or ""
        if isinstance(_vis, (dict, list)):
            _vis = json.dumps(_vis, sort_keys=True, ensure_ascii=False)
        _aud = item.get("audio_prompt") or item.get("musicSource") \
            or item.get("music_source") or item.get("voice") or ""
        if isinstance(_aud, (dict, list)):
            _aud = json.dumps(_aud, sort_keys=True, ensure_ascii=False)
        _nov_cand = {
            "script": str(item.get("script") or _lyr
                          or item.get("topic") or ""),
            "visual": str(_vis),
            "audio": str(_aud),
            "hook": str(item.get("hook_line")
                        or item.get("title") or "")}
        _nov = _cm.novelty_gate(state, _ch, **_nov_cand)
        if not _nov["ok"]:  # fail-closed: khaali jaanch bhi blocked
            summary.append({"id": item.get("id"), "container": entry["container"],
                            "kind": kind, "generation_status": "blocked",
                            "media_url": "", "artifact": "", "route": "",
                            "error": _nov["wajah"], "media_note": ""})
            continue
        if is_song:
            songs_run += 1
        job_dir = os.path.join(out_dir, str(item.get("id") or "job"))
        run_item = dict(item)
        run_item["_prompt_history"] = prompt_history
        # FrameWala persistent history: last-50 cooldown state se.
        run_item["variety_history"] = list(
            state.get("framewalaHistory") or [])
        run_item["snap_history"] = list(state.get("snapHistory") or [])
        _channel_run[_ch] = _channel_run.get(_ch, 0) + 1
        ch = _ch
        suffix = f" | {supabase_sync.CHANNEL_NAMES.get(ch, '')}"
        title = str(item.get("title") or "")
        if not run_item.get("hook_line") and title.endswith(suffix) \
                and len(title) > len(suffix):
            # Nightly IDEA post ka title hi hook line hai — script
            # usi hook par bane, agla hook utha kar title se alag nahi.
            run_item["_hook"] = {"hook_line": title[:-len(suffix)]}
        elif not run_item.get("hook_line") and hook_history.get(ch):
            # Aakhri hook dobara nahi: agla hook rotation se, par
            # history yahan aage nahi badhti (woh nightly pack ka
            # kaam hai) — sirf is job ki script ke liye chuna gaya.
            try:
                from hook_rotation import next_hook
                run_item["_hook"] = next_hook(
                    ch, item.get("topic") or item.get("title") or "reel",
                    history=hook_history[ch],
                    seed=f"job:{item.get('id')}")
            except Exception:
                pass
        # RamTech P0 gate: 72h daava / privacy / mockup-HOLD
        if _ch == "ramtech":
            import ramtech_p0 as _rp
            _g = _rp.gate(item)
            if not _g["ok"]:
                _st = "blocked"  # hold bhi blocked lifecycle, wajah saaf
                supabase_sync.apply_job_result(state, item.get("id"), {
                    "generation_status": _st, "kind": kind,
                    "generation_error": _g["wajah"],
                    "generation_note": "HOLD concept" if _g.get("status")=="hold" else "gate"})
                summary.append({"id": item.get("id"),
                    "container": entry["container"], "channel": _ch,
                    "kind": kind, "generation_status": _st,
                    "generation_lifecycle": "blocked", "media_url": "",
                    "thumbnail_url": "", "artifact": "", "route": "",
                    "error": _g["wajah"], "media_note": "", "note": "ramtech-p0 gate"})
                continue
        # Running pehle state mein + turant upsert (on_status) — app
        # mein Queued atka na dikhe jab asal kaam chal raha ho.
        supabase_sync.mark_job_running(state, item.get("id"))
        if on_status:
            try:
                on_status(state)
            except Exception:
                pass            # status upsert fail = kaam na ruke
        result = run_job(run_item, job_dir, env=env, runners=runners,
                         uploader=uploader)
        supabase_sync.apply_job_result(state, item.get("id"), result)
        snap_plan = (result.get("snap_plan")
                     or run_item.get("snap_plan") or {})
        if snap_plan.get("combo_key") and result.get(
                "generation_status") == "done":
            try:
                import snap_engine as _se
                _se.append_history(state, snap_plan)
            except Exception:
                pass
        variety = (result.get("variety") or run_item.get("variety")
                   or {})
        if variety.get("recipe") and result.get(
                "generation_status") == "done":
            try:
                import effect_recipe
                effect_recipe.append_history(state, variety["recipe"])
                post = next((p for p in state.get("posts") or []
                             if isinstance(p, dict) and p.get("id") in
                             (item.get("id"), item.get("post_id"))), {})
                effect_recipe.record_snapshot(state, variety["recipe"], {
                    "views": post.get("views"), "likes": post.get("likes"),
                    "shares": post.get("shares"),
                    "retention": post.get("retention")})
            except Exception:
                pass
        if result.get("generation_status") == "done":
            try:
                import asset_registry as _reg
                _sha = _reg.sha_of_file(result.get("file") or "")
                if not _sha:
                    _ar = {"ok": False, "wajah":
                           "exact file nahi mili — URL/id hash par "
                           "asset register band"}
                else:
                    _ar = _reg.register(
                        state, _sha, _ch, str(item.get("id") or ""),
                        content_type=str(
                            "song_teaser" if (result.get("song_outputs")
                                              or {}).get("long")
                            else kind or ""),
                        source=str(result.get("source") or
                                   item.get("source") or
                                   "channel-manager-generated"),
                        rights=str(result.get("rights") or
                                   item.get("rights") or "own-generated"),
                        media_ref=str(result.get("media_url") or ""),
                        thumbnail_sha=str(
                            result.get("thumbnail_sha256") or
                            item.get("thumbnail_sha256") or ""),
                        audio_sha=str(result.get("audio_sha256") or
                                      item.get("audio_sha256") or ""))
                # Gaana do MP4: long bhi alag asset (alag SHA,
                # content_type song_long, wahi audio_sha) — primary
                # teaser register hone se long ka saboot nahi banta.
                _outs2 = result.get("song_outputs") or {}
                if _ar["ok"] and isinstance(_outs2, dict) \
                        and (_outs2.get("long") or {}).get("file"):
                    _lsha = _reg.sha_of_file(_outs2["long"]["file"])
                    _lar = (_reg.register(
                        state, _lsha, _ch, str(item.get("id") or ""),
                        content_type="song_long",
                        source=str(result.get("source") or
                                   "channel-manager-generated"),
                        rights=str(result.get("rights") or
                                   "own-generated"),
                        media_ref=str(_outs2["long"].get(
                            "media_url") or ""),
                        audio_sha=str(result.get("audio_sha256")
                                      or ""))
                        if _lsha else {"ok": False, "wajah":
                                       "long MP4 exact file nahi "
                                       "mili — asset register band"})
                    if _lar["ok"]:
                        _outs2["long"]["asset_id"] = (
                            _lar.get("entry") or {}).get("asset_id", "")
                        _outs2["teaser"]["asset_id"] = (
                            _ar.get("entry") or {}).get("asset_id", "")
                    else:
                        _ar = _lar
                if _ar["ok"]:
                    for _p in state.get("posts") or []:
                        if isinstance(_p, dict) and _p.get("id") in (
                                item.get("id"), item.get("post_id")):
                            _p["asset_sha256"] = _sha
                    # asset_id state wale song_outputs mein bhi —
                    # apply_job_result registry se pehle chala tha.
                    _so = result.get("song_outputs") or {}
                    if _so.get("long"):
                        for _c in ("posts", "generation_jobs"):
                            for _it in state.get(_c) or []:
                                if isinstance(_it, dict) and _it.get(
                                        "id") in (item.get("id"),
                                                  item.get("post_id")) \
                                        and isinstance(
                                            _it.get("song_outputs"), dict):
                                    for _k in ("long", "teaser"):
                                        if _k in _it["song_outputs"]:
                                            _it["song_outputs"][_k][
                                                "asset_id"] = _so[_k].get(
                                                    "asset_id", "")
                else:
                    result["generation_status"] = "blocked"
                    result["generation_error"] = _ar["wajah"]
                    supabase_sync.apply_job_result(state, item.get("id"), result)
            except Exception as _e:  # registry error chhupana band
                result["generation_status"] = "blocked"
                result["generation_error"] = f"asset registry fail: {_e}"
                supabase_sync.apply_job_result(state, item.get("id"), result)
            try:
                import p0_amal
                if result.get("generation_status") == "done":
                    p0_amal.novelty_record(
                        state, _ch, job_id=str(item.get("id") or ""),
                        **_nov_cand)
                if (item.get("channel") or "") == "ramtech":
                    import ramtech_p0 as _rp2
                    _rp2.ledger_record(state, topic=str(item.get("topic") or item.get("title") or ""),
                        hook=str(item.get("hook_line") or item.get("title") or ""),
                        demo=str(item.get("visual_source") or "real"),
                        cta=str(item.get("cta") or ""), job_id=str(item.get("id") or ""))
                if kind in ("song", "song_reel") and not result.get(
                        "song_outputs"):
                    # Descriptor sirf tab jab asal MP4 nahi bane —
                    # bane hue outputs ko descriptor se mitana band.
                    result["song_outputs"] = p0_amal.song_outputs()
            except Exception:
                pass
        if on_status:
            try:
                on_status(state)
            except Exception:
                pass
        summary.append({
            "id": item.get("id"), "container": entry["container"],
            "channel": _ch,
            "kind": result.get("kind"),
            "generation_status": result["generation_status"],
            "generation_lifecycle": supabase_sync.lifecycle_of(
                result["generation_status"],
                next((p for p in state.get("posts") or []
                      if isinstance(p, dict)
                      and p.get("id") in (item.get("id"),
                                          item.get("post_id"))), None)),
            "media_url": result.get("media_url") or "",
            "thumbnail_url": result.get("thumbnail_url") or "",
            "artifact": result.get("artifact") or "",
            "route": result.get("route") or "",
            "error": result.get("generation_error") or "",
            "media_note": result.get("media_note") or "",
            "song_outputs": {
                k: {kk: v.get(kk) for kk in
                    ("platform", "kind", "aspect", "width", "height",
                     "artifact", "bytes", "duration_sec", "sha256",
                     "asset_id", "media_url", "upload_status", "ok")}
                for k, v in (result.get("song_outputs") or {}).items()
                if isinstance(v, dict) and v.get("artifact")},
            "note": result.get("generation_note") or ""})
    return summary


# ---------------- auto-post plan (taalon ke peeche) ----------------

# ---------------- posting P0: ledger + result save ----------------

def _ledger(state):
    led = state.get("postingLedger")
    if not isinstance(led, list):
        led = []
        state["postingLedger"] = led
    return led


def _ledger_entry(state, post_id, platform):
    for e in _ledger(state):
        if isinstance(e, dict) and e.get("post_id") == post_id \
                and e.get("platform") == platform:
            return e
    return None


def _download_media(url, dest_dir=None):
    """https media_url se local MP4 (YouTube ko bytes chahiye).
    Size jaanch ke saath; fail par saaf error, aadhi file nahi."""
    import tempfile, urllib.request
    if not str(url or "").startswith("https://"):
        raise ValueError("media_url https nahi hai")
    fd, path = tempfile.mkstemp(suffix=".mp4", dir=dest_dir)
    os.close(fd)
    try:
        req = urllib.request.Request(
            url, headers={"User-Agent": "channel-manager/1.0"})
        with urllib.request.urlopen(req, timeout=300) as r, \
                open(path, "wb") as f:
            while True:
                chunk = r.read(1024 * 1024)
                if not chunk:
                    break
                f.write(chunk)
        if os.path.getsize(path) <= 10_000:
            raise ValueError("download hui file bahut chhoti hai")
        return path
    except Exception:
        try:
            os.unlink(path)
        except OSError:
            pass
        raise


def _save_publish_result(state, post, platform, result):
    """Asal publish safal ho toh POSTED/posted_url/posted_at post
    mein + ledger mein. Dry-run/error par kuch nahi badalta."""
    if not isinstance(result, dict) or result.get("dry_run") \
            or result.get("error"):
        return False
    url = result.get("url") or ""
    media_id = result.get("video_id") or result.get("media_id") or ""
    if platform == "youtube" and not (url or media_id):
        return False
    if platform == "instagram" and not media_id:
        return False
    if platform == "instagram" and not url:
        url = f"https://www.instagram.com/reel/{media_id}/"
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    urls = post.get("posted_urls")
    if not isinstance(urls, dict):
        urls = {}
        post["posted_urls"] = urls
    urls[platform] = url
    post["status"] = "POSTED"
    post["posted_url"] = post.get("posted_url") or url
    post["posted_at"] = post.get("posted_at") or now
    post["posted_platform"] = platform
    led = _ledger_entry(state, post.get("id"), platform)
    if led is None:
        led = {"post_id": post.get("id"), "platform": platform}
        _ledger(state).append(led)
    led.update(status="posted", posted_url=url, media_id=str(media_id),
               posted_at=now)
    return True


def _already_posted(state, post, platform):
    led = _ledger_entry(state, post.get("id"), platform)
    if led and led.get("status") in ("posted", "attempting"):
        return led
    urls = post.get("posted_urls") or {}
    if isinstance(urls, dict) and urls.get(platform):
        return {"status": "posted", "posted_url": urls[platform]}
    return None


def _call_poster(fn, *a, state=None, **k):
    """Poster ko state (final OK) tabhi do jab woh leta ho —
    purane stub bina state ke bhi chalenge, asal posting.py
    state lekar app toggle ka final OK maanta hai."""
    import inspect
    try:
        params = inspect.signature(fn).parameters
        if "state" in params or any(
                v.kind == inspect.Parameter.VAR_KEYWORD
                for v in params.values()):
            k["state"] = state
    except (TypeError, ValueError):
        k["state"] = state
    return fn(*a, **k)

def posting_plans(state, local_files=None, today=None, poster=None):
    """APPROVED post (schedule aaj ya pehle) ke liye posting.py chalao.
    Taala band = dry-run payload, network nahi (posting.py ka niyam).
    Taala khula + media bytes runner par nahi = blocked, post nahi.
    local_files: {post_id: path} is run mein bani file ke liye."""
    import posting
    import channel_manifest as _cm0
    local_files = local_files or {}
    _now = today  # datetime aaye toh samay bhi enforce hoga
    today = _cm0.ist_today(today)
    plans = []
    for post in (state.get("posts") or []):
        if not isinstance(post, dict) or post.get("status") != "APPROVED":
            continue
        channel = post.get("channel")
        sched = str(post.get("scheduleDate") or "").strip()
        if not sched:
            plans.append({"id": post.get("id"), "channel": channel,
                          "status": "blocked",
                          "error": "scheduleDate khaali — tareekh "
                                   "bina post band"})
            continue
        import datetime as _dtv
        try:
            _sched_d = _dtv.date.fromisoformat(sched[:10])
            if len(sched) > 10 and sched[10] not in "T ":
                raise ValueError
        except ValueError:
            plans.append({"id": post.get("id"), "channel": channel,
                          "status": "blocked",
                          "error": f"scheduleDate galat: {sched} — post band"})
            continue
        if _sched_d > today:
            continue
        if channel not in supabase_sync.CHANNEL_NAMES:
            continue
        import channel_manifest as _cm3
        _dest = _cm3.destinations(post)
        if not _dest["ok"]:
            plans.append({"id": post.get("id"), "channel": channel,
                          "status": "blocked", "error": _dest["wajah"]})
            continue
        plats = _dest["destinations"]
        _due = _cm3.schedule_due(post, now=_now)
        if not _due["due"]:
            plans.append({"id": post.get("id"), "channel": channel,
                          "status": "blocked" if _due["blocked"] else "scheduled",
                          "error": _due["wajah"]})
            continue
        # SHA approval: fingerprint missing/FNV = blocked (dry-run mein
        # bhi). Exact bytes ki jaanch taale khulne par delivery se
        # pehle hogi; taale band hon toh network bilkul nahi.
        _fp = str(post.get("approval_fingerprint") or "")
        if not _fp.startswith("sha256-"):
            plans.append({"id": post.get("id"), "channel": channel,
                          "status": "blocked",
                          "error": "SHA-256 approval fingerprint nahi "
                                   "(missing/FNV band) — dobara "
                                   "approval chahiye"})
            continue
        allowed, why = posting.posting_gate(today=today, state=state)
        path = local_files.get(post.get("id"))
        media_url = str(post.get("media_url") or "")
        _dl_tmp = None
        if allowed:
            _bytes = None
            try:
                if path and os.path.isfile(path):
                    _bytes = open(path, "rb").read()
                elif media_url.startswith("https://"):
                    _dl = (poster or {}).get("download") or _download_media
                    _dl_tmp = _dl(media_url)
                    _bytes = open(_dl_tmp, "rb").read()
            except Exception as e:  # noqa: BLE001
                _bytes = None
                plans.append({"id": post.get("id"), "channel": channel,
                              "status": "blocked",
                              "error": f"media bytes padhe nahi gaye "
                                       f"({e}) — post band"})
                continue
            _av = _cm3.approval_valid(post, _bytes)
            if not _av["ok"]:
                if _dl_tmp:
                    try: os.unlink(_dl_tmp)
                    except OSError: pass
                plans.append({"id": post.get("id"), "channel": channel,
                              "status": "blocked",
                              "error": _av["wajah"]})
                continue
            if _dl_tmp and not path:
                path = _dl_tmp  # wahi exact file aage jayegi
        entry = {"id": post.get("id"), "channel": channel,
                 "title": post.get("title") or "",
                 "posting_allowed": allowed, "gate_note": why}
        if allowed and not path and not media_url.startswith("https://"):
            entry.update(status="blocked",
                         error="taale khule hain par media file/URL "
                               "runner ke paas nahi — post nahi hua")
            plans.append(entry)
            continue
        # Duplicate rok: ledger/post mein pehle se posted/attempting
        # ho toh us platform par dobara publish bilkul nahi.
        if allowed:
            for _plat in plats:
                _prev = _already_posted(state, post, _plat)
                if _prev:
                    entry[_plat] = {
                        "status": "already-" + str(_prev.get("status")),
                        "posted_url": _prev.get("posted_url") or "",
                        "note": "duplicate rok — ledger mein pehle se hai"}
        if allowed:
            for _plat in plats:
                if _plat not in entry:
                    _led = {"post_id": post.get("id"), "platform": _plat,
                            "status": "attempting",
                            "attempted_at": datetime.datetime.now(
                                datetime.timezone.utc).isoformat()}
                    _ledger(state).append(_led)
        def _recheck(_plat):
            # Har delivery se pehle exact bytes dobara hash — badlav
            # ho toh us platform par network call zero.
            if not allowed:
                return True
            try:
                _b = open(path, "rb").read() if path and \
                    os.path.isfile(path) else None
            except OSError:
                _b = None
            _r = _cm3.approval_valid(post, _b)
            if not _r["ok"]:
                entry[_plat] = {"status": "blocked",
                                "error": "per-delivery approval "
                                         "fail: " + _r["wajah"]}
                return False
            return True
        yt_path, yt_tmp = path, _dl_tmp
        if allowed and "youtube" in plats and "youtube" not in entry \
                and not path and media_url.startswith("https://"):
            # Sirf URL hai: pehle local MP4 download, phir YT bytes.
            try:
                dl = (poster or {}).get("download") or _download_media
                yt_tmp = dl(media_url)
                yt_path = yt_tmp
                entry["youtube_download"] = {
                    "bytes": os.path.getsize(yt_path)}
            except Exception as e:  # noqa: BLE001
                entry["youtube"] = {"status": "blocked",
                                    "error": f"media download fail: {e}"}
        if "youtube" in entry or "youtube" not in plats:
            pass
        elif not _recheck("youtube"):
            pass
        else:
            yt = (poster or {}).get("yt") or posting.yt_upload
            entry["youtube"] = _call_poster(yt,
                channel, post.get("title") or "",
                post.get("description") or "",
                [t for t in str(post.get("caption") or "").split()
                 if t.startswith("#")],
                video_url=media_url or None, video_path=yt_path,
                privacy="private", today=today, state=state)
        caption = post.get("caption") or post.get("title") or ""
        ig_route = os.environ.get("IG_UPLOAD_ROUTE", "video_url").strip().lower()
        if "instagram" in entry or "instagram" not in plats:
            pass
        elif not _recheck("instagram"):
            pass
        elif allowed and ig_route == "resumable" and path:
            # Bytes seedha Meta ko — public host hi nahi (Facebook Login
            # app shart; fail ho toh wajah mein video_url raasta likha hai)
            ig = (poster or {}).get("ig_resumable") or \
                posting.ig_post_reel_resumable
            entry["instagram"] = _call_poster(ig,channel, path, caption, today=today, state=state)
        elif allowed and not media_url.startswith("https://") and path:
            # Temp host asal wiring (backend f): local file hai, public
            # URL nahi — Litterbox 72h temp link banao, phir IG usi se
            # uthayega. Sirf taale khule hon tab; dry-run mein upload
            # bilkul nahi (neeche wala else dry payload dega).
            host = (poster or {}).get("host")
            try:
                if host:
                    hosted = host(path)
                else:
                    from media_host import litterbox_upload
                    hosted = litterbox_upload(path, retention="72h")
                media_url = hosted["url"]
                entry["instagram_host"] = {
                    "route": hosted.get("route", "litterbox"),
                    "retention": hosted.get("retention", "72h"),
                    "note": "temp link — publish FINISHED ke baad kaam "
                            "khatm, link khud udega"}
            except Exception as e:  # noqa: BLE001
                entry["instagram"] = {
                    "status": "blocked",
                    "error": f"temp host (Litterbox) fail: {e} — IG post "
                             "nahi hua, YT par asar nahi"}
                media_url = ""
            if media_url:
                ig = (poster or {}).get("ig") or posting.ig_post_reel
                entry["instagram"] = _call_poster(ig,channel, media_url, caption,
                                        today=today, state=state)
        elif allowed and "instagram" in plats and \
                not media_url.startswith("https://") and not path:
            entry["instagram"] = {"status": "blocked",
                                  "error": "Instagram ko public https "
                                           "video_url ya local file "
                                           "(temp host ke liye) chahiye — "
                                           "dono nahi, post nahi hua"}
        elif "instagram" in plats:
            ig = (poster or {}).get("ig") or posting.ig_post_reel
            entry["instagram"] = _call_poster(ig,
                channel, media_url or "https://example.invalid/reel.mp4",
                caption, today=today, state=state)
        # Idempotency + result save (P0): ledger mein posted/attempting
        # ho toh dobara publish nahi; safal publish post mein save.
        if allowed:
            for platform in plats:
                res = entry.get(platform)
                if isinstance(res, dict) and not res.get("dry_run") \
                        and not res.get("error") \
                        and res.get("status") != "blocked":
                    _save_publish_result(state, post, platform, res)
                elif isinstance(res, dict) and (res.get("error")
                        or res.get("status") == "blocked"):
                    _led = _ledger_entry(state, post.get("id"), platform)
                    if _led and _led.get("status") == "attempting":
                        _led["status"] = "failed"
                        _led["error"] = str(res.get("error") or "")[:200]
            if yt_tmp:
                try:
                    os.unlink(yt_tmp)
                except OSError:
                    pass
        entry["status"] = ("dry-run" if not allowed else
                           "posted" if post.get("status") == "POSTED"
                           else "attempted")
        plans.append(entry)
    return plans
