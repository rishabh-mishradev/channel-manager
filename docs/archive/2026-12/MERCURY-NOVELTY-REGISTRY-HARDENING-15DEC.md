# MERCURY-NOVELTY-REGISTRY-HARDENING-15DEC

Draft only — asal `pipeline/novelty_registry.py` apply **nahi** kiya gaya.
Cycle count: isse pehle 6 unapplied draft the, ye 7va hai. 10 wala limit nahi aaya, repeat gap nahi.

## Gap (probe se sabit, repeat nahi)
`pipeline/novelty_registry.py` par dedicated semantic hardening draft pehle nahi tha
(sirf Phase-3 facade + integration/fingerprints/similarity hardening the).

- **Forged candidate_bag (sabse bada):** `record(..., script="asal", candidate_bag=candidate(script="alag"))`
  bag ke sig/_fp ledger+event mein store kar deta tha — asal script dobara gate par **PASS**
  (last-60 repeat bypass + ledger poison).
- Malformed ledger crash: entry `_fp="junk"` ValueError, `_fp=123` TypeError;
  `noveltyEvents=["junk"]` record crash; ledger `["junk"]` duplicate-check crash;
  `posts=123` `_history_canon` crash.
- `seq = len(events)+1` takraav: events seq 999 ke baad naya seq 2 (last-60 kram bigadta).
- Whitespace/invisible visual/audio (`"   "`, zero-width) khaali-string fingerprint
  `e3b0c44...` ke saath available mana jata tha, NOT_AVAILABLE nahi.
- `kind=123`, `master_id=123/["x"]` gate ok=True. Khaali `script_sig=""` entry slot kha jati thi.
- Uppercase 16-hex legacy sig repeat miss karta tha (case-sensitive compare).
- Duplicate-job shortcut ledger validation se pehle ok de sakta tha.

## Mercury rounds
Low, max 65536, ek-ek call, 4 round kul **126,561 token**
(R1 20,112; R2 45,004; R3 27,088; R4 34,357).
R1 overlay 62/65 — asal candidate() bag ke `kind`/`candidate_id` key reject +
events malformed seq ok. R2 63/65 — bag `_fp` version keys reject.
R3 63/65 — bag `_fp` canon reject. R4 final: canon sirf gate-canon ke barabar ho toh
chalega, forged canon block, canon persist kabhi nahi.

## Jaanch (offline /tmp overlay, asal code untouched, network-zero)
- Naya test + maujooda `test_novelty_registry.py` kul **66/66 PASS**.
- Muse probe dobara: forged bag blocked + state byte-identical saaf; legit record ke
  baad repeat blocked; 11 malformed state shape gate/record dono blocked, crash nahi;
  `posts=123` fail-closed; seq 999 -> 1000; whitespace visual/audio NOT_AVAILABLE;
  kind/master galat type blocked; uppercase sig repeat blocked; RamTech bag
  topic/demo/cta extra sig ok + canon persist nahi; Hindi canon barkarar;
  derivative ledger slot nahi leta; duplicate job idempotent.
- Public API/signature barkarar (candidate/gate/record/reserve/release/strip_canon_fp/
  _canon/_sig/_last60/CHANNELS/COOLDOWN/MAX_LEGACY_LEDGER). Network/IO nahi.

## Behaviour (apply par, owner ko batana hai)
- candidate_bag ke script/visual/audio/hook sig aur _fp dimension gate se mel na khayein
  toh record blocked, state mein kuch nahi badlega. RamTech topic/demo/cta extra sig
  (16-hex) aur shingle_hashes (8-hex, cap 256) barkarar.
- Malformed ledger/events/posts ab crash ki jagah fail-closed blocked.
  `posts`/`generation_jobs` malformed ho toh gate bhi blocked hoga (pehle crash tha).
- Har present `*_sig` 16-hex lazmi; khaali/garbage sig wali purani entry ledger ko
  blocked karegi — apply se pehle asal state mein aisi entry hai ya nahi dekhna hoga.
- seq ab max(existing)+1. kind/job_id/master_id safe string lazmi.
- Snap script-only, RamTech topic/hook/script-only, channel independence,
  derivative-no-slot, duplicate idempotent — sab barkarar.

## NOT VERIFIED
Asal Supabase state ke ledger/event shapes, Windows laptop, live kuch nahi.
Kuch post/push/deploy/network nahi, posting taale band (`POSTING_ENABLED: "false"`).

## Apply notes
Module poora replacement hai; test file `pipeline/tests/test_novelty_registry_hardening_15dec.py`
naame se jayegi. Apply lane asal suite (novelty integration/migration/persistence/
fault-injection + batch8/16 wiring) overlay par chalaye; purani entry mein khaali sig
mile toh gate dheela na kare, entry saaf kare.

## Draft module — pipeline/novelty_registry.py
```python
# pipeline/novelty_registry.py
"""Novelty registry — Phase 3 facade.

Preserves old public API (`_canon`, `_sig`, `candidate`, `gate`, `record`)
and adds versioned fingerprints, explainable verdicts, per-channel last-60
with stable seq ordering, fail-closed malformed handling.

Design notes:
- Canonical event history lives in state["noveltyEvents"] and is append-only;
  it is never trimmed. The legacy state["noveltyLedger"] array remains only
  as a bounded compatibility projection (cap MAX_LEGACY_LEDGER) — canonical
  events retain full history.
- Pending reservations are NOT implemented this bulk: the stub fails closed.
- Legacy 16-hex sig entries still block exact repeats; RamTech topic/demo/cta
  sig entries are tolerated by validation and do not corrupt the general gate.
- Derivatives recorded via `derivative_of` / `master_id` do NOT consume a
   last-60 slot: they are stored in events but not inserted into the ledger.
"""
import hashlib
import re
import uuid
import unicodedata

# try relative imports (package usage) then fallback to top-level
# (flat pipeline usage)
try:
    from .novelty_fingerprints import (
        canonicalize_text, exact_fingerprint, legacy_exact_fingerprint,
        fingerprint_dimensions, NOT_AVAILABLE, NORMALIZER_VERSION, FP_SCHEMA_VERSION,
        token_shingles,
    )
    from .novelty_similarity import novelty_verdict, POLICY_VERSION, WEIGHTS
except ImportError:
    from novelty_fingerprints import (
        canonicalize_text, exact_fingerprint, legacy_exact_fingerprint,
        fingerprint_dimensions, NOT_AVAILABLE, NORMALIZER_VERSION, FP_SCHEMA_VERSION,
        token_shingles,
    )
    from novelty_similarity import novelty_verdict, POLICY_VERSION, WEIGHTS

CHANNELS = ("snap", "editing", "ramtech")
COOLDOWN = 60
MAX_LEGACY_LEDGER = 2000

_SHA256_HEX_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_SIG16_HEX_RE = re.compile(r"^[0-9a-fA-F]{16}$")
_SINGLE8_HEX_RE = re.compile(r"^[0-9a-fA-F]{8}$")
_CONTROL_BIDI_RE = re.compile(r"[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")
_ZWJ = "\u200d"

def _canon_legacy(v):
    """Legacy canonicalizer (kept only for old 16-hex sig computation)."""
    if not isinstance(v, str):
        raise TypeError("novelty input must be str")
    v = unicodedata.normalize("NFKC", v).lower()
    return re.sub(r"[^\w]+", " ", v, flags=re.UNICODE).strip()

def _canon(v):
    """New canonicalize_text (versioned, Hindi-safe)."""
    return canonicalize_text(v)

def _sig(v):
    """Legacy 16-hex signature (old behavior)."""
    return legacy_exact_fingerprint(_canon_legacy(v))

def _sig_v1(v):
    return {"version": FP_SCHEMA_VERSION,
            "value": exact_fingerprint(canonicalize_text(v))}

def _visual_audio_fp(text, kind):
    """Map non-empty audio/visual text to a fingerprint.

    - 64-char hex string → asset SHA fingerprint
    - otherwise → deterministic text fingerprint (kind label)
    - empty/whitespace/invisible-only → NOT_AVAILABLE
    """
    if not text or not text.strip() or not any(not c.isspace() and not unicodedata.category(c).startswith("C") for c in text):
        return NOT_AVAILABLE
    if _SHA256_HEX_RE.match(text):
        return {"value": text.lower(), "kind": "asset", "version": FP_SCHEMA_VERSION}
    canon = canonicalize_text(text)
    return {"value": exact_fingerprint(canon), "kind": kind, "version": FP_SCHEMA_VERSION}

def candidate(script="", visual="", audio="", hook="", topic="", structure=None,
              title="", caption="", cta="", kind=""):
    """Candidate fingerprint bag: legacy sigs + full fingerprint dims."""
    for name, val in (("script", script), ("visual", visual),
                      ("audio", audio), ("hook", hook), ("topic", topic),
                      ("title", title), ("caption", caption), ("cta", cta)):
        if not isinstance(val, str):
            raise TypeError(f"{name} must be a string")
    if not isinstance(kind, str):
        raise TypeError("kind must be a string")
    legacy = {}
    for k, v in (("script", script), ("visual", visual), ("audio", audio),
                 ("hook", hook)):
        if _canon_legacy(v):
            legacy[k + "_sig"] = _sig(v)

    # compute standard fingerprints
    fps = fingerprint_dimensions(
        script=script, hook=hook, topic=topic, structure=structure,
        title=title, caption=caption, cta=cta,
    )

    # override visual/audio with kind-aware mapping
    fps["visual_fingerprint"] = _visual_audio_fp(visual, "visual_text" if visual else None)
    if isinstance(fps["visual_fingerprint"], str): fps["visual_fingerprint"]={"version":FP_SCHEMA_VERSION,"value":fps["visual_fingerprint"]}
    fps["audio_fingerprint"] = _visual_audio_fp(audio, "audio_text" if audio else None)
    if isinstance(fps["audio_fingerprint"], str): fps["audio_fingerprint"]={"version":FP_SCHEMA_VERSION,"value":fps["audio_fingerprint"]}

    # RamTech fallback: if topic missing but demo/cta exists, use them as topic
    topic_source = topic
    if not _dim_available(fps.get("topic_fingerprint")):
        demo_cta = (cta if cta else "") if False else ""  # placeholder
        # actually use cta and caption as topic fallback
        topic_source = topic or script or cta or caption or ""
        if topic_source:
            fps["topic_fingerprint"] = {"value": exact_fingerprint(canonicalize_text(topic_source)),
                                          "kind": "topic_fallback",
                                          "version": FP_SCHEMA_VERSION}
    # Batch16 canon/shingle wiring: asal script/hook/topic canon
    # similarity ko jayega (pehle NO_TEXT par near-duplicate pakad
    # real path mein hoti hi nahi thi). Canon sirf in-memory hai —
    # ledger/event/reservation mein raw script kabhi store nahi k
    # (record/reserve strip karte hain); history side ka canon gate
    # state ke asal post/job se dobara banata hai. Saath mein
    # shingle_hashes: purani entry par shingle fallback chalega.
    for _dim, _text in (("script", script), ("hook", hook),
                        ("topic", topic_source)):
        _canon_text = canonicalize_text(_text) if _text else ""
        if not _canon_text:
            continue
        fps[_dim + "_canon"] = _canon_text
        _fp_dim = fps.get(_dim + "_fingerprint")
        if isinstance(_fp_dim, dict):
            _hashes = sorted({
                hashlib.sha256(" ".join(sh).encode("utf-8"))
                .hexdigest()[:8]
                for sh in token_shingles(_canon_text, n=3)})[:256]
            if _hashes:
                _fp_dim["shingle_hashes"] = _hashes
    return {**legacy, "_fp": fps, "kind": kind,
            "candidate_id": str(uuid.uuid4())}


def _dim_available(fp):
    return (isinstance(fp, dict)
            and isinstance(fp.get("value"), str)
            and fp.get("value")
            and fp["value"] != "NOT_AVAILABLE")

def _bad_ledger():
    return {
        "ok": False, "status": "blocked",
        "wajah": "NOVELTY_CHECK_BLOCKED — ledger kharab hai",
        "verdict": "NOVELTY_CHECK_BLOCKED", "allowed": False,
        "reason_code": "NOVELTY_CHECK_BLOCKED",
        "policy_version": POLICY_VERSION,
        "fingerprint_version": FP_SCHEMA_VERSION,
    }

def _blocked_generic(reason="NOVELTY_CHECK_BLOCKED", detail="invalid input"):
    return {
        "ok": False, "status": "blocked",
        "wajah": f"NOVELTY_CHECK_BLOCKED — {detail}",
        "verdict": "NOVELTY_CHECK_BLOCKED", "allowed": False,
        "reason_code": "NOVELTY_CHECK_BLOCKED",
        "reason_detail": reason,
        "policy_version": POLICY_VERSION,
        "fingerprint_version": FP_SCHEMA_VERSION,
    }

def _validate_sig16(value):
    return isinstance(value, str) and bool(_SIG16_HEX_RE.match(value))

def _validate_fp_value(value):
    if value is None:
        return True
    if not isinstance(value, dict):
        return False
    for k, v in value.items():
        if not isinstance(k, str):
            return False
        if k == "shingle_hashes":
            if not isinstance(v, list) or len(v) > 256:
                return False
            if not all(isinstance(x, str) and bool(_SINGLE8_HEX_RE.match(x)) for x in v):
                return False
        elif v is not None and not isinstance(v, str):
            return False
    return True

def _validate_fp(fp):
    if not isinstance(fp, dict):
        return False
    for k, v in fp.items():
        if not isinstance(k, str):
            return False
        if k.endswith("_fingerprint"):
            if not _validate_fp_value(v):
                return False
        elif k.endswith("_canon"):
            # canon in ledger is not trusted; ignore
            continue
        elif k == "shingle_hashes":
            if not isinstance(v, list) or len(v) > 256:
                return False
            if not all(isinstance(x, str) and bool(_SINGLE8_HEX_RE.match(x)) for x in v):
                return False
        # other keys allowed but must not be _sig
        elif k.endswith("_sig"):
            return False
    return True

def _validate_ledger(state):
    if not isinstance(state, dict) or not isinstance(state.get("noveltyLedger"), list):
        return False, "novelty ledger nahi mila / padha nahi gaya"
    for e in state["noveltyLedger"]:
        if not isinstance(e, dict):
            return False, "ledger entry not dict"
        ch = e.get("channel")
        if not isinstance(ch, str) or ch not in CHANNELS:
            return False, "ledger channel invalid"
        has_sig = False
        for field in ("script", "visual", "audio", "hook", "topic",
                      "demo", "cta"):
            key = field + "_sig"
            if key in e:
                has_sig = True
                if not _validate_sig16(e[key]):
                    return False, f"{key} invalid"
        if "_fp" in e:
            if not _validate_fp(e["_fp"]):
                return False, "_fp invalid"
        if "seq" in e:
            seq = e["seq"]
            if isinstance(seq, bool) or not isinstance(seq, int) or seq < 0:
                return False, "seq invalid"
        if not has_sig and "_fp" not in e:
            return False, "no sig/fp"
    return True, ""

def _last60(state, channel):
    """Return last COOLDOWN entries for channel with chronological order.

    Entries without a sequence number are legacy — they are placed before any
    entries that have a seq, preserving original array order.
    """
    led = state.get("noveltyLedger") or []
    indexed = []
    for i, e in enumerate(led):
        if isinstance(e, dict) and e.get("channel") == channel:
            seq = e.get("seq")
            has_seq = isinstance(seq, int) and not isinstance(seq, bool)
            # legacy (no seq) sort first, keep original index
            sort_key = (0 if not has_seq else 1, seq if has_seq else 0, i)
            indexed.append((sort_key, e))
    indexed.sort(key=lambda x: x[0])
    return [e for _, e in indexed][-COOLDOWN:]

def _legacy_match(filled, entry):
    """True if any legacy 16-hex sig equals candidate's legacy sig (case-insensitive)."""
    for field in ("script", "hook", "visual", "audio"):
        key = field + "_sig"
        cand_sig = filled.get(key)
        if (isinstance(cand_sig, str) and isinstance(entry.get(key), str)
                and cand_sig.lower() == entry[key].lower()):
            return True
    return False

def _channel_primary_missing(filled, channel):
    """Return list of missing primary dimensions for channel, or [] if ok."""
    primary_dims = {
        "snap": ("script_fingerprint", "hook_fingerprint"),
        "editing": ("script_fingerprint", "hook_fingerprint"),
        "ramtech": ("topic_fingerprint", "hook_fingerprint"),
    }.get(channel, ("script_fingerprint", "hook_fingerprint"))
    missing = [dim for dim in primary_dims if not _dim_available(filled["_fp"].get(dim))]
    return [] if len(missing) < len(primary_dims) else missing

def strip_canon_fp(fp):
    """_fp ki copy bina *_canon ke — persist karne layak roop."""
    if not isinstance(fp, dict):
        return fp
    return {k: v for k, v in fp.items() if not k.endswith("_canon")}


def _history_canon(state, entry):
    """Ledger entry ke job/post se asal script/hook/topic canon
    dobara banao (ledger mein raw text store nahi hota)."""
    if not isinstance(state, dict) or not isinstance(entry, dict):
        return {}
    ids = {str(entry.get(k)) for k in
           ("job_id", "creative_id", "candidate_id", "post_id")
           if entry.get(k)}
    if not ids:
        return {}
    for coll in ("generation_jobs", "posts"):
        for item in state.get(coll) or []:
            if not isinstance(item, dict):
                continue
            if str(item.get("id") or "") not in ids and \
                    str(item.get("post_id") or "") not in ids:
                continue
            out = {}
            for dim, fields in (("script", ("script", "lyrics")),
                                ("hook", ("hook_line", "hook")),
                                ("topic", ("topic", "title"))):
                for f in fields:
                    if item.get(f):
                        canon = canonicalize_text(str(item[f]))
                        if canon:
                            out[dim + "_canon"] = canon
                        break
            return out
    return {}

def _validate_candidate_bag(bag, filled, channel):
    """Validate a candidate_bag against gate-computed sigs/fps.

    Returns (ok, error_msg).
    """
    if bag is None:
        return True, ""
    if not isinstance(bag, dict):
        return False, "candidate_bag must be a dict"
    _fp = bag.get("_fp")
    if _fp is not None and not isinstance(_fp, dict):
        return False, "candidate_bag._fp must be a dict"

    # extra _sig fields: allowed only as valid 16-hex
    for k, v in bag.items():
        if k == "_fp":
            continue
        if k == "kind":
            if not isinstance(v, str) or _CONTROL_BIDI_RE.search(v):
                return False, "bag kind must be safe str"
            continue
        if k == "candidate_id":
            if not isinstance(v, str) or _CONTROL_BIDI_RE.search(v):
                return False, "bag candidate_id must be safe str"
            continue
        if k.endswith("_sig"):
            if not _validate_sig16(v):
                return False, f"{k} invalid format"
            field = k[:-4]
            if field in ("script", "visual", "audio", "hook"):
                gate_sig = filled.get(k)
                if gate_sig is not None and v.lower() != gate_sig.lower():
                    return False, f"{k} disagrees with gate sig"
            # topic/demo/cta sigs are extra fields — allowed
        elif k.endswith("_canon"):
            # canon allowed ONLY if exactly equal to gate _fp canon value
            if not isinstance(v, str):
                return False, f"bag {k} not str"
            gate_canon = filled["_fp"].get(k)
            if gate_canon is None or v != gate_canon:
                return False, f"bag {k} disagrees with gate canon"
        else:
            return False, f"unknown bag key {k}"

    if _fp is not None:
        for k, v in _fp.items():
            if not isinstance(k, str):
                return False, "bag _fp key not str"
            if k.endswith("_fingerprint"):
                if v is None:
                    continue
                if not isinstance(v, dict):
                    return False, f"bag {k} not dict"
                gate_fp = filled["_fp"].get(k)
                for fk, fv in v.items():
                    if fk == "shingle_hashes":
                        if not isinstance(fv, list) or len(fv) > 256:
                            return False, "shingle_hashes invalid"
                        if not all(isinstance(x, str) and bool(_SINGLE8_HEX_RE.match(x)) for x in fv):
                            return False, "shingle_hashes invalid format"
                        continue
                    if fk == "value":
                        if not isinstance(fv, str):
                            return False, f"bag {k}.value not str"
                        if isinstance(gate_fp, dict) and gate_fp.get("value") is not None and fv != gate_fp["value"]:
                            return False, f"bag {k}.value disagrees with gate"
                    elif fk == "kind":
                        if not isinstance(fv, str):
                            return False, f"bag {k}.kind not str"
                        if isinstance(gate_fp, dict) and gate_fp.get("kind") is not None and fv != gate_fp["kind"]:
                            return False, f"bag {k}.kind disagrees with gate"
                    elif fk == "version":
                        if not isinstance(fv, str):
                            return False, f"bag {k}.version not str"
                        if isinstance(gate_fp, dict) and gate_fp.get("version") is not None and fv != gate_fp["version"]:
                            return False, f"bag {k}.version disagrees with gate"
                    else:
                        return False, f"unknown bag fp key {fk}"
            elif k.endswith("_canon"):
                # canon allowed ONLY if exactly equal to gate _fp canon value
                if not isinstance(v, str):
                    return False, f"bag {k} not str"
                gate_canon = filled["_fp"].get(k)
                if gate_canon is None or v != gate_canon:
                    return False, f"bag {k} disagrees with gate canon"
            elif k in ("normalizer_version", "fingerprint_schema_version", "text_similarity_version"):
                if not isinstance(v, str):
                    return False, f"bag {k} not str"
                gate_v = filled["_fp"].get(k)
                if gate_v is not None and v != gate_v:
                    return False, f"bag {k} disagrees with gate"
            elif k == "shingle_hashes":
                if not isinstance(v, list) or len(v) > 256:
                    return False, "shingle_hashes invalid"
                if not all(isinstance(x, str) and bool(_SINGLE8_HEX_RE.match(x)) for x in v):
                    return False, "shingle_hashes invalid format"
            else:
                return False, f"unknown bag _fp key {k}"
    return True, ""

def _validate_state_shapes(state):
    """Validate state collections shapes before any mutation."""
    if not isinstance(state, dict):
        return False, "state not dict"
    if "noveltyEvents" in state and not isinstance(state["noveltyEvents"], list):
        return False, "noveltyEvents not list"
    if "posts" in state and not isinstance(state["posts"], list):
        return False, "posts not list"
    if "generation_jobs" in state and not isinstance(state["generation_jobs"], list):
        return False, "generation_jobs not list"
    for coll in ("posts", "generation_jobs"):
        for item in state.get(coll) or []:
            if not isinstance(item, dict):
                return False, f"{coll} entry not dict"
    # validate events entries are dicts with valid seq/event_id
    for e in state.get("noveltyEvents") or []:
        if not isinstance(e, dict):
            return False, "event entry not dict"
        if "seq" in e:
            seq = e["seq"]
            if isinstance(seq, bool) or not isinstance(seq, int) or seq < 0:
                return False, "event seq invalid"
        if "event_id" in e:
            if not isinstance(e["event_id"], str):
                return False, "event event_id not str"
    return True, ""

def _max_valid_seq(state):
    """Max valid seq across events and ledger."""
    max_seq = 0
    for e in state.get("noveltyEvents") or []:
        seq = e.get("seq")
        if isinstance(seq, int) and not isinstance(seq, bool) and seq >= 0:
            max_seq = max(max_seq, seq)
    for e in state.get("noveltyLedger") or []:
        seq = e.get("seq")
        if isinstance(seq, int) and not isinstance(seq, bool) and seq >= 0:
            max_seq = max(max_seq, seq)
    return max_seq


def gate(state, channel, script="", visual="", audio="", hook="", topic="",
         structure=None, title="", caption="", cta="", kind="",
         master_id="", derivative_of=""):
    """Gate: old ok/status/wajah/sig + explainable verdict keys.

    Extra args:
      master_id    – creative_id of the original this is a derivative of
      derivative_of – alias for master_id (kept for clarity)
    """
    if not isinstance(channel, str) or channel not in CHANNELS:
        return {"ok": False, "status": "blocked", "wajah": "channel galat",
                "verdict": "NOVELTY_CHECK_BLOCKED", "allowed": False,
                "policy_version": POLICY_VERSION,
                "fingerprint_version": FP_SCHEMA_VERSION}
    # merge derivative_of into master_id if both given
    if derivative_of and not master_id:
        master_id = derivative_of
    if not isinstance(master_id, str):
        return _blocked_generic(detail="master_id must be str")
    if _CONTROL_BIDI_RE.search(master_id):
        return _blocked_generic(detail="master_id contains control/bidi chars")
    if not isinstance(kind, str):
        return _blocked_generic(detail="kind must be str")
    if _CONTROL_BIDI_RE.search(kind):
        return _blocked_generic(detail="kind contains control/bidi chars")
    try:
        filled = candidate(script, visual, audio, hook, topic, structure,
                           title, caption, cta, kind)
    except (TypeError, ValueError) as exc:  # ValueError: canonicalize cap / visual-audio disagree (fingerprints hardening)
        return {"ok": False, "status": "blocked",
                "wajah": f"NOVELTY_CHECK_BLOCKED — invalid input: {exc}",
                "verdict": "NOVELTY_CHECK_BLOCKED", "allowed": False,
                "policy_version": POLICY_VERSION,
                "fingerprint_version": FP_SCHEMA_VERSION}

    # validate state shapes first (fail closed)
    ok, err = _validate_state_shapes(state)
    if not ok:
        return _bad_ledger()

    # check primary requirement for channel (fail closed)
    primary_missing = _channel_primary_missing(filled, channel)
    if primary_missing:
        return {
            "ok": False, "status": "blocked",
            "wajah": "missing primary dimensions: " + ",".join(primary_missing),
            "verdict": "INSUFFICIENT_DATA", "allowed": False,
            "allowed_as_derivative": False, "allowed_as_new_master": False,
            "reason_code": "INSUFFICIENT_DATA",
            "reason_detail": "missing primary dimensions",
            "candidate_id": filled["candidate_id"],
            "matched_creative_id": None,
            "dimension_scores": {},
            "missing_dimensions": [d for d in WEIGHTS if not _dim_available(filled["_fp"].get(d + "_fingerprint"))],
            "policy_version": POLICY_VERSION,
            "fingerprint_version": FP_SCHEMA_VERSION,
        }

    ok, err = _validate_ledger(state)
    if not ok:
        return _bad_ledger()

    best = None
    for e in _last60(state, channel):
        if _legacy_match(filled, e):
            best = {
                "verdict": "EXACT_DUPLICATE", "allowed": False,
                "allowed_as_derivative": False,
                "allowed_as_new_master": False,
                "reason_code": "EXACT_DUPLICATE",
                "reason_detail": "legacy signature match",
                "matched_creative_id": e.get("creative_id") or e.get("job_id"),
                "similarity": 1.0, "dimension_scores": {},
                "missing_dimensions": [],
                "reasons": ["legacy signature match"],
                "policy_version": POLICY_VERSION,
                "fingerprint_version": FP_SCHEMA_VERSION,
            }
            break
        hist_fp = e.get("_fp")
        if not hist_fp:
            if _legacy_match(filled, e):
                best = {
                    "verdict": "EXACT_DUPLICATE",
                    "allowed": False,
                    "allowed_as_derivative": False,
                    "allowed_as_new_master": False,
                    "reason_code": "EXACT_DUPLICATE",
                    "reason_detail": "legacy signature match",
                    "matched_creative_id": e.get("creative_id") or e.get("job_id"),
                    "similarity": 1.0,
                    "dimension_scores": {},
                    "missing_dimensions": [d for d in WEIGHTS if not _dim_available(filled["_fp"].get(d + "_fingerprint"))],
                    "reasons": ["legacy signature match"],
                    "policy_version": POLICY_VERSION,
                    "fingerprint_version": FP_SCHEMA_VERSION,
                }
                break
            continue
        cand_for_sim = dict(filled["_fp"])
        cand_for_sim["candidate_id"] = filled["candidate_id"]
        cand_for_sim["kind"] = kind
        if master_id:
            cand_for_sim["master_id"] = master_id
        hist_for_sim = dict(hist_fp)
        for _k, _v in _history_canon(state, e).items():
            hist_for_sim.setdefault(_k, _v)
        hist_for_sim["creative_id"] = e.get("creative_id") or e.get("job_id")
        hist_for_sim["master_id"] = e.get("master_id")
        hist_for_sim["kind"] = e.get("kind")
        v = novelty_verdict(cand_for_sim, hist_for_sim, channel=channel)
        if not v["allowed"]:
            best = v
            break
        if best is None or (v.get("similarity") or 0) > (best.get("similarity") or 0):
            best = v

    if best and not best["allowed"]:
        return {
            "ok": False, "status": "blocked",
            "wajah": best["reason_detail"] or "last-60 novelty repeat",
            "sig": filled,
            "verdict": best["verdict"], "allowed": False,
            "allowed_as_derivative": best.get("allowed_as_derivative", False),
            "allowed_as_new_master": best.get("allowed_as_new_master", False),
            "candidate_id": filled["candidate_id"],
            "matched_creative_id": best.get("matched_creative_id"),
            "reason_code": best["reason_code"],
            "dimension_scores": best.get("dimension_scores", {}),
            "missing_dimensions": best.get("missing_dimensions", []),
            "policy_version": POLICY_VERSION,
            "fingerprint_version": FP_SCHEMA_VERSION,
        }
    return {
        "ok": True, "status": "ok", "wajah": "",
        "sig": filled, "verdict": "DISTINCT", "allowed": True,
        "allowed_as_derivative": False,
        "allowed_as_new_master": True,
        "candidate_id": filled["candidate_id"],
        "matched_creative_id": None,
        "reason_code": "DISTINCT", "reason_detail": "",
        "dimension_scores": {},
        "missing_dimensions": [d for d in WEIGHTS if not _dim_available(filled["_fp"].get(d + "_fingerprint"))],
        "policy_version": POLICY_VERSION,
        "fingerprint_version": FP_SCHEMA_VERSION,
    }

def record(state, channel, job_id="", master_id="", derivative_of="", candidate_bag=None, **kw):
    """Record a candidate as a success event (gate must pass).

    If `master_id` or `derivative_of` is provided the entry is recorded as a
    derivative and does NOT consume a slot in the last-60 window (i.e. it is
    not appended to the ledger). Duplicate job_id is checked *before* the gate
    so idempotent retries return duplicate=True.
    """
    allowed = {"script", "visual", "audio", "hook", "topic", "structure",
               "title", "caption", "cta", "kind"}
    extra = set(kw) - allowed
    if extra:
        return {"ok": False, "status": "blocked",
                "wajah": "NOVELTY_CHECK_BLOCKED — unknown kwargs",
                "verdict": "NOVELTY_CHECK_BLOCKED", "allowed": False,
                "policy_version": POLICY_VERSION,
                "fingerprint_version": FP_SCHEMA_VERSION}
    if not isinstance(job_id, str):
        return {"ok": False, "status": "blocked",
                "wajah": "NOVELTY_CHECK_BLOCKED — job_id must be str",
                "verdict": "NOVELTY_CHECK_BLOCKED", "allowed": False,
                "policy_version": POLICY_VERSION,
                "fingerprint_version": FP_SCHEMA_VERSION}
    if _CONTROL_BIDI_RE.search(job_id):
        return _blocked_generic(detail="job_id contains control/bidi chars")

    # validate state shapes first (fail closed, no mutation)
    ok, err = _validate_state_shapes(state)
    if not ok:
        return _bad_ledger()

    # validate ledger shape before duplicate check
    ok, err = _validate_ledger(state)
    if not ok:
        return _bad_ledger()

    # duplicate check before gate (idempotent retry)
    led = state.get("noveltyLedger") if isinstance(state, dict) else None
    if not isinstance(led, list):
        led = []
    if job_id and any(e.get("job_id") == job_id and e.get("channel") == channel
                     for e in led):
        # return a fake “success” with duplicate=True (no gate performed)
        return {"ok": True, "status": "ok", "wajah": "",
                "verdict": "DISTINCT", "allowed": True,
                "allowed_as_derivative": False, "allowed_as_new_master": True,
                "duplicate": True, "candidate_id": None,
                "matched_creative_id": None,
                "reason_code": "DISTINCT", "reason_detail": "duplicate retry",
                "dimension_scores": {}, "missing_dimensions": [],
                "policy_version": POLICY_VERSION,
                "fingerprint_version": FP_SCHEMA_VERSION}

    # merge derivative_of into master_id
    if derivative_of and not master_id:
        master_id = derivative_of
    if not isinstance(master_id, str):
        return _blocked_generic(detail="master_id must be str")
    if _CONTROL_BIDI_RE.search(master_id):
        return _blocked_generic(detail="master_id contains control/bidi chars")

    r = gate(state, channel, master_id=master_id, **kw)
    if not r["ok"] and not (master_id and r.get("allowed_as_derivative")):
        return r
    if master_id and r.get("allowed_as_derivative"):
        r = {**r, "ok": True, "status": "derivative"}

    # validate candidate_bag against gate-computed sigs/fps
    ok, bagerr = _validate_candidate_bag(candidate_bag, r["sig"], channel)
    if not ok:
        return _blocked_generic(detail=bagerr)

    # compute new seq from max valid existing seq
    seq = _max_valid_seq(state) + 1

    # determine prior_event_id from last valid event
    prior_event_id = None
    events = state.get("noveltyEvents")
    if events:
        last = events[-1]
        if isinstance(last, dict) and isinstance(last.get("event_id"), str):
            prior_event_id = last["event_id"]

    event = {
        "event_id": str(uuid.uuid4()),
        "creative_id": str(uuid.uuid4()),
        "channel": channel,
        "event_type": "GENERATION_SUCCEEDED",
        "event_version": 1,
        "job_id": job_id,
        "master_id": master_id or None,
        "candidate_fingerprint": strip_canon_fp(
            (candidate_bag or {}).get("_fp") or r["sig"].get("_fp")),
        "prior_event_id": prior_event_id,
        "reason_code": "DISTINCT",
        "reason_detail": "",
        "actor_type": "system",
        "actor_id": None,
        "payload_version": 1,
        "seq": seq,
    }

    # atomic: validate everything before mutating
    # (already validated: state shapes, ledger, bag, gate result)

    state.setdefault("noveltyEvents", [])
    state["noveltyEvents"].append(event)

    # do NOT add derivative to ledger (doesn't consume slot)
    if not master_id:
        _bag = candidate_bag if isinstance(candidate_bag, dict) else {}
        entry = {"channel": channel, "job_id": job_id, "seq": seq,
                 "creative_id": event["creative_id"], "kind": kw.get("kind", ""),
                 **{k: v for k, v in r["sig"].items() if k != "_fp"},
                 **{k: v for k, v in _bag.items()
                    if k.endswith("_sig") and isinstance(v, str)},
                 "_fp": strip_canon_fp(_bag.get("_fp") or r["sig"]["_fp"])}
        led.append(entry)
        if len(led) > MAX_LEGACY_LEDGER:
            del led[:-MAX_LEGACY_LEDGER]

    return r

def reserve_candidate(state, channel, **kw):
    """Stub: reservations are next bulk. Fails closed."""
    return {"ok": False, "status": "blocked",
            "wajah": "reservations not implemented in this bulk (next bulk)",
            "verdict": "NOVELTY_CHECK_BLOCKED", "allowed": False,
            "policy_version": POLICY_VERSION,
            "fingerprint_version": FP_SCHEMA_VERSION}

def release_reservation(state, reservation_id):
    return {"ok": False, "status": "blocked",
            "wajah": "reservations not implemented in this bulk (next bulk)"}
```

## Draft test — pipeline/tests/test_novelty_registry_hardening_15dec.py
```python
# pipeline/tests/test_novelty_registry_hardening_15dec.py
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import unittest
from novelty_registry import (
    gate, record, _last60, candidate, _sig, _canon,
    CHANNELS, COOLDOWN, MAX_LEGACY_LEDGER,
    strip_canon_fp, _validate_ledger, _legacy_match,
)

def _fresh_state():
    return {"noveltyLedger": [], "noveltyEvents": []}

def _state_with_events(events):
    return {"noveltyLedger": [], "noveltyEvents": list(events)}

class TestForgedCandidateBag(unittest.TestCase):
    def test_forged_bag_sig_blocked_no_mutation(self):
        st = _fresh_state()
        r = record(st, "snap", script="asal script", hook="asal hook",
                   candidate_bag=candidate(script="alag", hook="alag"))
        self.assertFalse(r["ok"])
        self.assertEqual(r["verdict"], "NOVELTY_CHECK_BLOCKED")
        self.assertEqual(st, _fresh_state())

    def test_forged_bag_fp_value_blocked(self):
        st = _fresh_state()
        bag = candidate(script="asal")
        bag["_fp"]["script_fingerprint"]["value"] = "0" * 64
        r = record(st, "snap", script="asal", candidate_bag=bag)
        self.assertFalse(r["ok"])
        self.assertEqual(st, _fresh_state())

    def test_legit_ramtech_extra_sigs_allowed(self):
        st = _fresh_state()
        bag = candidate(script="asal")
        bag["topic_sig"] = "a" * 16
        bag["demo_sig"] = "b" * 16
        bag["cta_sig"] = "c" * 16
        r = record(st, "snap", script="asal", candidate_bag=bag)
        self.assertTrue(r["ok"], r)
        self.assertEqual(len(st["noveltyEvents"]), 1)
        entry = st["noveltyLedger"][0]
        self.assertEqual(entry["topic_sig"], "a" * 16)
        self.assertEqual(entry["demo_sig"], "b" * 16)
        self.assertEqual(entry["cta_sig"], "c" * 16)

    def test_bag_extra_sig_invalid_format_blocked(self):
        st = _fresh_state()
        bag = candidate(script="asal")
        bag["topic_sig"] = "nothex"
        r = record(st, "snap", script="asal", candidate_bag=bag)
        self.assertFalse(r["ok"])
        self.assertEqual(st, _fresh_state())

    def test_bag_shingle_hashes_allowed(self):
        st = _fresh_state()
        bag = candidate(script="asal")
        bag["_fp"]["script_fingerprint"]["shingle_hashes"] = ["ab" * 4]
        r = record(st, "snap", script="asal", candidate_bag=bag)
        self.assertTrue(r["ok"], r)

    def test_bag_shingle_hashes_invalid_blocked(self):
        st = _fresh_state()
        bag = candidate(script="asal")
        bag["_fp"]["script_fingerprint"]["shingle_hashes"] = ["nothex"]
        r = record(st, "snap", script="asal", candidate_bag=bag)
        self.assertFalse(r["ok"])
        self.assertEqual(st, _fresh_state())

    def test_bag_canon_not_trusted_blocked(self):
        st = _fresh_state()
        bag = candidate(script="asal")
        bag["_fp"]["script_canon"] = "forged"
        r = record(st, "snap", script="asal", candidate_bag=bag)
        self.assertFalse(r["ok"])
        self.assertEqual(st, _fresh_state())

    def test_legit_bag_canon_allowed(self):
        st = _fresh_state()
        bag = candidate(script="asal", hook="asal hook", topic="asal topic")
        r = record(st, "snap", script="asal", hook="asal hook", topic="asal topic",
                   candidate_bag=bag)
        self.assertTrue(r["ok"], r)
        self.assertEqual(len(st["noveltyEvents"]), 1)
        entry = st["noveltyLedger"][0]
        # canon should NOT be persisted
        self.assertNotIn("script_canon", entry["_fp"])
        self.assertNotIn("hook_canon", entry["_fp"])
        self.assertNotIn("topic_canon", entry["_fp"])

    def test_non_dict_bag_blocked(self):
        st = _fresh_state()
        r = record(st, "snap", script="asal", candidate_bag="junk")
        self.assertFalse(r["ok"])
        self.assertEqual(st, _fresh_state())

    def test_non_dict_bag_fp_blocked(self):
        st = _fresh_state()
        r = record(st, "snap", script="asal", candidate_bag={"_fp": "junk"})
        self.assertFalse(r["ok"])
        self.assertEqual(st, _fresh_state())

    def test_unknown_bag_key_blocked(self):
        st = _fresh_state()
        r = record(st, "snap", script="asal", candidate_bag={"evil": 1})
        self.assertFalse(r["ok"])
        self.assertEqual(st, _fresh_state())

class TestMalformedLedger(unittest.TestCase):
    def test_ledger_fp_junk_blocked(self):
        st = _fresh_state()
        st["noveltyLedger"].append({"channel": "snap", "_fp": "junk"})
        r = gate(st, "snap", script="new")
        self.assertFalse(r["ok"])
        self.assertEqual(r["verdict"], "NOVELTY_CHECK_BLOCKED")
        r2 = record(st, "snap", script="new", job_id="j1")
        self.assertFalse(r2["ok"])
        self.assertEqual(st["noveltyEvents"], [])

    def test_ledger_fp_int_blocked(self):
        st = _fresh_state()
        st["noveltyLedger"].append({"channel": "snap", "_fp": 123})
        r = gate(st, "snap", script="new")
        self.assertFalse(r["ok"])
        r2 = record(st, "snap", script="new", job_id="j1")
        self.assertFalse(r2["ok"])
        self.assertEqual(st["noveltyEvents"], [])

    def test_ledger_empty_sig_blocked(self):
        st = _fresh_state()
        st["noveltyLedger"].append({"channel": "snap", "script_sig": ""})
        r = gate(st, "snap", script="new")
        self.assertFalse(r["ok"])
        r2 = record(st, "snap", script="new", job_id="j1")
        self.assertFalse(r2["ok"])
        self.assertEqual(st["noveltyEvents"], [])

    def test_ledger_seq_bool_blocked(self):
        st = _fresh_state()
        st["noveltyLedger"].append({"channel": "snap", "_fp": {"script_fingerprint": {"value": "x"}}, "seq": True})
        r = gate(st, "snap", script="new")
        self.assertFalse(r["ok"])

    def test_ledger_no_sig_no_fp_blocked(self):
        st = _fresh_state()
        st["noveltyLedger"].append({"channel": "snap"})
        r = gate(st, "snap", script="new")
        self.assertFalse(r["ok"])

    def test_posts_123_gate_blocked(self):
        st = _fresh_state()
        st["posts"] = 123
        r = gate(st, "snap", script="new")
        self.assertFalse(r["ok"])
        self.assertEqual(r["verdict"], "NOVELTY_CHECK_BLOCKED")

    def test_events_junk_record_blocked(self):
        st = _fresh_state()
        st["noveltyEvents"] = ["junk"]
        r = record(st, "snap", script="new", job_id="j1")
        self.assertFalse(r["ok"])
        self.assertEqual(st["noveltyEvents"], ["junk"])

    def test_ledger_junk_record_blocked(self):
        st = _fresh_state()
        st["noveltyLedger"] = ["junk"]
        r = record(st, "snap", script="new", job_id="j1")
        self.assertFalse(r["ok"])
        self.assertEqual(st["noveltyLedger"], ["junk"])

    def test_generation_jobs_junk_gate_blocked(self):
        st = _fresh_state()
        st["generation_jobs"] = [123]
        r = gate(st, "snap", script="new")
        self.assertFalse(r["ok"])

class TestSeqCollision(unittest.TestCase):
    def test_seq_from_max_existing_plus_one(self):
        st = _fresh_state()
        st["noveltyEvents"].append({"event_id": "e1", "seq": 999})
        r = record(st, "snap", script="new", job_id="j1")
        self.assertTrue(r["ok"], r)
        self.assertEqual(st["noveltyEvents"][1]["seq"], 1000)
        self.assertEqual(st["noveltyLedger"][0]["seq"], 1000)

    def test_seq_malformed_blocked_before_mutation(self):
        st = _fresh_state()
        st["noveltyEvents"].append({"event_id": "e1", "seq": "bad"})
        r = record(st, "snap", script="new", job_id="j1")
        self.assertFalse(r["ok"])
        self.assertEqual(len(st["noveltyEvents"]), 1)
        self.assertEqual(st["noveltyLedger"], [])

    def test_prior_event_id_from_last_valid_event(self):
        st = _fresh_state()
        st["noveltyEvents"].append({"event_id": "e1", "seq": 1})
        r = record(st, "snap", script="new", job_id="j1")
        self.assertTrue(r["ok"], r)
        self.assertEqual(st["noveltyEvents"][1]["prior_event_id"], "e1")

class TestWhitespaceInvisible(unittest.TestCase):
    def test_visual_whitespace_only_na(self):
        cand = candidate(visual="   ")
        self.assertEqual(cand["_fp"]["visual_fingerprint"]["value"], "NOT_AVAILABLE")

    def test_audio_invisible_only_na(self):
        cand = candidate(audio="\u200b")
        self.assertEqual(cand["_fp"]["audio_fingerprint"]["value"], "NOT_AVAILABLE")

    def test_visual_whitespace_gate_insufficient(self):
        st = _fresh_state()
        r = gate(st, "snap", script="new", visual="   ")
        self.assertTrue(r["ok"], r)

class TestKindMasterIdValidation(unittest.TestCase):
    def test_kind_int_blocked(self):
        st = _fresh_state()
        r = gate(st, "snap", script="new", kind=123)
        self.assertFalse(r["ok"])
        self.assertEqual(r["verdict"], "NOVELTY_CHECK_BLOCKED")

    def test_master_id_int_blocked(self):
        st = _fresh_state()
        r = gate(st, "snap", script="new", master_id=123)
        self.assertFalse(r["ok"])
        self.assertEqual(r["verdict"], "NOVELTY_CHECK_BLOCKED")

    def test_master_id_list_blocked(self):
        st = _fresh_state()
        r = gate(st, "snap", script="new", master_id=["x"])
        self.assertFalse(r["ok"])

    def test_control_char_in_kind_blocked(self):
        st = _fresh_state()
        r = gate(st, "snap", script="new", kind="bad\x00")
        self.assertFalse(r["ok"])

    def test_bidi_char_in_job_id_blocked(self):
        st = _fresh_state()
        r = record(st, "snap", script="new", job_id="bad\u202e")
        self.assertFalse(r["ok"])
        self.assertEqual(st["noveltyEvents"], [])

    def test_devanagari_zwj_script_ok(self):
        st = _fresh_state()
        r = gate(st, "snap", script="नमस्ते\u200dदुनिया")
        self.assertTrue(r["ok"], r)

class TestDuplicateJobShortcut(unittest.TestCase):
    def test_duplicate_shortcut_validates_ledger_first(self):
        st = _fresh_state()
        st["noveltyLedger"].append({"channel": "snap", "_fp": "junk"})
        r = record(st, "snap", job_id="dup", script="x")
        self.assertFalse(r["ok"])
        self.assertEqual(r["verdict"], "NOVELTY_CHECK_BLOCKED")

    def test_duplicate_retry_valid_ledger_idempotent(self):
        st = _fresh_state()
        r1 = record(st, "snap", job_id="same", script="content")
        self.assertTrue(r1["ok"])
        r2 = record(st, "snap", job_id="same", script="different")
        self.assertTrue(r2.get("duplicate", False))
        self.assertEqual(len(st["noveltyEvents"]), 1)
        self.assertEqual(len(st["noveltyLedger"]), 1)

class TestLegacyMatchCaseInsensitive(unittest.TestCase):
    def test_uppercase_sig_matches_repeat(self):
        st = _fresh_state()
        sig = _sig("hello world").upper()
        st["noveltyLedger"].append({
            "channel": "snap", "job_id": "legacy1",
            "script_sig": sig, "creative_id": "crlegacy"
        })
        r = gate(st, "snap", script="hello world")
        self.assertFalse(r["ok"])
        self.assertEqual(r["verdict"], "EXACT_DUPLICATE")

class TestAtomicRecord(unittest.TestCase):
    def test_blocked_bag_leaves_state_identical(self):
        st = _fresh_state()
        before = dict(st)
        bag = candidate(script="asal")
        bag["_fp"]["script_fingerprint"]["value"] = "0" * 64
        r = record(st, "snap", script="asal", candidate_bag=bag)
        self.assertFalse(r["ok"])
        self.assertEqual(st, before)

    def test_blocked_ledger_leaves_state_identical(self):
        st = _fresh_state()
        st["noveltyLedger"].append({"channel": "snap", "_fp": "junk"})
        before = dict(st)
        r = record(st, "snap", script="new", job_id="j1")
        self.assertFalse(r["ok"])
        self.assertEqual(st, before)

    def test_derivative_does_not_consume_ledger_slot(self):
        st = _fresh_state()
        r = record(st, "snap", job_id="orig", script="original", kind="song")
        self.assertTrue(r["ok"])
        r = record(st, "snap", job_id="deriv", script="remix", kind="remix",
                   master_id=st["noveltyEvents"][-1]["creative_id"])
        self.assertTrue(r["ok"])
        self.assertNotIn("deriv", [e["job_id"] for e in st["noveltyLedger"]])
        self.assertEqual(len(st["noveltyEvents"]), 2)

    def test_ledger_cap_preserved(self):
        st = _fresh_state()
        for i in range(2100):
            r = record(st, "snap", job_id=f"job{i}", script=f"script {i}")
            self.assertTrue(r["ok"], r)
        self.assertEqual(len(st["noveltyLedger"]), MAX_LEGACY_LEDGER)
        self.assertEqual(len(st["noveltyEvents"]), 2100)

class TestSecretHygiene(unittest.TestCase):
    def test_blocked_reason_detail_no_echo(self):
        st = _fresh_state()
        r = record(st, "snap", script="secret script", job_id="secretjob",
                   candidate_bag={"evil": "secretbag"})
        self.assertFalse(r["ok"])
        self.assertNotIn("secret script", str(r))
        self.assertNotIn("secretjob", str(r))
        self.assertNotIn("secretbag", str(r))

    def test_blocked_wajah_no_echo(self):
        st = _fresh_state()
        r = record(st, "snap", script="secret script", job_id="secretjob",
                   candidate_bag={"evil": "secretbag"})
        self.assertFalse(r["ok"])
        self.assertNotIn("secret script", r.get("wajah", ""))
        self.assertNotIn("secretjob", r.get("wajah", ""))
        self.assertNotIn("secretbag", r.get("wajah", ""))

class TestPreservedBehaviours(unittest.TestCase):
    def test_snap_script_only_ok(self):
        st = _fresh_state()
        r = gate(st, "snap", script="some script")
        self.assertTrue(r["ok"])
        self.assertEqual(r["verdict"], "DISTINCT")

    def test_ramtech_topic_only_ok(self):
        st = _fresh_state()
        r = gate(st, "ramtech", topic="topic only")
        self.assertTrue(r["ok"])

    def test_ramtech_hook_only_ok(self):
        st = _fresh_state()
        r = gate(st, "ramtech", hook="hook only")
        self.assertTrue(r["ok"])

    def test_ramtech_script_only_ok(self):
        st = _fresh_state()
        r = gate(st, "ramtech", script="script only")
        self.assertTrue(r["ok"])

    def test_ramtech_visual_only_blocked(self):
        st = _fresh_state()
        r = gate(st, "ramtech", visual="visual only")
        self.assertFalse(r["ok"])

    def test_channel_independence(self):
        st = _fresh_state()
        record(st, "snap", script="scriptA")
        r = gate(st, "editing", script="scriptA")
        self.assertTrue(r["ok"])

    def test_legacy_sig_repeat_blocked(self):
        st = _fresh_state()
        sig = _sig("hello world")
        st["noveltyLedger"].append({
            "channel": "snap", "job_id": "legacy1",
            "script_sig": sig, "creative_id": "crlegacy"
        })
        r = gate(st, "snap", script="hello world")
        self.assertFalse(r["ok"])
        self.assertEqual(r["verdict"], "EXACT_DUPLICATE")

    def test_61_records_last60_excludes_oldest(self):
        st = _fresh_state()
        for i in range(61):
            r = record(st, "snap", job_id=f"job{i}", script=f"script {i}")
            self.assertTrue(r["ok"], r)
        last60 = _last60(st, "snap")
        self.assertEqual(len(last60), 60)
        self.assertNotIn("job0", [e["job_id"] for e in last60])
        self.assertIn("job60", [e["job_id"] for e in last60])
        self.assertEqual(len(st["noveltyEvents"]), 61)

    def test_visual_64_hex_asset_kind(self):
        sha = "a" * 64
        cand = candidate(visual=sha)
        fp = cand["_fp"]["visual_fingerprint"]
        self.assertEqual(fp["kind"], "asset")
        self.assertEqual(fp["value"], sha.lower())

    def test_hindi_canon(self):
        text = "नमस्ते\u200bदुनिया"
        self.assertEqual(_canon(text), "नमस्ते दुनिया")
        self.assertEqual(len(_sig(text)), 16)

    def test_reserve_release_fail_closed(self):
        from novelty_registry import reserve_candidate, release_reservation
        st = _fresh_state()
        r = reserve_candidate(st, "snap", script="x")
        self.assertFalse(r["ok"])
        r = release_reservation(st, "rid")
        self.assertFalse(r["ok"])

    def test_strip_canon_fp(self):
        fp = {"script_fingerprint": {"value": "x"}, "script_canon": "y"}
        stripped = strip_canon_fp(fp)
        self.assertNotIn("script_canon", stripped)
        self.assertIn("script_fingerprint", stripped)

if __name__ == "__main__":
    unittest.main()
```
