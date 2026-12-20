"""RamTech P0 (hardened):
- 72 ghante wala daava BAND (samay ka jhootha vaada nahi)
- Mockup = sirf CONCEPT, HOLD — asal screenshot/demo bina READY nahi
- Privacy masking gate: phone/email/UPI/password/GSTIN dikhe toh rok
- RamTech last-60 ledger (topic/hook/demo/CTA alag)
- Weekly 6 seed (alag topic, concept HOLD jab tak asal demo na mile)
- Approval fingerprint: approve ke baad badlav = approval bekaar
"""
import hashlib, os, re, unicodedata

COOLDOWN = 60
MAX_MEDIA_BYTES = 50 * 1024 * 1024  # 50 MB
_MEDIA_MAGIC = {
    b"\xff\xd8\xff": "jpeg",
    b"\x89PNG\r\n\x1a\n": "png",
    b"GIF87a": "gif", b"GIF89a": "gif",
    b"BM": "bmp",
    b"II*\x00": "tiff", b"MM\x00*": "tiff",
    b"RIFF": "webp",  # WEBP: RIFF....WEBP
    b"\x00\x00\x00\x18ftypmp42": "mp4",
    b"\x00\x00\x00\x20ftypisom": "mp4",
    b"\x00\x00\x00\x14ftypqt": "mov",
    b"\x1aE\xdf\xa3": "webm",
}
_SECRET_FILENAMES = (".env", ".env.local", "id_rsa", "id_ed25519",
                     ".git-credentials", "credentials.json", ".htpasswd",
                     "secret", "token", "password", "api_key", "apikey")

# --- normalization helpers ---
_ZERO_WIDTH = r"[\u200b-\u200f\ufeff]"
_WS = r"\s+"
_DEVANAGARI_DIGITS = str.maketrans('०१२३४५६७८९', '0123456789')

def _norm(text):
    """NFKC, zero-width removal, whitespace collapse, Devanagari digits -> ASCII."""
    if not isinstance(text, str):
        return ""
    t = unicodedata.normalize('NFKC', text)
    t = re.sub(_ZERO_WIDTH, "", t)
    t = re.sub(_WS, " ", t).strip()
    t = t.translate(_DEVANAGARI_DIGITS)
    return t

def _canon(s):
    """Canonical form for exact string comparisons (case/space/fullwidth/zero-width)."""
    return re.sub(_WS, "", _norm(s)).casefold()

_TOO_DEEP = "\x00__too_deep__"

def _flatten(value, depth=0):
    """Recursively yield all strings from nested dict/list including keys.
    Depth cap par _TOO_DEEP marker — cyclic/gehra item gate par BLOCK,
    RecursionError nahi."""
    if depth > 50:
        yield _TOO_DEEP
        return
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield str(k)
            yield from _flatten(v, depth + 1)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _flatten(v, depth + 1)
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        yield str(value)

def _nonempty_str_list(val):
    """Only non-empty string or list with at least one non-empty string."""
    if isinstance(val, str):
        return bool(val.strip())
    if isinstance(val, (list, tuple)):
        return any(isinstance(x, str) and x.strip() for x in val)
    return False

# --- anti-spectacular claims ---
# 72h / 3 din ke sab roop (days/teen/three/72h) — aam "2 din" nahi
CLAIM_72 = re.compile(
    r"(?<![\w\d])(?:"
    r"(?:72|seventy[- ]?two|bahattar)\s*-?\s*(?:ghante|ghanta|hours?|hrs?|h|din|days?)"
    r"|(?:3|three|teen)\s*-?\s*(?:din|days?|ghante|ghanta|hours?|hrs?)"
    r"|(?:72|3|three)\s*h\b"
    r")(?![\w\d])",
    re.I,
)

def strip_72_claim(text):
    """72h daava hata kar imaandaar line."""
    if text is None:
        return ""
    t = _norm(str(text))
    t = CLAIM_72.sub("jaldi", t)
    return t.replace("jaldi mein site live", "site live, demo dekho") \
            .replace("jaldi mein live", "live demo dekho")

# --- PII patterns (work on normalized input) ---
_PII = [
    ("phone", re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9](?:[\s.-]?\d){9}(?!\d)")),
    ("email", re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")),
    ("upi", re.compile(r"[\w.-]+@(?:upi|ok\w+|paytm|ybl|ibl|axl)\b", re.I)),
    ("gstin", re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z]\d[A-Z\d]{2}\b", re.I)),
    ("pan", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")),
    ("aadhaar", re.compile(r"\b\d{4}[ -]\d{4}[ -]\d{4}\b")),
    ("card", re.compile(r"\b(?:\d[ -]?){16}\b")),
    ("ifsc", re.compile(r"\b[A-Z]{4}0[A-Z0-9]{6}\b", re.I)),
    ("bank_account", re.compile(r"(?<!\d)\d{9,18}(?!\d)")),
    # Placeholder value (<redacted> / •••masked•••) asal secret nahi
    # hai — redact()/mask_text() ke baad wahi text dobara scan hokar
    # gate jhootha block karta tha. Placeholder ke turant baad asal
    # akshar jude hon (<redacted>hunter) toh woh ab bhi hit hai.
    ("secret", re.compile(
        r"(password|passwd|api[_-]?key|token|otp)\s*[:=]\s*"
        r"(?![\"']?(?:<redacted>|•••masked•••)"
        r"(?![\w<]))\S+", re.I)),
    ("secret_phrase", re.compile(
        r"\b(password|passwd|api[_-]?key|token|otp)\s+is\s+"
        r"(?![\"']?(?:<redacted>|•••masked•••)"
        r"(?![\w<]))\S+", re.I)),
]

def privacy_scan(text):
    t = _norm(str(text or ""))
    hits = [name for name, rx in _PII if rx.search(t)]
    return {"ok": not hits, "hits": hits}

def mask_text(text):
    t = _norm(str(text or ""))
    for _n, rx in _PII:
        t = rx.sub("•••masked•••", t)
    return t

# --- media validation ---
def _is_media_file(path):
    """Asal image/video magic bytes + size seema + symlink/hardlink refuse + secret-naam refuse."""
    if not isinstance(path, str) or not path.strip():
        return False
    p = path.strip()
    base = os.path.basename(p).lower()
    if any(secret in base for secret in _SECRET_FILENAMES):
        return False
    if os.path.islink(p):
        return False
    if not os.path.isfile(p):
        return False
    try:
        if os.stat(p).st_nlink > 1:
            return False
        if os.path.getsize(p) == 0 or os.path.getsize(p) > MAX_MEDIA_BYTES:
            return False
        with open(p, "rb") as f:
            head = f.read(32)
    except OSError:
        return False
    if head.startswith(b"RIFF") and head[8:12] != b"WEBP":
        return False
    if head[4:8] == b"ftyp":  # mp4/mov/heic — brand kuch bhi ho
        return True
    return any(head.startswith(magic) for magic in _MEDIA_MAGIC)

# Andar ke field display text nahi hain — run #51 jad: history /
# attempts / generation_error mein run-id, timestamp aur hash ke
# lambe ank bank_account pattern pakad kar asal RamTech job rok
# dete the. Ye field scan se bahar; display aur ajnabee field
# ab bhi poori tarah scan honge (PII chhupana band).
_INTERNAL_KEYS = {
    "screenshot", "screen_record", "id", "post_id", "job_id",
    "fix_resume_history", "effect_ledger", "attempts",
    "photo_attempts", "generation_error", "generation_note",
    "generation_status", "status", "requested_at", "created_at",
    "updated_at", "waiting_since", "lease_owner", "version",
    "sha256", "sha256_hex", "component_fingerprints",
    "novelty", "reservation", "reservation_id", "lease_version",
    "used_topic_key", "week_key", "scheduled_weekday",
}

def _is_internal_key(k):
    if not isinstance(k, str):
        return False
    low = k.strip().lower()
    if low.startswith("_") or low in _INTERNAL_KEYS:
        return True
    if low.endswith(("history", "sha256", "fingerprint",
                     "fingerprints", "_sig", "_hash", "_hashes",
                     "_id", "_at", "_url")):
        return True
    return any(x in low for x in
               ("novelty", "reservation", "fingerprint", "ledger"))

def _scan_pairs(item):
    """Scan ke layak (key, value) — andar ke field chhod kar."""
    return [(k, v) for k, v in item.items()
            if not _is_internal_key(k)]


def _flatten_scan(value, depth=0):
    """_flatten jaisa, par andar ke (internal) key har gehrai par
    chhod kar. Run #51: metadata ke andar snap_history /
    _prompt_history ke lambe ank bank_account false-hit dete the,
    top-level chhodna kaafi nahi tha. Display/ajnabee nested
    field ab bhi poora scan hoga."""
    if depth > 50:
        yield _TOO_DEEP
        return
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            if _is_internal_key(k):
                continue
            yield str(k)
            yield from _flatten_scan(v, depth + 1)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _flatten_scan(v, depth + 1)
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        yield str(value)

# --- gate ---
def gate(item):
    """RamTech job chalega ya HOLD. Wapas {ok, status, wajah}."""
    if not isinstance(item, dict):
        return {"ok": False, "status": "blocked", "wajah": "item must be dict"}

    ch = item.get("channel")
    if not isinstance(ch, str) or not ch.strip():
        return {"ok": False, "status": "blocked", "wajah": "channel missing/blank"}
    canon_ch = _canon(ch)
    if canon_ch in ("ramtech", "ramtechlabs", "ram-tech"):
        pass  # RamTech (incl. aliases) — full gate
    else:
        # Non-RamTech channel: bina scan pass (sirf RamTech gate)
        return {"ok": True}

    # Display/ajnabee field scan karo (andar ke history/status
    # field nahi — run #51); depth cap par BLOCK barkarar.
    _pairs = _scan_pairs(item)
    blob = _norm(" ".join(
        _flatten_scan({k: v for k, v in _pairs})))
    if _TOO_DEEP in blob:
        return {"ok": False, "status": "blocked",
                "wajah": "item bahut gehra nested hai — scan nahi ho paya"}
    if CLAIM_72.search(blob):
        return {"ok": False, "status": "blocked",
                "wajah": "72 ghante ka daava band hai — line badlo"}

    hits = []
    for k, v in _pairs:
        # top-level numeric metadata (views/timestamp) text nahi;
        # nested number phir bhi _flatten se scan hota hai
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            continue
        r = privacy_scan(" ".join(_flatten_scan(v)))
        hits.extend(f"{k}:{h}" for h in r["hits"])
    if hits:
        return {"ok": False, "status": "blocked",
                "wajah": "privacy masking gate: " + ",".join(hits)
                         + " dikh raha hai — asal text mask karo"}

    # real demo validation: asal image/video file (magic bytes + size + no symlink)
    def _asal_file(val):
        vals = val if isinstance(val, (list, tuple)) else [val]
        return any(_is_media_file(v) for v in vals)
    real = _asal_file(item.get("screenshot")) or \
        _asal_file(item.get("screen_record"))

    if not real:
        # Rishabh faisla 16 Dec 11:45 IST: service/occupation/problem
        # wala video bina jhoothe screenshot ke ban sakta hai, basharte
        # visual par saaf "concept demo" label ho. Bina label wala
        # mockup ab bhi HOLD — nakli demo asal bolkar nahi chalega.
        label = _canon(item.get("concept_label") or "").replace("_", "")
        visual = _canon(item.get("visual_source") or "").replace("_", "")
        has_brief = all(
            isinstance(item.get(k), str) and item.get(k).strip()
            for k in ("occupation", "service", "problem"))
        if (label == "conceptdemo" and visual == "conceptdemo"
                and has_brief):
            return {"ok": True, "status": "concept_demo",
                    "wajah": "concept demo label ke saath service/"
                             "occupation/problem video chalega; "
                             "asal screenshot ka daava nahi"}
        return {"ok": False, "status": "hold",
                "wajah": "mockup sirf CONCEPT hai — HOLD, asal "
                         "screenshot/screen-record mile tabhi READY; "
                         "ya concept demo label + occupation/service/"
                         "problem ke saath bhejo"}

    return {"ok": True}

# --- signature helpers ---
def _norm_sig(s):
    """Canonical string for signatures: casefold + whitespace collapse + length-prefix."""
    t = _norm(str(s or ""))
    t = "".join(t.lower().split())
    return f"{len(t)}|{t}"

def _sig_legacy(*p):
    """Batch-5 se pehle wala sig — purane persisted ledger record
    se repeat pakadne ke liye (hash badla, purana match na toote)."""
    return hashlib.sha256("|".join(str(x) for x in p).encode()).hexdigest()[:16]

def _sig(*p):
    parts = (_norm_sig(x) for x in p)
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]

# --- ledger ---
def _ledger(state):
    """Validate state, merge old ramtechLedger into noveltyLedger."""
    if not isinstance(state, dict):
        raise ValueError("state must be a dict")

    if "noveltyLedger" in state and not isinstance(state["noveltyLedger"], list):
        raise ValueError("noveltyLedger must be a list")
    if "ramtechLedger" in state and not isinstance(state["ramtechLedger"], list):
        raise ValueError("ramtechLedger must be a list")

    led = state.setdefault("noveltyLedger", [])
    old = state.pop("ramtechLedger", [])
    for e in old:
        if isinstance(e, dict) and e not in led:
            led.append({"channel": "ramtech", **e})

    return [e for e in led
            if isinstance(e, dict) and _canon(e.get("channel")) == "ramtech"][-COOLDOWN:]

def _novelty_integration():
    try:
        import novelty_integration
    except ImportError:
        from pipeline import novelty_integration
    return novelty_integration


def ledger_check(state, topic="", hook="", demo="", cta=""):
    """Phase-3 canonical gate delegate (per-field _sig wiring
    novelty_integration mein). gate()/weekly_seed untouched."""
    return _novelty_integration().ramtech_ledger_check(
        state, topic=topic, hook=hook, demo=demo, cta=cta)


def ledger_record(state, topic="", hook="", demo="", cta="", job_id=""):
    return _novelty_integration().ramtech_ledger_record(
        state, topic=topic, hook=hook, demo=demo, cta=cta,
        job_id=job_id)


# --- weekly seeds ---
WEEKLY_TOPICS = (
    ("cafe-qr", "Cafe QR ordering demo", "Comment DEMO"),
    ("billing", "Billing/POS parchi se system tak", "Comment BILLING"),
    ("website", "Chhote business ki website demo", "Comment WEBSITE"),
    ("crm", "Customer follow-up CRM demo", "Comment CRM"),
    ("clinic", "Clinic/lab appointment demo", "Comment CLINIC"),
    ("guesthouse", "Guest house booking demo", "Comment BOOKING"),
)

def weekly_seed(state, today=None):
    """Sirf AAJ ke weekday ka RamTech topic, har platform alag seed
    (2) — duplicate nahi. Din-wise (Rishabh 16 Dec 13:11): pehle
    hafte ke 6 topic x 2 platform = 12 post ek saath seed ho jate
    the. RamTech Som-Shani roz 1, Ravivaar chhutti (koi seed nahi).
    Rishabh 16 Dec 11:45: occupation/service/problem rotation, visual
    saaf "concept demo" label ke saath; generation seed weekly_queue
    hai, ye idea-pool hai isliye status IDEA rehta hai. Wapas id list."""
    import datetime

    if not isinstance(state, dict):
        raise ValueError("state must be a dict")
    if "posts" in state and not isinstance(state["posts"], list):
        raise ValueError("posts must be a list")

    if today is None:
        today = datetime.date.today()
    if not isinstance(today, (datetime.date, datetime.datetime)):
        raise ValueError("today must be a date or datetime")

    iso = today.isocalendar()
    prefix = f"ramtech-{iso[0]}w{iso[1]:02d}-"
    have = {p.get("id") for p in state.get("posts") or []
            if isinstance(p, dict)}

    try:
        import weekly_queue as _wq
        rotation = _wq.RAMTECH_ROTATION
    except Exception:
        rotation = ()
    weekday = today.weekday()  # 0=Somvaar ... 6=Ravivaar (chhutti)
    if weekday >= len(WEEKLY_TOPICS):
        return []
    seeded = []
    for i, (slug, topic, cta) in [(weekday + 1, WEEKLY_TOPICS[weekday])]:
        occ = svc = prob = ""
        if rotation:
            occ, svc, prob = rotation[
                _wq._rotation_index(f"{iso[0]}-W{iso[1]:02d}", i - 1,
                                    len(rotation))]
            topic = f"{occ} ke liye {svc} — problem: {prob}"
        for plat, tag in (("youtube", "yt"), ("instagram", "ig")):
            jid = f"{prefix}{i}-{slug}-{tag}"
            if jid in have:
                continue
            try:
                chk = ledger_check(state, topic=topic, cta=cta)
            except Exception as exc:
                chk = {"ok": False, "wajah": f"ledger check error: {exc}"[:300]}
            if not chk["ok"]:
                state.setdefault("posts", []).append({
                    "id": jid, "channel": "ramtech",
                    "platform": plat, "destinations": [plat],
                    "title": topic, "topic": topic, "cta": cta,
                    "script": "", "description": "", "caption": "",
                    "rights": "NOT_VERIFIED", "status": "SKIPPED",
                    "generation_status": "blocked",
                    "generation_error": str(
                        chk.get("wajah") or chk.get("reason")
                        or "RamTech ledger skip")[:500],
                    "generation_kind": "reel", "reel_kind": "ramtech",
                    "concept_only": True, "visual_source": "concept_demo",
                    "concept_label": "concept demo",
                    "scheduled_weekday": weekday,
                    "source": "din-wise weekly seed (ledger skip)",
                    "ledger_ok": "fail", "requested_at": today.isoformat()})
                seeded.append(jid)
                continue
            state.setdefault("posts", []).append({
                "id": jid, "channel": "ramtech",
                "platform": plat, "destinations": [plat],
                "title": topic, "topic": topic, "cta": cta, "script": "",
                "occupation": occ, "service": svc, "problem": prob,
                "description": "", "caption": "", "rights": "NOT_VERIFIED",
                "status": "IDEA", "generation_status": "hold",
                "generation_kind": "reel", "reel_kind": "ramtech",
                "concept_only": True, "visual_source": "concept_demo",
                "concept_label": "concept demo",
                "scheduled_weekday": weekday,
                "source": "din-wise weekly seed (concept demo label)",
                "ledger_ok": "pending", "requested_at": today.isoformat()})
            seeded.append(jid)
    return seeded

# --- approval (delegated, unchanged) ---
def approval_fingerprint(post, media_bytes=None):
    import channel_manifest
    return channel_manifest.approval_sha(post, media_bytes)

def approval_valid(post, media_bytes=None):
    import channel_manifest
    return channel_manifest.approval_valid(post, media_bytes)
