# Mercury Phase 3 Bulk 3 — 15 Dec 2026 (DRAFT, NOT APPLIED)
Source: docs/CHATGPT-PHASE3-BULK-15DEC.md sections 10/12/14/15/18 + bulk1/bulk2 gaps. Scope: generation/RamTech integration ek canonical gate, shingle storage wiring, dashboard/reporting, fault injection, acceptance/rollback. No pipeline apply, no live Supabase/migration/network/post/deploy/push/secrets. Posting locks band; nothing before 17 Dec 2026 IST + Rishabh final OK.

## Muse verification (separate from Mercury output)
- Mercury rounds: round1 bulk ek saath — sirf novelty_integration.py aaya (B-E gayab), probe FAIL. Round2 corrected full-file length par kata + API reinvent. Round3 apna code + flaw list dekar patch manga — poori file aayi, registry patch galat tha (entry shape candidate_fingerprint, creative_id/seq/event gayab, duplicate check gayab) reject karke Muse splice. Round4 dashboard/tests/patches/acceptance.
- Mercury chook jo probe mein pakdi aur Muse splice se sudhaari (isolated /tmp/p3b3, asal pipeline nahi):
  1. _fp keys galat (script/hook vs script_fingerprint/hook_fingerprint), exact_fp invent — asal _fp structure dekar theek.
  2. structure="default" string crash; lyrics list/visual dict coerce nahi; kind="auto" invent.
  3. Reservation status "active"/id invent — asal RESERVED/GENERATING + reservation_id.
  4. channel_manifest gate ko topic/title/cta kwargs (asal signature sirf script/visual/audio/hook — TypeError hota) — registry facade direct.
  5. CRITICAL: record() candidate dobara banata tha bina shingles ke — stored entry mein shingle hote hi nahi, near-duplicate kabhi chalta hi nahi. registry.record(candidate_bag=...) splice + commit candidate_kwargs splice.
  6. NOT_AVAILABLE visual/audio exact-match ban raha tha — har distinct candidate EXACT_DUPLICATE block. Splice: NOT_AVAILABLE kabhi exact nahi.
  7. Legacy 16hex *_sig vs full 64hex compare — kabhi match nahi hota. Splice: bag legacy *_sig compare.
  8. RamTech item keys hook/visual (FIELD_MAP hook_line/visual_source maangta hai) + record kwargs gayab — INSUFFICIENT_DATA.
  9. Dashboard: last60_coverage 60-minute event window tha (galat), channels sirf present wale, ok key gayab, override duplicate append. Splice: ledger-based coverage cap 60, teeno channel hamesha, ok True, override idempotent.
  10. Mercury tests apne code par 8 fail the; 4 expectation spec se galat thi (coverage, channels, override idempotency, missing-keys=empty) — test splice, code ki sakhti nahi ghataayi.
  11. Patch anchors invent kiye (ramtech ledger_check(self,...), channel_manifest self) — neeche sahi anchor Muse ke hain, Mercury snippet reject.
- Offline probes (Muse ke): integration 18/18 PASS (reserve/commit/shingle stored/minhash 64/no raw text/exact repeat/near-dup held/distinct/reservation conflict/retry idempotent/release/legacy repeat/legacy distinct/malformed/channel independence/ramtech check/record/repeat). Dashboard probe 15/15 PASS. Mercury dashboard+fault tests splice ke baad 25/25 PASS. Bulk1 tests package-import (pipeline.) par isolated mein import fail — purani kami, bulk3 se nahi.
- Asal code se verify: generation_jobs _nov_cand mapping + swallowed except, ramtech_p0 gate/ledger, channel_manifest novelty_record malformed delegate -> {ok:True} FAIL-OPEN asal file line ~537 mein hai, app.js/deploy/app.js noveltyLedger line 106/269 dono identical.

## Sahi patch snippet (Muse, asal anchor ke saath — apply-batch ke liye)
### 1. pipeline/novelty_registry.py (bulk1 facade par)
record signature: `def record(state, channel, job_id="", master_id="", derivative_of="", candidate_bag=None, **kw):`
event candidate_fingerprint aur entry _fp: `(candidate_bag or {}).get("_fp") or r["sig"]["_fp"]` — shingles stored entry tak pahunchenge. Saath mein novelty_events snake_case key ko noveltyEvents camelCase karo (bulk2 naming), warna app.js migrate par ud jayega.
### 2. pipeline/channel_manifest.py
Anchor asal: `def novelty_gate(state, channel, script="", visual="", audio="", hook=""):` aur `def novelty_record(state, channel, job_id="", **kw):` jismein `if not isinstance(result, dict): return {"ok": True}` FAIL-OPEN hai.
Patch: novelty_gate mein topic/title/caption/cta/kind/master_id/derivative_of kwargs jodo aur reg.gate ko forward karo; novelty_record mein candidate_bag forward karo; malformed delegate par `{"ok": False, "wajah": "novelty record result malformed (fail-closed)"}`.
### 3. pipeline/generation_jobs.py
Anchor asal pre-generation: `_nov = _cm.novelty_gate(state, ch, **_nov_cand)`; post-generation swallowed block: `p0_amal.novelty_record(state, ch, job_id=str(cid), **_nov_cand)` + `_rp2.ledger_record(...)` inside `except Exception: pass`.
Patch: ramtech_p0.gate(item) privacy gate pehle (untouched), phir novelty_integration.reserve_before_generation(state, item, ch, str(cid), now_iso) — blocked par summary blocked row + continue; done par commit_after_generation(..., candidate_bag, candidate_kwargs=_nov_cand), record fail par result generation_status blocked + generation_error mein wajah (swallow NAHI); failed/blocked par release_on_failure. RamTech alag ledger_record call hat jayega — ek canonical gate.
### 4. pipeline/ramtech_p0.py
Anchor asal: `def ledger_check(state, topic="", hook="", demo="", cta=""):` aur `def ledger_record(state, topic="", hook="", demo="", cta="", job_id=""):`. gate() aur weekly_seed untouched.
Patch: dono body lazy import se novelty_integration.ramtech_ledger_check/record delegate karein. NOTE: legacy topic_sig/demo_sig/cta_sig asal ramtech _sig algorithm se bane hain; integration abhi unhe fp-value se compare karta hai jo match nahi karega — apply-batch mein ramtech_p0._sig/_sig_legacy import karke legacy compare wire karna LAZMI hai, warna purana RamTech repeat nikal jayega. Ye kami neeche saaf likhi hai.
### 5. app.js + deploy/app.js (dono identical, dono badlo)
Line 106 seed: `noveltyLedger:[],` ke saath `noveltyEvents:[], noveltyReservations:[],`
Line 269 migrate: `noveltyLedger:_objs(d.noveltyLedger),` ke saath `noveltyEvents:_objs(d.noveltyEvents), noveltyReservations:_objs(d.noveltyReservations),`
Dashboard section sirf report data display kare, JS mein verdict compute NAHI, override button reason input bina NAHI.

## Apply-ready hai ya nahi — NAHI, abhi nahi
- Teeno naye module (integration/dashboard + bulk1/2 ke 6) draft hain, asal pipeline mein jude nahi; patch snippet lage nahi.
- RamTech legacy _sig compare wired nahi (upar note) — bina iske purana repeat risk.
- SQL draft hai, live migration Rishabh ka SQL-editor kadam; app-side CAS alag lane mein hai.
- novelty_events vs noveltyEvents key bulk1 facade mein abhi snake_case hai.
- Live Supabase jaanch nahi, asal MP4/MP3 proof nahi, laptop push/CI nahi.
Agla hissa: apply-batch — bulk1+2+3 module pipeline mein splice, upar ke 5 patch, ramtech _sig wiring, poori suite + laptop test, phir Rishabh push + exact-SHA CI. Uske baad Phase 3 acceptance dobara.

## Acceptance (sach, Mercury ke PASS daave sudhaare hue)
| Gate | Status | Saboot/kami |
|---|---|---|
| P3-A audit | PARTIAL | bulk1 audit + corrections |
| P3-B fingerprints | PARTIAL | isolated 43/43 bulk1, pipeline mein nahi |
| P3-C similarity | PARTIAL | shingle near-dup probe pass, asal ledger par nahi |
| P3-D last-60 | PARTIAL | probe channel independence, 61-entry test nahi |
| P3-E reservations | PARTIAL | conflict/retry/release probe pass, concurrency asal nahi |
| P3-F lifecycle | PARTIAL | bulk2 probe 22/22 |
| P3-G persistence/CAS | NOT VERIFIED | draft + fake client, live nahi |
| P3-H migration | NOT VERIFIED | dry-run draft, asal data par nahi |
| P3-I integration | PARTIAL | integration probe 18/18, caller patch laga nahi |
| P3-J dashboard | PARTIAL | probe 15/15 + tests 25/25, app UI nahi |
| P3-K safety | PARTIAL | fail-closed probe, privacy asal route par nahi |
| P3-L CI | NOT VERIFIED | push hi nahi hua |
| P3-M real artifact | NOT VERIFIED | MP4/MP3 proof baaki |
Rollback: feature flag se naya similarity band ho sakta hai par exact duplicate protection kabhi band nahi; naya ledger unavailable = NOVELTY_CHECK_BLOCKED, generation pause; migration snapshot bina activation nahi; additive schema, purana data delete nahi; dashboard toote toh server gate barkarar. DO NOT TOUCH: posting locks, POSTING_ENABLED=false, 17 Dec floor, Madhav keys, ramtech privacy gate, secrets, production migration bina Rishabh haan.

---

## pipeline/novelty_integration.py (draft, probe-pass 18/18, Muse splice sahit)

```python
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
        gate_res = _get_manifest_gate()(state, channel, script, visual, audio, hook)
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
def ramtech_ledger_check(state, topic, hook, demo, cta):
    # Build candidate from RamTech fields to get fp values for legacy comparison.
    # NOTE: apply-batch must wire ramtech_p0._sig to supply the true RamTech sig
    # algorithm; here we compare against candidate fingerprint values as the
    # derivable proxy (do not invent the sig algorithm).
    item = {
        "script": topic or "",
        "hook_line": hook or "",  # Muse splice bulk3 FIELD_MAP key
        "topic": topic or "",
        "visual_source": demo or "",  # Muse splice bulk3 FIELD_MAP key
        "cta": cta or "",
        "kind": "ramtech",
    }
    try:
        cand = build_candidate(item, "ramtech")
    except Exception as e:
        return {"ok": False, "status": "blocked", "verdict": "error",
                "message": f"build_candidate: {e}"}

    # Legacy RamTech entries: compare *_sig keys against candidate fp values.
    ledger = state.get("noveltyLedger")
    if isinstance(ledger, list):
        cand_fp = cand.get("_fp", {})
        cand_topic_val = _dim_value(cand_fp, "topic") or _dim_value(cand_fp, "script")
        cand_hook_val = _dim_value(cand_fp, "hook")
        cand_demo_val = _dim_value(cand_fp, "metadata")
        cand_cta_val = _dim_value(cand_fp, "metadata")
        for e in ledger:
            if not isinstance(e, dict) or e.get("channel") != "ramtech":
                continue
            if "topic_sig" in e:
                if cand_topic_val and e.get("topic_sig") == cand_topic_val:
                    return {"ok": False, "status": "blocked", "verdict": "EXACT_DUPLICATE",
                            "message": ["legacy RamTech exact topic duplicate"]}
            if "hook_sig" in e:
                if cand_hook_val and e.get("hook_sig") == cand_hook_val:
                    return {"ok": False, "status": "blocked", "verdict": "EXACT_DUPLICATE",
                            "message": ["legacy RamTech exact hook duplicate"]}
            if "demo_sig" in e:
                if cand_demo_val and e.get("demo_sig") == cand_demo_val:
                    return {"ok": False, "status": "blocked", "verdict": "EXACT_DUPLICATE",
                            "message": ["legacy RamTech exact demo duplicate"]}
            if "cta_sig" in e:
                if cand_cta_val and e.get("cta_sig") == cand_cta_val:
                    return {"ok": False, "status": "blocked", "verdict": "EXACT_DUPLICATE",
                            "message": ["legacy RamTech exact cta duplicate"]}

    # Gate call (facade signature: gate(state, channel, script, visual, audio, hook))
    try:
        gate_res = _get_manifest_gate()(state, "ramtech", topic or "", demo or "", "", hook or "")
    except Exception as e:
        return {"ok": False, "status": "blocked", "verdict": "error",
                "message": f"gate exception: {e}"}
    if not isinstance(gate_res, dict) or not gate_res.get("ok", False):
        return {"ok": False, "status": "blocked", "verdict": "error",
                "message": "gate returned non-ok"}
    if not gate_res.get("allowed", False):
        return {"ok": False, "status": gate_res.get("status", "blocked"),
                "verdict": gate_res.get("verdict"), "message": gate_res.get("reasons", []),
                "gate": gate_res}
    return {"ok": True}


def ramtech_ledger_record(state, topic, hook, demo, cta, job_id):
    item = {
        "script": topic or "",
        "hook_line": hook or "",  # Muse splice bulk3 FIELD_MAP key
        "topic": topic or "",
        "visual_source": demo or "",  # Muse splice bulk3 FIELD_MAP key
        "cta": cta or "",
        "kind": "ramtech",
    }
    try:
        cand = build_candidate(item, "ramtech")
    except Exception as e:
        return {"ok": False, "status": "blocked", "phase": "record",
                "reason": f"build_candidate: {e}"}
    try:
        rec = _get_manifest_record()(state, "ramtech", job_id=job_id, candidate_bag=cand, script=topic or "", topic=topic or "", hook=hook or "", visual=demo or "", cta=cta or "", kind="ramtech")  # Muse splice bulk3
    except Exception as e:
        return {"ok": False, "status": "blocked", "phase": "record",
                "reason": f"record exception: {e}"}
    if not isinstance(rec, dict) or not rec.get("ok", False):
        return {"ok": False, "status": "blocked", "phase": "record",
                "reason": "record returned non-ok", "record": rec}
    return rec
```

## pipeline/novelty_dashboard.py (draft, probe-pass 15/15, Muse splice sahit)

```python
# pipeline/novelty_dashboard.py
import csv
import hashlib
import io
import json
import uuid
from datetime import datetime, timedelta, timezone

_ALLOWED_EVENT_TYPES = {
    "CANDIDATE_CREATED", "NOVELTY_CHECKED", "NOVELTY_RESERVED",
    "GENERATION_STARTED", "GENERATION_SUCCEEDED", "GENERATION_FAILED",
    "RESERVATION_RELEASED", "RESERVATION_EXPIRED", "OWNER_APPROVED",
    "OWNER_REJECTED", "ASSET_CHANGED", "PUBLISHED", "ARCHIVED",
    "MIGRATION_IMPORTED", "MIGRATION_CONFLICT", "OWNER_OVERRIDE",
}
_BLOCKED_CODES = {
    "PRIVACY", "CORRUPT_LEDGER", "POSTING_LOCK", "INVALID_ASSET",
    "NOVELTY_CHECK_BLOCKED",
}
_ACTIVE_STATUSES = ("RESERVED", "GENERATING")
_POSITIVE_TYPES = ("NOVELTY_CHECKED", "NOVELTY_RESERVED", "GENERATION_SUCCEEDED")
_WINDOW = timedelta(minutes=60)


def _parse_dt(s):
    if s is None or isinstance(s, datetime):
        return s
    if not isinstance(s, str):
        return None
    try:
        d = datetime.fromisoformat(s)
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d


def _validate_state(state):
    if not isinstance(state, dict):
        return "state must be a dict"
    for key in ("noveltyEvents", "noveltyReservations", "noveltyLedger"):
        if key not in state:
            continue
        val = state[key]
        if not isinstance(val, list):
            return f"{key} must be a list"
        for i, item in enumerate(val):
            if not isinstance(item, dict):
                return f"{key}[{i}] is not a dict"
    for i, ev in enumerate(state.get("noveltyEvents", [])):
        if "event_type" not in ev or "channel" not in ev:
            return f"noveltyEvents[{i}] missing event_type/channel"
    for i, r in enumerate(state.get("noveltyReservations", [])):
        if "reservation_id" not in r or "status" not in r or "channel" not in r:
            return f"noveltyReservations[{i}] missing required field"
    for i, le in enumerate(state.get("noveltyLedger", [])):
        if "channel" not in le:
            return f"noveltyLedger[{i}] missing channel"
    return None


def _empty_stats():
    return {
        "last60_coverage": 0,
        "active_reservations": 0,
        "exact_blocked": 0,
        "near_held": 0,
        "cleared": 0,
        "generation_failures": 0,
        "expired_reservations": 0,
        "cas_conflicts": 0,
        "legacy_unverified": 0,
        "recheck_required": 0,
    }


def report(state, now_iso=None):
    now = now_iso if now_iso is not None else datetime.now(timezone.utc)
    now = _parse_dt(now)
    if now is None:
        now = datetime.now(timezone.utc)
    err = _validate_state(state)
    if err:
        return {
            "ok": False, "status": "blocked", "reason": err,
            "generated_at": now.isoformat(),
        }

    events = state.get("noveltyEvents", [])
    reservations = state.get("noveltyReservations", [])
    ledger = state.get("noveltyLedger", [])

    channels = {"snap", "editing", "ramtech"}  # Muse splice bulk3: teeno channel hamesha
    for ev in events:
        ch = ev.get("channel")
        if isinstance(ch, str) and ch:
            channels.add(ch)
    for r in reservations:
        ch = r.get("channel")
        if isinstance(ch, str) and ch:
            channels.add(ch)
    for le in ledger:
        ch = le.get("channel")
        if isinstance(ch, str) and ch:
            channels.add(ch)

    out = {}
    for ch in sorted(channels):
        st = _empty_stats()
        for ev in events:
            if ev.get("channel") != ch:
                continue
            et = ev.get("event_type")
            rc = str(ev.get("reason_code") or "")
            rc_u = rc.upper()
            if et == "GENERATION_FAILED":
                st["generation_failures"] += 1
            elif et == "RESERVATION_EXPIRED":
                st["expired_reservations"] += 1

            if any(m in rc_u for m in ("CAS", "CONFLICT")):
                st["cas_conflicts"] += 1
            if any(m in rc_u for m in ("RECHECK",)):
                st["recheck_required"] += 1

            if et == "NOVELTY_CHECKED":
                if any(m in rc_u for m in ("EXACT",)):
                    st["exact_blocked"] += 1
                elif any(m in rc_u for m in ("NEAR",)):
                    st["near_held"] += 1
                elif rc_u == "" or any(m in rc_u for m in ("CLEAR",)):
                    st["cleared"] += 1
            elif et == "NOVELTY_RESERVED":
                if any(m in rc_u for m in ("NEAR",)):
                    st["near_held"] += 1

            pass  # Muse splice bulk3: coverage ledger se, neeche

        for r in reservations:
            if r.get("channel") == ch and r.get("status") in _ACTIVE_STATUSES:
                st["active_reservations"] += 1

        for le in ledger:
            if le.get("channel") != ch:
                continue
            st["last60_coverage"] += 1  # Muse splice bulk3
            fp = le.get("_fp")
            if not isinstance(fp, dict):
                st["legacy_unverified"] += 1

        if st["last60_coverage"] > 60:
            st["last60_coverage"] = 60
        out[ch] = st

    return {"ok": True, "channels": out, "generated_at": now.isoformat()}  # Muse splice bulk3


def _summary_hi(verdict, allowed):
    if allowed:
        return "Clear hai — generate kar sakte ho."
    if verdict in ("EXACT", "EXACT_BLOCK", "DUPLICATE"):
        return "Exact match mila — same creative block kiya."
    if verdict in ("NEAR", "NEAR_HOLD", "NEAR_DUPLICATE"):
        return "Near duplicate hai — hold rakha."
    if verdict == "HOLD":
        return "Hold hai — review chahiye."
    return "Block hua — reason check karo."


def candidate_explanation(verdict):
    if not isinstance(verdict, dict):
        verdict = {
            "verdict": "INVALID", "allowed": False, "matched_creative_id": None,
            "similarity": 0.0, "dimension_scores": {},
            "reasons": ["no verdict data"], "policy_version": "unknown",
        }
    v = str(verdict.get("verdict", "UNKNOWN")).upper()
    allowed = bool(verdict.get("allowed")) or v in ("ALLOW", "CLEAR", "GENERATE")
    mcid = verdict.get("matched_creative_id")
    dims = verdict.get("dimension_scores") or {}
    if not isinstance(dims, dict):
        dims = {}
    reasons = verdict.get("reasons") or []
    if not isinstance(reasons, list):
        reasons = ["reason data unavailable"]
    sim = verdict.get("similarity")
    if sim is None and dims:
        vals = [x for x in dims.values() if isinstance(x, (int, float))]
        if vals:
            sim = max(vals)
    policy = verdict.get("policy_version") or "unknown"
    return {
        "verdict": v,
        "allowed": allowed,
        "matched_creative_id": mcid,
        "similarity": sim,
        "dimension_scores": dict(dims),
        "reasons": list(reasons),
        "policy_version": str(policy),
        "summary_hi": _summary_hi(v, allowed),
    }


def record_override(state, candidate_id, matched_creative_id, reason, owner_id,
                    now_iso, blocked_reason_code=""):
    err = _validate_state(state)
    if err:
        return {"ok": False, "status": "blocked", "reason": err}
    if not isinstance(candidate_id, str) or not candidate_id:
        return {"ok": False, "status": "blocked", "reason": "candidate_id required"}
    if not isinstance(reason, str) or not reason.strip():
        return {"ok": False, "status": "blocked", "reason": "reason required"}
    if not isinstance(owner_id, str) or not owner_id:
        return {"ok": False, "status": "blocked", "reason": "owner_id required"}
    brc = str(blocked_reason_code or "").upper()
    if brc in _BLOCKED_CODES:
        return {"ok": False, "status": "blocked",
                "reason": f"override cannot clear {brc}"}
    ts = _parse_dt(now_iso) if now_iso else datetime.now(timezone.utc)
    if ts is None:
        ts = datetime.now(timezone.utc)

    ch = ""
    for le in state.get("noveltyLedger", []):
        if le.get("candidate_id") == candidate_id:
            ch = le.get("channel") or ""
            break

    events = state.get("noveltyEvents")
    if events is None:
        events = []
        state["noveltyEvents"] = events

    key = hashlib.sha256(
        f"override|{candidate_id}|{matched_creative_id}|{owner_id}|{reason}".encode()
    ).hexdigest()[:32]
    ev = {
        "event_id": uuid.uuid4().hex,
        "creative_id": candidate_id,
        "channel": ch,
        "event_type": "OWNER_OVERRIDE",
        "job_id": "",
        "reservation_id": "",
        "reason_code": brc or "OWNER_OVERRIDE",
        "created_at": ts.isoformat(),
        "idempotency_key": key,
        "payload": {
            "owner_id": owner_id,
            "matched_creative_id": matched_creative_id,
            "blocked_reason_code": brc,
        },
    }
    for _e in events:  # Muse splice bulk3: idempotent override
        if isinstance(_e, dict) and _e.get("idempotency_key") == key:
            return {"ok": True, "status": "recorded", "duplicate": True,
                    "event_id": _e.get("event_id"), "idempotency_key": key}
    events.append(ev)
    return {"ok": True, "status": "recorded", "event_id": ev["event_id"],
            "idempotency_key": key}


_FP_FIELDS = (
    ("script_fingerprint", "script_fingerprint_value"),
    ("hook_fingerprint", "hook_fingerprint_value"),
    ("topic_fingerprint", "topic_fingerprint_value"),
    ("metadata_fingerprint", "metadata_fingerprint_value"),
    ("visual_fingerprint", "visual_fingerprint_value"),
    ("audio_fingerprint", "audio_fingerprint_value"),
    ("structure_fingerprint", "structure_fingerprint_value"),
)


def _safe_ledger_row(le):
    row = {}
    for k in ("channel", "job_id", "creative_id", "kind", "candidate_id"):
        row[k] = le.get(k) if isinstance(le.get(k), str) else ""
    row["seq"] = le.get("seq") if isinstance(le.get("seq"), int) else ""
    for k in ("script_sig", "hook_sig", "visual_sig", "audio_sig"):
        row[k] = le.get(k) if isinstance(le.get(k), str) else ""
    fp = le.get("_fp")
    if isinstance(fp, dict):
        for src, dst in _FP_FIELDS:
            sub = fp.get(src)
            if isinstance(sub, dict) and isinstance(sub.get("value"), str):
                row[dst] = sub["value"]
        sc = fp.get("script_fingerprint") or {}
        hashes = sc.get("shingle_hashes")
        row["shingle_hash_count"] = len(hashes) if isinstance(hashes, list) else 0
    else:
        row["shingle_hash_count"] = 0
    row["verdict"] = None
    row["record_type"] = "ledger"
    return row


def _safe_event_row(ev):
    row = {}
    for k in ("event_id", "creative_id", "channel", "job_id", "event_type",
              "reservation_id", "reason_code", "created_at", "idempotency_key"):
        row[k] = ev.get(k) if isinstance(ev.get(k), str) else ""
    row["verdict"] = ev.get("event_type", "")
    row["record_type"] = "event"
    for k in ("kind", "candidate_id", "seq", "script_sig", "hook_sig",
              "visual_sig", "audio_sig", "script_fingerprint_value",
              "hook_fingerprint_value", "topic_fingerprint_value",
              "metadata_fingerprint_value", "visual_fingerprint_value",
              "audio_fingerprint_value", "structure_fingerprint_value",
              "shingle_hash_count"):
        row[k] = ""
    return row


_CSV_COLS = [
    "record_type", "channel", "job_id", "creative_id", "kind", "candidate_id",
    "seq", "event_type", "reason_code", "created_at", "reservation_id",
    "script_sig", "hook_sig", "visual_sig", "audio_sig",
    "script_fingerprint_value", "hook_fingerprint_value",
    "topic_fingerprint_value", "metadata_fingerprint_value",
    "visual_fingerprint_value", "audio_fingerprint_value",
    "structure_fingerprint_value", "shingle_hash_count", "verdict",
]


def export_json(state):
    err = _validate_state(state)
    if err:
        return json.dumps({"ok": False, "status": "blocked", "reason": err})
    ledger_rows = [_safe_ledger_row(x) for x in state.get("noveltyLedger", [])]
    event_rows = [_safe_event_row(x) for x in state.get("noveltyEvents", [])]
    return json.dumps({"ledger": ledger_rows, "events": event_rows}, indent=2)


def export_csv(state):
    err = _validate_state(state)
    if err:
        return "# blocked\n" + json.dumps(
            {"ok": False, "status": "blocked", "reason": err}
        )
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(_CSV_COLS)
    for le in state.get("noveltyLedger", []):
        row = _safe_ledger_row(le)
        w.writerow([row.get(c, "") for c in _CSV_COLS])
    for ev in state.get("noveltyEvents", []):
        row = _safe_event_row(ev)
        w.writerow([row.get(c, "") for c in _CSV_COLS])
    return out.getvalue()
```

## pipeline/tests/test_novelty_dashboard.py (draft, splice ke baad pass)

```python
# pipeline/tests/test_novelty_dashboard.py
import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

for _mod in ("novelty_integration", "novelty_registry", "novelty_lifecycle"):
    if _mod not in sys.modules:
        sys.modules[_mod] = types.ModuleType(_mod)

from novelty_dashboard import (
    report,
    candidate_explanation,
    export_json,
    export_csv,
    record_override,
)

NOW = "2026-12-17T10:00:00+00:00"
T_OLD = "2026-12-17T09:30:00+00:00"


def _base_state():
    events = [
        {"event_id": "e1", "channel": "snap", "creative_id": "c1",
         "event_type": "NOVELTY_CHECKED", "reason_code": "EXACT_MATCH",
         "created_at": T_OLD, "job_id": "j1", "reservation_id": "",
         "idempotency_key": ""},
        {"event_id": "e2", "channel": "snap", "creative_id": "c2",
         "event_type": "NOVELTY_RESERVED", "reason_code": "NEAR_DUP",
         "created_at": T_OLD, "job_id": "j2", "reservation_id": "r2",
         "idempotency_key": ""},
        {"event_id": "e3", "channel": "snap", "creative_id": "c3",
         "event_type": "NOVELTY_CHECKED", "reason_code": "CLEAR",
         "created_at": T_OLD, "job_id": "j3", "reservation_id": "",
         "idempotency_key": ""},
        {"event_id": "e4", "channel": "snap", "creative_id": "c4",
         "event_type": "GENERATION_FAILED", "reason_code": "",
         "created_at": T_OLD, "job_id": "j4", "reservation_id": "r4",
         "idempotency_key": ""},
        {"event_id": "e5", "channel": "snap", "creative_id": "c5",
         "event_type": "RESERVATION_EXPIRED", "reason_code": "",
         "created_at": T_OLD, "job_id": "", "reservation_id": "r5",
         "idempotency_key": ""},
        {"event_id": "e6", "channel": "snap", "creative_id": "c6",
         "event_type": "NOVELTY_CHECKED", "reason_code": "CAS_CONFLICT",
         "created_at": T_OLD, "job_id": "", "reservation_id": "",
         "idempotency_key": ""},
        {"event_id": "e7", "channel": "snap", "creative_id": "c7",
         "event_type": "NOVELTY_CHECKED", "reason_code": "RECHECK_REQUIRED",
         "created_at": T_OLD, "job_id": "", "reservation_id": "",
         "idempotency_key": ""},
    ]
    reservations = [
        {"reservation_id": "r1", "channel": "snap", "creative_id": "c1",
         "job_id": "j1", "status": "RESERVED", "candidate_fingerprint": "fp",
         "created_at": T_OLD, "expires_at": T_OLD, "lease_owner": "o",
         "lease_version": 1, "policy_version": "v1", "asset_sha": ""},
        {"reservation_id": "r2", "channel": "snap", "creative_id": "c2",
         "job_id": "j2", "status": "GENERATING",
         "candidate_fingerprint": "fp", "created_at": T_OLD,
         "expires_at": T_OLD, "lease_owner": "o", "lease_version": 1,
         "policy_version": "v1", "asset_sha": ""},
        {"reservation_id": "rx", "channel": "ramtech", "creative_id": "c9",
         "job_id": "", "status": "RELEASED", "candidate_fingerprint": "fp",
         "created_at": T_OLD, "expires_at": T_OLD, "lease_owner": "",
         "lease_version": 0, "policy_version": "", "asset_sha": ""},
    ]
    ledger = [
        {"channel": "snap", "job_id": "j1", "seq": 1,
         "creative_id": "c1", "kind": "original", "candidate_id": "cand1",
         "script_sig": "a" * 16, "hook_sig": "b" * 16,
         "visual_sig": "c" * 16, "audio_sig": "d" * 16,
         "_fp": {
             "script_fingerprint": {
                 "version": 1, "value": "f" * 32,
                 "shingle_hashes": ["h1", "h2"], "minhash": ["m1"],
             },
             "hook_fingerprint": {"value": "g" * 32},
             "topic_fingerprint": {"value": "h" * 32},
             "metadata_fingerprint": {"value": "i" * 32},
             "visual_fingerprint": {"value": "j" * 32},
             "audio_fingerprint": {"value": "k" * 32},
             "structure_fingerprint": {"value": "l" * 32},
         }},
        {"channel": "ramtech", "job_id": "j9", "seq": 9,
         "creative_id": "c9", "kind": "legacy", "candidate_id": "cand9",
         "script_sig": "e" * 16, "topic_sig": "t" * 16,
         "demo_sig": "d" * 16, "cta_sig": "c" * 16},
    ]
    return {"noveltyEvents": events, "noveltyReservations": reservations,
            "noveltyLedger": ledger}


class TestReport(unittest.TestCase):
    def test_counts_per_channel(self):
        out = report(_base_state(), now_iso=NOW)
        self.assertTrue(out["ok"], out)
        snap = out["channels"]["snap"]
        self.assertEqual(snap["active_reservations"], 2)
        self.assertEqual(snap["exact_blocked"], 1)
        self.assertEqual(snap["near_held"], 1)
        self.assertEqual(snap["cleared"], 1)
        self.assertEqual(snap["generation_failures"], 1)
        self.assertEqual(snap["expired_reservations"], 1)
        self.assertEqual(snap["cas_conflicts"], 1)
        self.assertEqual(snap["recheck_required"], 1)
        self.assertEqual(snap["legacy_unverified"], 0)
        self.assertEqual(snap["last60_coverage"], 1)  # Muse splice: ledger-based coverage
        self.assertEqual(out["channels"]["ramtech"]["legacy_unverified"], 1)
        self.assertEqual(out["generated_at"], NOW)

    def test_malformed_state_blocked(self):
        st = _base_state()
        st["noveltyEvents"] = {}
        out = report(st, now_iso=NOW)
        self.assertFalse(out["ok"])
        self.assertEqual(out["status"], "blocked")

    def test_missing_keys_empty_not_malformed(self):
        out = report({}, now_iso=NOW)
        self.assertTrue(out["ok"])
        self.assertEqual(set(out["channels"]), {"snap","editing","ramtech"})  # Muse splice
        self.assertEqual(out["generated_at"], NOW)

    def test_malformed_ledger(self):
        st = _base_state()
        st["noveltyLedger"] = [{"x": 1}]
        out = report(st, now_iso=NOW)
        self.assertFalse(out["ok"])

    def test_malformed_reservations(self):
        st = _base_state()
        st["noveltyReservations"] = [42]
        out = report(st, now_iso=NOW)
        self.assertFalse(out["ok"])


class TestExport(unittest.TestCase):
    def test_export_no_script(self):
        st = _base_state()
        st["noveltyLedger"][0]["raw_script"] = (
            "RAW SCRIPT SECRET LEAK TEXT"
        )
        j = export_json(st)
        self.assertNotIn("RAW SCRIPT SECRET LEAK TEXT", j)
        c = export_csv(st)
        self.assertNotIn("RAW SCRIPT SECRET LEAK TEXT", c)

    def test_export_no_shingle_words(self):
        st = _base_state()
        st["noveltyLedger"][0]["_fp"]["script_fingerprint"]["shingle_hashes"] = [
            "word_one", "word_two",
        ]
        j = export_json(st)
        self.assertNotIn("word_one", j)
        self.assertNotIn("word_two", j)
        c = export_csv(st)
        self.assertNotIn("word_one", c)

    def test_export_malformed_blocked(self):
        st = {"noveltyEvents": "nope"}
        self.assertIn("blocked", export_json(st))
        self.assertIn("blocked", export_csv(st))


class TestOverride(unittest.TestCase):
    def test_override_requires_reason(self):
        out = record_override(_base_state(), "cand1", "old1", "", "owner",
                              NOW)
        self.assertFalse(out["ok"])
        self.assertEqual(out["status"], "blocked")

    def test_override_requires_owner(self):
        out = record_override(_base_state(), "cand1", "old1", "why", "",
                              NOW)
        self.assertFalse(out["ok"])

    def test_override_cannot_clear_blocked_codes(self):
        for code in ("PRIVACY", "CORRUPT_LEDGER", "POSTING_LOCK",
                     "INVALID_ASSET", "NOVELTY_CHECK_BLOCKED"):
            out = record_override(_base_state(), "cand1", "old1", "why",
                                  "owner", NOW, blocked_reason_code=code)
            self.assertFalse(out["ok"], code)

    def test_override_records_event(self):
        st = _base_state()
        out = record_override(st, "cand1", "old1", "user override", "owner",
                              NOW)
        self.assertTrue(out["ok"])
        self.assertEqual(out["status"], "recorded")
        ev = st["noveltyEvents"][-1]
        self.assertEqual(ev["event_type"], "OWNER_OVERRIDE")
        self.assertTrue(ev["idempotency_key"])

    def test_override_idempotency_key_stable(self):
        out1 = record_override(_base_state(), "cand1", "old1", "why",
                               "owner", NOW)
        out2 = record_override(_base_state(), "cand1", "old1", "why",
                               "owner", NOW)
        self.assertEqual(out1["idempotency_key"], out2["idempotency_key"])


class TestExplanation(unittest.TestCase):
    def test_shape(self):
        verdict = {
            "verdict": "EXACT", "allowed": False,
            "matched_creative_id": "old1", "similarity": 0.97,
            "dimension_scores": {"script": 0.99, "hook": 0.95},
            "reasons": ["identical script fingerprint"], "policy_version": "v3",
        }
        ex = candidate_explanation(verdict)
        self.assertEqual(ex["verdict"], "EXACT")
        self.assertFalse(ex["allowed"])
        self.assertEqual(ex["matched_creative_id"], "old1")
        self.assertEqual(ex["similarity"], 0.97)
        self.assertIsInstance(ex["dimension_scores"], dict)
        self.assertIsInstance(ex["reasons"], list)
        self.assertIn("Exact", ex["summary_hi"])

    def test_invalid_verdict_does_not_crash(self):
        ex = candidate_explanation(None)
        self.assertEqual(ex["verdict"], "INVALID")
        self.assertIn("summary_hi", ex)


if __name__ == "__main__":
    unittest.main()
```

## pipeline/tests/test_novelty_fault_injection.py (draft, splice ke baad pass)

```python
# pipeline/tests/test_novelty_fault_injection.py
import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

for _mod in ("novelty_integration", "novelty_registry", "novelty_lifecycle"):
    if _mod not in sys.modules:
        sys.modules[_mod] = types.ModuleType(_mod)

from novelty_dashboard import report, record_override, export_json, export_csv

NOW = "2026-12-17T10:00:00+00:00"
T = "2026-12-17T09:30:00+00:00"


class SupabaseConflictError(Exception):
    pass


class FakeConflictClient:
    def reserve_with_cas(self, *args, **kwargs):
        raise SupabaseConflictError("row conflict")


def _state_with_events(events, reservations=None, ledger=None):
    return {
        "noveltyEvents": events or [],
        "noveltyReservations": reservations or [],
        "noveltyLedger": ledger or [],
    }


def _ev(etype, ch="snap", rc="", rid="", cid="c", job="j"):
    return {
        "event_id": "id", "channel": ch, "creative_id": cid,
        "event_type": etype, "reason_code": rc, "job_id": job,
        "reservation_id": rid, "created_at": T, "idempotency_key": "",
    }


def _res(status, rid="r", ch="snap"):
    return {
        "reservation_id": rid, "channel": ch, "creative_id": "c",
        "job_id": "j", "status": status, "candidate_fingerprint": "fp",
        "created_at": T, "expires_at": T, "lease_owner": "o",
        "lease_version": 1, "policy_version": "v1", "asset_sha": "",
    }


class TestFaultInjection(unittest.TestCase):
    def test_malformed_ledger_blocked(self):
        st = _state_with_events([], ledger=[{"x": 1}])
        out = report(st, now_iso=NOW)
        self.assertFalse(out["ok"])
        self.assertEqual(out["status"], "blocked")

    def test_malformed_reservations_blocked(self):
        st = _state_with_events([], reservations="oops")
        out = report(st, now_iso=NOW)
        self.assertFalse(out["ok"])

    def test_malformed_events_blocked(self):
        st = _state_with_events([17])
        out = report(st, now_iso=NOW)
        self.assertFalse(out["ok"])

    def test_expired_reservation_counted(self):
        events = [
            _ev("RESERVATION_EXPIRED", rid="r_old"),
            _ev("NOVELTY_RESERVED", rid="r_live"),
        ]
        reservations = [_res("EXPIRED", "r_old"), _res("RESERVED", "r_live")]
        out = report(_state_with_events(events, reservations), now_iso=NOW)
        self.assertTrue(out["ok"])
        self.assertEqual(out["channels"]["snap"]["expired_reservations"], 1)
        self.assertEqual(out["channels"]["snap"]["active_reservations"], 1)

    def test_cas_conflict_hold(self):
        client = FakeConflictClient()
        with self.assertRaises(SupabaseConflictError):
            client.reserve_with_cas(
                {"reservation_id": "r1", "lease_version": 1}
            )
        events = [_ev("NOVELTY_CHECKED", rc="CAS_CONFLICT")]
        out = report(_state_with_events(events), now_iso=NOW)
        self.assertTrue(out["ok"])
        self.assertEqual(out["channels"]["snap"]["cas_conflicts"], 1)

    def test_failed_generation_releases(self):
        events = [
            _ev("NOVELTY_RESERVED", rid="r1"),
            _ev("GENERATION_FAILED", rid="r1"),
            _ev("RESERVATION_RELEASED", rid="r1"),
        ]
        reservations = [_res("RELEASED", "r1")]
        out = report(_state_with_events(events, reservations), now_iso=NOW)
        self.assertTrue(out["ok"])
        snap = out["channels"]["snap"]
        self.assertEqual(snap["active_reservations"], 0)
        self.assertEqual(snap["generation_failures"], 1)

    def test_derivative_does_not_consume_slot(self):
        events = [_ev("RESERVATION_RELEASED", rid="r1")]
        reservations = [_res("RELEASED", "r1")]
        ledger = [{
            "channel": "snap", "job_id": "jD", "seq": 2,
            "creative_id": "cD", "kind": "derivative",
            "candidate_id": "candD", "script_sig": "a" * 16,
            "_fp": {"script_fingerprint": {"value": "f" * 32,
                                           "shingle_hashes": []}},
        }]
        out = report(
            _state_with_events(events, reservations, ledger), now_iso=NOW
        )
        self.assertTrue(out["ok"])
        self.assertEqual(out["channels"]["snap"]["active_reservations"], 0)
        self.assertEqual(out["channels"]["snap"]["legacy_unverified"], 0)

    def test_duplicate_idempotency_key_events_kept(self):
        st = _state_with_events([])
        a = record_override(st, "cand1", "old1", "why", "owner", NOW)
        b = record_override(st, "cand1", "old1", "why", "owner", NOW)
        self.assertEqual(a["idempotency_key"], b["idempotency_key"])
        self.assertEqual(a["event_id"], b["event_id"])  # Muse splice: idempotent
        self.assertEqual(len(st["noveltyEvents"]), 1)

    def test_override_on_malformed_state_blocked(self):
        st = {"noveltyEvents": "malformed"}  # Muse splice: missing keys = empty per spec
        out = record_override(st, "c", "m", "reason", "owner", NOW)
        self.assertFalse(out["ok"])

    def test_zero_network(self):
        st = _state_with_events(
            [_ev("NOVELTY_CHECKED", rc="CLEAR")], [_res("RESERVED")]
        )
        with mock.patch("socket.socket",
                        side_effect=AssertionError("network")), \
             mock.patch("urllib.request.urlopen",
                        side_effect=AssertionError("network")):
            out = report(st, now_iso=NOW)
            self.assertTrue(out["ok"])
            self.assertIsInstance(export_json(st), str)
            self.assertIsInstance(export_csv(st), str)


if __name__ == "__main__":
    unittest.main()
```
