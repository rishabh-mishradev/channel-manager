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
