#!/usr/bin/env python3
"""ACE-Step doosre HF Spaces — fallback client (official Space ke alawa).

14 Dec 2026 ko live jaancha (sirf /gradio_api/info, GPU quota nahi jala):
- Earthaioa/openvoicelabs   /generate_song  7 params, vocal_language hai
- Johnblick187/tk-ace-step  /compose       16 params, vocal_language+bpm,
                                            model 'turbo'/'xl-turbo'
- Yfc-daniel/Ace-Step-1.5-Demo /generate   10 params, vocal_language NAHI
                                            (Hindi ke liye kamzor)

Sach jo yaad rakhna hai: ZeroGPU quota Space-wise nahi, caller-wise hai
— anonymous ~2 min GPU/roz, free account ~5 min/roz, saare Spaces mila
kar. Doosra Space quota nahi badhata; fayda sirf itna hai ki (a) official
Space down/queue-bhara ho toh ye chal sakte hain, (b) inka API saada hai
(official ke 54-input wale nazuk raaste se kam toot-ta hai). Ye teesre
paksh ke Spaces hain — kabhi bhi band/badle ja sakte hain, isliye ye
fallback hai, mukhya raasta nahi. Lyrics in par bhejne se pehle ye samjho
ki gaana kisi aur ke Space par banta hai (apne shabd, koi private data
kabhi nahi).

Token: HF_TOKEN env se (GitHub Secret / app settings), code mein kabhi
nahi, print kabhi nahi. Bina token sirf ACE_ANONYMOUS=true par chalega.
"""
import json, os, urllib.error, urllib.request, uuid

SPACES = {
    "openvoicelabs": {
        "base": "https://earthaioa-openvoicelabs.hf.space",
        "endpoint": "/generate_song"},
    "tk-ace-step": {
        "base": "https://johnblick187-tk-ace-step.hf.space",
        "endpoint": "/compose"},
    "yfc-demo": {
        "base": "https://yfc-daniel-ace-step-1-5-demo.hf.space",
        "endpoint": "/generate"},
}
# Fallback kram (input-pipe jaanch 28 Dec): sabse poori recipe
# wala pehle. tk-ace-step hi ekmatra Space hai jo vocal_language
# + bpm + shift 3.0 + steps + seed + lm_temperature sab leta hai;
# openvoicelabs seed/bpm/shift leta hi nahi (server default par
# gaana banta tha, jeeta seed bhi record nahi hota tha) aur
# yfc-demo vocal_language bhi nahi leta — woh aakhir mein.
FALLBACK_ORDER = ["tk-ace-step", "openvoicelabs", "yfc-demo"]

# Har Space par kaunsi recipe-field server tak NAHI pahunchti —
# sach record ke liye, taaki degraded input chhupa na rahe.
RECIPE_GAPS = {
    "tk-ace-step": ["use_cot_caption"],
    "openvoicelabs": ["seed", "bpm", "shift", "steps",
                      "lm_temperature", "use_cot_caption"],
    "yfc-demo": ["vocal_language", "shift", "steps",
                 "lm_temperature", "use_cot_caption"],
}


def space_data(name, payload):
    """Har Space ke endpoint ke params usi kram mein (14 Dec jaanch).

    Input-pipe (28 Dec): payload pehle yahin parkho — galat
    language/shift/lambi caption-lyrics HF quota jalane se pehle
    ruke, server chup-chaap kaat kar mumbling na de. Jo field
    Space leta hi nahi woh RECIPE_GAPS mein sach likha hai.
    """
    if not isinstance(payload, dict):
        raise ValueError("payload dict hona chahiye")
    style, lyrics = payload.get("style"), payload.get("lyrics")
    if not isinstance(style, str) or not style.strip() \
            or not isinstance(lyrics, str) or not lyrics.strip():
        raise ValueError("style/lyrics non-empty string hone chahiye")
    if len(style) > 512:
        raise ValueError(
            f"caption {len(style)} akshar, documented seema 512")
    if len(lyrics) > 4096:
        raise ValueError(
            f"lyrics {len(lyrics)} akshar, documented seema 4096")
    lang = payload.get("vocal_language", "hi")
    if lang != "hi":
        raise ValueError(
            f"vocal_language 'hi' pakka hai, mila {lang!r}")
    _shift_all = payload.get("shift", 3.0)
    if isinstance(_shift_all, bool) or not isinstance(
            _shift_all, (int, float)) or float(_shift_all) != 3.0:
        raise ValueError("shift acestep-v15-turbo ke liye 3.0 pakka hai")
    dur, bpm = payload.get("duration", 60), payload.get("bpm", 84)
    for _v, _n, _lo, _hi in ((dur, "duration", 10, 300),
                             (bpm, "bpm", 40, 240)):
        if isinstance(_v, bool) or not isinstance(_v, int) \
                or not (_lo <= _v <= _hi):
            raise ValueError(f"{_n} {_lo}..{_hi} int hona chahiye")
    thinking = payload.get("thinking", True)
    if not isinstance(thinking, bool):
        raise ValueError("thinking bool hona chahiye")
    seed = payload.get("seed", -1)
    if isinstance(seed, bool) or not isinstance(seed, int) \
            or not (-1 <= seed <= 2147483647):
        raise ValueError("seed -1 ya 0..2147483647 int hona chahiye")
    if name == "openvoicelabs":
        # prompt, lyrics, audio_duration, vocal_language, instrumental,
        # thinking, audio_format
        return [style, lyrics, dur, lang, False, thinking, "mp3"]
    if name == "tk-ace-step":
        # caption, lyrics, instrumental, duration, bpm, keyscale,
        # timesignature, vocal_language, model, steps, shift, seed,
        # thinking, lm_temperature, lm_cfg_scale, lm_top_p
        # model 'turbo' (2B) — xl-turbo zyada GPU-quota khata hai
        # shift payload se (turbo pakka 3.0), lm_temperature 0.7
        # consistency ke liye — Kaggle recipe se ek sach.
        _shift = payload.get("shift", 3.0)
        if isinstance(_shift, bool) or not isinstance(
                _shift, (int, float)) or float(_shift) != 3.0:
            raise ValueError("shift acestep-v15-turbo ke liye 3.0 pakka hai")
        return [style, lyrics, False, dur, bpm, "", "4", lang, "turbo",
                8, float(_shift), seed, thinking, 0.7, 2.0, 0.9]
    if name == "yfc-demo":
        # caption, lyrics, instrumental, duration, batch_size, seed,
        # thinking, bpm, keyscale, timesignature (batch_size string hai)
        return [style, lyrics, False, dur, "1", seed, thinking, bpm,
                None, "4"]
    raise ValueError(f"anjaan Space: {name}")


def _headers(token):
    h = {"Content-Type": "application/json"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    return h


def _fn_index(base, endpoint, token, timeout=30):
    """Endpoint ka fn_index /config se; na mile toh None (call-API raasta)."""
    try:
        req = urllib.request.Request(base + "/config",
                                     headers=_headers(token))
        with urllib.request.urlopen(
                req, timeout=max(1.0, min(30.0, float(timeout)))) as r:
            cfg = json.loads(r.read())
        for i, dep in enumerate(cfg.get("dependencies", [])):
            if "/" + str(dep.get("api_name", "")) == endpoint:
                return i
    except Exception:
        pass  # C49:PARSE-GUARD
    return None


def call_space(name, payload, token=None, timeout=None, env=None,
               deadline=None):
    """Ek Space ko queue raaste se bulao; audio dicts ki list lautao.
    Fail par RuntimeError exact wajah ke saath (quota/error chhupata nahi).

    Guarantee3-route: timeout/deadline KUL budget hai —
    fn-index (30s) + join (60s) + stream pehle budget se bahar
    the, isliye per-Space 180s ka reserve asal mein 270s+ ja
    sakta tha aur download ke 180s alag. Ab har hissa bache
    samay se bandha hai."""
    import time as _time
    if deadline is None:
        _budget = timeout or float(
            (env if env is not None else os.environ).get(
                "ACE_TIMEOUT") or 900)
        deadline = _time.monotonic() + float(_budget)
    else:
        _budget = max(0.0, deadline - _time.monotonic())

    def _remaining():
        return deadline - _time.monotonic()

    base, endpoint = SPACES[name]["base"], SPACES[name]["endpoint"]
    data = space_data(name, payload)
    fn = _fn_index(base, endpoint, token, timeout=_remaining())
    session = uuid.uuid4().hex
    if fn is not None:
        url = base + "/gradio_api/queue/join"
        body = {"data": data, "fn_index": fn, "session_hash": session}
    else:
        url = base + "/gradio_api/call" + endpoint
        body = {"data": data}
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers=_headers(token))
    if _remaining() <= 0:
        raise RuntimeError(
            f"{name}: HF kul budget {_budget:.0f}s fn-index mein "
            "khatm — join nahi hua")
    try:
        with urllib.request.urlopen(
                req, timeout=max(1.0, min(60.0, _remaining()))) as r:
            join_status = r.getcode()
            join_raw = r.read()
            print(f"[ace-fallback] {name}: join HTTP {join_status}",
                  flush=True)
            event_id = json.loads(join_raw).get("event_id")
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")[:500]
        if token:
            raw = raw.replace(token, "[REDACTED]")
        print(f"[ace-fallback] {name}: join HTTP {e.code} "
              f"wajah={raw}", flush=True)
        raise RuntimeError(f"{name} join HTTP {e.code}: {raw}")
    if fn is not None:
        data_url = base + f"/gradio_api/queue/data?session_hash={session}"
    else:
        data_url = base + f"/gradio_api/call{endpoint}/{event_id}"
    req = urllib.request.Request(data_url, headers=_headers(token))
    seen = []
    # 4th trial B4: socket timeout inactivity ka hai, heartbeat
    # aata rahe toh loop kabhi khatm nahi hota tha. Wall-clock
    # deadline pakka — ab kul budget wali deadline hi hai.
    if _remaining() <= 0:
        raise RuntimeError(
            f"{name}: HF kul budget {_budget:.0f}s join mein "
            "khatm — stream nahi khula")
    try:
        with urllib.request.urlopen(
                req, timeout=max(1.0, _remaining())) as r:
            for raw in r:
                if _time.monotonic() > deadline:
                    raise RuntimeError(
                        f"{name}: HF stream deadline "
                        f"{_budget:.0f}s paar "
                        f"| queue: {' ; '.join(seen[-3:])[:400]}")
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                try:
                    msg = json.loads(line[5:])
                except ValueError:
                    continue
                if isinstance(msg, list):  # call-API seedha result deta hai
                    return msg
                kind = msg.get("msg")
                if kind in ("estimation", "process_starts", "progress",
                            "log", "heartbeat"):
                    seen.append(json.dumps(msg)[:200])
                elif kind == "process_completed":
                    out = msg.get("output") or {}
                    if out.get("error"):
                        raise RuntimeError(
                            f"{name} Space error: {str(out['error'])[:800]}"
                            f" | queue: {' ; '.join(seen[-3:])[:400]}")
                    return out.get("data") or []
                elif kind == "close_stream":
                    break
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")[:500]
        if token:
            raw = raw.replace(token, "[REDACTED]")
        print(f"[ace-fallback] {name}: data HTTP {e.code} "
              f"wajah={raw}", flush=True)
        raise RuntimeError(f"{name} data HTTP {e.code}: {raw}")
    raise RuntimeError(f"{name}: stream bina result band | "
                       f"{' ; '.join(seen[-3:])[:400]}")



def _is_audio(data):
    """reel_factory.is_audio_bytes ka mirror (ye file alag folder mein
    hai, import ka jhanjhat nahi): magic + >=10KB, error page nahi."""
    if not data or len(data) < 10000:
        return False
    return (data[:3] == b"ID3" or data[:2] in (b"\xff\xfb", b"\xff\xf3",
            b"\xff\xf2") or (data[:4] == b"RIFF" and data[8:12] == b"WAVE")
            or data[:4] == b"OggS" or data[:4] == b"fLaC")


_DOWNLOAD_HOSTS = ("hf.space", "huggingface.co")
_DOWNLOAD_MAX_BYTES = 100 * 1024 * 1024


def _download_audio(url, token, opener=None, timeout=180):
    """C18: sirf HF host se download, token sirf wahi jayega,
    size cap stream mein — bahar host par token kabhi nahi."""
    import urllib.parse
    parsed = urllib.parse.urlparse(str(url or ""))
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not any(
            host == h or host.endswith("." + h)
            for h in _DOWNLOAD_HOSTS):
        raise RuntimeError(
            f"download host allowlist mein nahi: {host or '?'}")
    req = urllib.request.Request(url, headers=_headers(token))
    open_fn = opener or urllib.request.urlopen
    with open_fn(req, timeout=max(1.0, min(180.0, float(timeout)))) as r:
        chunks, total = [], 0
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            total += len(chunk)
            if total > _DOWNLOAD_MAX_BYTES:
                raise RuntimeError("download size cap paar")
            chunks.append(chunk)
    return b"".join(chunks)


def submit_with_fallback(payload, out_dir, order=None, env=None):
    """Kram se Spaces try karo; pehla audio-ready jeeta. Har fail ki wajah
    job file mein. ACE_ENABLED=true + (HF_TOKEN ya ACE_ANONYMOUS=true)
    bina dry-run — network bilkul nahi, quota bilkul nahi jalta."""
    env = env if env is not None else os.environ
    os.makedirs(out_dir, exist_ok=True)
    job = {"route": "hf-spaces-fallback", "payload": payload,
           "status": "dry-run", "attempts": []}
    token = env.get("HF_TOKEN")
    anonymous = str(env.get("ACE_ANONYMOUS") or "").strip().lower() == "true"
    # Per-Space timeout alag bandh sakte hain (nightly budget): bina
    # iske har Space ACE_TIMEOUT tak rukta tha — 3 Space x 1200s =
    # step timeout se kahin zyada, beech mein kill, wajah masked.
    # Env na ho toh purana vyavhaar (call_space ACE_TIMEOUT lega).
    fb_timeout = None
    raw_fb = env.get("ACE_FALLBACK_TIMEOUT")
    if raw_fb is not None and str(raw_fb).strip() != "":
        try:
            fb_timeout = float(raw_fb)
            if not (fb_timeout > 0) or fb_timeout != fb_timeout:
                raise ValueError
        except (TypeError, ValueError):
            print("[ace-fallback] ACE_FALLBACK_TIMEOUT galat hai "
                  f"({str(raw_fb)[:40]!r}) — ACE_TIMEOUT lagega",
                  flush=True)
            fb_timeout = None
    if env.get("ACE_ENABLED") == "true" and (token or anonymous):
        job["auth"] = "hf-token" if token else "anonymous"
        for name in (order or FALLBACK_ORDER):
            print(f"[ace-fallback] {name}: try shuru"
                  + (f" (timeout {fb_timeout:.0f}s)" if fb_timeout else ""),
                  flush=True)
            try:
                # Guarantee3-route: per-Space kul budget —
                # call_space ke andar fn-index/join/stream aur
                # yahan download, sab ek hi ghadi se.
                import time as _time_fb
                _space_start = _time_fb.monotonic()
                returns = call_space(name, payload, token,
                                     timeout=fb_timeout, env=env)
                audio = next((a for a in returns
                              if isinstance(a, dict)
                              and (a.get("url") or a.get("path"))), None)
                if not audio:
                    raise RuntimeError("complete hua par audio khaali")
                base = SPACES[name]["base"]
                url = audio.get("url") or (base + "/gradio_api/file="
                                           + audio["path"])
                if url.startswith("/"):
                    url = base + url
                ext = os.path.splitext(
                    (audio.get("orig_name") or audio.get("path")
                     or "x.mp3").split("?")[0])[1] or ".mp3"
                dest = os.path.join(out_dir, f"ace-song-{name}{ext}")
                if fb_timeout:
                    _left = fb_timeout - (
                        _time_fb.monotonic() - _space_start)
                    if _left <= 0:
                        raise RuntimeError(
                            f"{name}: HF kul budget "
                            f"{fb_timeout:.0f}s generation mein "
                            "khatm — download nahi hua")
                    data = _download_audio(url, token,
                                           timeout=_left)
                else:
                    data = _download_audio(url, token)
                if not _is_audio(data):
                    raise RuntimeError(
                        f"download asal audio nahi ({len(data)} bytes)")
                with open(dest, "wb") as f:
                    f.write(data)
                job["attempts"].append(
                    {"space": name, "status": "ok",
                     "recipe_gaps": RECIPE_GAPS.get(name, [])})
                job.update(status="audio-ready", space=name,
                           audio_file=dest,
                           audio_bytes=os.path.getsize(dest))
                break
            except Exception as e:
                wajah = f"{type(e).__name__}: {e}"[:900]
                if token:
                    wajah = wajah.replace(str(token), "[REDACTED]")
                print(f"[ace-fallback] {name}: fail — {wajah[:400]}",
                      flush=True)
                job["attempts"].append(
                    {"space": name, "status": "error",
                     "error": wajah})
                # Quota khatm ho toh baaki Spaces bhi wahi quota hai —
                # aur try karke waqt/quota mat jalao. Guarantee2-A:
                # akela "exceeded" (duration/size exceeded) quota
                # nahi hai — us par baaki Space ruk jate the, jabki
                # dusra Space wahi gaana bana sakta tha.
                _el = str(e).lower()
                if ("quota" in _el or "rate limit" in _el
                        or "zerogpu" in _el
                        or "too many requests" in _el):
                    break
        else:
            job["status"] = "error"
        if job["status"] == "dry-run":
            job["status"] = "error"
    with open(os.path.join(out_dir, "ace-spaces-job.json"), "w",
              encoding="utf-8") as f:
        json.dump(job, f, ensure_ascii=False, indent=2)
    return job


if __name__ == "__main__":
    import sys
    payload = {"style": os.environ.get("ACE_STYLE", "Hindi romantic ballad"),
               "lyrics": os.environ.get("ACE_LYRICS", "[Verse]\ntest"),
               "vocal_language": "hi", "bpm": 84, "duration": 60,
               "thinking": True}
    out = sys.argv[1] if len(sys.argv) > 1 else "ace_spaces_out"
    print(json.dumps(submit_with_fallback(payload, out),
                     ensure_ascii=False, indent=2))
