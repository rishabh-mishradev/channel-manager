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

# try relative imports (package usage) then fallback to top‑level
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
    """Map non‑empty audio/visual text to a fingerprint.

    - 64‑char hex string → asset SHA fingerprint
    - otherwise → deterministic text fingerprint (kind label)
    - empty → NOT_AVAILABLE
    """
    if not text:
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

    # override visual/audio with kind‑aware mapping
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
    # ledger/event/reservation mein raw script kabhi store nahi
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
                if not isinstance(e[key], str):
                    return False, f"{key} not str"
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
            has_seq = isinstance(seq, int)
            # legacy (no seq) sort first, keep original index
            sort_key = (0 if not has_seq else 1, seq if has_seq else 0, i)
            indexed.append((sort_key, e))
    indexed.sort(key=lambda x: x[0])
    return [e for _, e in indexed][-COOLDOWN:]

def _legacy_match(filled, entry):
    """True if any legacy 16-hex sig equals candidate's legacy sig."""
    for field in ("script", "hook", "visual", "audio"):
        key = field + "_sig"
        cand_sig = filled.get(key)
        if (isinstance(cand_sig, str) and isinstance(entry.get(key), str)
                and cand_sig == entry[key]):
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
    try:
        filled = candidate(script, visual, audio, hook, topic, structure,
                           title, caption, cta, kind)
    except (TypeError, ValueError) as exc:  # ValueError: canonicalize cap / visual-audio disagree (fingerprints hardening)
        return {"ok": False, "status": "blocked",
                "wajah": f"NOVELTY_CHECK_BLOCKED — invalid input: {exc}",
                "verdict": "NOVELTY_CHECK_BLOCKED", "allowed": False,
                "policy_version": POLICY_VERSION,
                "fingerprint_version": FP_SCHEMA_VERSION}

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

    r = gate(state, channel, master_id=master_id, **kw)
    if not r["ok"] and not (master_id and r.get("allowed_as_derivative")):
        return r
    if master_id and r.get("allowed_as_derivative"):
        r = {**r, "ok": True, "status": "derivative"}

    if "noveltyEvents" in state and not isinstance(state["noveltyEvents"], list):
        return _bad_ledger()
    state.setdefault("noveltyEvents", [])
    seq = len(state["noveltyEvents"]) + 1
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
        "prior_event_id": (state["noveltyEvents"][-1].get("event_id")
                           if state["noveltyEvents"] else None),
        "reason_code": "DISTINCT",
        "reason_detail": "",
        "actor_type": "system",
        "actor_id": None,
        "payload_version": 1,
        "seq": seq,
    }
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

