"""#30 Comment/DM engine — draft pehle, Rishabh ki haan, phir official API.

Niyam:
- Auto-DM sirf comment ke jawab mein private reply (growth_pack guard)
- Lead/price wale jawab mein nakli rate nahi — Rishabh ke hisaab se
- Gaali/spam par auto-jawab nahi, hide/report ke liye flag
- Ek comment ka ek hi jawab (dedup), raftaar seema (spam na lage)
- Token na ho toh draft queue banti hai, bhejna API connect ke baad
"""
import hashlib, os, re, urllib.parse, urllib.request, json
from brand_bible import channel_brand
from growth_pack import private_reply_payload

SPAM_WORDS = ("crypto", "free followers", "earn money", "whatsapp me", "dm me for")
ABUSE_WORDS = ("gali", "bakwas channel", "fraud", "scam")  # bada list baad mein, flag hi hoga
QUESTION_HINTS = ("?", "kaise", "kya", "kab", "kitna", "price", "rate", "charge")

def classify(text, channel):
    t = (text or "").lower()
    keyword = (channel_brand(channel).get("comment_keyword") or "").lower()
    if keyword and re.search(rf"\b{re.escape(keyword)}\b", t):
        return "keyword_lead"
    if any(w in t for w in SPAM_WORDS):
        return "spam"
    if any(w in t for w in ABUSE_WORDS):
        return "abuse_flag"
    if any(w in t for w in QUESTION_HINTS):
        return "question"
    if any(w in t for w in ("nice", "badhiya", "super", "mast", "dil", "❤", "🔥", "👏")):
        return "praise"
    return "general"

DRAFTS = {
    "snap": {"praise": "Dil se shukriya bhai ❤ roz nayi reel aayegi, saath bane raho",
             "question": "Achha sawaal hai — is par alag reel banaunga, follow karke rakho",
             "general": "Shukriya comment ke liye ❤ agla video kis topic par chahiye?"},
    "ramtech": {"keyword_lead": "Dhanyavaad! Demo ki jaankari main aapko yahi comment ke jawab mein bhej raha hoon.",
                "praise": "Dhanyavaad! Aapke business ke liye bhi aisa system ban sakta hai — DEMO comment karo",
                "question": "Achha sawaal hai. Sahi jawab ke liye aapka business type batao, main yahi samjha dunga — rate ka pakka hisaab Rishabh se confirm karke dunga, andaza nahi.",
                "general": "Dhanyavaad! Demo dekhna ho toh DEMO comment karo"},
    "editing": {"keyword_lead": "Dhanyavaad! Editing ki jaankari main aapko yahi comment ke jawab mein bhej raha hoon.",
                "praise": "Dhanyavaad! Aisi editing apne video ke liye chahiye toh EDIT comment karo",
                "question": "Achha sawaal hai — settings agle video mein khol kar dikhaunga. Apna video type batao?",
                "general": "Dhanyavaad! Before/after aur dekhna ho toh EDIT comment karo"},
}

def draft_reply(comment, channel):
    """comment: {id,text,author}. -> draft + action + approval zaroorat."""
    kind = classify(comment.get("text", ""), channel)
    cid = comment.get("id", "")
    dedup_key = hashlib.sha256(f"{channel}:{cid}".encode()).hexdigest()[:16]
    if kind in ("spam", "abuse_flag"):
        return {"comment_id": cid, "kind": kind, "action": "flag_hide",
                "draft": None, "needs_approval": True, "dedup_key": dedup_key,
                "note": "auto-jawab nahi — Rishabh dekhe, hide/report faisla uska"}
    draft = DRAFTS[channel].get(kind) or DRAFTS[channel]["general"]
    action = "private_reply" if kind == "keyword_lead" else "public_reply"
    return {"comment_id": cid, "kind": kind, "action": action, "draft": draft,
            "needs_approval": kind in ("keyword_lead", "question"),
            "dedup_key": dedup_key,
            "note": ("DM sirf is comment ke jawab mein jayega" if action == "private_reply"
                     else "public comment jawab")}

def build_queue(comments, channel, already_replied=None):
    """Dedup + queue. already_replied: dedup_key ka set/list."""
    done = set(already_replied or [])
    queue, skipped = [], 0
    for c in comments:
        d = draft_reply(c, channel)
        if d["dedup_key"] in done:
            skipped += 1
            continue
        done.add(d["dedup_key"])
        queue.append(d)
    return {"channel": channel, "queue": queue, "skipped_duplicates": skipped,
            "rate_rule": "jawab ke beech kam se kam 60s, ghante mein 20 se zyada nahi"}

def send_payload(draft, ig_user_id=None, video_id=None):
    """Official API payload. Bhejna approval ke baad hi (guardrails)."""
    if draft["action"] == "private_reply":
        if not ig_user_id:
            raise ValueError("IG_USER_ID chahiye private reply ke liye")
        return private_reply_payload(ig_user_id, draft["comment_id"], draft["draft"])
    if draft["action"] == "public_reply":
        return {"method": "POST",
                "url": f"https://graph.facebook.com/v21.0/{draft['comment_id']}/replies",
                "params": {"message": draft["draft"]},
                "youtube_alt": {"method": "POST",
                                "url": "https://www.googleapis.com/youtube/v3/comments?part=snippet",
                                "json": {"snippet": {"parentId": draft["comment_id"],
                                                     "textOriginal": draft["draft"]}}}}
    raise ValueError("flag wale comment par bhejna nahi hai")

def fetch_ig_comments(media_id, opener=None):
    token = os.environ.get("IG_ACCESS_TOKEN")
    if not token:
        return {"error": "IG_ACCESS_TOKEN nahi — draft system taiyaar, fetch token ke baad (#11)"}
    q = urllib.parse.urlencode({"fields": "id,text,username,timestamp",
                                "access_token": token})
    url = f"https://graph.facebook.com/v21.0/{media_id}/comments?{q}"
    if opener:
        return opener(url)
    with urllib.request.urlopen(url, timeout=60) as r:
        return json.loads(r.read())


CHANNEL_ENV = {"snap": "SNAP", "ramtech": "RAMTECH", "editing": "EDITING"}

def _graph_get(path, token, params=None):
    q = urllib.parse.urlencode({**(params or {}), "access_token": token})
    with urllib.request.urlopen(f"https://graph.facebook.com/v21.0/{path}?{q}", timeout=60) as r:
        return json.loads(r.read())

def fetch_recent_comments(channel, media_limit=5, opener=None):
    """Official Graph API se apne hi account ke taaza comment.
    Token IG_TOKEN_<CHANNEL> (GitHub Secret), user id IG_USER_ID_<CHANNEL>
    ya token se /me. Dusron ka scrape kabhi nahi. Token na ho toh saaf error."""
    suffix = CHANNEL_ENV[channel]
    token = os.environ.get(f"IG_TOKEN_{suffix}") or os.environ.get("IG_ACCESS_TOKEN")
    if not token:
        return {"channel": channel, "comments": [],
                "error": f"IG_TOKEN_{suffix} env mein nahi — draft system taiyaar, fetch token ke baad"}
    try:
        uid = os.environ.get(f"IG_USER_ID_{suffix}") or os.environ.get("IG_USER_ID")
        if not uid:
            uid = _graph_get("me", token, {"fields": "id"}).get("id")
        media = _graph_get(f"{uid}/media", token,
                           {"fields": "id,timestamp", "limit": media_limit}).get("data", [])
        comments = []
        for m in media:
            for c in _graph_get(f"{m['id']}/comments", token,
                                {"fields": "id,text,username,timestamp", "limit": 20}).get("data", []):
                comments.append({"id": c.get("id", ""), "text": c.get("text", ""),
                                 "author": c.get("username", ""), "media_id": m["id"]})
        return {"channel": channel, "comments": comments}
    except Exception as e:
        return {"channel": channel, "comments": [], "error": f"{type(e).__name__}: {e}"[:300]}

def ai_draft_reply(comment, channel):
    """AI draft pehle (Groq->Gemini->NVIDIA), template sirf backup.
    Spam/abuse par AI bhi nahi — flag hi hoga. Bhejna haan ke baad."""
    base = draft_reply(comment, channel)
    if base["action"] == "flag_hide":
        base["draft_source"] = "flag (AI nahi chalaya)"
        return base
    try:
        from dynamic_prompt_engine import _llm
        src, text = _llm(
            f"Channel: {channel}. Comment: {comment.get('text','')!r}. "
            "Ek chhota Hinglish jawab do (1-2 line), nakli rate/number bilkul nahi, "
            "spam jaisa nahi. Sirf jawab likho, kuch aur nahi.")
        text = text.strip().strip('"')[:400]
        if text:
            base["draft"] = text
            base["draft_source"] = f"ai:{src}"
            return base
        raise RuntimeError("AI jawab khaali")
    except Exception as e:
        base["draft_source"] = f"template-backup (AI fail: {e})"[:200]
        return base

def nightly_reply_drafts(channels=("snap", "ramtech", "editing")):
    """Nightly pack ke liye: asal comment -> AI draft queue + haalat."""
    drafts, status = [], {}
    for ch in channels:
        got = fetch_recent_comments(ch)
        if got.get("error"):
            status[ch] = got["error"]
            continue
        status[ch] = f"{len(got['comments'])} comment mile"
        seen = set()
        for c in got["comments"]:
            d = ai_draft_reply(c, ch)
            if d["dedup_key"] in seen:
                continue
            seen.add(d["dedup_key"])
            drafts.append({"id": c["id"], "comment_id": c["id"],
                           "text": c["text"], "author": c.get("author", ""),
                           "channel": ch, "platform": "instagram",
                           "media_id": c.get("media_id", ""),
                           "draft": d["draft"], "kind": d["kind"],
                           "action": d["action"],
                           # Bhejna hamesha Rishabh ki haan ke baad
                           "needs_approval": True, "status": "PENDING",
                           "dedup_key": d["dedup_key"],
                           "draft_source": d["draft_source"]})
    return drafts, status


def _reply_ledger(state):
    led = state.get("replyLedger")
    if not isinstance(led, list):
        led = state.get("reply_ledger") if isinstance(state.get("reply_ledger"), list) else []
        state["replyLedger"] = led
    return led

def send_reply(reply, state=None, opener=None, today=None):
    """Approval + ledger dedupe + posting taale. Bina APPROVED bhejna nahi;
    ledger mein sent/attempting ho toh dobara nahi (duplicate rok)."""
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
    if prev and prev.get("status") in ("sent", "attempting"):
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
        entry.update(status="failed", error=str(e)[:300])
        reply["reply_error"] = str(e)[:300]
        return {"status": "failed", "error": str(e)[:300], "dedup_key": dedup}
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    entry.update(status="sent", sent_at=now, reply_id=str(rid))
    reply.update(status="SENT", sent_at=now, reply_id=str(rid))
    return {"status": "sent", "sent_at": now, "reply_id": str(rid), "dedup_key": dedup}

def process_approved_replies(state, opener=None, today=None):
    out = []
    for r in state.get("replies") or []:
        if isinstance(r, dict) and (r.get("status") == "APPROVED" or r.get("approved_at")) \
                and r.get("status") != "SENT":
            out.append({"id": r.get("id"), **send_reply(r, state=state, opener=opener, today=today)})
    return out
