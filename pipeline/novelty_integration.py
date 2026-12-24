# ======================================================================
# pipeline/novelty_integration.py
# Phase-3 / Bulk-3 integration layer (DRAFT ONLY)
# Offline only. Fail-closed. No posting. No raw scripts stored.
# ======================================================================

import copy
import hashlib
import json
import uuid
from datetime import datetime, timezone

# ----------------------------------------------------------------------
# Lazy imports (mockable in tests)
# ----------------------------------------------------------------------
_manifest_gate = None
_manifest_record = None
_lifecycle_reserve = None
_lifecycle_commit = None
_lifecycle_release = None
_registry_candidate = None


def _get_manifest_gate():
    global _manifest_gate
    if _manifest_gate is None:
        try:
            from novelty_registry import gate as _g
            _manifest_gate = _g
        except ImportError:
            from .novelty_registry import gate as _g
            _manifest_gate = _g
    return _manifest_gate


def _get_manifest_record():
    global _manifest_record
    if _manifest_record is None:
        try:
            from novelty_registry import record as _r
            _manifest_record = _r
        except ImportError:
            from .novelty_registry import record as _r
            _manifest_record = _r
    return _manifest_record


def _get_lifecycle_reserve():
    global _lifecycle_reserve
    if _lifecycle_reserve is None:
        try:
            from novelty_lifecycle import reserve as _r
            _lifecycle_reserve = _r
        except ImportError:
            from .novelty_lifecycle import reserve as _r
            _lifecycle_reserve = _r
    return _lifecycle_reserve


def _get_lifecycle_commit():
    global _lifecycle_commit
    if _lifecycle_commit is None:
        try:
            from novelty_lifecycle import commit_generated as _c
            _lifecycle_commit = _c
        except ImportError:
            from .novelty_lifecycle import commit_generated as _c
            _lifecycle_commit = _c
    return _lifecycle_commit


def _get_lifecycle_release():
    global _lifecycle_release
    if _lifecycle_release is None:
        try:
            from novelty_lifecycle import release as _r
            _lifecycle_release = _r
        except ImportError:
            from .novelty_lifecycle import release as _r
            _lifecycle_release = _r
    return _lifecycle_release


def _get_registry_candidate():
    global _registry_candidate
    if _registry_candidate is None:
        try:
            from novelty_registry import candidate as _c
            _registry_candidate = _c
        except ImportError:
            from .novelty_registry import candidate as _c
            _registry_candidate = _c
    return _registry_candidate


def canonicalize_any(text):
    """Expose canonicalization locally, but only for hashing; never store raw."""
    try:
        from novelty_fingerprints import canonicalize_text
    except ImportError:
        from .novelty_fingerprints import canonicalize_text
    return canonicalize_text(text if text else "")


# ----------------------------------------------------------------------
# Shingle helpers
# ----------------------------------------------------------------------
SHINGLE_K = 3
SHINGLE_CAP = 256
MINHASH_COUNT = 64
MINHASH_SEED = 42


def shingle_hashes(canon_text):
    """Sorted unique 8-hex truncated sha256 of token-shingles. Cap 256."""
    if not isinstance(canon_text, str) or not canon_text:
        return []
    try:
        from novelty_fingerprints import token_shingles
    except ImportError:
        from .novelty_fingerprints import token_shingles
    out = set()
    for sh in token_shingles(canon_text, n=SHINGLE_K):
        if isinstance(sh, (tuple, list)):
            st = " ".join(str(x) for x in sh)
        else:
            st = str(sh)
        h = hashlib.sha256(st.encode("utf-8")).hexdigest()[:8]
        out.add(h)
        if len(out) >= SHINGLE_CAP:
            break
    return sorted(out)


def minhash_list(canon_text):
    """List of 64 uint32 from minhash_signature."""
    if not isinstance(canon_text, str) or not canon_text:
        return [0] * MINHASH_COUNT
    try:
        from novelty_fingerprints import minhash_signature
    except ImportError:
        from .novelty_fingerprints import minhash_signature
    sig = minhash_signature(canon_text, num_hashes=MINHASH_COUNT, seed=MINHASH_SEED)
    return [int(x) % (2**32) for x in sig]


def shingle_jaccard(a_hashes, b_hashes):
    if not isinstance(a_hashes, (list, set, frozenset)) or not isinstance(b_hashes, (list, set, frozenset)):
        return 0.0
    if not a_hashes or not b_hashes:
        return 0.0
    sa = {x for x in a_hashes if isinstance(x, str)}
    sb = {x for x in b_hashes if isinstance(x, str)}
    inter = len(sa & sb)
    union = len(sa | sb)
    if union == 0:
        return 0.0
    return inter / union


# ----------------------------------------------------------------------
# Field coercion helpers
# ----------------------------------------------------------------------
def _coerce_str(v):
    """Coerce any value to str for fingerprint dims."""
    if v is None:
        return ""
    if isinstance(v, str):
        return v
    if isinstance(v, (list, tuple)):
        return " ".join(str(x) for x in v if isinstance(x, (str, int, float)))[:4000]
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return str(v)
    try:
        return json.dumps(v, sort_keys=True, ensure_ascii=False)[:4000]
    except Exception:
        return ""


def _structure_list(it):
    s = it.get("structure")
    if isinstance(s, (list, tuple)):
        return list(s)
    return None


# ----------------------------------------------------------------------
# Candidate building / attach_shingles
# ----------------------------------------------------------------------
FIELD_MAP = {
    "script": lambda it: _coerce_str(it.get("script") or it.get("lyrics") or it.get("lines") or it.get("topic") or ""),
    "visual": lambda it: _coerce_str(it.get("visual_prompt") or it.get("image_prompt") or it.get("visual_source")
                                     or it.get("style") or it.get("recipe") or it.get("thumbnail_title") or ""),
    "audio":  lambda it: _coerce_str(it.get("audio_prompt") or it.get("musicSource") or it.get("music_source")
                                     or it.get("voice") or ""),
    "hook":   lambda it: _coerce_str(it.get("hook_line") or it.get("title") or ""),
    "topic":  lambda it: _coerce_str(it.get("topic") or it.get("title") or ""),
    "structure": _structure_list,
    "title":  lambda it: _coerce_str(it.get("title") or ""),
    "caption": lambda it: _coerce_str(it.get("caption") or ""),
    "cta":    lambda it: _coerce_str(it.get("cta") or ""),
}


# Constant-field saafai (21 Dec takkar hole): ye moolya har job
# par ek jaise hote hain — candidate mein ghusein toh legacy sig
# kisi bhi purane job se takra kar naya kaam band kar deta hai.
_CONSTANT_FIELD_VALUES = {
    "concept_demo", "ai_photo_edit_filter", "mockup_concept",
    "pixabay / library", "pixabay", "library", "concept demo",
}


def _strip_constant_fields(fields, item):
    """Asal prompt na ho toh constant visual/audio candidate se
    bahar. Asal visual_prompt/audio_prompt kabhi nahi katega."""
    asal_visual = _coerce_str(
        item.get("visual_prompt") or item.get("image_prompt")).strip()
    if not asal_visual:
        visual = _coerce_str(fields.get("visual")).strip()
        source = _coerce_str(item.get("visual_source")).strip()
        if visual.lower() in _CONSTANT_FIELD_VALUES \
                or (source and visual == source):
            fields["visual"] = ""
    if not _coerce_str(item.get("audio_prompt")).strip():
        # musicSource/voice naam source-label hai, content nahi —
        # har job par wahi awaaz/source legacy takraav banata tha.
        fields["audio"] = ""
    return fields


def _candidate_fields(item, channel=""):
    """Novelty candidate ke asal field — ek hi source.

    Run #51 jad: seed job ka script placeholder ("SEED PENDING...")
    aur title ("Test reel...") har baar ek jaisa tha, aur gate
    koi ek field legacy sig match par block karta hai — isliye
    har naya test-reel purane job se takra kar blocked hota tha,
    asal script banne se pehle hi. Placeholder asal content nahi
    hai: seed job ka candidate uske iraade (topic + kind +
    format/occupation) se banega. Topic repeat ho toh ab bhi
    block hoga. Asal lyrics/lines hon toh wahi chalenge, kabhi
    override nahi. visual_source constant (concept_demo /
    ai_photo_edit_filter) bhi candidate nahi hai — asal
    visual_prompt ho toh wahi, warna topic-based visual.
    """
    fields = {name: FIELD_MAP[name](item) for name in
              ("script", "visual", "audio", "hook", "topic",
               "title", "caption", "cta")}
    fields["structure"] = FIELD_MAP["structure"](item)
    script_raw = _coerce_str(item.get("script"))
    asal_lines = _coerce_str(item.get("lyrics") or item.get("lines"))
    is_seed = (item.get("seed_placeholder") is True
               or script_raw.strip().upper().startswith(
                   "SEED PENDING"))
    if asal_lines.strip():
        # Asal lyrics/lines hi candidate hain, placeholder
        # script unhe kabhi nahi dabayega.
        fields["script"] = asal_lines
        return _strip_constant_fields(fields, item)
    if not is_seed:
        return _strip_constant_fields(fields, item)
    topic = _coerce_str(item.get("topic")).strip()
    kind = _coerce_str(item.get("reel_kind")
                       or item.get("generation_kind")
                       or item.get("kind")).strip()
    # Run #55: iraada sirf topic+kind tha -- alag din/hafta ke
    # seed ek hi fingerprint par takra kar 14 job blocked hue.
    # Week/date slot iraade ka hissa hai: wahi topic wahi din
    # duplicate ab bhi blocked, doosra din naya iraada hai;
    # published duplicate ledger cooldown se ab bhi rukega.
    import re as _re_slot
    _req = _coerce_str(item.get("requested_at")).strip()
    if not _re_slot.fullmatch(r"\d{4}-\d{2}-\d{2}", _req):
        _req = ""  # timestamp seed ko unique karke script rok na khaye
    _slot = " ".join(x for x in (
        _coerce_str(item.get("week_key")).strip(), _req) if x)
    iraada = " ".join(x for x in (topic, kind, _slot) if x).strip()
    if not iraada:
        return fields
    fields["script"] = iraada
    fields["hook"] = topic or iraada
    fields["title"] = topic or iraada
    fields["caption"] = topic or iraada
    fields["topic"] = topic or iraada
    asal_visual = _coerce_str(item.get("visual_prompt")
                              or item.get("image_prompt")).strip()
    if asal_visual:
        fields["visual"] = asal_visual
    else:
        visual_bits = [topic, kind,
                       _coerce_str(item.get("format_label")
                                   or item.get("format")).strip(),
                       _coerce_str(item.get("occupation")).strip(),
                       _coerce_str(item.get("service")).strip(),
                       _coerce_str(item.get("problem")).strip()]
        fields["visual"] = " ".join(
            x for x in visual_bits if x).strip()
    # Placeholder job ki awaaz abhi bani nahi — voice naam constant
    # hota hai, woh bhi legacy takraav banata tha.
    fields["audio"] = _coerce_str(item.get("audio_prompt")).strip()
    return fields


def _dim_value(fp, dim_name):
    d = fp.get(dim_name + "_fingerprint")
    if isinstance(d, dict):
        return d.get("value")
    if isinstance(d, str):
        return d
    return None


def attach_shingles(candidate_bag, script, hook, topic=None, demo=None, cta=None):
    """
    Attach shingle hashes + minhash to _fp dims (script_fingerprint/hook_fingerprint,
    plus topic_fingerprint/metadata_fingerprint for RamTech). Never stores raw text.
    """
    if not isinstance(candidate_bag, dict):
        raise ValueError("candidate_bag must be dict")
    fp = candidate_bag.get("_fp")
    if not isinstance(fp, dict):
        raise ValueError("candidate_bag missing _fp dict")
    script, hook = _coerce_str(script), _coerce_str(hook)
    topic = _coerce_str(topic) if topic is not None else None
    demo = _coerce_str(demo) if demo is not None else None
    cta = _coerce_str(cta) if cta is not None else None

    def _store(dim_name, text):
        if not text:
            return
        canon = canonicalize_any(text)
        hashes = shingle_hashes(canon)
        mh = minhash_list(canon)
        fp_dim = dim_name + "_fingerprint"
        dim = fp.get(fp_dim)
        if dim is None:
            dim = {}
            fp[fp_dim] = dim
        elif isinstance(dim, str):
            fp[fp_dim] = {"value": dim}
            dim = fp[fp_dim]
        elif not isinstance(dim, dict):
            fp[fp_dim] = {"value": str(dim)}
            dim = fp[fp_dim]
        if "value" not in dim:
            dim["value"] = ""
        dim["shingle_hashes"] = hashes
        dim["minhash"] = mh

    # 1) script/hook (always applied)
    _store("script", script)
    _store("hook", hook)

    # 2) ramtech dims: topic -> topic_fingerprint, demo/cta -> metadata_fingerprint
    _store("topic", topic)
    meta_parts = []
    if demo is not None:
        meta_parts.append(demo)
    if cta is not None:
        meta_parts.append(cta)
    if meta_parts:
        _store("metadata", " ".join(meta_parts))

    return candidate_bag


def build_candidate(item, channel):
    """
    Build candidate bag using the same field mapping as generation_jobs.
    RamTech additionally maps topic / demo / cta into topic/metadata/cta dims.
    """
    if not isinstance(item, dict):
        raise ValueError("item must be dict")
    if not isinstance(channel, str) or not channel.strip():
        raise ValueError("channel must be non-empty str")
    _f = _candidate_fields(item, channel)
    script = _f["script"]
    visual = _f["visual"]
    audio = _f["audio"]
    hook = _f["hook"]
    topic = _f["topic"]
    structure = _f["structure"]
    title = _f["title"]
    caption = _f["caption"]
    cta = _f["cta"]
    kind = (item.get("kind") or item.get("generation_kind")
            or item.get("reel_kind") or "")
    cand = _get_registry_candidate()(script, visual, audio, hook, topic, structure,
                                     title, caption, cta, kind)
    if channel == "ramtech":
        # visual_source constant (concept_demo) demo sig nahi
        # banega — saaf kiya visual hi demo hai.
        demo = visual
        attach_shingles(cand, script, hook, topic=topic, demo=demo, cta=cta)
    else:
        attach_shingles(cand, script, hook)
    return cand


# ----------------------------------------------------------------------
# Near-duplicate detection (shingle + legacy exact fallback)
# ----------------------------------------------------------------------
_BLOCK_VERDICT = {
    "verdict": "blocked", "allowed": False, "similarity": 1.0,
    "dimension_scores": {}, "reasons": ["fail-closed: malformed ledger"],
    "matched_creative_id": None, "policy_version": "novelty-v1", "legacy": False,
}


def near_duplicate_check(candidate_bag, state, channel, exclude_job_ids=(),
                         candidate_job_id=""):
    if not isinstance(state, dict) or not isinstance(candidate_bag, dict):
        return dict(_BLOCK_VERDICT)
    if not isinstance(channel, str) or not channel.strip():
        return dict(_BLOCK_VERDICT)
    if not isinstance(candidate_bag.get("_fp"), dict):
        return dict(_BLOCK_VERDICT)
    ledger = state.get("noveltyLedger")
    if not isinstance(ledger, list):
        return dict(_BLOCK_VERDICT)
    # Corrupt entry quarantine mein alag (apni entry fail-closed)
    # — ek poison entry near-duplicate jaanch sab ke liye band
    # na kare. Import fail par purana sakht vyavhaar.
    try:
        try:
            from novelty_registry import \
                quarantine_corrupt_ledger as _quarantine
        except ImportError:
            from .novelty_registry import \
                quarantine_corrupt_ledger as _quarantine
        _quarantine(state, own_job_id=candidate_job_id,
                    channel=channel)
        ledger = state.get("noveltyLedger")
        if not isinstance(ledger, list):
            return dict(_BLOCK_VERDICT)
    except Exception:
        pass  # C49:OPTIONAL-IMPORT
    if any(not isinstance(e, dict) for e in ledger):
        return dict(_BLOCK_VERDICT)

    entries = [e for e in ledger if e.get("channel") == channel]
    for e in entries:
        if "_fp" in e and not isinstance(e.get("_fp"), dict):
            return dict(_BLOCK_VERDICT)
        if "_fp" not in e and not any(k.endswith("_sig") for k in e):
            return dict(_BLOCK_VERDICT)
    # A34: ek window paribhasha (registry)
    try:
        try:
            from novelty_registry import window_entries as _we
        except ImportError:
            from .novelty_registry import window_entries as _we
        last60 = _we(ledger, channel)
    except Exception:
        last60 = entries[-60:] if len(entries) > 60 else entries

    cand_fp = candidate_bag.get("_fp", {})
    def _hashes(dim):
        d = cand_fp.get(dim + "_fingerprint")
        h = d.get("shingle_hashes") if isinstance(d, dict) else None
        return [x for x in h if isinstance(x, str)] if isinstance(h, list) else []
    cand_script_h = _hashes("script")
    cand_hook_h = _hashes("hook")
    cand_script_val = _dim_value(cand_fp, "script")
    cand_hook_val = _dim_value(cand_fp, "hook")
    cand_visual_val = _dim_value(cand_fp, "visual")
    cand_audio_val = _dim_value(cand_fp, "audio")

    # Legacy sig key mapping per channel
    if channel == "ramtech":
        legacy_map = {
            "script": ["topic_sig"],
            "hook": ["hook_sig"],
            "visual": ["demo_sig"],
            "audio": [],
            "metadata": ["demo_sig", "cta_sig"],
        }
    else:
        legacy_map = {
            "script": ["script_sig"],
            "hook": ["hook_sig"],
            "visual": ["visual_sig"],
            "audio": ["audio_sig"],
            "metadata": [],
        }

    best_sim = 0.0
    matched_id = None
    matched_reason = ""
    legacy_match = False
    dim_scores = {"script": 0.0, "hook": 0.0}

    _exclude = {str(x) for x in (exclude_job_ids or ()) if x}
    for e in last60:
        if not isinstance(e, dict):
            return dict(_BLOCK_VERDICT)
        # Wahi job / wahi post ka derivative apne hi record se
        # duplicate nahi hai (nightly #23 jad).
        if str(e.get("job_id") or "") in _exclude:
            continue
        # Run #58: jo purana job kabhi bana/publish hi nahi hua
        # (dono copy blocked/failed, media/approval kahin nahi),
        # uski entry near-duplicate par bhi nahi rokegi — warna
        # gate stale-skip ke baad yahi doosri jaanch wahi script
        # takraav dobara khada kar deti thi. Import fail ho toh
        # skip nahi (fail-closed, rok barkarar).
        try:
            try:
                from novelty_registry import stale_entry_skip as _ses
            except ImportError:
                from .novelty_registry import stale_entry_skip as _ses
            if _ses(state, e, candidate_job_id):
                continue
        except Exception:
            pass  # C49:OPTIONAL-IMPORT
        # Derivative entry (photo/thumbnail) master candidate ko
        # near-duplicate par bhi block nahi karegi (nightly #25);
        # asal master duplicate scan mein aage pakda jayega.
        _entry_kind = str(e.get("kind") or "").strip().lower()
        _candidate_kind = str(candidate_bag.get("kind") or "").strip().lower()
        if _entry_kind in ("photo_post", "thumbnail", "image") and \
                _candidate_kind in (
                    "song", "song_reel", "song_master", "song_video",
                    "gaana", "gaana_video", "reel", "video", "long_video"):
            continue
        e_fp = e.get("_fp")
        e_script_h = []
        e_hook_h = []
        e_exact_map = {}

        if isinstance(e_fp, dict):
            e_script = e_fp.get("script_fingerprint")
            e_hook = e_fp.get("hook_fingerprint")
            if isinstance(e_script, dict):
                e_script_h = [x for x in (e_script.get("shingle_hashes") or []) if isinstance(x, str)] if isinstance(e_script.get("shingle_hashes"), list) else []
                e_exact_map["script"] = e_script.get("value")
            elif isinstance(e_script, str):
                e_exact_map["script"] = e_script
            if isinstance(e_hook, dict):
                e_hook_h = [x for x in (e_hook.get("shingle_hashes") or []) if isinstance(x, str)] if isinstance(e_hook.get("shingle_hashes"), list) else []
                e_exact_map["hook"] = e_hook.get("value")
            elif isinstance(e_hook, str):
                e_exact_map["hook"] = e_hook
            e_visual = e_fp.get("visual_fingerprint")
            if isinstance(e_visual, dict):
                e_exact_map["visual"] = e_visual.get("value")
            elif isinstance(e_visual, str):
                e_exact_map["visual"] = e_visual
            e_audio = e_fp.get("audio_fingerprint")
            if isinstance(e_audio, dict):
                e_exact_map["audio"] = e_audio.get("value")
            elif isinstance(e_audio, str):
                e_exact_map["audio"] = e_audio
            e_meta = e_fp.get("metadata_fingerprint")
            if isinstance(e_meta, dict):
                e_exact_map["metadata"] = e_meta.get("value")
            elif isinstance(e_meta, str):
                e_exact_map["metadata"] = e_meta
        else:
            # Legacy entry: collect *_sig keys
            for key, sig_keys in legacy_map.items():
                for sig_key in sig_keys:
                    if sig_key in e:
                        e_exact_map[key] = e.get(sig_key)
                        break
            if not e_exact_map:
                # No recognizable fingerprint data; skip
                continue

        # Shingle similarity
        sim_s = shingle_jaccard(cand_script_h, e_script_h) if cand_script_h and e_script_h else 0.0
        sim_h = shingle_jaccard(cand_hook_h, e_hook_h) if cand_hook_h and e_hook_h else 0.0
        sim = max(sim_s, sim_h)

        # Exact comparisons
        for key, cand_val in (("script", cand_script_val), ("hook", cand_hook_val),
                              ("visual", cand_visual_val), ("audio", cand_audio_val),
                              ("metadata", _dim_value(cand_fp, "metadata"))):
            entry_val = e_exact_map.get(key)
            if entry_val and cand_val and entry_val == cand_val and cand_val != "NOT_AVAILABLE":  # Muse splice bulk3
                if sim < 1.0:
                    sim = 1.0
                legacy_match = True
                if not matched_reason:
                    matched_reason = f"legacy exact {key} duplicate"

        # Muse splice bulk3: legacy entries store 16hex *_sig; compare bag legacy sigs
        if not isinstance(e_fp, dict):
            for _k in ("script_sig", "hook_sig", "visual_sig", "audio_sig"):
                if e.get(_k) and candidate_bag.get(_k) and e.get(_k) == candidate_bag.get(_k):
                    sim = 1.0
                    legacy_match = True
                    matched_reason = f"legacy exact {_k} duplicate"
        if sim > best_sim:
            best_sim = sim
            matched_id = e.get("job_id") or e.get("creative_id") or e.get("id")
            dim_scores = {"script": sim_s, "hook": sim_h}
            if not matched_reason:
                matched_reason = "similarity"

    # Verdict mapping
    if best_sim >= 0.90:
        verdict = "EXACT_DUPLICATE" if legacy_match else "NEAR_DUPLICATE"
        allowed = False
    elif best_sim >= 0.80:
        verdict = "HOLD"
        allowed = False
    elif best_sim >= 0.65:
        verdict = "TOPIC_OVERLAP"
        allowed = True
    else:
        verdict = "DISTINCT"
        allowed = True

    if not matched_reason:
        matched_reason = f"similarity {best_sim:.2f}"

    return {
        "verdict": verdict,
        "reason_code": verdict,  # A39 ek wajah-code
        "allowed": allowed,
        "similarity": best_sim,
        "dimension_scores": dim_scores,
        "reasons": [matched_reason],
        "matched_creative_id": matched_id,
        "policy_version": "novelty-v1",
        "legacy": legacy_match,
    }


# ----------------------------------------------------------------------
# Reservation lifecycle wrappers
# ----------------------------------------------------------------------
def _reservation_status(state, reservation_id):
    if not isinstance(state, dict):
        return None
    reservs = state.get("noveltyReservations")
    if not isinstance(reservs, list):
        return None
    for r in reservs:
        if isinstance(r, dict) and r.get("reservation_id") == reservation_id:
            return r.get("status")
    return None


def _not_expired(expires_at, now_iso):
    try:
        exp = datetime.fromisoformat(str(expires_at).replace("Z", "+00:00"))
        now = datetime.fromisoformat(str(now_iso).replace("Z", "+00:00"))
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        return exp > now
    except Exception:
        return False


def _item_script_text(item):
    for field in ("script", "lyrics"):
        value = item.get(field)
        if isinstance(value, str) and value.strip():
            return value
    lines = item.get("lines")
    if isinstance(lines, (list, tuple)):
        return " ".join(str(x) for x in lines
                        if isinstance(x, str))
    return ""


def _supersede_candidates(state, item, channel, job_id, cand,
                          cand_script):
    """Wahi script wali purani queued/QA/WAITING copy jo kabhi
    approval nahi gayi (run #60 reserve supersede).

    Pehchan do raaste se: ledger entry ka script_sig candidate
    se takraye, ya copy ka asal script/lyrics/lines candidate
    script se canon-mel khaye. Qualification registry ke
    _copies_never_approved(allow_queued=True) se hai — done/
    running/READY/APPROVED/POSTED, approval_pending/
    package_ready, published, preview-bina media, complete
    verified package, non-song artifact wali copy kabhi
    supersede nahi hogi. Wapas: [(ids, copies), ...] jahan
    copies (container, item) jode hain."""
    try:
        try:
            from novelty_registry import (
                _stale_copies, _copies_never_approved,
                _is_derivative_copy, _status_norm)
        except ImportError:
            from .novelty_registry import (
                _stale_copies, _copies_never_approved,
                _is_derivative_copy, _status_norm)
    except Exception:
        return []
    seeds = []
    cand_sig = str((cand or {}).get("script_sig") or "").lower()
    if cand_sig:
        for entry in state.get("noveltyLedger") or []:
            if not isinstance(entry, dict) \
                    or entry.get("channel") != channel:
                continue
            if str(entry.get("script_sig") or "").lower() \
                    != cand_sig:
                continue
            ids = {str(entry.get(k) or "")
                   for k in ("job_id", "post_id")}
            ids.discard("")
            if ids:
                seeds.append(ids)
    cand_canon = ""
    if cand_script:
        try:
            cand_canon = canonicalize_any(cand_script)
        except Exception:
            cand_canon = ""
    if cand_canon:
        for coll in ("generation_jobs", "posts"):
            for old in state.get(coll) or []:
                if not isinstance(old, dict) \
                        or _is_derivative_copy(old):
                    continue
                text = _item_script_text(old)
                if not text:
                    continue
                try:
                    if canonicalize_any(text) != cand_canon:
                        continue
                except Exception:
                    continue
                ids = {str(old.get("id") or ""),
                       str(old.get("post_id") or "")}
                ids.discard("")
                if ids:
                    seeds.append(ids)
    # Overlapping pehchan ek karo (wahi copy do seed se aaye toh
    # ek hi baar mark/restore ho).
    merged = []
    for ids in seeds:
        copies = _stale_copies(state, ids)
        if not copies:
            continue
        copy_keys = {id(it) for _c, it in copies}
        for slot in merged:
            if slot[2] & copy_keys:
                slot[0] |= ids
                slot[1] = _stale_copies(state, slot[0])
                slot[2] = {id(it) for _c, it in slot[1]}
                break
        else:
            merged.append([set(ids), copies, copy_keys])
    out = []
    for ids, copies, _keys in merged:
        # Apna hi job kabhi supersede nahi (retry hai).
        if any(str(it.get("id") or "") == str(job_id)
               for _c, it in copies):
            continue
        # Dusre channel ki copy haath nahi lagegi.
        if any(it.get("channel") not in (None, "", channel)
               for _c, it in copies):
            continue
        # Copy ka asal script badal chuka ho toh sig takraav ke
        # bawjud supersede nahi — woh ab alag content hai, use
        # maarna galat hoga (fail-closed).
        _script_badla = False
        if cand_canon:
            for _c, it in copies:
                if _is_derivative_copy(it):
                    continue
                _text = _item_script_text(it)
                if not _text:
                    continue
                try:
                    if canonicalize_any(_text) != cand_canon:
                        _script_badla = True
                except Exception:
                    _script_badla = True
        if _script_badla:
            continue
        if not _copies_never_approved(copies, allow_queued=True):
            continue
        # Supersede sirf queued/QA/WAITING atki copy ke liye hai;
        # blocked/failed stale-skip + sweep se pehle hi saaf hai.
        stuck = False
        for _c, it in copies:
            if _is_derivative_copy(it):
                continue
            song_wait = _status_norm(it.get("song_wait_status"))
            for status in (
                    _status_norm(it.get("generation_status")),
                    _status_norm(it.get("status")), song_wait,
                    _status_norm(it.get("generation_lifecycle"))):
                if status in ("queued", "qa_failed") or (
                        status and status.startswith(
                            "waiting_for_")) or (
                        status == "waiting" and song_wait
                        and song_wait.startswith("waiting_for_")):
                    stuck = True
        if stuck:
            out.append((ids, copies))
    return out


def reserve_before_generation(state, item, channel, job_id, now_iso, ttl_seconds=3600):
    # ttl_seconds: lifecycle commit ab expiry ke baad blocked hai, isliye
    # lambi generation wala caller bada ttl (1..86400) de sakta hai.
    if not isinstance(state, dict) or not isinstance(item, dict):
        return {"ok": False, "status": "blocked", "verdict": "error",
                "message": "malformed reserve input"}
    if not isinstance(channel, str) or not channel.strip() \
            or not isinstance(job_id, str) or not job_id.strip():
        return {"ok": False, "status": "blocked", "verdict": "error",
                "message": "malformed reserve input"}
    # Purani atki reservation saaf karo (16 Dec proof-fix): expire()
    # kahin call hi nahi hota tha, aur terminal (blocked/done/failed)
    # job ki reservation bhi 6h TTL tak zinda reh kar agle run ko
    # takraav par rok deti thi.
    try:
        try:
            from novelty_lifecycle import expire as _expire
        except ImportError:
            from .novelty_lifecycle import expire as _expire
        _expire(state, now_iso)
    except Exception:
        pass  # C49:OPTIONAL-IMPORT
    try:
        # Sweep dono copy alag (run #60): pehle dict[id]=status
        # mein posts copy generation_jobs copy ko overwrite kar
        # deti thi — blocked job + MAKING posts copy par
        # reservation atki rehti thi, aur queued job + blocked
        # posts copy par galti se chhoot sakti thi. Ab har copy
        # alag jaanchi jati hai: reservation tabhi chhoote jab
        # kam se kam ek copy terminal ho aur koi copy active
        # (queued/running/rendered) ya READY/APPROVED/POSTED na
        # ho; IDEA/SCRIPT/MAKING posts stage terminal job ko
        # nahi rokti.
        _sweep_terminal = {"blocked", "done", "failed",
                           "published", "waiting", "generated",
                           "released", "expired", "qa_failed"}
        _sweep_active = {"queued", "running", "rendered",
                         "ready", "approved", "posted"}
        _sweep_stage = {"idea", "script", "making", ""}
        _copies_by_id = {}
        for _cont in ("generation_jobs", "posts"):
            _items = state.get(_cont)
            if isinstance(_items, list):
                for _it in _items:
                    if not isinstance(_it, dict):
                        continue
                    for _key in {str(_it.get("id") or ""),
                                 str(_it.get("post_id") or "")}:
                        if _key:
                            _copies_by_id.setdefault(
                                _key, []).append(_it)
        _reservs0 = state.get("noveltyReservations")
        if isinstance(_reservs0, list):
            for _r in _reservs0:
                if not (isinstance(_r, dict)
                        and _r.get("status")
                        in ("RESERVED", "GENERATING")
                        and str(_r.get("job_id") or "") != job_id):
                    continue
                _copies = _copies_by_id.get(
                    str(_r.get("job_id") or "")) or []
                if not _copies:
                    continue  # copy-na-mile: fail-closed, rok
                _terminal_seen = False
                _sweep_ok = True
                for _it in _copies:
                    _statuses = {
                        str(_it.get(_f) or "").strip().lower()
                        for _f in ("generation_status", "status",
                                   "song_wait_status",
                                   "generation_lifecycle")}
                    _statuses.discard("")
                    if _statuses & _sweep_active:
                        _sweep_ok = False
                        break
                    if _statuses & _sweep_terminal or any(
                            _st.startswith("waiting_for_")
                            for _st in _statuses):
                        _terminal_seen = True
                    elif not _statuses <= _sweep_stage:
                        _sweep_ok = False
                        break
                if _sweep_ok and _terminal_seen:
                    _safe_release(state, _r.get("reservation_id"),
                                  "terminal_job_sweep", now_iso)
    except Exception:
        pass  # C49:OPTIONAL-FEATURE
    # Idempotent same-job retry: look for active reservation first.
    reservs = state.get("noveltyReservations")
    if isinstance(reservs, list):
        for r in reservs:
            if (isinstance(r, dict) and r.get("job_id") == job_id
                    and r.get("channel") == channel
                    and r.get("status") in ("RESERVED", "GENERATING")
                    and r.get("reservation_id")
                    and _not_expired(r.get("expires_at"), now_iso)):
                return {"ok": True,
                        "reservation_id": r.get("reservation_id"),
                        "lease_version": r.get("lease_version"),
                        "candidate": r.get("candidate"),
                        "already": True}

    # ---------- build candidate ----------
    try:
        cand = build_candidate(item, channel)
    except Exception as e:
        return {"ok": False, "status": "blocked", "verdict": "error",
                "message": "build_candidate failed"}

    # ---------- canonical gate ----------
    _cf = _candidate_fields(item, channel)
    script = _cf["script"]
    visual = _cf["visual"]
    audio = _cf["audio"]
    hook = _cf["hook"]
    master_id = item.get("master_id")
    # ---------- queued supersede (run #60) ----------
    # Wahi script wali purani queued/QA/WAITING copy jo kabhi
    # approval nahi gayi, naye reserve ko hamesha rok deti thi
    # (gate par queued sakht rok hai, reservation lifecycle par
    # takrati hai). Use blocked+superseded mark karke uski
    # reservation chhodo; reserve kisi bhi kadam par fail ho
    # toh purani copy + reservation snapshot se restore karo —
    # aadha supersede kabhi state mein nahi bachega.
    _superseded_ids = []
    _supersede_snapshot = None
    try:
        _sup_candidates = _supersede_candidates(
            state, item, channel, job_id, cand, script)
    except Exception:
        _sup_candidates = []
    if _sup_candidates:
        _snap_items = []
        _seen_snap = set()
        for _ids, _copies in _sup_candidates:
            for _coll, _it in _copies:
                if id(_it) not in _seen_snap:
                    _seen_snap.add(id(_it))
                    _snap_items.append((_it, copy.deepcopy(_it)))
        _supersede_snapshot = (
            _snap_items,
            copy.deepcopy(state.get("noveltyReservations"))
            if isinstance(state.get("noveltyReservations"), list)
            else None,
            copy.deepcopy(state.get("noveltyEvents"))
            if isinstance(state.get("noveltyEvents"), list)
            else None)
        try:
            from novelty_registry import \
                _is_derivative_copy as _is_deriv_copy
        except ImportError:
            try:
                from .novelty_registry import \
                    _is_derivative_copy as _is_deriv_copy
            except Exception:
                _is_deriv_copy = lambda _it: False
        for _ids, _copies in _sup_candidates:
            for _coll, _it in _copies:
                if _is_deriv_copy(_it):
                    continue
                _it["generation_status"] = "blocked"
                _it["generation_lifecycle"] = "blocked"
                _it["superseded"] = True
                _it["superseded_by"] = str(job_id)
                _it["superseded_at"] = str(now_iso)
                if _coll == "generation_jobs":
                    _it["status"] = "blocked"
                elif str(_it.get("status") or "").strip().lower() \
                        not in ("idea", "script", "making"):
                    _it["status"] = "MAKING"
                _superseded_ids.append(str(_it.get("id") or ""))
            for _r in state.get("noveltyReservations") or []:
                if (isinstance(_r, dict)
                        and _r.get("status")
                        in ("RESERVED", "GENERATING")
                        and str(_r.get("job_id") or "") in _ids
                        and str(_r.get("job_id") or "")
                        != str(job_id)):
                    _safe_release(state,
                                  _r.get("reservation_id"),
                                  "superseded", now_iso)
        _superseded_ids = sorted({x for x in _superseded_ids if x})

    def _restore_superseded():
        if _supersede_snapshot is None:
            return
        _snap_items, _snap_reservs, _snap_events = \
            _supersede_snapshot
        for _it, _orig in _snap_items:
            _it.clear()
            _it.update(copy.deepcopy(_orig))
        if _snap_reservs is not None and isinstance(
                state.get("noveltyReservations"), list):
            state["noveltyReservations"][:] = copy.deepcopy(
                _snap_reservs)
        if _snap_events is not None and isinstance(
                state.get("noveltyEvents"), list):
            state["noveltyEvents"][:] = copy.deepcopy(_snap_events)


    try:
        gate_res = _get_manifest_gate()(
            state, channel, script, visual, audio, hook,
            topic=_cf["topic"], title=_cf["title"],
            caption=_cf["caption"], cta=_cf["cta"],
            kind=str(item.get("kind") or item.get("generation_kind")
                     or item.get("reel_kind") or ""),
            master_id=str(master_id or ""),
            self_job_id=str(job_id),
            self_post_id=str(item.get("post_id") or item.get("id") or ""))
    except Exception as e:
        _restore_superseded()
        return {"ok": False, "status": "blocked", "verdict": "error",
                "message": "gate failed"}
    # Wahi job apna hi purana (legacy) record takraye toh ye retry
    # hai, duplicate nahi (nightly #22: song seed EXISTS queued/done
    # tha, legacy signature match par blocked, Groq call hi nahi hua).
    # Ek hi faisla: self-match par gate ki dono jaanch aur
    # near-duplicate skip; dusre job ka duplicate ab bhi blocked.
    _g0 = gate_res if isinstance(gate_res, dict) else {}
    _matched0 = str(_g0.get("matched_creative_id") or "")
    # Jad (nightly #23): ledger creative_id random uuid hai, gate
    # matched_creative_id mein wahi deta tha — job_id se kabhi
    # milta hi nahi tha, same-job retry har baar blocked. Asal
    # pehchan matched_job_id hai. Same post_id akela self-match nahi:
    # usi post ka doosra master render duplicate gate se guzrega.
    # Photo/song derivative exemption sirf kind-pair ke zariye
    # near_duplicate_check mein hota hai, blanket post-id bypass nahi.
    _matched_job = str(_g0.get("matched_job_id") or "")
    _self_match = bool(
        (_matched_job and _matched_job in (str(job_id), str(master_id or "")))
        or (_matched0 and _matched0 in (str(job_id), str(master_id or ""))))
    if not isinstance(gate_res, dict) or not gate_res.get("ok", False):
        if not _self_match:
            _restore_superseded()
            return {"ok": False, "status": _g0.get("status", "blocked"),
                    "verdict": _g0.get("verdict", "error"),
                    "message": _g0.get("wajah") or _g0.get("reason_detail")
                    or "gate returned non-ok", "gate": _g0}
    if not _self_match and not gate_res.get("allowed", False):
        if not (master_id and gate_res.get("allowed_as_derivative")):
            _restore_superseded()
            return {"ok": False, "status": gate_res.get("status", "blocked"),
                    "verdict": gate_res.get("verdict"), "message": gate_res.get("reasons", []),
                    "gate": gate_res}

    # ---------- near-duplicate check ----------
    _item_post = str(item.get("post_id") or item.get("id") or "")
    _candidate_kind = str(item.get("kind") or item.get("generation_kind")
                          or item.get("reel_kind") or "")
    _same_post_jobs = [str(job_id)]
    if master_id:
        _same_post_jobs.append(str(master_id))
    # Resolve a legacy ledger row's post_id through generation_jobs/posts.
    # Exclude it only for a real master<->visual derivative pair on the
    # same post, or the exact legacy stable-id resume (job_id == post_id).
    # A fresh same-kind job such as j2 on post p1 is never excluded.
    _legacy_stable_resume = bool(_item_post and str(job_id) == _item_post)
    try:
        try:
            from novelty_registry import (
                _entry_post_id as _ledger_post_id,
                _is_cross_kind_derivative as _cross_kind_derivative)
        except ImportError:
            from .novelty_registry import (
                _entry_post_id as _ledger_post_id,
                _is_cross_kind_derivative as _cross_kind_derivative)
        for _entry in state.get("noveltyLedger") or []:
            if (isinstance(_entry, dict)
                    and _entry.get("channel") == channel
                    and _entry.get("job_id")
                    and _ledger_post_id(state, _entry) == _item_post
                    and (_cross_kind_derivative(
                            _candidate_kind, _entry.get("kind"))
                         or _legacy_stable_resume)):
                _same_post_jobs.append(str(_entry["job_id"]))
    except Exception:
        # Do not broaden exclusions if legacy identity cannot be resolved.
        pass  # C49:OPTIONAL-IMPORT
    nd = {"allowed": True} if _self_match else near_duplicate_check(
        cand, state, channel, exclude_job_ids=tuple(_same_post_jobs),
        candidate_job_id=str(job_id))
    if not nd.get("allowed", False):
        _restore_superseded()
        return {"ok": False, "status": nd.get("verdict", "blocked"),
                "verdict": nd.get("verdict"), "message": nd.get("reasons", []),
                "near_duplicate": nd}

    # ---------- lifecycle reserve ----------
    try:
        try:
            from novelty_registry import strip_canon_fp as _strip_canon
        except ImportError:
            from .novelty_registry import strip_canon_fp as _strip_canon
        try:
            res = _get_lifecycle_reserve()(
                state, channel, job_id, _strip_canon(cand.get("_fp")),
                now_iso, ttl_seconds=ttl_seconds,
                derivative_of=_matched_job if _self_match else "")
        except TypeError:
            res = _get_lifecycle_reserve()(state, channel, job_id,
                                           _strip_canon(cand.get("_fp")), now_iso,
                                           ttl_seconds=ttl_seconds)
    except Exception as e:
        _restore_superseded()
        return {"ok": False, "status": "blocked", "verdict": "error",
                "message": "reserve failed"}
    if not res.get("ok"):
        _restore_superseded()
        return res

    res_id = res.get("reservation", {}).get("reservation_id") or res.get("reservation", {}).get("id")
    lease_ver = res.get("reservation", {}).get("lease_version")

    _out = {"ok": True,
            "reservation_id": res_id,
            "lease_version": lease_ver,
            "candidate": cand}
    if _superseded_ids:
        _out["superseded"] = _superseded_ids
    return _out


def commit_after_generation(state, reservation_id, lease_version, asset_sha,
                            now_iso, channel, job_id, candidate_bag, candidate_kwargs=None, post_id=""):  # Muse splice bulk3
    if not isinstance(state, dict):
        return {"ok": False, "status": "blocked", "phase": "commit",
                "reason": "malformed state"}
    # A36: TTL expiry par commit blocked, wajah saaf (6h lease)
    for _r in state.get("noveltyReservations") or []:
        if isinstance(_r, dict) and _r.get(
                "reservation_id") == reservation_id and not _not_expired(
                _r.get("expires_at"), now_iso):
            return {"ok": False, "status": "blocked",
                    "phase": "commit",
                    "reason_code": "RESERVATION_EXPIRED",
                    "reason": "reservation TTL khatm ("
                    + str(_r.get("expires_at")) + ") — dobara "
                    "reserve karo, purana commit band"}
    # 1) lifecycle commit
    try:
        commit_res = _get_lifecycle_commit()(state, reservation_id, lease_version,
                                             asset_sha, now_iso)
    except Exception as e:
        if _reservation_status(state, reservation_id) in ("RESERVED", "GENERATING"):
            _safe_release(state, reservation_id, "commit_exception", now_iso)
        return {"ok": False, "status": "blocked", "phase": "commit",
                "reason": "commit failed"}
    if not isinstance(commit_res, dict) or not commit_res.get("ok"):
        if _reservation_status(state, reservation_id) in ("RESERVED", "GENERATING"):
            _safe_release(state, reservation_id, "commit_failed", now_iso)
        return {"ok": False, "status": "blocked", "phase": "commit",
                "reason": "lifecycle commit failed", "commit": commit_res}

    # 2) ledger record (MUST be visible — never swallowed)
    try:
        # reserved=True: novelty faisla reserve par, lease lifecycle
        # commit par verify — record gate dobara nahi (nightly #25).
        rec = _get_manifest_record()(state, channel, job_id=job_id, post_id=str(post_id or ""), candidate_bag=candidate_bag, reserved=True, **(candidate_kwargs or {}))
    except Exception as e:
        # Asset exists; do NOT release. Allow caller to retry record idempotently.
        return {"ok": False, "status": "blocked", "phase": "record",
                "reason": "record failed", "reservation_id": reservation_id}

    if not isinstance(rec, dict) or not rec.get("ok", False):
        return {"ok": False, "status": "blocked", "phase": "record",
                "reason": "record returned non-ok: " + str(
                    (rec or {}).get("wajah") or (rec or {}).get("verdict")
                    or "unknown") if isinstance(rec, dict)
                else "record returned non-ok", "record": rec,
                "reservation_id": reservation_id}

    return {"ok": True, "commit": commit_res, "record": rec}


def release_on_failure(state, reservation_id, reason, now_iso):
    try:
        return _get_lifecycle_release()(state, reservation_id, reason, now_iso)
    except Exception as e:
        return {"ok": False, "status": "blocked",
                "reason_code": "RELEASE_FAIL",
                "reason": f"release failed: {type(e).__name__}: {e}"[:240]}


def _safe_release(state, reservation_id, reason, now_iso):
    try:
        _get_lifecycle_release()(state, reservation_id, reason, now_iso)
    except Exception:
        pass  # C49:BEST-EFFORT-SYNC


# ----------------------------------------------------------------------
# RamTech delegation (called by patched ramtech_p0.py)
# ----------------------------------------------------------------------
def _ramtech_sig_helpers():
    """Lazy import — circular import band, asal ramtech sig algorithm."""
    try:
        import ramtech_p0 as _rp
    except ImportError:
        from pipeline import ramtech_p0 as _rp
    return _rp


def _ramtech_demo_visual(demo):
    d = _coerce_str(demo).strip()
    return "" if d.lower() in _CONSTANT_FIELD_VALUES else (demo or "")


def ramtech_ledger_check(state, topic="", hook="", demo="", cta=""):
    """Purana ramtech ledger_check contract: {ok, wajah, sig}.
    Per-field _sig + _sig_legacy compare (purana persisted repeat
    pakda jayega), phir canonical gate + near-duplicate."""
    if not isinstance(state, dict):
        return {"ok": False, "wajah": "malformed state", "sig": {},
                "verdict": "NOVELTY_CHECK_BLOCKED", "allowed": False}
    _rp = _ramtech_sig_helpers()
    try:
        led = _rp._ledger(state)  # ramtechLedger merge + validate (ValueError)
    except Exception:
        return {"ok": False, "wajah": "malformed ledger", "sig": {},
                "verdict": "NOVELTY_CHECK_BLOCKED", "allowed": False}
    cand = {"topic_sig": _rp._sig(topic), "hook_sig": _rp._sig(hook),
            "demo_sig": _rp._sig(demo), "cta_sig": _rp._sig(cta)}
    legacy = {"topic_sig": _rp._sig_legacy(topic),
              "hook_sig": _rp._sig_legacy(hook),
              "demo_sig": _rp._sig_legacy(demo),
              "cta_sig": _rp._sig_legacy(cta)}
    filled = [k for k, v in (("topic_sig", topic), ("hook_sig", hook),
              ("demo_sig", demo), ("cta_sig", cta))
              if _rp._norm_sig(v) != "0|"]
    for e in led:
        if any(e.get(k) in (cand[k], legacy[k]) for k in filled):
            return {"ok": False, "wajah": "RamTech last-60 repeat",
                    "sig": cand, "verdict": "EXACT_DUPLICATE",
                    "allowed": False}
    if not filled:
        return {"ok": True, "sig": cand}
    # canonical gate (topic/hook primary) + shingle near-duplicate
    item = {"script": topic or "", "hook_line": hook or "",
            "topic": topic or "", "visual_prompt": _ramtech_demo_visual(demo),
            "cta": cta or "", "kind": "ramtech"}
    try:
        bag = build_candidate(item, "ramtech")
        gate_res = _get_manifest_gate()(
            state, "ramtech", topic or "", _ramtech_demo_visual(demo), "", hook or "",
            topic=topic or "", cta=cta or "", kind="ramtech")
    except Exception as e:
        return {"ok": False, "wajah": "novelty gate error",
                "sig": cand, "verdict": "NOVELTY_CHECK_BLOCKED",
                "allowed": False}
    if not isinstance(gate_res, dict) or not gate_res.get("ok"):
        return {"ok": False,
                "wajah": (gate_res or {}).get("wajah")
                         or "RamTech novelty blocked",
                "sig": cand, "verdict": (gate_res or {}).get("verdict"),
                "allowed": False, "gate": gate_res}
    nd = near_duplicate_check(bag, state, "ramtech")
    if not nd.get("allowed", False):
        return {"ok": False, "wajah": "RamTech near-duplicate repeat",
                "sig": cand, "verdict": nd.get("verdict"),
                "allowed": False, "near_duplicate": nd}
    return {"ok": True, "sig": cand}


def ramtech_ledger_record(state, topic="", hook="", demo="", cta="",
                          job_id=""):
    """Purana contract: check pass toh canonical record, entry mein
    per-field topic/hook/demo/cta sig stored (candidate_bag se)."""
    _rp = _ramtech_sig_helpers()
    r = ramtech_ledger_check(state, topic, hook, demo, cta)
    if not r["ok"]:
        return r
    led = state.get("noveltyLedger") if isinstance(state.get("noveltyLedger"), list) else []
    jid = _rp._norm(job_id)
    if jid and any(isinstance(e, dict) and e.get("job_id") == jid
                   for e in led):
        return r
    if not any(_rp._norm_sig(v) != "0|"
               for v in (topic, hook, demo, cta)):
        return r
    item = {"script": topic or "", "hook_line": hook or "",
            "topic": topic or "", "visual_prompt": _ramtech_demo_visual(demo),
            "cta": cta or "", "kind": "ramtech"}
    try:
        bag = build_candidate(item, "ramtech")
        bag.update(r["sig"])  # per-field ramtech sig entry tak
        rec = _get_manifest_record()(
            state, "ramtech", job_id=jid, candidate_bag=bag,
            script=topic or "", topic=topic or "", hook=hook or "",
            visual=_ramtech_demo_visual(demo), cta=cta or "", kind="ramtech")
    except Exception as e:
        return {"ok": False, "wajah": "novelty record error",
                "sig": r["sig"]}
    if not isinstance(rec, dict) or not rec.get("ok"):
        return {"ok": False,
                "wajah": (rec or {}).get("wajah")
                         or "RamTech novelty record blocked",
                "sig": r["sig"], "record": rec}
    return {**r, "record": rec}
