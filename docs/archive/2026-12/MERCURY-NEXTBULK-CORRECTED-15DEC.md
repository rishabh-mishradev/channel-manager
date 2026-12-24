Neeche sudhre hua draft **sirf affected sections** mein de raha hoon. Jo code maine chhua nahi, woh bilkul waise hi hai.

---

## 1. `pipeline/comment_dm_engine.py` — `send_reply`

File: `pipeline/comment_dm_engine.py`  
Asal `send_reply` ke andar dedup check aur catch block.

```python
def send_reply(reply, state=None, opener=None, today=None, persist=None):
    """Approval + ledger dedupe + posting taale. Bina APPROVED bhejna nahi;
    ledger mein sent/attempting/outcome_unknown ho toh dobara nahi (duplicate rok)."""
    import datetime, posting
    state = state if isinstance(state, dict) else {}
    dedup = reply.get("dedup_key") or hashlib.sha256(
        f"{reply.get('channel')}:{reply.get('comment_id') or reply.get('id')}".encode()).hexdigest()[:16]
    reply["dedup_key"] = dedup
    if reply.get("status") != "APPROVED" and not reply.get("approved_at"):
        return {"status": "blocked", "error": "approval nahi — Rishabh ki haan pehle"}
    if reply.get("action") == "flag_hide" or not reply.get("draft"):
        return {"status": "blocked", "error": "flag/draft-khaali par bhejna nahi"}
    led = _reply_ledger(state)
    prev = next((x for x in led if x.get("dedup_key") == dedup), None)
    if prev and prev.get("status") in ("sent", "attempting", "outcome_unknown"):
        return {"status": "already-" + prev["status"], "dedup_key": dedup,
                "note": "duplicate rok — ledger mein pehle se hai"}
    _pb = posting._pending_block(
        reply.get("channel"),
        "youtube" if reply.get("platform") == "youtube" else "instagram")
    if _pb:
        return {"status": "blocked", "error": _pb["error"],
                "dedup_key": dedup}
    allowed, why = posting.posting_gate(today=today, state=state)
    if not allowed:
        return {"status": "dry-run", "dry_run": True, "dedup_key": dedup, "note": why}
    entry = prev or {"dedup_key": dedup, "comment_id": reply.get("comment_id") or reply.get("id"),
                     "channel": reply.get("channel"), "platform": reply.get("platform", "instagram")}
    if prev is None: led.append(entry)
    entry.update(status="attempting",
                 attempted_at=datetime.datetime.now(datetime.timezone.utc).isoformat())

    # Pre-network durable ledger: caller ko yahan state upsert karna hoga.
    # Caller example:
    #   send_reply(reply, state=state,
    #              persist=lambda st: supabase_sync.upsert_app_state(st))
    if persist is not None:
        try:
            persist(state)
        except Exception as pe:
            entry.update(status="failed", error="ledger persist fail: " + str(pe)[:300])
            reply["reply_error"] = entry["error"]
            return {"status": "failed", "error": entry["error"], "dedup_key": dedup}

    call = opener or posting._request
    try:
        if reply.get("platform") == "youtube":
            tok = posting.yt_access_token(reply["channel"], opener=opener)
            if "error" in tok: raise RuntimeError(tok["error"])
            d = call("https://www.googleapis.com/youtube/v3/comments?part=snippet",
                     data=None, headers={"Authorization": f"Bearer {tok['access_token']}",
                                         "Content-Type": "application/json"},
                     method="POST") if False else None
            # _request form-encoded hai; YT JSON ke liye seedha urllib
            import urllib.request as _u
            req = _u.Request("https://www.googleapis.com/youtube/v3/comments?part=snippet",
                data=json.dumps({"snippet": {"parentId": entry["comment_id"],
                    "textOriginal": reply["draft"]}}).encode(),
                headers={"Authorization": f"Bearer {tok['access_token']}",
                         "Content-Type": "application/json"}, method="POST")
            with _u.urlopen(req, timeout=60) as r: d = json.loads(r.read() or b"{}")
            rid = d.get("id", "")
        else:
            token = os.environ.get(f"IG_TOKEN_{str(reply.get('channel','')).upper()}")
            if not token: raise RuntimeError("IG token nahi — GitHub Secrets jaancho")
            if reply.get("action") == "private_reply":
                uid = posting.IG_USER_ID[reply["channel"]]
                d = call(f"{posting.GRAPH}/{uid}/messages", data={
                    "recipient": json.dumps({"comment_id": entry["comment_id"]}),
                    "message": json.dumps({"text": reply["draft"]}),
                    "access_token": token})
            else:
                d = call(f"{posting.GRAPH}/{entry['comment_id']}/replies",
                         data={"message": reply["draft"], "access_token": token})
            if isinstance(d, dict) and d.get("error"): raise RuntimeError(str(d["error"])[:300])
            rid = (d or {}).get("id", "")
    except Exception as e:
        # Timeout/connection ambiguity = outcome_unknown (request ho sakta hai
        # ja chuka ho). Pakki failure (4xx, token error, API error dict) = failed.
        ambiguous = False
        import urllib.error as _uer
        if isinstance(e, (TimeoutError, ConnectionError)):
            ambiguous = True
        elif isinstance(e, _uer.URLError) and not isinstance(e, _uer.HTTPError):
            ambiguous = True
        elif isinstance(e, _uer.HTTPError) and e.code >= 500:
            ambiguous = True

        if ambiguous:
            entry.update(status="outcome_unknown", error=str(e)[:300],
                         unknown_at=datetime.datetime.now(datetime.timezone.utc).isoformat())
            reply["reply_error"] = str(e)[:300]
            return {"status": "outcome_unknown", "error": str(e)[:300],
                    "dedup_key": dedup}

        entry.update(status="failed", error=str(e)[:300])
        reply["reply_error"] = str(e)[:300]
        return {"status": "failed", "error": str(e)[:300], "dedup_key": dedup}
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    entry.update(status="sent", sent_at=now, reply_id=str(rid))
    reply.update(status="SENT", sent_at=now, reply_id=str(rid))
    return {"status": "sent", "sent_at": now, "reply_id": str(rid), "dedup_key": dedup}
```

**Note on persistence:**  
`state` Supabase `app_state` mein upsert hota hai. `send_reply` mein network se pehle `attempting` entry durable karni hai, toh caller ko `persist` callback dena hoga:

```python
send_reply(reply, state=state,
           persist=lambda st: supabase_sync.upsert_app_state(st))
```

`persist` fail ho toh network call **nahi** hogi, kyunki ledger durable nahi hua.

---

## 2. `pipeline/generation_jobs.py` — `_run_image` song-video section

File: `pipeline/generation_jobs.py`  
Line ~449 / ~463 ke aas-paas.

Asal:

```python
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
```

Sudhra hua:

```python
        # Long video: saari lines. Teaser: pehli 6.
        # Job ke apne lines nahi hain par gaana chal gaya (ACE_LYRICS
        # env fallback) toh wahi env lines le lo.
        long_lines = _lines(item, limit=None)
        if not long_lines:
            import reel_factory as rf
            long_lines = rf.current_lyrics(env=env)
        teaser_lines = long_lines[:6]

        # Gaana = DO alag MP4 (Gate 6): full 16:9 YouTube +
        # teaser 9:16 <=30s Instagram, dono ffprobe jaanch ke saath.
        # Ek 9:16 poora-gaana render purana raasta tha — woh na
        # teaser tha na long, isliye band.
        import song_video
        job["lines"] = long_lines
        job["teaser_lines"] = teaser_lines
        meta = song_video.render_song_outputs(
            job, long_lines, out_dir, audio_path)
```

Isse `_run_song` ka `6-40` gate nahi toota. `_run_song` apne `_lines(item, limit=40)` se chalega. Video ab long ke liye saari lines le raha hai, teaser ke