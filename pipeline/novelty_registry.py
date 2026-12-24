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
# A34: ek window paribhasha — script/near-dup/media/audio sab
# perceptual jaanch aakhiri NOVELTY_WINDOW entry/channel par;
# exact sha/sig hamesha poori registry par (sasta dict lookup).
NOVELTY_WINDOW = COOLDOWN


def window_entries(entries, channel, window=NOVELTY_WINDOW):
    """Channel ki aakhiri `window` entry, kram barkarar."""
    rows = [e for e in (entries or [])
            if isinstance(e, dict) and e.get("channel") == channel]
    return rows[-window:] if window and len(rows) > window else rows


def stale_entry_skip(state, entry, job_id=""):
    """A33: stale-skip ek function — registry/integration/media/
    audio chaaron yahi bulayenge. Orphan/import-fail = skip nahi
    (fail-closed, rok barkarar) — likha hua niyam."""
    try:
        return (_legacy_entry_stale(state, entry) is True
                or _nonready_song_for_other_job(state, entry, job_id)
                or _old_week_entry_stale(state, entry, job_id) is True)
    except Exception:
        return False


def unified_novelty_verdict(script=None, near=None, media=None, audio=None):
    """A39: teen faisla-jagah, ek verdict + ek wajah-code.
    Kram: exact > near-dup > media > audio > review > distinct.
    Har saboot record mein rahega, faisla ek hoga."""
    saboot = {"script": script, "near": near,
              "media": media, "audio": audio}
    def _code(res):
        if not isinstance(res, dict):
            return ""
        return str(res.get("reason_code") or res.get("verdict")
                   or res.get("status") or "")
    for name, res in (("script", script), ("near", near)):
        if isinstance(res, dict) and res.get("allowed") is False:
            return {"ok": False, "allowed": False,
                    "status": "blocked",
                    "reason_code": _code(res) or "NOVELTY_BLOCK",
                    "source": name, "saboot": saboot,
                    "wajah": str(res.get("wajah")
                                 or res.get("message") or name)}
    for name, res in (("media", media), ("audio", audio)):
        if isinstance(res, dict) and res.get("ok") is False:
            st = str(res.get("status") or "blocked")
            return {"ok": False, "allowed": False, "status": st,
                    "reason_code": (
                        "MEDIA_REVIEW" if "REVIEW" in st.upper()
                        else _code(res) or "MEDIA_REPEAT"),
                    "source": name, "saboot": saboot,
                    "wajah": str(res.get("wajah") or name)}
    return {"ok": True, "allowed": True, "status": "ok",
            "reason_code": "DISTINCT", "source": "",
            "saboot": saboot, "wajah": "sab novelty jaanch pass"}


def owner_clear_quarantine(state, confirm=False):
    """A32: quarantine bhara ho toh owner raasta — confirm=True
    par hi saaf, ginati wapas (chup-chaap delete nahi)."""
    if not isinstance(state, dict) or confirm is not True:
        return {"ok": False, "cleared": 0,
                "wajah": "owner confirm=True chahiye"}
    quar = state.get("noveltyQuarantine")
    n = len(quar) if isinstance(quar, list) else 0
    state["noveltyQuarantine"] = []
    state["noveltyQuarantineCleared"] = int(
        state.get("noveltyQuarantineCleared") or 0) + n
    return {"ok": True, "cleared": n}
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
    return (type(value) is str or isinstance(value, str)) \
        and bool(_SIG16_HEX_RE.match(value))


# 24 Dec raftaar jad: ledger validation har record par poore
# ledger (2000 entry tak) par chalta hai; neeche wahi kasauti
# hai, sirf garam raaste par type() fast-path aur kam call
# overhead hai. Subclass ke liye isinstance fallback barkarar,
# isliye faisla har haal mein pehle jaisa hi hai.
def _valid_shingle_hashes(v):
    if type(v) is not list and not isinstance(v, list):
        return False
    if len(v) > 256:
        return False
    _match = _SINGLE8_HEX_RE.match
    for x in v:
        if (type(x) is not str and not isinstance(x, str)) \
                or not _match(x):
            return False
    return True


def _validate_fp_value(value):
    if value is None:
        return True
    if type(value) is not dict and not isinstance(value, dict):
        return False
    for k, v in value.items():
        if type(k) is not str and not isinstance(k, str):
            return False
        if k == "shingle_hashes":
            if not _valid_shingle_hashes(v):
                return False
        elif k == "minhash":
            # novelty_integration.attach_shingles legit bag/ledger mein
            # 64 uint32 minhash rakhta hai — use reject karna asal
            # integration path tod deta (apply-lane jaanch, 15 Dec).
            if (type(v) is not list and not isinstance(v, list)) \
                    or len(v) > 64:
                return False
            for x in v:
                if type(x) is not int or not 0 <= x < 2 ** 32:
                    # bool type(x) is int nahi hai — pehle jaisa
                    # reject; int subclass bhi yahan reject hoga
                    # (JSON se kabhi nahi aata, sakhti badhi).
                    return False
        elif v is not None and type(v) is not str \
                and not isinstance(v, str):
            return False
    return True

def _validate_fp(fp):
    if type(fp) is not dict and not isinstance(fp, dict):
        return False
    for k, v in fp.items():
        if type(k) is not str and not isinstance(k, str):
            return False
        if k.endswith("_fingerprint"):
            if not _validate_fp_value(v):
                return False
        elif k.endswith("_canon"):
            # canon in ledger is not trusted; ignore
            continue
        elif k == "shingle_hashes":
            if not _valid_shingle_hashes(v):
                return False
        # other keys allowed but must not be _sig
        elif k.endswith("_sig"):
            return False
    return True

def _ledger_entry_error(e):
    """Ek entry ki kharabi ki wajah, ya None agar entry sahi hai.
    Har present *_sig 16-hex lazmi — sirf jaane-pehchane field
    nahi; khaali/garbage sig wali entry corrupt hai."""
    if type(e) is not dict and not isinstance(e, dict):
        return "ledger entry not dict"
    ch = e.get("channel")
    if (type(ch) is not str and not isinstance(ch, str)) \
            or ch not in CHANNELS:
        return "ledger channel invalid"
    has_sig = False
    for key in e:
        if (type(key) is str or isinstance(key, str)) \
                and key.endswith("_sig"):
            has_sig = True
            if not _validate_sig16(e[key]):
                return f"{key} invalid"
    if "_fp" in e:
        if not _validate_fp(e["_fp"]):
            return "_fp invalid"
    if "seq" in e:
        seq = e["seq"]
        if type(seq) is not int or seq < 0:
            # bool bhi reject (type is int nahi); int subclass
            # JSON se nahi aata — sakhti barkarar/badhhi.
            return "seq invalid"
    if not has_sig and "_fp" not in e:
        return "no sig/fp"
    return None


def _validate_ledger(state):
    if not isinstance(state, dict) or not isinstance(state.get("noveltyLedger"), list):
        return False, "novelty ledger nahi mila / padha nahi gaya"
    for e in state["noveltyLedger"]:
        err = _ledger_entry_error(e)
        if err:
            return False, err
    return True, ""


_QUARANTINE_CAP = 200


def quarantine_corrupt_ledger(state, own_job_id="", channel=""):
    """Corrupt ledger entry quarantine mein alag karo (21 Dec
    takkar hole): ek poison entry saare channel/job hamesha ke
    liye band kar deti thi, recovery ka raasta hi nahi tha.
    Kharab entry noveltyQuarantine mein wajah samet surakshit
    rehti hai (delete nahi), valid entry par duplicate rok
    poori taakat se barkarar hai.

    Khud-ba-khud (channel diya ho) sirf doosre channel ki
    corrupt entry alag hogi — woh is candidate ka duplicate ho
    hi nahi sakti. Apne channel ki / anjaan corrupt entry
    fail-closed block karegi (hardening niyam barkarar); use
    saaf karna owner ka jaan-boojh kar kiya kaam hai: bina
    channel ke yehi function saari corrupt entry quarantine
    kar dega. Candidate ki APNI corrupt entry kabhi move
    nahi hogi. Quarantine list kharab/bhari ho toh kuch move
    nahi hoga (fail-closed). Return: quarantine ginti."""
    return _quarantine_and_validate(state, own_job_id, channel)[0]


def _quarantine_and_validate(state, own_job_id="", channel=""):
    """Quarantine + ledger validate EK pass mein (24 Dec jad:
    gate/record har baar poora ledger 4 baar parkhta tha —
    quarantine, validate, phir gate ke andar wahi dohra —
    2100-record cap test 280s paar kar gaya. Sakhti wahi:
    har entry wahi kasauti se parkhi jati hai, sirf dohra
    kaam hata hai.) Return: (moved, ok, err)."""
    if not isinstance(state, dict) \
            or not isinstance(state.get("noveltyLedger"), list):
        return 0, False, "novelty ledger nahi mila / padha nahi gaya"
    led = state["noveltyLedger"]
    bad = [(e, _ledger_entry_error(e)) for e in led]
    bad = [(e, err) for e, err in bad if err]
    if not bad:
        return 0, True, ""
    own = str(own_job_id or "")
    movable = [(e, err) for e, err in bad
               if not (own and isinstance(e, dict)
                       and str(e.get("job_id") or "") == own)
               and (not channel
                    or (isinstance(e, dict)
                        and e.get("channel") in CHANNELS
                        and e.get("channel") != channel))]
    if not movable:
        return 0, False, bad[0][1]
    quar = state.get("noveltyQuarantine")
    if quar is None:
        quar = []
    if not isinstance(quar, list) \
            or len(quar) + len(movable) > _QUARANTINE_CAP:
        # A32: bhara haal wajah ke saath — owner_clear_quarantine
        # raasta hai, chup park nahi.
        state["noveltyQuarantineFullWajah"] = (
            f"quarantine bhara hai ({len(quar) if isinstance(quar, list) else 'kharab'}"
            f"/{_QUARANTINE_CAP}) — owner_clear_quarantine(confirm=True) chalao")
        return 0, False, bad[0][1]
    movable_ids = {id(e) for e, _err in movable}
    state["noveltyLedger"] = [e for e in led
                              if id(e) not in movable_ids]
    quar.extend({"entry": e, "wajah": err} for e, err in movable)
    state["noveltyQuarantine"] = quar
    remaining = [err for e, err in bad if id(e) not in movable_ids]
    if remaining:
        return len(movable), False, remaining[0]
    return len(movable), True, ""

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

def _legacy_match_fields(filled, entry):
    """Legacy sig match wale field naam (script/hook/visual/audio)."""
    out = []
    for field in ("script", "hook", "visual", "audio"):
        key = field + "_sig"
        cand_sig = filled.get(key)
        if (isinstance(cand_sig, str) and isinstance(entry.get(key), str)
                and cand_sig.lower() == entry[key].lower()):
            out.append(field)
    return out


def _legacy_match(filled, entry):
    """True if any legacy 16-hex sig equals candidate's legacy sig (case-insensitive)."""
    return bool(_legacy_match_fields(filled, entry))


# Derivative (photo/thumbnail) master se hi banta hai — uski ledger
# entry master ko kabhi block nahi karegi (nightly #25: photo entry
# alag post_id se thi, song commit record gate par legacy signature
# match blocked). Asal master duplicate scan mein aage pakda jayega.
_DERIVATIVE_KINDS = {"photo_post", "photo-post", "photo",
                     "thumbnail", "image"}
_MASTER_KINDS = {"song", "song_reel", "song_master", "reel", "video", "long_video"}
# Run #51 jad: weekly snap job ka kind "shayari"/"comedy" hota hai
# (weekly_queue kind_field), editing/ramtech ka "reels" -- ye sab
# master reel hain par _MASTER_KINDS mein nahi the, isliye purani
# photo_post entry ka hook/visual sig nayi reel ko legacy match
# bolkar rok deta tha (mxpra8vvilpmd3). Alias ek hi jagah saaf.
_MASTER_ALIASES = {
    "shayari": "reel", "bakchodi": "reel", "comedy": "reel",
    "editing": "reel", "ramtech": "reel", "reels": "reel",
    "snap": "reel", "short": "reel", "shorts": "reel",
    "song_video": "song", "gaana_video": "song",
}


def _canon_kind(kind):
    k = str(kind or "").strip().lower()
    return _MASTER_ALIASES.get(k, k)


def _is_cross_kind_derivative(candidate_kind, entry_kind):
    """True only for master<->visual derivative pairs; same-kind jobs
    with the same post_id are still duplicate candidates, not retries."""
    ck = _canon_kind(candidate_kind)
    ek = _canon_kind(entry_kind)
    return ((ck in _MASTER_KINDS and ek in _DERIVATIVE_KINDS)
            or (ck in _DERIVATIVE_KINDS and ek in _MASTER_KINDS))


def _derivative_legacy_skip(kind, entry, fields):
    ekind = _canon_kind(entry.get("kind"))
    if ekind in _DERIVATIVE_KINDS and _canon_kind(kind) in _MASTER_KINDS:
        return True
    # Derivative candidate ka sirf hook/visual (title) match script
    # duplicate nahi hai — photo apne master ke title se takrayegi hi.
    if _canon_kind(kind) in _DERIVATIVE_KINDS and "script" not in fields:
        return True
    return False

# Run #60 stale v2 pehchan set. Derivative copy master ke liye
# banti hai — uska done/media master ko rok nahi sakta, par
# published derivative rok barkarar rakhega.
_DERIVATIVE_COPY_KINDS = {"photo_post", "photo-post", "photo",
                          "thumbnail", "image"}
_SONG_KINDS = {"song", "song_reel", "song_master", "song_video",
               "gaana", "gaana_video", "song_long", "song_teaser",
               "long_song"}
# Koshish wale status: kaam hua, par kabhi done/approval tak
# nahi pahuncha. WAITING_FOR_* prefix se pehchana jata hai.
_ATTEMPT_STATUSES = {"blocked", "failed", "qa_failed"}
_POST_STAGE_STATUSES = {"idea", "script", "making"}


def _status_norm(value):
    """Status string normalize; present-par-non-string None
    (malformed — fail-closed, stale kabhi nahi)."""
    if value is None:
        return ""
    if not isinstance(value, str):
        return None
    return value.strip().lower()


def _is_attempt_status(status):
    return (status in _ATTEMPT_STATUSES
            or status.startswith("waiting_for_"))


def _copy_kind(item):
    for field in ("generation_kind", "kind", "reel_kind"):
        kind = str(item.get(field) or "").strip().lower()
        if kind:
            return kind
    return ""


def _is_derivative_copy(item):
    kinds = {str(item.get(field) or "").strip().lower()
             for field in ("generation_kind", "kind", "reel_kind")}
    if kinds & _SONG_KINDS:
        return False
    return bool(kinds & _DERIVATIVE_COPY_KINDS)


def _is_song_copy(item, entry=None):
    kinds = {str(item.get(field) or "").strip().lower()
             for field in ("generation_kind", "kind", "reel_kind")}
    if kinds & _SONG_KINDS:
        return True
    if isinstance(entry, dict) and str(
            entry.get("kind") or "").strip().lower() in _SONG_KINDS:
        return True
    if str(item.get("id") or "").startswith("snap-song-"):
        return True
    outs = item.get("song_outputs")
    return isinstance(outs, dict) and bool(outs)


def _stale_copies(state, ids):
    """Identity closure ki saari copy (container, item) jode mein.

    Pehchan band karo: entry post_id khaali ho toh bhi job ke
    post_id se posts copy milegi; derivative copy apne
    master_id/derivative_of/song_master_id se bhi milegi, par
    uski id se aage pehchan nahi phailti (sibling master na
    ghuse). Bina terminal status wali copy stale nahi maani
    jayegi (nightly #23 duplicate-rok)."""
    ids = {str(i) for i in (ids or ()) if i}
    if not isinstance(state, dict) or not ids:
        return []
    copies = []
    seen_items = set()
    changed = True
    while changed:
        changed = False
        for coll in ("generation_jobs", "posts"):
            for item in state.get(coll) or []:
                if not isinstance(item, dict) \
                        or id(item) in seen_items:
                    continue
                item_ids = {str(item.get("id") or ""),
                            str(item.get("post_id") or "")}
                item_ids.discard("")
                link_ids = item_ids | {
                    str(item.get(field) or "")
                    for field in ("master_id", "derivative_of",
                                  "song_master_id")}
                link_ids.discard("")
                if not (link_ids & ids):
                    continue
                seen_items.add(id(item))
                copies.append((coll, item))
                if _is_derivative_copy(item):
                    continue
                if not item_ids <= ids:
                    ids |= item_ids
                    changed = True
    return copies


def _complete_verified_song_package(item):
    outs = item.get("song_outputs")
    if not isinstance(outs, dict):
        return False
    for key in ("teaser", "long", "mp3"):
        out = outs.get(key)
        if not isinstance(out, dict) or not out.get("media_url") \
                or out.get("upload_status") != "uploaded" \
                or out.get("remote_verified") is not True:
            return False
    return True


def _copy_reviewable_in_approval(item):
    """Purane hafte ki copy Approval mein reviewable/ready hai?

    Sirf yahi roop naye hafte ke content ko rok sakta hai (published,
    done, ready, running aur complete verified song package alag hard
    blocks hain). Baaki har adhura roop stale hai.
    """
    if not isinstance(item, dict):
        return False
    media = item.get("media_url")
    if not (isinstance(media, str) and media.startswith("https://")):
        return False
    if not (item.get("package_ready") is True
            and item.get("remote_verified") is True):
        return False
    ap = item.get("approval_pending")
    if ap is True:
        return True
    if isinstance(ap, dict):
        if (ap.get("status") == "pending"
                and ap.get("probe_ok") is True
                and ap.get("remote_verified") is True
                and ap.get("package_ready") is True):
            return True
    return item.get("approval_ready") is True


def _has_prior_attempt_evidence(item, entry=None):
    """Queued copy pichhli failed koshish ka saaf nishan rakhti hai?

    Run #61: weekly song blocked/QA_FAILED se queued retry banta hai,
    par purane ledger/media fingerprints uske queued rehte hi naye
    content ko block karte rahe. Aise queued item ko attempt maano
    (stale), taaki purani adhoori koshish doosre job ko na roke.
    Fresh queued item par koi nishan nahi hota — woh active hi rehta hai.
    """
    if not isinstance(item, dict):
        return False
    if item.get("preview_only") is True or item.get("superseded") is True:
        return True
    song_wait = _status_norm(item.get("song_wait_status")) or ""
    if song_wait:
        return True
    for field in ("generation_error", "ready_blocked_wajah",
                  "preview_upload_error"):
        value = item.get(field)
        if isinstance(value, str) and value.strip():
            return True
    for field in ("retry_count", "vocal_attempts", "fix_resume_count"):
        value = item.get(field)
        if isinstance(value, int) and not isinstance(value, bool) \
                and value > 0:
            return True
    for field in ("artifact", "generation_artifact", "file"):
        value = item.get(field)
        if isinstance(value, str) and value.strip():
            return True
    song_outputs = item.get("song_outputs")
    if isinstance(song_outputs, dict) and song_outputs:
        return True
    return False


def _copy_never_approved(item, entry=None, allow_queued=False):
    """Ek master copy kabhi done/approval/published nahi hui?

    Rok nahi: blocked/failed/QA_FAILED/WAITING_FOR_* koshish,
    preview-only media, thumbnail, partial song_outputs, song
    artifact, post IDEA/SCRIPT/MAKING.
    Rok barkarar: done/rendered/running/queued (allow_queued
    sirf reserve-supersede ke liye)/generic waiting/READY/
    APPROVED/POSTED, approval_pending/package_ready, published,
    preview-bina media, complete verified song package,
    non-song artifact, malformed status/outputs."""
    gen = _status_norm(item.get("generation_status"))
    post = _status_norm(item.get("status"))
    song_wait = _status_norm(item.get("song_wait_status"))
    lifecycle = _status_norm(item.get("generation_lifecycle"))
    if None in (gen, post, song_wait, lifecycle):
        return False
    # Phase5-off: WAITING_FOR_LYRICS aadi generation_status=
    # "waiting" + song_wait_status="WAITING_FOR_*" bankar aata
    # hai. Generic waiting akela sakht rok hai; song_wait ke
    # saath wahi asal WAITING_FOR_* koshish hai.
    waiting_explained = song_wait.startswith("waiting_for_")
    # Waiting tentative (21 Dec takkar hole): park kiya seed
    # (deferred_seed) sirf tentative hai — woh bana/publish nahi
    # hua, isliye uski ledger entry naye kaam ko nahi rokegi.
    # Bina deferred nishan wala generic waiting pehle ki tarah
    # sakht rok hai. Neeche ke approval/media guard barkarar.
    waiting_tentative = item.get("deferred_seed") is True
    attempt = False
    for status in (gen, post, song_wait, lifecycle):
        if not status:
            continue
        if _is_attempt_status(status):
            attempt = True
            continue
        if status == "waiting" and waiting_explained:
            continue
        if status == "waiting" and waiting_tentative:
            attempt = True
            continue
        if status in _POST_STAGE_STATUSES:
            continue
        if status == "queued" and (
                allow_queued or _has_prior_attempt_evidence(item, entry)):
            attempt = True
            continue
        return False
    # Koshish ka saboot lazmi: attempt status, ya post abhi
    # IDEA/SCRIPT par hai (shuru hi nahi hua). MAKING akela ya
    # khaali copy active ho sakti hai — rok barkarar.
    if not attempt and post not in ("idea", "script"):
        return False
    # Approval/published ka koi bhi nishan rok barkarar.
    # approval_pending khaali dict bhi nishan hai (Mercury
    # jaanch) — sirf False/None/khaali string maaf hai.
    approval = item.get("approval_pending")
    if approval not in (None, False, ""):
        return False
    if item.get("package_ready") not in (None, False, ""):
        return False
    if item.get("approval_ready") not in (None, False, ""):
        return False
    if (item.get("published_url") or item.get("published_at")
            or item.get("published") is True):
        return False
    preview = item.get("preview_only") is True
    # Preview-bina media asal bana hua content hai — rok.
    # Preview-only media kabhi approval nahi gaya — rok nahi,
    # uske uploaded/remote_verified nishan samet.
    if (item.get("media_url") or item.get("video_url")
            or item.get("audio_url")) and not preview:
        return False
    if not preview and (
            item.get("remote_verified") is True
            or str(item.get("upload_status") or "")
            .strip().lower() in ("uploaded", "published")):
        return False
    # Artifact: gaane ka artifact adhoori koshish hai, non-song
    # artifact bana hua content hai.
    if (item.get("artifact") or item.get("generation_artifact")
            or item.get("file")) and not _is_song_copy(item, entry):
        return False
    # Song package poora verified ho toh woh approval-layak
    # asal package hai, preview nishan ke bawjud rok. Partial
    # song_outputs (media samet) adhoori koshish hai.
    song_outputs = item.get("song_outputs")
    if song_outputs not in (None, "", {}):
        if not isinstance(song_outputs, dict):
            return False
        if _complete_verified_song_package(item):
            return False
    # Generic outputs: planned naam chalega, asal media/file
    # wala output bana hua content hai — rok.
    outputs = item.get("outputs")
    if outputs not in (None, "", [], {}):
        values = (outputs.values() if isinstance(outputs, dict)
                  else outputs if isinstance(outputs, (list, tuple))
                  else None)
        if values is None:
            return False
        for out in values:
            if isinstance(out, dict) and (
                    out.get("media_url") or out.get("file")
                    or out.get("artifact") or out.get("url")
                    or out.get("audio_url")
                    or out.get("video_url")):
                return False
    return True


def _copies_never_approved(copies, entry=None,
                           allow_queued=False):
    """Saari copy jaancho: master copy kam se kam ek lazmi
    (copy-na-mile / sirf derivative mile toh rok), har master
    copy kabhi-approval-na-hui, derivative copy sirf published
    ho toh rokegi."""
    master_seen = False
    # Ek hi job ki ek copy par failed-attempt nishan ho toh mirror
    # queued copy ko bhi attempt maano (warna ek copy error clear
    # hone se doosri copy purane fingerprint ko active bana deti thi).
    _group_allow_queued = bool(allow_queued) or any(
        not _is_derivative_copy(it)
        and _has_prior_attempt_evidence(it, entry)
        for _c, it in copies or () if isinstance(it, dict))
    for _coll, item in copies or ():
        if _is_derivative_copy(item):
            post = _status_norm(item.get("status"))
            gen = _status_norm(item.get("generation_status"))
            if (item.get("published_url")
                    or item.get("published_at")
                    or item.get("published") is True
                    or post in ("posted", "approved")
                    or gen in ("posted", "published")):
                return False
            continue
        master_seen = True
        if not _copy_never_approved(item, entry,
                                    allow_queued=_group_allow_queued):
            return False
    return master_seen


def _legacy_entry_stale(state, entry):
    """Stale v2 (run #60): ledger entry ka kaam kabhi done/
    approval/published hi nahi hua, toh uske lyrics/script
    dobara istemal duplicate nahi hai.

    Run #58 v1 sirf blocked/failed + media-khaali maanta tha;
    run #60 mein wahi snap-song-2026-W51 entry QA_FAILED/
    WAITING_FOR_* koshish, preview-only media, thumbnail,
    partial song_outputs, song artifact, post IDEA/SCRIPT/
    MAKING aur derivative photo/thumbnail copy ke saath phir
    takra gayi. v2 ye sab adhoori koshish maanta hai, par gate
    sakht hai: done/rendered/running/queued/generic waiting/
    READY/APPROVED/POSTED, approval_pending/package_ready,
    published, preview-bina media, complete verified song
    package, non-song artifact, ya copy-na-mile — inmein se
    kuch bhi mile toh rok poori taakat se barkarar."""
    if not isinstance(state, dict) or not isinstance(entry, dict):
        return False
    ids = {str(entry.get(k) or "") for k in ("job_id", "post_id")}
    ids.discard("")
    if not ids:
        return False
    return _copies_never_approved(_stale_copies(state, ids), entry)


_STATUS_FIELDS = ("status", "generation_status",
                  "song_wait_status", "generation_lifecycle")
_HARD_BLOCK_STATUSES = {"posted", "published", "approved"}
_ACTIVE_STATUSES = {"queued", "running"}
_DONE_STATUSES = {"done", "rendered", "generated"}
_WEEK_TOKEN_RE = re.compile(
    r"(?<![0-9A-Za-z])(\d{4})-W(\d{2})(?![0-9A-Za-z])")


def _marker_allowed(value):
    """approval marker ka maaf shape: missing/None, explicit
    False (identity — 0 nahi), ya khaali string. Dict/True/{}/1/
    []/"pending" sab live/malformed marker hai — rok."""
    return (value is None or value is False
            or (isinstance(value, str) and value == ""))


def _published_block(item):
    """Published nishan: url/at truthy, ya `published` field
    present aur exactly False nahi (None/0/""/"false" samet)."""
    if item.get("published_url") or item.get("published_at"):
        return True
    return "published" in item and item.get("published") is not False


def _published_asal(item):
    """Old-week band soochi: sirf asal published saboot roke —
    url/at, True/1, ya saaf published shabd. None/0/""/"false"
    adhura roop hai, asal gaana nahi rokega."""
    if item.get("published_url") or item.get("published_at"):
        return True
    value = item.get("published")
    return value is True or (value == 1
                             and not isinstance(value, bool)) \
        or (isinstance(value, str)
            and value.strip().lower() in
            ("true", "yes", "1", "published", "posted",
             "released", "public", "live"))


def _copy_has_media(item):
    """Tier B media: asal media/artifact/output/upload nishan.
    Thumbnail aur non-song artifact bhi media hai — preview
    bina ye bana hua content hai. Malformed outputs bhi media
    maano (fail-closed, preview lazmi hoga)."""
    for field in ("media_url", "video_url", "audio_url",
                  "thumbnail_url", "thumbnail", "artifact",
                  "generation_artifact", "file"):
        if item.get(field):
            return True
    if (item.get("remote_verified") is True
            and str(item.get("upload_status") or "")
            .strip().lower() in ("uploaded", "published")):
        return True
    for field in ("song_outputs", "outputs"):
        outs = item.get(field)
        if outs in (None, "", {}, []):
            continue
        if isinstance(outs, dict):
            values = outs.values()
        elif isinstance(outs, (list, tuple)):
            values = outs
        else:
            return True
        for out in values:
            if isinstance(out, dict) and (
                    out.get("media_url") or out.get("file")
                    or out.get("artifact") or out.get("url")
                    or out.get("audio_url")
                    or out.get("video_url")):
                return True
    return False


def _copy_has_package(item):
    if item.get("package_ready"):
        return True
    if _complete_verified_song_package(item):
        return True
    return (item.get("remote_verified") is True
            and str(item.get("upload_status") or "")
            .strip().lower() in ("uploaded", "published"))


def _week_of_id(value):
    """Id se ISO hafta: (saal, hafta) tuple, hafta-token hi
    nahi toh None, token hai par malformed/ambiguous toh
    False. Boundary: token ke aage-peeche alnum nahi chalega
    (x2026-W51y nahi), par hyphen chalega
    (ramtech-reels-2026-W51-0 asal id hai). W53 sirf usi saal
    mein jismein asal ISO 53va hafta hai."""
    tokens = _WEEK_TOKEN_RE.findall(value)
    if not tokens:
        return None
    import datetime as _dt
    weeks = set()
    for year_s, week_s in tokens:
        year, week = int(year_s), int(week_s)
        try:
            _dt.date.fromisocalendar(year, week, 1)
        except ValueError:
            return False
        weeks.add((year, week))
    if len(weeks) != 1:
        return False
    return weeks.pop()


def _candidate_week_for_stale(state, candidate_job_id):
    """Candidate ka ISO week: id se, warna state item ke week/date se."""
    week = _week_of_id(candidate_job_id)
    if week:
        return week
    # Run #70: test-reel-ramtech-20261222 jaisi id mein ISO week token
    # nahi hota — id ke 8-digit date se hafta nikalo (warna purani W51
    # entry naye test-reel ko rok deti thi).
    m = re.search(r"(?<!\d)(20\d{2})(\d{2})(\d{2})(?!\d)",
                  str(candidate_job_id or ""))
    if m:
        import datetime as _dt
        try:
            d = _dt.date(int(m.group(1)), int(m.group(2)),
                         int(m.group(3)))
            iso = d.isocalendar()
            return (int(iso[0]), int(iso[1]))
        except ValueError:
            pass  # C49:PARSE-GUARD
    if not isinstance(state, dict):
        return None
    import datetime as _dt
    for coll in ("generation_jobs", "posts"):
        items = state.get(coll)
        if not isinstance(items, (list, tuple)):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            if candidate_job_id not in (str(item.get("id") or ""),
                                        str(item.get("post_id") or "")):
                continue
            wk = _week_of_id(str(item.get("week_key") or ""))
            if wk:
                return wk
            for field in ("requested_at", "created_at", "scheduled_date",
                          "target_date", "post_date", "date"):
                raw = item.get(field)
                if not isinstance(raw, str):
                    continue
                try:
                    d = _dt.date.fromisoformat(raw.strip()[:10])
                    iso = d.isocalendar()
                    return (int(iso[0]), int(iso[1]))
                except Exception:
                    continue
            wk = _week_of_id(str(item.get("id") or ""))
            if wk:
                return wk
    return None


def _old_week_entry_stale_reason(state, entry, candidate_job_id):
    """_old_week_entry_stale + False ki exact shart ka code.

    Run #72: W52 candidate phir W51 entry se takraya par wajah
    annotation mein dikhi hi nahi — kaunsi shart False di, pata
    hi nahi chala. Ab gate block wajah mein ye chhota code jata
    hai (state value nahi, sirf shart ka naam), taaki agla run
    sach dikhaye aur andhere mein fix na lage.
    Wapas (stale_bool, reason_code).
    """
    if not isinstance(state, dict) or not isinstance(entry, dict):
        return False, "malformed-state-entry"
    candidate_week = _candidate_week_for_stale(state, candidate_job_id)
    if not candidate_week:
        return False, "candidate-week-na-mila"
    ids = set()
    for key in ("job_id", "post_id"):
        value = entry.get(key)
        if value is None or value == "":
            continue
        if not isinstance(value, str) or not value.strip():
            return False, "entry-id-malformed"
        ids.add(value)
    if not ids:
        return False, "entry-id-khaali"
    weeks = set()
    for entry_id in ids:
        wk = _week_of_id(entry_id)
        if wk is False:
            return False, "entry-week-malformed"
        if wk is not None:
            weeks.add(wk)
    # Run #72 jad-fix (a): bina-week post_id (legacy row ka stable
    # post id) poori skip gira deta tha, jabki _nonready orphan
    # tier bina-week id ignore karta hai. Ab kam se kam ek id mein
    # week lazmi, week-wale saare id ek hi hafta dein; malformed
    # week-token ab bhi rok. Copies ki sakht jaanch neeche waisi
    # hi hai — week sirf pehchan hai, chhoot copies se milti hai.
    if len(weeks) != 1:
        for _coll, _item in _stale_copies(state, ids):
            if not isinstance(_item, dict):
                continue
            _wk = _week_of_id(str(_item.get("week_key") or ""))
            if _wk:
                weeks.add(_wk)
        weeks.discard(False)
    if len(weeks) != 1:
        return False, "entry-week-na-mila-ya-alag"
    if not weeks.pop() < candidate_week:
        return False, "entry-same-ya-naya-hafta"
    copies = _stale_copies(state, ids)
    if not copies:
        # Orphan old-week entry (uska job/post state se saf ho chuka):
        # naye hafte ka audio is purane ledger bache ko nahi rokta.
        return True, "orphan-old-week"
    # NAYI BAND SOOCHI (23 Dec, Rishabh aadesh): purane hafte ki
    # copy sirf tab roke jab asal suraksha ka saboot ho —
    # (1) published, (2) Approval mein reviewable,
    # (3) master done/running/ready/approved/posted/published,
    # (4) complete verified song package,
    # (5) derivative published/reviewable (1-2 se hi pakda jata hai).
    # Is soochi ke bahar har roop stale hai: marker, media-bina-
    # preview, derivative ready/approved akela, attempt-saboot
    # na hona, malformed/anjaan status, sirf-derivative copy.
    # Sakhti barkarar: asal duplicate/published hamesha rukega.
    _canon = {"complete": "done", "completed": "done",
              "finished": "done", "success": "done",
              "in_progress": "running", "processing": "running",
              "generating": "running", "live": "published"}
    for _coll, item in copies:
        if not isinstance(item, dict):
            continue
        statuses = [_canon.get(_status_norm(item.get(field)) or "",
                               _status_norm(item.get(field)) or "")
                    for field in _STATUS_FIELDS]
        if _published_asal(item) or "published" in statuses \
                or "posted" in statuses:
            return False, "copy-published"
        if _copy_reviewable_in_approval(item):
            return False, "copy-reviewable-in-approval"
        if _is_derivative_copy(item):
            continue
        if any(status in _HARD_BLOCK_STATUSES
               or status == "ready" for status in statuses):
            return False, "copy-hard-ya-ready-status"
        if any(status in _DONE_STATUSES for status in statuses):
            return False, "copy-done-status"
        if "running" in statuses:
            return False, "copy-running"
        if _complete_verified_song_package(item):
            return False, "copy-complete-song-package"
    return True, "old-week-stale-copy"


def _old_week_entry_stale(state, entry, candidate_job_id):
    """Purane hafte ki active/queued entry naye candidate ko na roke.

    Gate, near-duplicate aur audio/media — teeno raaston par
    wired hai (run #71 se gate par bhi). Sakht hard blocks waise
    hi: published/approved/READY/done/running completed package,
    preview-bina media, markers, malformed ids. Sirf strictly
    purane hafte ki queued/attempt/preview copy stale maani jati
    hai; running copy ab bhi rokegi.
    """
    return _old_week_entry_stale_reason(
        state, entry, candidate_job_id)[0]

def _nonready_entry_for_other_job(state, entry, candidate_job_id):
    """Purani non-approved entry doosre job ko na roke (run #66 jad).

    Jad: producers approval_pending pop karte hain, isliye
    explicit False state mein banta hi nahi tha aur purani
    W51 reel entry W52 candidate ko takra kar rok deti thi.
    Ab teen tier, har copy par hard block pehle (any-copy-
    blocks, channel/kind koi bhi):

    Hard block (sab tier): candidate/entry id malformed
    (non-string/khaali), self id, published nishan, chaaron
    status field mein malformed (non-string), posted/
    published/approved status, approval_pending ya
    approval_ready ka live/malformed marker (dict/True/{}/1/
    []/"pending"/0), active queued/running, bina
    deferred_seed generic waiting. Derivative copy par
    published/approved/ready/marker bhi block; sirf
    derivative mile toh bhi block.

    Tier A: kisi master copy par explicit
    approval_pending=False aur baaki sab allowed shape —
    READY/done/media/package ke bawjud skip (run #62 asal
    roop: READY + False = Approval mein kabhi gaya hi nahi).
    Status READY akela block nahi; READY + marker missing
    live card ho sakta hai, isliye Tier B mein block hai.

    Tier B: marker missing/None/"" — skip tabhi jab har
    master copy preview_only=True ya attempt status
    (blocked/failed/qa_failed/waiting_for_*/deferred waiting)
    rakhti ho; media ho toh preview lazmi; done/package
    sirf preview ke saath; complete verified song package
    preview ke bawjud block (woh approval-layak asal
    package hai). W51 kind=reel isi tier se skip hoti hai.

    Tier G5 orphan: ek bhi copy na mile toh skip tabhi jab
    entry ka ISO hafta (job/post id se) candidate ke hafte
    se sakhti purana ho; same/future/unparseable/alag-alag
    hafta block. Cleanup requeue karta hai, published copy
    delete nahi hoti — purane hafte ki orphan entry adhoori
    koshish ka bacha ledger hai, live kaam nahi.
    """
    if not isinstance(candidate_job_id, str) \
            or not candidate_job_id.strip():
        return False
    if not isinstance(state, dict) or not isinstance(entry, dict):
        return False
    ids = set()
    for key in ("job_id", "post_id"):
        value = entry.get(key)
        if value is None or value == "":
            continue
        if not isinstance(value, str) or not value.strip():
            return False
        ids.add(value)
    if not ids or candidate_job_id in ids:
        return False
    # Chhupi copy: kisi item ki pehchan field non-string
    # container mein entry id rakhe toh identity closure use
    # dhoondh nahi payegi — live copy chhup sakti hai, block.
    for coll in ("generation_jobs", "posts"):
        items = state.get(coll)
        if not isinstance(items, (list, tuple)):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            for field in ("id", "post_id", "master_id",
                          "derivative_of", "song_master_id"):
                value = item.get(field)
                if isinstance(value, (list, tuple, set)):
                    if ids & {v for v in value
                              if isinstance(v, str)}:
                        return False
                elif isinstance(value, dict):
                    if ids & {v for v in value.values()
                              if isinstance(v, str)}:
                        return False
                elif value is not None and not isinstance(value, str) \
                        and str(value) in ids:
                    return False
    try:
        copies = _stale_copies(state, ids)
    except Exception:
        return False
    if not copies:
        candidate_week = _week_of_id(candidate_job_id)
        if not candidate_week:
            return False
        entry_weeks = set()
        for entry_id in ids:
            week = _week_of_id(entry_id)
            if week is False:
                return False
            if week is not None:
                entry_weeks.add(week)
        if len(entry_weeks) != 1:
            return False
        return entry_weeks.pop() < candidate_week
    masters = []
    for _coll, item in copies:
        if not isinstance(item, dict):
            return False
        statuses = [_status_norm(item.get(field))
                    for field in _STATUS_FIELDS]
        if any(status is None for status in statuses):
            return False
        if _published_block(item):
            return False
        if not _marker_allowed(item.get("approval_pending")):
            return False
        if not _marker_allowed(item.get("approval_ready")):
            return False
        if _is_derivative_copy(item):
            if any(status in _HARD_BLOCK_STATUSES
                   or status == "ready" for status in statuses):
                return False
            continue
        masters.append((item, statuses))
    if not masters:
        return False
    explicit_false = False
    for item, statuses in masters:
        if any(status in _HARD_BLOCK_STATUSES
               for status in statuses):
            return False
        if any(status in _ACTIVE_STATUSES for status in statuses):
            return False
        song_wait = statuses[2] or ""
        if "waiting" in statuses \
                and not song_wait.startswith("waiting_for_") \
                and item.get("deferred_seed") is not True:
            return False
        if item.get("approval_pending") is False:
            explicit_false = True
    if explicit_false:
        return True
    for item, statuses in masters:
        if "ready" in statuses:
            return False
        preview = item.get("preview_only") is True
        attempt = any(_is_attempt_status(status)
                      for status in statuses if status) or (
            "waiting" in statuses
            and item.get("deferred_seed") is True)
        if not preview and not attempt:
            return False
        if _copy_has_media(item) and not preview:
            return False
        if any(status in _DONE_STATUSES for status in statuses) \
                and not preview:
            return False
        if _copy_has_package(item) and not preview:
            return False
        if _complete_verified_song_package(item):
            return False
    return True

# Purana naam: media/audio/near-duplicate consumer yahi import
# karte hain — unhe bhi RamTech stale-skip milega.
_nonready_song_for_other_job = _nonready_entry_for_other_job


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

def _ramtech_sig(text):
    """ramtech_p0._sig ka wahi algorithm (length-prefixed norm).
    RamTech bag ka hook_sig isi se banta hai, registry legacy sig se
    nahi — use forged maan-na asal RamTech record tod deta hai
    (apply-lane integration jaanch, 15 Dec)."""
    if not isinstance(text, str):
        text = ""
    t = unicodedata.normalize("NFKC", text)
    t = re.sub(r"[\u200b-\u200f\ufeff]", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    t = t.translate(str.maketrans("०१२३४५६७८९", "0123456789"))
    t = "".join(t.lower().split())
    return hashlib.sha256(f"{len(t)}|{t}".encode()).hexdigest()[:16]


def _validate_candidate_bag(bag, filled, channel, kw=None):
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
                if (channel == "ramtech" and k == "hook_sig"
                        and v.lower() == _ramtech_sig((kw or {}).get("hook", ""))):
                    pass  # asal RamTech hook sig (khaali hook par bhi)
                elif gate_sig is None or v.lower() != gate_sig.lower():
                    # Gate par woh dimension khaali hai toh bag sig
                    # forged hai — absent dimension ka sig ledger
                    # poison karega.
                    return False, f"{k} disagrees with gate sig"
            # topic/demo/cta sigs are extra fields — allowed
        elif k.endswith("_canon"):
            if not isinstance(v, str):
                return False, f"bag {k} not str"
            # script/hook canon gate se mel lazmi; topic canon bag
            # title/topic se bana ho sakta hai jab commit kwargs mein
            # topic na ho — canon persist kabhi nahi hota, isliye
            # topic mismatch par block nahi (store gate fp hota hai).
            if k in ("script_canon", "hook_canon"):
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
                if k not in filled["_fp"]:
                    return False, f"unknown bag fingerprint {k}"
                gate_fp = filled["_fp"].get(k)
                # Primary identity dims (script/visual/audio/hook) gate
                # se mel lazmi — forged bag yahin rukta hai. Baaki dims
                # (topic/metadata/structure) bag mein title/topic se
                # bane ho sakte hain jab commit kwargs subset hon
                # (reserve/commit asal flow); unka mismatch block nahi,
                # par store gate fp hota hai (_stored_fp) — forged
                # topic/metadata ledger mein ja hi nahi sakta.
                primary = k in ("script_fingerprint", "visual_fingerprint",
                                "audio_fingerprint", "hook_fingerprint")
                if gate_fp is None and primary:
                    return False, f"bag {k} has no gate fingerprint"
                for fk, fv in v.items():
                    if fk == "shingle_hashes":
                        if not isinstance(fv, list) or len(fv) > 256:
                            return False, "shingle_hashes invalid"
                        if not all(isinstance(x, str) and bool(_SINGLE8_HEX_RE.match(x)) for x in fv):
                            return False, "shingle_hashes invalid format"
                        continue
                    if fk == "minhash":
                        # attach_shingles ka legit 64-uint32 minhash.
                        if not isinstance(fv, list) or len(fv) > 64:
                            return False, "minhash invalid"
                        if not all(isinstance(x, int)
                                   and not isinstance(x, bool)
                                   and 0 <= x < 2 ** 32 for x in fv):
                            return False, "minhash invalid format"
                        continue
                    if fk == "value":
                        if not isinstance(fv, str):
                            return False, f"bag {k}.value not str"
                        if primary and isinstance(gate_fp, dict) and gate_fp.get("value") is not None and fv != gate_fp["value"]:
                            return False, f"bag {k}.value disagrees with gate"
                    elif fk == "kind":
                        if not isinstance(fv, str):
                            return False, f"bag {k}.kind not str"
                        if primary and isinstance(gate_fp, dict) and gate_fp.get("kind") is not None and fv != gate_fp["kind"]:
                            return False, f"bag {k}.kind disagrees with gate"
                    elif fk == "version":
                        if not isinstance(fv, str):
                            return False, f"bag {k}.version not str"
                        if primary and isinstance(gate_fp, dict) and gate_fp.get("version") is not None and fv != gate_fp["version"]:
                            return False, f"bag {k}.version disagrees with gate"
                    else:
                        return False, f"unknown bag fp key {fk}"
            elif k.endswith("_canon"):
                if not isinstance(v, str):
                    return False, f"bag {k} not str"
                if k in ("script_canon", "hook_canon"):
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

def _stored_fp(bag_fp, gate_fp):
    """Persist hone wala _fp: aadhar gate fp; bag dim sirf tab jab
    uska value gate value se mel khaye (tab shingle/minhash barkarar).
    Mismatched/forged topic/metadata/structure dim gate roop mein
    store hota hai — ledger poison nahi, legit reserve/commit flow
    (bag title/topic se, kwargs subset) bhi nahi tootta."""
    out = strip_canon_fp(dict(gate_fp or {}))
    if isinstance(bag_fp, dict):
        for k, v in bag_fp.items():
            if not (isinstance(k, str) and k.endswith("_fingerprint")):
                continue
            gate_dim = out.get(k)
            if (isinstance(v, dict) and isinstance(gate_dim, dict)
                    and v.get("value") == gate_dim.get("value")):
                out[k] = v
    return out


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


def _entry_post_id(state, entry):
    """Ledger entry ka post_id: stored ho toh wahi, warna purani
    entry (post_id store nahi hota tha) ke job ko state
    generation_jobs/posts mein dhoondh kar. Na mile toh "" —
    tab sirf job_id self-match chalega, baaki block barkarar."""
    pid = str(entry.get("post_id") or "")
    if pid:
        return pid
    jid = str(entry.get("job_id") or "")
    if not jid or not isinstance(state, dict):
        return ""
    for coll in ("generation_jobs", "posts"):
        for item in state.get(coll) or []:
            if isinstance(item, dict) and str(item.get("id") or "") == jid:
                return str(item.get("post_id") or item.get("id") or "")
    return ""


def _old_week_skip_diag(state, entry, self_job_id):
    """Gate block wajah ke liye old-week skip ki exact shart.

    Run #72: block wajah mein ye nahi tha ki skip kyun nahi hua,
    isliye jad andhere mein dhoondhna pada. Sirf shart ka code
    jata hai, state ki koi value nahi.
    """
    if not self_job_id:
        return ""
    try:
        _stale, _reason = _old_week_entry_stale_reason(
            state, entry, self_job_id)
    except Exception:
        return " [old-week-skip: jaanch-giri]"
    return f" [old-week-skip: {_reason}]"


def gate(state, channel, script="", visual="", audio="", hook="", topic="",
         structure=None, title="", caption="", cta="", kind="",
         master_id="", derivative_of="", self_job_id="", self_post_id="",
         _ledger_prevalidated=False):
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

    # validate state shapes first (fail closed); record() se
    # aaya ho toh wahi jaanch abhi ho chuki hai, state badla nahi.
    if not _ledger_prevalidated:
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

    # Corrupt entry quarantine mein alag — ek poison entry sab
    # band na kare; apni corrupt entry fail-closed rahegi.
    # _ledger_prevalidated sirf record() deta hai, jisne wahi
    # own/channel se abhi quarantine+validate kiya hai aur beech
    # mein ledger badla nahi — dohra pass hatana hai, kasauti nahi.
    if _ledger_prevalidated:
        _quarantined = 0
    else:
        _quarantined, ok, err = _quarantine_and_validate(
            state, own_job_id=self_job_id, channel=channel)
        if not ok:
            return _bad_ledger()

    best = None
    _stale_cache = {}
    for e in _last60(state, channel):
        # Apna hi record (wahi job retry, ya wahi post ka
        # derivative — photo/song ek hi post) duplicate nahi hai
        # (nightly #24: reserve self-skip tha par record() ke
        # andar gate bina self jaankari chalta tha, photo upload
        # ke baad "record returned non-ok" blocked; song par
        # pehla legacy match derivative entry tha, gate wahi
        # break karke self entry tak pahuncha hi nahi).
        # Dusre post ka duplicate ab bhi blocked.
        if self_job_id and str(e.get("job_id") or "") == str(self_job_id):
            continue
        if (self_post_id
                and _entry_post_id(state, e) == str(self_post_id)
                and (_is_cross_kind_derivative(kind, e.get("kind"))
                     # Legacy rows used the post's stable id as the job id.
                     # Permit that exact id-only resume, but not a fresh j2
                     # job merely because it points at the same post.
                     or (self_job_id
                         and str(self_job_id) == str(self_post_id)))):
            continue
        # Run #55/#58: purana job blocked pada tha, file/media
        # kahin nahi, phir bhi uski ledger entry naye kaam ko
        # hamesha rok rahi thi — pehle photo_post, run #58 mein
        # kind=reel wali snap-song-2026-W51 entry (skip sirf
        # derivative kind par tha, fresh regen script badal hi
        # nahi sakta tha kyunki lyrics owner ke hain). Jo
        # content kabhi bana/publish hi nahi hua, woh duplicate
        # nahi hai — kind koi bhi ho, legacy ya near-duplicate
        # dono par. Run #60 stale v2: QA/WAITING koshish,
        # preview-only media, partial song package bhi adhoori
        # koshish hai; done/approval/published/preview-bina
        # media wali entry ab bhi poori taakat se rokegi
        # (_legacy_entry_stale sakht hai).
        _stale_key = (str(e.get("job_id") or ""),
                      str(e.get("post_id") or ""))
        if _stale_key not in _stale_cache:
            _stale_cache[_stale_key] = _legacy_entry_stale(state, e)
        if _stale_cache[_stale_key]:
            continue
        if _nonready_song_for_other_job(state, e, self_job_id):
            continue
        # Run #71: purane hafte ki stale/orphan entry (W51 script
        # signature) naye hafte ke candidate ko gate par bhi na
        # roke — wahi sakht _old_week_entry_stale kasauti jo
        # audio/media par thi (published/READY/done/package
        # hard block barkarar). Gate par ye wiring gayab thi,
        # isliye snap short fresh-reserve par takrata raha.
        if self_job_id and _old_week_entry_stale(state, e, self_job_id):
            continue
        _lm_fields = _legacy_match_fields(filled, e)
        if _lm_fields and _derivative_legacy_skip(kind, e, _lm_fields):
            continue
        if _lm_fields:
            _lm_detail = (
                "legacy signature match: "
                + "+".join(_lm_fields)
                + f" purane job {e.get('job_id') or '?'}"
                + f" ({e.get('kind') or 'kind?'}) se takraya"
                + " — wahi content dobara band, naya content do"
                + _old_week_skip_diag(state, e, self_job_id))
            best = {
                "verdict": "EXACT_DUPLICATE", "allowed": False,
                "allowed_as_derivative": False,
                "allowed_as_new_master": False,
                "reason_code": "EXACT_DUPLICATE",
                "reason_detail": _lm_detail,
                "matched_creative_id": e.get("creative_id") or e.get("job_id"),
                "matched_job_id": e.get("job_id"),
                "similarity": 1.0, "dimension_scores": {},
                "missing_dimensions": [],
                "reasons": [_lm_detail],
                "policy_version": POLICY_VERSION,
                "fingerprint_version": FP_SCHEMA_VERSION,
            }
            break
        hist_fp = e.get("_fp")
        if not hist_fp:
            if _legacy_match(filled, e):
                _lm_detail = (
                    "legacy signature match: "
                    + "+".join(_legacy_match_fields(filled, e))
                    + f" purane job {e.get('job_id') or '?'}"
                    + f" ({e.get('kind') or 'kind?'}) se takraya"
                    + " — wahi content dobara band, naya content do"
                    + _old_week_skip_diag(state, e, self_job_id))
                best = {
                    "verdict": "EXACT_DUPLICATE",
                    "allowed": False,
                    "allowed_as_derivative": False,
                    "allowed_as_new_master": False,
                    "reason_code": "EXACT_DUPLICATE",
                    "reason_detail": _lm_detail,
                    "matched_creative_id": e.get("creative_id") or e.get("job_id"),
                "matched_job_id": e.get("job_id"),
                    "similarity": 1.0,
                    "dimension_scores": {},
                    "missing_dimensions": [d for d in WEIGHTS if not _dim_available(filled["_fp"].get(d + "_fingerprint"))],
                    "reasons": [_lm_detail],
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
        v.setdefault("matched_job_id", e.get("job_id"))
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
            "matched_job_id": best.get("matched_job_id"),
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
        **({"quarantined": _quarantined} if _quarantined else {}),
    }

def record(state, channel, job_id="", master_id="", derivative_of="", candidate_bag=None, post_id="", reserved=False, **kw):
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

    # Corrupt entry quarantine (apni entry fail-closed) +
    # validate ledger ek pass mein, duplicate check se pehle
    _moved, ok, err = _quarantine_and_validate(
        state, own_job_id=job_id, channel=channel)
    if not ok:
        return _bad_ledger()

    # duplicate check before gate (idempotent retry)
    led = state.get("noveltyLedger") if isinstance(state, dict) else None
    if not isinstance(led, list):
        led = []
    _dup_entry = next(
        (e for e in led if isinstance(e, dict)
         and e.get("job_id") == job_id
         and e.get("channel") == channel), None) if job_id else None
    if _dup_entry is not None:
        # A38: same id par ALAG content bhi ok mil jata tha.
        # Script fingerprint mel na khaye toh blocked; wahi
        # content idempotent retry hi rahega.
        _old_sig = _dup_entry.get("sig") or {}
        _old_script = _dup_entry.get("script_sig") or (
            _old_sig.get("script_sig")
            if isinstance(_old_sig, dict) else None)
        _new_script_text = kw.get("script", "")
        if _old_script and _new_script_text:
            try:
                _new_sig = candidate(script=_new_script_text)
                _new_script = _new_sig.get("script_sig") \
                    if isinstance(_new_sig, dict) else None
            except Exception:
                _new_script = None
            if _new_script and _new_script != _old_script:
                return _blocked_generic(
                    detail="same job_id par alag script — "
                           "duplicate id content takkar")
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

    if reserved:
        # Novelty faisla reserve par ho chuka, lifecycle lease commit
        # par verify ho chuka — commit par gate dobara chalana wahi
        # kaam rok deta tha jo generation ke baad record tak aaya
        # (nightly #25 song legacy signature blocked). Yahan sirf
        # candidate banao; shape/ledger/bag validation barkarar.
        # Direct record() (reserved=False) par gate pura chalega.
        try:
            filled = candidate(
                kw.get("script", ""), kw.get("visual", ""),
                kw.get("audio", ""), kw.get("hook", ""),
                kw.get("topic", ""), kw.get("structure"),
                kw.get("title", ""), kw.get("caption", ""),
                kw.get("cta", ""), kw.get("kind", ""))
        except (TypeError, ValueError) as exc:
            return {"ok": False, "status": "blocked",
                    "wajah": f"NOVELTY_CHECK_BLOCKED — invalid input: {exc}",
                    "verdict": "NOVELTY_CHECK_BLOCKED", "allowed": False,
                    "policy_version": POLICY_VERSION,
                    "fingerprint_version": FP_SCHEMA_VERSION}
        r = {"ok": True, "status": "ok", "wajah": "", "sig": filled,
             "verdict": "DISTINCT", "allowed": True,
             "allowed_as_derivative": False,
             "allowed_as_new_master": True,
             "candidate_id": filled["candidate_id"],
             "matched_creative_id": None,
             "reason_code": "DISTINCT",
             "reason_detail": "reserved commit",
             "dimension_scores": {}, "missing_dimensions": [],
             "policy_version": POLICY_VERSION,
             "fingerprint_version": FP_SCHEMA_VERSION}
    else:
        r = gate(state, channel, master_id=master_id,
                 self_job_id=job_id, self_post_id=str(post_id or ""),
                 _ledger_prevalidated=True, **kw)
        if not r["ok"] and not (master_id and r.get("allowed_as_derivative")):
            return r
        if master_id and r.get("allowed_as_derivative"):
            r = {**r, "ok": True, "status": "derivative"}

    # validate candidate_bag against gate-computed sigs/fps
    ok, bagerr = _validate_candidate_bag(candidate_bag, r["sig"], channel, kw)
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
        "candidate_fingerprint": _stored_fp(
            (candidate_bag or {}).get("_fp"), r["sig"].get("_fp")),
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
        entry = {"channel": channel, "job_id": job_id,
                 "post_id": str(post_id or ""), "seq": seq,
                 "creative_id": event["creative_id"], "kind": kw.get("kind", ""),
                 **{k: v for k, v in r["sig"].items() if k != "_fp"},
                 **{k: v for k, v in _bag.items()
                    if k.endswith("_sig") and isinstance(v, str)},
                 "_fp": _stored_fp(_bag.get("_fp"), r["sig"]["_fp"])}
        led.append(entry)
        if len(led) > MAX_LEGACY_LEDGER:
            del led[:-MAX_LEGACY_LEDGER]

    return r

def reserve_candidate(state, channel, **kw):
    """A29: stub band — asal lifecycle reserve (fail-closed wahi)."""
    try:
        try:
            from novelty_lifecycle import reserve as _reserve
        except ImportError:
            from .novelty_lifecycle import reserve as _reserve
        cand = candidate(channel=channel, **{
            k: v for k, v in kw.items()
            if k in ("script", "visual", "audio", "hook", "topic",
                     "kind")})
        return _reserve(
            state, channel=channel,
            job_id=str(kw.get("job_id") or ""),
            candidate_fp=cand.get("_fp") or {},
            now_iso=str(kw.get("now_iso") or ""),
            ttl_seconds=int(kw.get("ttl_seconds") or 3600))
    except Exception as e:
        return {"ok": False, "status": "blocked",
                "wajah": f"reserve fail: {type(e).__name__}: {e}"[:300],
                "verdict": "NOVELTY_CHECK_BLOCKED", "allowed": False,
                "policy_version": POLICY_VERSION,
                "fingerprint_version": FP_SCHEMA_VERSION}

def release_reservation(state, reservation_id, reason="owner",
                        now_iso=""):
    try:
        try:
            from novelty_lifecycle import release as _release
        except ImportError:
            from .novelty_lifecycle import release as _release
        import datetime as _dt
        return _release(
            state, reservation_id, reason,
            now_iso or _dt.datetime.now(
                _dt.timezone.utc).isoformat())
    except Exception as e:
        return {"ok": False, "status": "blocked",
                "wajah": f"release fail: {type(e).__name__}: {e}"[:300]}
