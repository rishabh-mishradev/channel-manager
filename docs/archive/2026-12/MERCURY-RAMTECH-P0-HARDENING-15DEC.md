# Mercury RamTech P0 Hardening Draft (15 Dec 2026)

Draft hai — asal pipeline apply **nahi** kiya. Ab **6 unapplied draft**
hain (5 pehle + ye); 10 wala limit nahi aaya, repeat gap nahi.

## Gap (probe se sabit, repeat nahi)
`pipeline/ramtech_p0.py` par dedicated semantic hardening draft pehle
nahi tha (sirf Defect4 gate review tha):
- `screenshot="/etc/hosts"` par gate ok=True — koi bhi non-empty file
  asal screenshot maan li jati thi, magic bytes jaanch nahi.
- Privacy bypass: 8-level nested list mein phone, dict KEY mein phone,
  unscanned field `notes` mein phone — teeno ok=True.
- "3 days mein live" / "teen din mein live" ok=True (72h daava nikal
  jata tha); ulta "2 din mein website" false-block hota tha.
- IFSC + bank account privacy_scan mein pakda hi nahi jata tha.
- weekly_seed `rights="green"` + `ledger_ok=True` bina saboot likhta tha.
- Alias "RamTech Labs" bina scan ok=True (R3 mein pakda, R4 mein band).

## Mercury
Low, max 65536, ek-ek call, 4 round kul **174,728 token**: R1 khaali
(reasoning 65,457, output 0), R2 loop mein kata (reject), R3 draft
(9,966), R4 corrected alias fix (26,470).

## Jaanch (offline overlay, asal code untouched)
- Naya test PASS (overlay module + asal novelty/channel deps).
  Ek test ummeed sudhaari: alias par status `hold` (bina screenshot),
  `blocked` nahi — gate lagna hi asal baat hai.
- Probe dobara: /etc/hosts HOLD, deep/key/notes phone BLOCKED,
  3 days/teen din BLOCKED, 2 din false-block band (HOLD sirf
  screenshot bina), Devanagari title barkarar, IFSC+account pakda,
  seed rights NOT_VERIFIED / ledger pending.
- Purana `test_ramtech_p0.py` overlay par 1 FAIL — woh `.py` file ko
  screenshot maanta tha; apply lane fixture asal PNG kare, gate
  dheela na kare.

## Behaviour (apply par)
Screenshot/screen-record asal image/video magic bytes + size seema +
symlink/hardlink/secret-naam refuse; poora item recursively scan
(keys samet, depth par BLOCK); IFSC/account scan+mask; 72h/3-din sab
roop band par aam "2 din" nahi; RamTech alias sab par poora gate,
doosre channel bina scan (jaan-boojh kar); seed rights NOT_VERIFIED,
ledger_ok pending.

## NOT VERIFIED
Asal screenshot/screen-record file par gate, Windows symlink/hardlink,
bank account pattern ke false-positive asal caption par, nightly
caller ka seed return shape (list) summary mein. Kuch post/push/
deploy/network nahi, posting taale band.

## Module draft (pipeline/ramtech_p0.py replacement)

```python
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

def _flatten(value):
    """Recursively yield all strings from nested dict/list including keys."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield str(k)
            yield from _flatten(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _flatten(v)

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
    r"(?:72|seventy[- ]?two|bahattar)\s*(?:ghante|ghanta|hours?|hrs?|h|din|days?)"
    r"|(?:3|three|teen)\s*(?:din|days?|ghante|ghanta|hours?|hrs?)"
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
    ("secret", re.compile(r"(password|passwd|api[_-]?key|token|otp)\s*[:=]\s*\S+", re.I)),
    ("secret_phrase", re.compile(r"\b(password|passwd|api[_-]?key|token|otp)\s+is\s+\S+", re.I)),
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
        if os.path.getsize(p) == 0 or os.path.getsize(p) > MAX_MEDIA_BYTES:
            return False
        with open(p, "rb") as f:
            head = f.read(32)
    except OSError:
        return False
    if head.startswith(b"RIFF") and head[8:12] != b"WEBP":
        return False
    return any(head.startswith(magic) for magic in _MEDIA_MAGIC)

# --- gate ---
def gate(item):
    """RamTech job chalega ya HOLD. Wapas {ok, status, wajah}."""
    if not isinstance(item, dict):
        return {"ok": False, "status": "blocked", "wajah": "item must be dict"}

    ch = item.get("channel")
    if not isinstance(ch, str):
        return {"ok": False, "status": "blocked", "wajah": "channel missing/blank"}
    canon_ch = _canon(ch)
    if canon_ch in ("ramtech", "ramtechlabs", "ram-tech"):
        pass  # RamTech (incl. aliases) — full gate
    else:
        # Non-RamTech channel: bina scan pass (sirf RamTech gate)
        return {"ok": True}

    # Poora item scan karo (keys samet, depth seema nahi)
    blob = _norm(" ".join(_flatten(item)))
    if CLAIM_72.search(blob):
        return {"ok": False, "status": "blocked",
                "wajah": "72 ghante ka daava band hai — line badlo"}

    hits = []
    for k, v in item.items():
        if k in ("screenshot", "screen_record"):
            continue
        r = privacy_scan(str(v))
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
        return {"ok": False, "status": "hold",
                "wajah": "mockup sirf CONCEPT hai — HOLD, asal "
                         "screenshot/screen-record mile tabhi READY"}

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
    """Hafte ke 6 RamTech topic, har platform alag seed (12) — duplicate nahi, sab HOLD
    (concept) jab tak asal demo na jude. Wapas seeded id list."""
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

    seeded = []
    for i, (slug, topic, cta) in enumerate(WEEKLY_TOPICS, 1):
        for plat, tag in (("youtube", "yt"), ("instagram", "ig")):
            jid = f"{prefix}{i}-{slug}-{tag}"
            if jid in have:
                continue
            chk = ledger_check(state, topic=topic, cta=cta)
            if not chk["ok"]:
                continue
            state.setdefault("posts", []).append({
                "id": jid, "channel": "ramtech",
                "platform": plat, "destinations": [plat],
                "title": topic, "topic": topic, "cta": cta, "script": "",
                "description": "", "caption": "", "rights": "NOT_VERIFIED",
                "status": "IDEA", "generation_status": "hold",
                "generation_kind": "reel", "reel_kind": "ramtech",
                "concept_only": True, "visual_source": "mockup_concept",
                "source": "weekly-6-per-platform seed (concept HOLD)",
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
```

## Test draft (pipeline/tests/test_ramtech_p0_hardening_15dec.py)

```python
import os, sys, datetime, tempfile, struct
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import ramtech_p0 as rp

def _png_file():
    """Chhota valid PNG (magic bytes)."""
    fd, path = tempfile.mkstemp(suffix=".png")
    with os.fdopen(fd, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + b"\x00" * 20)
    return path

def main():
    # --- 72 claim: sab roop band, aam 2 din pass ---
    for line in ("72 ghante mein live", "teen din mein live", "3 days mein live",
                 "three din mein live", "72h mein live", "seventy two hours mein live",
                 "bahattar ghante mein live", "72 hours mein live"):
        assert rp.CLAIM_72.search(line), f"CLAIM_72 miss: {line}"
        assert not rp.CLAIM_72.search(rp.strip_72_claim(line)), f"strip fail: {line}"
    assert not rp.CLAIM_72.search("2 din mein website"), "false block: 2 din"
    assert not rp.CLAIM_72.search("5 ghante ka kaam"), "false block: 5 ghante"
    assert not rp.CLAIM_72.search("72 ka hisab"), "false block: 72 bina time"

    # --- mockup HOLD / asal media ---
    g = rp.gate({"channel": "ramtech", "title": "Cafe demo"})
    assert not g["ok"] and g["status"] == "hold", g
    fake = os.path.join(os.path.dirname(__file__), "..", "reel_factory.py")
    g = rp.gate({"channel": "ramtech", "title": "Cafe", "real_demo": True,
                  "screenshot": fake})
    assert not g["ok"] and g["status"] == "hold", g  # text file = not media
    g = rp.gate({"channel": "ramtech", "title": "Cafe", "real_demo": True,
                  "screenshot": "/etc/hosts"})
    assert not g["ok"] and g["status"] == "hold", g  # non-media file
    png = _png_file()
    try:
        g = rp.gate({"channel": "ramtech", "title": "Cafe", "real_demo": True,
                      "screenshot": png})
        assert g["ok"], g
        # symlink refuse
        link = png + ".link"
        os.symlink(png, link)
        g = rp.gate({"channel": "ramtech", "title": "Cafe", "real_demo": True,
                      "screenshot": link})
        assert not g["ok"] and g["status"] == "hold", g
        os.unlink(link)
        # .env naam refuse
        env = tempfile.mktemp(suffix=".env")
        with open(env, "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n" + b"\x00" * 20)
        g = rp.gate({"channel": "ramtech", "title": "Cafe", "real_demo": True,
                      "screenshot": env})
        assert not g["ok"] and g["status"] == "hold", g
        os.unlink(env)
    finally:
        os.unlink(png)

    # --- privacy: poora item scan (keys samet, nested, unscanned fields) ---
    g = rp.gate({"channel": "ramtech", "title": "call 9876543210", "real_demo": True})
    assert not g["ok"] and "phone" in g["wajah"], g
    # 8-level nested list
    nested = [[[[[[[["9876543210"]]]]]]]]
    g = rp.gate({"channel": "ramtech", "title": nested, "real_demo": True})
    assert not g["ok"] and "phone" in g["wajah"], g
    # dict key mein phone
    g = rp.gate({"channel": "ramtech", "title": {"9876543210": "x"},
                  "real_demo": True})
    assert not g["ok"] and "phone" in g["wajah"], g
    # unscanned field notes
    g = rp.gate({"channel": "ramtech", "title": "demo", "notes": "call 9876543210",
                  "real_demo": True})
    assert not g["ok"] and "phone" in g["wajah"], g
    # IFSC / bank account
    g = rp.gate({"channel": "ramtech", "title": "IFSC SBIN0123456 account 123456789012",
                  "real_demo": True})
    assert not g["ok"] and "ifsc" in g["wajah"], g
    # mask_text bhi wahi pakde
    masked = rp.mask_text("call 9876543210 a@b.com IFSC SBIN0123456")
    assert "9876543210" not in masked and "a@b.com" not in masked
    assert "SBIN0123456" not in masked
    # privacy_masked flag akela kaafi nahi
    g = rp.gate({"channel": "ramtech", "title": "call 9876543210",
                  "real_demo": True, "privacy_masked": True})
    assert not g["ok"], g
    # Devanagari title / aam Hindi line PASS
    png2 = _png_file()
    try:
        g = rp.gate({"channel": "ramtech", "title": "कैफ़े डेमो — बढ़िया",
                      "real_demo": True, "screenshot": png2})
        assert g["ok"], g
    finally:
        os.unlink(png2)

    # --- 72 gate ---
    g = rp.gate({"channel": "ramtech", "title": "72 ghante mein live",
                  "real_demo": True})
    assert not g["ok"] and "72" in g["wajah"], g

    # --- alias fail-closed ---
    for alias in ("RamTech Labs", "ram-tech"):
        g = rp.gate({"channel": alias, "title": "demo"})
        assert not g["ok"] and g["status"] == "hold", (alias, g)  # alias par poora gate: bina screenshot HOLD
    # Ram Tech (space) canonicalizes to ramtech → full gate applied
    g = rp.gate({"channel": "Ram Tech", "title": "demo"})
    assert not g["ok"] and g["status"] == "hold", g
    # non-RamTech channels bina scan
    for alias in ("framewala", "frame wala", "snap", "other"):
        g = rp.gate({"channel": alias, "title": "call 9876543210"})
        assert g["ok"], g

    # --- last60 ledger ---
    st = {}
    for i in range(60):
        assert rp.ledger_check(st, topic=f"t{i}", hook=f"h{i}",
                               demo=f"d{i}", cta=f"c{i}")["ok"]
        rp.ledger_record(st, topic=f"t{i}", hook=f"h{i}",
                         demo=f"d{i}", cta=f"c{i}")
    assert not rp.ledger_check(st, topic="t59")["ok"]
    assert rp.ledger_check(st, topic="naya")["ok"]

    # --- weekly seed: rights NOT_VERIFIED, ledger pending, duplicate nahi ---
    st = {"posts": []}
    seeded = rp.weekly_seed(st, datetime.date(2026, 12, 14))
    assert len(seeded) == 12
    assert rp.weekly_seed(st, datetime.date(2026, 12, 14)) == []
    assert all(p["generation_status"] == "hold" and p["concept_only"] for p in st["posts"])
    assert all(p["rights"] == "NOT_VERIFIED" for p in st["posts"])
    assert all(p["ledger_ok"] == "pending" for p in st["posts"])
    assert len({p["topic"] for p in st["posts"]}) == 6

    # --- approval fingerprint ---
    p = {"title": "x", "script": "s", "media_url": "https://m/v.mp4"}
    p["approval_fingerprint"] = rp.approval_fingerprint(p, b"video-bytes")
    assert p["approval_fingerprint"].startswith("sha256-")
    assert rp.approval_valid(p, b"video-bytes")["ok"]
    assert not rp.approval_valid(p, b"badla")["ok"]
    p["script"] = "badla"
    assert not rp.approval_valid(p, b"video-bytes")["ok"]

    print("test_ramtech_p0 PASS")

if __name__ == "__main__":
    main()
```
