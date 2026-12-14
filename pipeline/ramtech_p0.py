"""RamTech P0 (14 Dec ChatGPT audit amal):
- 72 ghante wala daava BAND (samay ka jhootha vaada nahi)
- Mockup = sirf CONCEPT, HOLD — asal screenshot/demo bina READY nahi
- Privacy masking gate: phone/email/UPI/password/GSTIN dikhe toh rok
- RamTech last-60 ledger (topic/hook/demo/CTA alag)
- Weekly 6 seed (alag topic, concept HOLD jab tak asal demo na mile)
- Approval fingerprint: approve ke baad badlav = approval bekaar
"""
import hashlib, re

COOLDOWN = 60
CLAIM_72 = re.compile(r"72\s*(ghante|hours?|hrs?|hour)", re.I)
_PII = [
    ("phone", re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)")),
    ("email", re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")),
    ("upi", re.compile(r"[\w.-]+@(?:upi|ok\w+|paytm|ybl|ibl|axl)\b", re.I)),
    ("gstin", re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z]\d[A-Z\d]{2}\b")),
    ("secret", re.compile(r"(password|passwd|api[_-]?key|token|otp)\s*[:=]\s*\S+", re.I)),
]
WEEKLY_TOPICS = [
    ("cafe-qr", "Cafe QR ordering demo", "Comment DEMO"),
    ("billing", "Billing/POS parchi se system tak", "Comment BILLING"),
    ("website", "Chhote business ki website demo", "Comment WEBSITE"),
    ("crm", "Customer follow-up CRM demo", "Comment CRM"),
    ("clinic", "Clinic/lab appointment demo", "Comment CLINIC"),
    ("guesthouse", "Guest house booking demo", "Comment BOOKING"),
]

def _sig(*p):
    return hashlib.sha256("|".join(str(x) for x in p).encode()).hexdigest()[:16]

def strip_72_claim(text):
    """72h daava hata kar imaandaar line."""
    t = CLAIM_72.sub("jaldi", str(text or ""))
    return t.replace("jaldi mein site live", "site live, demo dekho") \
            .replace("jaldi mein live", "live demo dekho")

def privacy_scan(text):
    hits = [name for name, rx in _PII if rx.search(str(text or ""))]
    return {"ok": not hits, "hits": hits}

def mask_text(text):
    t = str(text or "")
    for _n, rx in _PII:
        t = rx.sub("•••masked•••", t)
    return t

def gate(item):
    """RamTech job chalega ya HOLD. Wapas {ok, status, wajah}."""
    if (item.get("channel") or "") != "ramtech":
        return {"ok": True}
    blob = " ".join(str(item.get(k) or "") for k in
                    ("title", "script", "caption", "description", "topic"))
    if CLAIM_72.search(blob):
        return {"ok": False, "status": "blocked",
                "wajah": "72 ghante ka daava band hai — line badlo"}
    scan = privacy_scan(blob)
    if not scan["ok"] and not item.get("privacy_masked"):
        return {"ok": False, "status": "blocked",
                "wajah": "privacy masking gate: " + ",".join(scan["hits"])
                         + " dikh raha hai — mask karke privacy_masked=true karo"}
    real = bool(item.get("real_demo") or item.get("screenshot")
                or item.get("screen_record")
                or str(item.get("visual_source") or "").lower()
                in ("real", "screenshot", "screen_record", "live_demo"))
    if not real:
        return {"ok": False, "status": "hold",
                "wajah": "mockup sirf CONCEPT hai — HOLD, asal "
                         "screenshot/screen-record mile tabhi READY"}
    return {"ok": True}

def _ledger(state):
    """Ek hi ledger: noveltyLedger (channel=ramtech). Purana
    ramtechLedger yahin mil jata hai, alag ledger nahi rehta."""
    led = state.get("noveltyLedger")
    if not isinstance(led, list):
        led = []
        state["noveltyLedger"] = led
    for e in state.pop("ramtechLedger", []) or []:
        if isinstance(e, dict) and e not in led:
            led.append({"channel": "ramtech", **e})
    return [e for e in led if isinstance(e, dict)
            and e.get("channel") == "ramtech"][-COOLDOWN:]

def ledger_check(state, topic="", hook="", demo="", cta=""):
    led = _ledger(state)
    cand = {"topic_sig": _sig(topic), "hook_sig": _sig(hook),
            "demo_sig": _sig(demo), "cta_sig": _sig(cta)}
    filled = [k for k, v in (("topic_sig", topic), ("hook_sig", hook),
              ("demo_sig", demo), ("cta_sig", cta)) if v]
    for e in led:
        if any(e.get(k) == cand[k] for k in filled):
            return {"ok": False, "wajah": "RamTech last-60 repeat", "sig": cand}
    return {"ok": True, "sig": cand}

def ledger_record(state, topic="", hook="", demo="", cta="", job_id=""):
    r = ledger_check(state, topic, hook, demo, cta)
    led = state["noveltyLedger"]
    if not any(e.get("job_id") == job_id and job_id for e in led
               if isinstance(e, dict)):
        led.append({"channel": "ramtech", "job_id": job_id, **r["sig"]})
    del led[:-2000]
    return r

def weekly_seed(state, today=None):
    """Hafte ke 6 RamTech concept seed — duplicate nahi, sab HOLD
    (concept) jab tak asal demo na jude. Wapas seeded id list."""
    import datetime
    today = today or datetime.date.today()
    iso = today.isocalendar()
    prefix = f"ramtech-{iso[0]}w{iso[1]:02d}-"
    have = {p.get("id") for p in state.get("posts") or []
            if isinstance(p, dict)}
    seeded = []
    for i, (slug, topic, cta) in enumerate(WEEKLY_TOPICS, 1):
        jid = f"{prefix}{i}-{slug}"
        if jid in have:
            continue
        chk = ledger_check(state, topic=topic, cta=cta)
        state.setdefault("posts", []).append({
            "id": jid, "channel": "ramtech",
            "platform": "PENDING_OWNER_DECISION", "destinations": [],
            "title": topic, "topic": topic, "cta": cta, "script": "",
            "description": "", "caption": "", "rights": "green",
            "status": "IDEA", "generation_status": "hold",
            "generation_kind": "reel", "reel_kind": "ramtech",
            "concept_only": True, "visual_source": "mockup_concept",
            "source": "weekly-6 seed (concept HOLD)",
            "ledger_ok": chk["ok"], "requested_at": today.isoformat()})
        seeded.append(jid)
    return seeded

def approval_fingerprint(post, media_bytes=None):
    # SHA-256 hi chalega (Phase 1.2) — purana FNV band.
    import channel_manifest
    return channel_manifest.approval_sha(post, media_bytes)

def approval_valid(post, media_bytes=None):
    import channel_manifest
    return channel_manifest.approval_valid(post, media_bytes)
