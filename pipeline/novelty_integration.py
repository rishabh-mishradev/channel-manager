# ======================================================================
# pipeline/novelty_integration.py
# Phase-3 / Bulk-3 integration layer (DRAFT ONLY)
# Offline only. Fail-closed. No posting. No raw scripts stored.
# ======================================================================

import hashlib
import json
import uuid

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
    if not canon_text:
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
    if not canon_text:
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
    sa, sb = set(a_hashes), set(b_hashes)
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
        return " ".join(str(x) for x in v)
    try:
        return json.dumps(v, sort_keys=True, ensure_ascii=False)
    except Exception:
        return str(v)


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
    fp = candidate_bag.get("_fp")
    if not isinstance(fp, dict):
        raise ValueError("candidate_bag missing _fp dict")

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
    script = FIELD_MAP["script"](item)
    visual = FIELD_MAP["visual"](item)
    audio = FIELD_MAP["audio"](item)
    hook = FIELD_MAP["hook"](item)
    topic = FIELD_MAP["topic"](item)
    structure = FIELD_MAP["structure"](item)
    title = FIELD_MAP["title"](item)
    caption = FIELD_MAP["caption"](item)
    cta = FIELD_MAP["cta"](item)
    kind = item.get("kind") or ""
    cand = _get_registry_candidate()(script, visual, audio, hook, topic, structure,
                                     title, caption, cta, kind)
    if channel == "ramtech":
        demo = item.get("visual_source") or visual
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


def near_duplicate_check(candidate_bag, state, channel):
    ledger = state.get("noveltyLedger")
    if not isinstance(ledger, list):
        return dict(_BLOCK_VERDICT)

    entries = [e for e in ledger if isinstance(e, dict) and e.get("channel") == channel]
    last60 = entries[-60:] if len(entries) > 60 else entries

    cand_fp = candidate_bag.get("_fp", {})
    cand_script_h = cand_fp.get("script_fingerprint", {}).get("shingle_hashes", []) or []
    cand_hook_h = cand_fp.get("hook_fingerprint", {}).get("shingle_hashes", []) or []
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

    for e in last60:
        if not isinstance(e, dict):
            return dict(_BLOCK_VERDICT)
        e_fp = e.get("_fp")
        e_script_h = []
        e_hook_h = []
        e_exact_map = {}

        if isinstance(e_fp, dict):
            e_script = e_fp.get("script_fingerprint")
            e_hook = e_fp.get("hook_fingerprint")
            if isinstance(e_script, dict):
                e_script_h = e_script.get("shingle_hashes", []) or []
                e_exact_map["script"] = e_script.get("value")
            elif isinstance(e_script, str):
                e_exact_map["script"] = e_script
            if isinstance(e_hook, dict):
                e_hook_h = e_hook.get("shingle_hashes", []) or []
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
    reservs = state.get("noveltyReservations")
    if not isinstance(reservs, list):
        return None
    for r in reservs:
        if isinstance(r, dict) and r.get("reservation_id") == reservation_id:
            return r.get("status")
    return None


def reserve_before_generation(state, item, channel, job_id, now_iso):
    # Idempotent same-job retry: look for active reservation first.
    reservs = state.get("noveltyReservations")
    if isinstance(reservs, list):
        for r in reservs:
            if (isinstance(r, dict) and r.get("job_id") == job_id
                    and r.get("channel") == channel
                    and r.get("status") in ("RESERVED", "GENERATING")):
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
                "message": f"build_candidate: {e}"}

    # ---------- canonical gate ----------
    script = FIELD_MAP["script"](item)
    visual = FIELD_MAP["visual"](item)
    audio = FIELD_MAP["audio"](item)
    hook = FIELD_MAP["hook"](item)
    master_id = item.get("master_id")

    try:
        gate_res = _get_manifest_gate()(
            state, channel, script, visual, audio, hook,
            topic=FIELD_MAP["topic"](item), title=FIELD_MAP["title"](item),
            caption=FIELD_MAP["caption"](item), cta=FIELD_MAP["cta"](item),
            kind=str(item.get("kind") or ""),
            master_id=str(master_id or ""))
    except Exception as e:
        return {"ok": False, "status": "blocked", "verdict": "error",
                "message": f"gate exception: {e}"}
    if not isinstance(gate_res, dict) or not gate_res.get("ok", False):
        return {"ok": False, "status": "blocked", "verdict": "error",
                "message": "gate returned non-ok"}
    if not gate_res.get("allowed", False):
        if not (master_id and gate_res.get("allowed_as_derivative")):
            return {"ok": False, "status": gate_res.get("status", "blocked"),
                    "verdict": gate_res.get("verdict"), "message": gate_res.get("reasons", []),
                    "gate": gate_res}

    # ---------- near-duplicate check ----------
    nd = near_duplicate_check(cand, state, channel)
    if not nd.get("allowed", False):
        return {"ok": False, "status": nd.get("verdict", "blocked"),
                "verdict": nd.get("verdict"), "message": nd.get("reasons", []),
                "near_duplicate": nd}

    # ---------- lifecycle reserve ----------
    try:
        res = _get_lifecycle_reserve()(state, channel, job_id, cand.get("_fp"), now_iso)
    except Exception as e:
        return {"ok": False, "status": "blocked", "verdict": "error",
                "message": f"reserve exception: {e}"}
    if not res.get("ok"):
        return res

    res_id = res.get("reservation", {}).get("reservation_id") or res.get("reservation", {}).get("id")
    lease_ver = res.get("reservation", {}).get("lease_version")

    return {"ok": True,
            "reservation_id": res_id,
            "lease_version": lease_ver,
            "candidate": cand}


def commit_after_generation(state, reservation_id, lease_version, asset_sha,
                            now_iso, channel, job_id, candidate_bag, candidate_kwargs=None):  # Muse splice bulk3
    # 1) lifecycle commit
    try:
        commit_res = _get_lifecycle_commit()(state, reservation_id, lease_version,
                                             asset_sha, now_iso)
    except Exception as e:
        if _reservation_status(state, reservation_id) in ("RESERVED", "GENERATING"):
            _safe_release(state, reservation_id, "commit_exception", now_iso)
        return {"ok": False, "status": "blocked", "phase": "commit",
                "reason": f"commit exception: {e}"}
    if not isinstance(commit_res, dict) or not commit_res.get("ok"):
        if _reservation_status(state, reservation_id) in ("RESERVED", "GENERATING"):
            _safe_release(state, reservation_id, "commit_failed", now_iso)
        return {"ok": False, "status": "blocked", "phase": "commit",
                "reason": "lifecycle commit failed", "commit": commit_res}

    # 2) ledger record (MUST be visible — never swallowed)
    try:
        rec = _get_manifest_record()(state, channel, job_id=job_id, candidate_bag=candidate_bag, **(candidate_kwargs or {}))  # Muse splice bulk3
    except Exception as e:
        # Asset exists; do NOT release. Allow caller to retry record idempotently.
        return {"ok": False, "status": "blocked", "phase": "record",
                "reason": f"record exception: {e}", "reservation_id": reservation_id}

    if not isinstance(rec, dict) or not rec.get("ok", False):
        return {"ok": False, "status": "blocked", "phase": "record",
                "reason": "record returned non-ok", "record": rec,
                "reservation_id": reservation_id}

    return {"ok": True, "commit": commit_res, "record": rec}


def release_on_failure(state, reservation_id, reason, now_iso):
    try:
        return _get_lifecycle_release()(state, reservation_id, reason, now_iso)
    except Exception as e:
        return {"ok": False, "status": "blocked", "reason": str(e)}


def _safe_release(state, reservation_id, reason, now_iso):
    try:
        _get_lifecycle_release()(state, reservation_id, reason, now_iso)
    except Exception:
        pass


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


def ramtech_ledger_check(state, topic="", hook="", demo="", cta=""):
    """Purana ramtech ledger_check contract: {ok, wajah, sig}.
    Per-field _sig + _sig_legacy compare (purana persisted repeat
    pakda jayega), phir canonical gate + near-duplicate."""
    _rp = _ramtech_sig_helpers()
    led = _rp._ledger(state)  # ramtechLedger merge + validate (ValueError)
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
            "topic": topic or "", "visual_source": demo or "",
            "cta": cta or "", "kind": "ramtech"}
    try:
        bag = build_candidate(item, "ramtech")
        gate_res = _get_manifest_gate()(
            state, "ramtech", topic or "", demo or "", "", hook or "",
            topic=topic or "", cta=cta or "", kind="ramtech")
    except Exception as e:
        return {"ok": False, "wajah": f"novelty gate error: {e}",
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
    led = state["noveltyLedger"]
    jid = _rp._norm(job_id)
    if jid and any(isinstance(e, dict) and e.get("job_id") == jid
                   for e in led):
        return r
    if not any(_rp._norm_sig(v) != "0|"
               for v in (topic, hook, demo, cta)):
        return r
    item = {"script": topic or "", "hook_line": hook or "",
            "topic": topic or "", "visual_source": demo or "",
            "cta": cta or "", "kind": "ramtech"}
    try:
        bag = build_candidate(item, "ramtech")
        bag.update(r["sig"])  # per-field ramtech sig entry tak
        rec = _get_manifest_record()(
            state, "ramtech", job_id=jid, candidate_bag=bag,
            script=topic or "", topic=topic or "", hook=hook or "",
            visual=demo or "", cta=cta or "", kind="ramtech")
    except Exception as e:
        return {"ok": False, "wajah": f"novelty record error: {e}",
                "sig": r["sig"]}
    if not isinstance(rec, dict) or not rec.get("ok"):
        return {"ok": False,
                "wajah": (rec or {}).get("wajah")
                         or "RamTech novelty record blocked",
                "sig": r["sig"], "record": rec}
    return {**r, "record": rec}
