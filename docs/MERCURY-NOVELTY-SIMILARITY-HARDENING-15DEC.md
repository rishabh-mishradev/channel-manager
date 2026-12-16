# Mercury novelty_similarity hardening draft — 15 Dec 2026

Status: DRAFT ONLY. Asal pipeline apply NAHI kiya. Posting taale band.

## Gap (probe se sabit, asal code par)
- History khaali / primary dono taraf comparable nahi -> `DISTINCT allowed=True` fail-open.
- Identical script+hook canon (ulta kram bhi, token-Jaccard 1.0) par alag fingerprint -> similarity 0.45 `DISTINCT allowed=True` (fixed denominator). Asal caller `novelty_registry` `*_canon` bhejta hi nahi, isliye near-duplicate text score real path mein kabhi banta hi nahi tha — canon mile toh ab sakht gate, na mile toh fingerprint-antar hi saboot (real path tootta nahi).
- Exact hook repeat script-missing par `DISTINCT allowed=True`.
- Derivative advisory exact script+visual+audio par bhi jeet-ta tha.
- Whitespace fingerprint primary maan liya jaata tha; SHA-256 upper/lower exact miss; version-mismatch fingerprint exact-match ho jaata tha.
- `channel=["snap"]` TypeError crash; unknown/uppercase channel chup-chaap snap default; policy_version kuch bhi chal jaata tha.
- `dimension_similarity` non-dict / dim=123 crash; NO_TEXT/NO_ALG nakli 0.0 score (distinct saboot jaisa).
- Bada canon text bina cap token-set (DoS); non-str candidate/creative id raw echo.

## Mercury rounds (low, ek-ek call)
- Round 1: 67,714 token, finish=length, output 0 char — REJECT (reasoning budget kha gaya).
- Round 2 (12,969 token): module zyadatar sahi, par derivative advisory visual/audio-only karke existing test toda, `channel` list aur `dim=123` crash bache, test import `pipeline.` invent + apne 2 test FAIL.
- Corrected round (13,087 token): module probe 22/22 PASS; test file pytest-style thi (unittest 0 test) — REJECT, neeche Muse unittest splice hai.

## Test (offline asal run, /tmp overlay, network-zero)
- Muse probe 22/22 PASS.
- Muse splice test file 20/20 PASS.
- Maujooda overlay: test_novelty_similarity + registry + fingerprints 43/43 PASS; dashboard + fault_injection 25/25 PASS.

## Behaviour badlav owner ko batana hai
- History mein comparable primary na ho -> INSUFFICIENT_DATA blocked (pehle allowed).
- Script Jaccard >=0.80 NEAR_DUPLICATE blocked; hook/topic Jaccard >=0.90 TOPIC_OVERLAP blocked (derivative advisory hook/topic par jeetegi, script par nahi).
- Exact script derivative par bhi block; exact visual/audio master-link par advisory barkarar.
- Unknown channel / galat policy_version -> NOVELTY_CHECK_BLOCKED.
- Threshold (0.80/0.90) calibration asal content par NOT VERIFIED.

## Apply-ready
Haan draft ke roop mein — poori file replacement `pipeline/novelty_similarity.py` + nayi test file `pipeline/tests/test_novelty_similarity_hardening_15dec.py`, phir poori suite + laptop/push/CI. Asal near-duplicate text pakad tabhi hogi jab caller canon/shingle bheje — woh wiring alag gap hai, is draft ka daava nahi.

## Module (Mercury corrected, jaisa aaya)
```python
# novelty_similarity.py
"""Versioned similarity policy and explainable verdicts.

Hard rules always win; weighted score never overrides an exact duplicate,
derivative linkage, or non-available dimension.

Missing-dimension policy:
- Primary requirements per channel (fail closed if unmet):
    snap/editing   : script OR hook must be present
    ramtech        : topic OR hook must be present
- Non‑primary missing dimensions are recorded NOT_AVAILABLE and contribute 0
  weight; score denominator is fixed (sum of all weights = 1.0).
- Exposes missing_dimensions for diagnostics.
"""

VERDICTS = (
    "EXACT_DUPLICATE", "NEAR_DUPLICATE", "STRUCTURAL_DUPLICATE",
    "VISUAL_REUSE", "AUDIO_REUSE", "TOPIC_OVERLAP",
    "DISTINCT", "INSUFFICIENT_DATA", "NOVELTY_CHECK_BLOCKED",
)

POLICY_VERSION = "novelty-v1"
FP_VERSION_REF = "fp-v1"

WEIGHTS = {
    "script": 0.25,
    "hook": 0.20,
    "topic": 0.15,
    "structure": 0.15,
    "visual": 0.10,
    "audio": 0.10,
    "metadata": 0.05,
}
# sum of WEIGHTS == 1.0 (fixed denominator)

BANDS = {"block": 0.90, "hold": 0.80, "warning": 0.65}

CORE = ("script_fingerprint", "hook_fingerprint", "topic_fingerprint")

# per‑channel primary requirements: each channel must have at least one of
# the listed dimensions available
PRIMARY_BY_CHANNEL = {
    "snap": ("script_fingerprint", "hook_fingerprint"),
    "editing": ("script_fingerprint", "hook_fingerprint"),
    "ramtech": ("topic_fingerprint", "hook_fingerprint"),
}

_CANON_LIMIT = 20000

def _strip_value(v):
    return v.strip() if isinstance(v, str) else v

def _dim_available(fp):
    if not isinstance(fp, dict):
        return False
    val = fp.get("value")
    if not isinstance(val, str):
        return False
    val = val.strip()
    if not val or val == "NOT_AVAILABLE":
        return False
    version = fp.get("version")
    if version is not None and version != FP_VERSION_REF:
        return False
    return True

def _is_sha256_hex(s):
    """True if s is a 64‑character hex string (SHA‑256)."""
    return len(s) == 64 and all(c in "0123456789abcdefABCDEF" for c in s)

def _values_equal(a, b):
    a = _strip_value(a)
    b = _strip_value(b)
    if _is_sha256_hex(a) and _is_sha256_hex(b):
        return a.lower() == b.lower()
    return a == b

def dimension_similarity(cand, hist, dim):
    """Returns (score, reason, detail). score None => dimension unavailable."""
    if not isinstance(cand, dict) or not isinstance(hist, dict):
        return None, "MALFORMED", "candidate/history not dict"
    if not isinstance(dim, str) or dim not in WEIGHTS:
        return None, "NO_ALG", "unknown dimension"
    key = dim + "_fingerprint"
    c = cand.get(key)
    h = hist.get(key)
    if not _dim_available(c):
        return None, "NOT_AVAILABLE", "candidate dimension unavailable"
    if not _dim_available(h):
        return None, "NOT_AVAILABLE", "history dimension unavailable"
    if _values_equal(c["value"], h["value"]):
        return 1.0, "EXACT_MATCH", f"{dim} exact fingerprint match"
    if dim in ("script", "hook", "topic", "structure", "metadata"):
        cc = cand.get(dim + "_canon")
        hc = hist.get(dim + "_canon")
        if not isinstance(cc, str) or not isinstance(hc, str):
            return None, "NO_TEXT", "no canonical text"
        if len(cc) > _CANON_LIMIT or len(hc) > _CANON_LIMIT:
            return None, "CANON_OVERSIZED", "canonical text too large"
        cset = set(cc.split())
        hset = set(hc.split())
        if not cset or not hset:
            return None, "NO_TOKENS", "empty token sets"
        inter = cset & hset
        return len(inter) / len(cset | hset), "TOKEN_JACCARD", f"{dim} token Jaccard"
    return None, "NO_ALG", "no algorithm for dimension"

def _hard_rules(cand, hist):
    """Returns (rule, reason). rule in {block, hold-review, advisory-derivative}."""
    # exact script always blocks
    cs, hs = cand.get("script_fingerprint"), hist.get("script_fingerprint")
    if (_dim_available(cs) and _dim_available(hs) and _values_equal(cs["value"], hs["value"])):
        return "block", "exact script fingerprint match"

    # derivative advisory if master link exists (before other exact checks)
    master_id = cand.get("master_id")
    creative_id = hist.get("creative_id")
    master_ok = isinstance(master_id, str) and master_id.strip()
    creative_ok = isinstance(creative_id, str) and creative_id.strip()
    if master_ok and creative_ok and master_id.strip() == creative_id.strip():
        return "advisory-derivative", "derivative of same master"

    # exact hook -> block
    ch, hh = cand.get("hook_fingerprint"), hist.get("hook_fingerprint")
    if (_dim_available(ch) and _dim_available(hh) and _values_equal(ch["value"], hh["value"])):
        return "block", "exact hook match"

    # exact visual -> block
    cv, hv = cand.get("visual_fingerprint"), hist.get("visual_fingerprint")
    if (_dim_available(cv) and _dim_available(hv) and _values_equal(cv["value"], hv["value"])):
        return "block", "exact visual reuse"

    # exact audio -> block or hold-review for teaser
    ca, ha = cand.get("audio_fingerprint"), hist.get("audio_fingerprint")
    if _dim_available(ca) and _dim_available(ha) and _values_equal(ca["value"], ha["value"]):
        cand_kind = cand.get("kind")
        hist_kind = hist.get("kind")
        if isinstance(cand_kind, str):
            cand_kind = cand_kind.strip().lower()
        if isinstance(hist_kind, str):
            hist_kind = hist_kind.strip().lower()
        if cand_kind in ("teaser", "song_teaser") and hist_kind in ("song", "long_song"):
            if master_ok and creative_ok and master_id.strip() == creative_id.strip():
                return "advisory-derivative", "same audio reused for linked teaser"
            return "hold-review", "same audio reused for teaser without master link"
        return "block", "exact audio reuse"

    # exact structure -> hold-review
    cst, hst = cand.get("structure_fingerprint"), hist.get("structure_fingerprint")
    if (_dim_available(cst) and _dim_available(hst) and _values_equal(cst["value"], hst["value"])):
        return "hold-review", "structural duplicate workflow"
    return None, None

def _collect_missing_dimensions(cand):
    """Return list of dimension names that are NOT_AVAILABLE (or missing)."""
    missing = []
    for dim in WEIGHTS:
        fp = cand.get(dim + "_fingerprint")
        if not _dim_available(fp):
            missing.append(dim)
    return missing

def _sanitize_id(value):
    if isinstance(value, str):
        return value.strip() or None
    return None

def _base_response(cand, hist, channel, policy_version):
    cand_id = _sanitize_id(cand.get("candidate_id")) if isinstance(cand, dict) else None
    hist_id = _sanitize_id(hist.get("creative_id")) if isinstance(hist, dict) else None
    return {
        "candidate_id": cand_id,
        "matched_creative_id": hist_id,
        "channel": channel,
        "policy_version": policy_version,
        "fingerprint_version": FP_VERSION_REF,
        "allowed": False,
        "allowed_as_derivative": False,
        "allowed_as_new_master": False,
    }

def novelty_verdict(cand, hist, channel="snap", policy_version=POLICY_VERSION):
    """Explainable verdict vs one historical creative.

    channel determines which primary dimensions are required. For snap/editing
    script OR hook must be present; for ramtech topic OR hook must be present.
    Missing non‑primary dimensions are recorded NOT_AVAILABLE, they do not block.
    """
    if not isinstance(cand, dict) or not isinstance(hist, dict):
        resp = {"verdict": "NOVELTY_CHECK_BLOCKED",
                "reason_code": "NOVELTY_CHECK_BLOCKED",
                "reason_detail": "malformed candidate/history",
                "similarity": None, "dimension_scores": {},
                "missing_dimensions": [], "reasons": ["malformed input"]}
        resp.update(_base_response(cand or {}, hist or {}, channel, policy_version))
        return resp

    # channel and policy validation (must be strings)
    if not isinstance(channel, str) or not isinstance(policy_version, str):
        resp = {"verdict": "NOVELTY_CHECK_BLOCKED",
                "reason_code": "NOVELTY_CHECK_BLOCKED",
                "reason_detail": "unsupported channel or policy version",
                "similarity": None, "dimension_scores": {},
                "missing_dimensions": _collect_missing_dimensions(cand),
                "reasons": ["unsupported channel or policy version"]}
        resp.update(_base_response(cand, hist, channel, policy_version))
        return resp

    if channel not in PRIMARY_BY_CHANNEL or policy_version != POLICY_VERSION:
        resp = {"verdict": "NOVELTY_CHECK_BLOCKED",
                "reason_code": "NOVELTY_CHECK_BLOCKED",
                "reason_detail": "unsupported channel or policy version",
                "similarity": None, "dimension_scores": {},
                "missing_dimensions": _collect_missing_dimensions(cand),
                "reasons": ["unsupported channel or policy version"]}
        resp.update(_base_response(cand, hist, channel, policy_version))
        return resp

    # script canon oversized -> block
    cs_canon = cand.get("script_canon")
    hs_canon = hist.get("script_canon")
    if (isinstance(cs_canon, str) and len(cs_canon) > _CANON_LIMIT) or \
       (isinstance(hs_canon, str) and len(hs_canon) > _CANON_LIMIT):
        resp = {"verdict": "NOVELTY_CHECK_BLOCKED",
                "reason_code": "NOVELTY_CHECK_BLOCKED",
                "reason_detail": "script canon oversized",
                "similarity": None, "dimension_scores": {},
                "missing_dimensions": _collect_missing_dimensions(cand),
                "reasons": ["script canon oversized"]}
        resp.update(_base_response(cand, hist, channel, policy_version))
        return resp

    # primary availability on both sides
    primary = PRIMARY_BY_CHANNEL[channel]
    cand_present = [dim for dim in primary if _dim_available(cand.get(dim))]
    hist_present = [dim for dim in primary if _dim_available(hist.get(dim))]
    if not cand_present or not hist_present:
        missing_core = [dim for dim in primary if not _dim_available(cand.get(dim))]
        resp = {"verdict": "INSUFFICIENT_DATA",
                "reason_code": "INSUFFICIENT_DATA",
                "reason_detail": "missing primary dimensions: " + ",".join(missing_core),
                "similarity": None, "dimension_scores": {},
                "missing_dimensions": _collect_missing_dimensions(cand),
                "reasons": ["missing core data — not enough to judge"]}
        resp.update(_base_response(cand, hist, channel, policy_version))
        return resp

    rule, rule_reason = _hard_rules(cand, hist)
    base = _base_response(cand, hist, channel, policy_version)

    if rule == "block":
        if "script" in rule_reason:
            verdict = "EXACT_DUPLICATE"
        elif "hook" in rule_reason:
            verdict = "TOPIC_OVERLAP"
        elif "visual" in rule_reason:
            verdict = "VISUAL_REUSE"
        elif "audio" in rule_reason:
            verdict = "AUDIO_REUSE"
        else:
            verdict = "EXACT_DUPLICATE"
        resp = {"verdict": verdict, "reason_code": verdict,
                "reason_detail": rule_reason, "similarity": 1.0,
                "dimension_scores": {},
                "missing_dimensions": _collect_missing_dimensions(cand),
                "reasons": [rule_reason]}
        resp.update(base)
        resp["allowed"] = False
        resp["allowed_as_derivative"] = False
        resp["allowed_as_new_master"] = False
        return resp

    if rule == "advisory-derivative":
        # Only script Jaccard can override derivative; hook/topic are ignored.
        script_sc = None
        sc, how, why = dimension_similarity(cand, hist, "script")
        if sc is not None:
            script_sc = sc
        if script_sc is not None and script_sc >= 0.80:
            resp = {"verdict": "NEAR_DUPLICATE", "reason_code": "NEAR_DUPLICATE",
                    "reason_detail": "script token Jaccard >= 0.80",
                    "similarity": round(script_sc, 4),
                    "dimension_scores": {"script": {"score": round(script_sc, 2), "status": how, "reason": why}},
                    "missing_dimensions": _collect_missing_dimensions(cand),
                    "reasons": ["script token Jaccard >= 0.80"]}
            resp.update(base)
            resp["allowed"] = False
            resp["allowed_as_derivative"] = False
            resp["allowed_as_new_master"] = False
            return resp
        resp = {"verdict": "DISTINCT", "reason_code": "ADVISORY_DERIVATIVE",
                "reason_detail": rule_reason, "similarity": None,
                "dimension_scores": {},
                "missing_dimensions": _collect_missing_dimensions(cand),
                "reasons": [rule_reason],
                "allowed": False, "allowed_as_derivative": True,
                "allowed_as_new_master": False}
        resp.update(base)
        resp["allowed_as_derivative"] = True
        resp["allowed_as_new_master"] = False
        return resp

    scores = {}
    reasons = []
    weighted = 0.0
    for dim, w in WEIGHTS.items():
        sc, how, why = dimension_similarity(cand, hist, dim)
        if sc is None:
            scores[dim] = {"score": None, "status": how, "reason": why}
            continue
        scores[dim] = {"score": round(sc, 2), "status": how, "reason": why}
        weighted += w * sc
        if how == "EXACT_MATCH":
            reasons.append(why)
        elif how == "TOKEN_JACCARD" and sc >= 0.6:
            reasons.append(f"{why} ({sc:.2f})")

    # hard rule thresholds for token Jaccard (independent of weights)
    script_sc = scores.get("script", {}).get("score")
    hook_sc = scores.get("hook", {}).get("score")
    topic_sc = scores.get("topic", {}).get("score")
    if script_sc is not None and script_sc >= 0.80:
        resp = {"verdict": "NEAR_DUPLICATE", "reason_code": "NEAR_DUPLICATE",
                "reason_detail": "script token Jaccard >= 0.80",
                "similarity": round(weighted, 4),
                "dimension_scores": scores,
                "missing_dimensions": _collect_missing_dimensions(cand),
                "reasons": ["script token Jaccard >= 0.80"]}
        resp.update(base)
        resp["allowed"] = False
        resp["allowed_as_derivative"] = False
        resp["allowed_as_new_master"] = False
        return resp
    if hook_sc is not None and hook_sc >= 0.90:
        resp = {"verdict": "TOPIC_OVERLAP", "reason_code": "TOPIC_OVERLAP",
                "reason_detail": "hook token Jaccard >= 0.90",
                "similarity": round(weighted, 4),
                "dimension_scores": scores,
                "missing_dimensions": _collect_missing_dimensions(cand),
                "reasons": ["hook token Jaccard >= 0.90"]}
        resp.update(base)
        resp["allowed"] = False
        resp["allowed_as_new_master"] = False
        resp["allowed_as_derivative"] = False
        return resp
    if topic_sc is not None and topic_sc >= 0.90:
        resp = {"verdict": "TOPIC_OVERLAP", "reason_code": "TOPIC_OVERLAP",
                "reason_detail": "topic token Jaccard >= 0.90",
                "similarity": round(weighted, 4),
                "dimension_scores": scores,
                "missing_dimensions": _collect_missing_dimensions(cand),
                "reasons": ["topic token Jaccard >= 0.90"]}
        resp.update(base)
        resp["allowed"] = False
        resp["allowed_as_new_master"] = False
        resp["allowed_as_derivative"] = False
        return resp

    similarity = weighted  # fixed denominator = 1.0

    if rule == "hold-review":
        if "structural" in rule_reason:
            verdict = "STRUCTURAL_DUPLICATE"
        elif "audio" in rule_reason:
            verdict = "AUDIO_REUSE"
        else:
            verdict = "TOPIC_OVERLAP"
        resp = {"verdict": verdict, "reason_code": verdict,
                "reason_detail": rule_reason,
                "similarity": round(similarity, 4),
                "dimension_scores": scores,
                "missing_dimensions": _collect_missing_dimensions(cand),
                "reasons": [rule_reason]}
        resp.update(base)
        resp["allowed"] = False
        resp["allowed_as_derivative"] = False
        resp["allowed_as_new_master"] = False
        return resp

    if similarity >= BANDS["block"] or similarity >= BANDS["hold"]:
        verdict = "NEAR_DUPLICATE"
    elif similarity >= BANDS["warning"]:
        topic_score = scores.get("topic", {}).get("score")
        if topic_score is not None and topic_score >= 0.7:
            verdict = "TOPIC_OVERLAP"
        else:
            verdict = "DISTINCT"
    else:
        verdict = "DISTINCT"

    resp = {"verdict": verdict, "reason_code": verdict,
            "reason_detail": "; ".join(reasons) if reasons else "no strong overlap",
            "similarity": round(similarity, 4),
            "dimension_scores": scores,
            "missing_dimensions": _collect_missing_dimensions(cand),
            "reasons": reasons}
    resp.update(base)
    if verdict in ("DISTINCT", "TOPIC_OVERLAP"):
        resp["allowed"] = True
        resp["allowed_as_new_master"] = True
        resp["allowed_as_derivative"] = False
    else:
        resp["allowed"] = False
        resp["allowed_as_new_master"] = False
        resp["allowed_as_derivative"] = False
    return resp
```

## Test file (Muse splice)
```python
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from novelty_similarity import novelty_verdict as V, dimension_similarity as D

def fp(v, version="fp-v1"):
    return {"value": v, "version": version}

BC = {"candidate_id": "c", "kind": "clip",
      "script_fingerprint": fp("s1"), "hook_fingerprint": fp("h1")}
BH = {"creative_id": "cr1", "kind": "clip",
      "script_fingerprint": fp("s2"), "hook_fingerprint": fp("h2")}
WORDS = " ".join("w%d" % i for i in range(20))
WORDS2 = " ".join(["w%d" % i for i in range(19)] + ["x"])  # jaccard 19/21

class TestHardening(unittest.TestCase):
    def test_derivative_diff_advisory(self):
        v = V({**BC, "master_id": "cr1"}, BH)
        self.assertEqual(v["reason_code"], "ADVISORY_DERIVATIVE")
        self.assertTrue(v["allowed_as_derivative"])
        self.assertFalse(v["allowed_as_new_master"])
    def test_derivative_exact_script_blocks(self):
        v = V({**BC, "master_id": "cr1", "script_fingerprint": fp("same")},
              {**BH, "script_fingerprint": fp("same")})
        self.assertEqual(v["verdict"], "EXACT_DUPLICATE"); self.assertFalse(v["allowed"])
    def test_derivative_visual_advisory(self):
        v = V({**BC, "master_id": "cr1", "visual_fingerprint": fp("v")},
              {**BH, "visual_fingerprint": fp("v")})
        self.assertTrue(v["allowed_as_derivative"])
    def test_channel_list_blocked_no_crash(self):
        self.assertEqual(V(BC, BH, channel=["snap"])["verdict"], "NOVELTY_CHECK_BLOCKED")
    def test_channel_upper_blocked(self):
        self.assertEqual(V(BC, BH, channel="RAMTECH")["verdict"], "NOVELTY_CHECK_BLOCKED")
    def test_policy_list_blocked(self):
        self.assertEqual(V(BC, BH, policy_version=["x"])["verdict"], "NOVELTY_CHECK_BLOCKED")
    def test_dimension_malformed(self):
        self.assertIsNone(D({}, {}, 123)[0]); self.assertIsNone(D(None, {}, "script")[0])
        self.assertIsNone(D({}, {}, "bogus")[0])
    def test_hist_empty_insufficient(self):
        v = V(BC, {"creative_id": "x"})
        self.assertEqual(v["verdict"], "INSUFFICIENT_DATA"); self.assertFalse(v["allowed"])
    def test_script_jaccard_near_duplicate(self):
        v = V({**BC, "script_canon": WORDS}, {**BH, "script_canon": WORDS2})
        self.assertEqual(v["verdict"], "NEAR_DUPLICATE"); self.assertFalse(v["allowed"])
    def test_hook_jaccard_blocked(self):
        v = V({**BC, "hook_canon": WORDS}, {**BH, "hook_canon": WORDS2})
        self.assertEqual(v["verdict"], "TOPIC_OVERLAP"); self.assertFalse(v["allowed"])
    def test_topic_jaccard_blocked(self):
        v = V({**BC, "topic_fingerprint": fp("t"), "topic_canon": WORDS},
              {**BH, "topic_fingerprint": fp("t2"), "topic_canon": WORDS2})
        self.assertEqual(v["verdict"], "TOPIC_OVERLAP"); self.assertFalse(v["allowed"])
    def test_hook_exact_script_missing_blocked(self):
        v = V({"hook_fingerprint": fp("h")},
              {"script_fingerprint": fp("s"), "hook_fingerprint": fp("h")})
        self.assertFalse(v["allowed"])
    def test_whitespace_primary_insufficient(self):
        self.assertEqual(V({"script_fingerprint": fp("  ")}, BH)["verdict"], "INSUFFICIENT_DATA")
    def test_sha_case_exact(self):
        v = V({**BC, "script_fingerprint": fp("A" * 64)},
              {**BH, "script_fingerprint": fp("a" * 64)})
        self.assertEqual(v["verdict"], "EXACT_DUPLICATE")
    def test_oversized_script_canon_blocked(self):
        v = V({**BC, "script_canon": "x " * 11000}, {**BH, "script_canon": "y"})
        self.assertEqual(v["verdict"], "NOVELTY_CHECK_BLOCKED")
    def test_teaser_strip_lower(self):
        v = V({**BC, "kind": " Teaser ", "audio_fingerprint": fp("a")},
              {**BH, "kind": "song", "audio_fingerprint": fp("a")})
        self.assertEqual(v["verdict"], "AUDIO_REUSE"); self.assertFalse(v["allowed"])
    def test_non_str_ids_none(self):
        v = V({**BC, "candidate_id": 123}, {**BH, "creative_id": ["x"]})
        self.assertIsNone(v["candidate_id"]); self.assertIsNone(v["matched_creative_id"])
    def test_distinct_real_allowed(self):
        v = V(BC, BH); self.assertTrue(v["allowed"]); self.assertEqual(v["verdict"], "DISTINCT")
    def test_malformed_blocked(self):
        self.assertEqual(V(None, None)["verdict"], "NOVELTY_CHECK_BLOCKED")
    def test_script_only_distinct_allowed(self):
        c = {"script_fingerprint": fp("s1"), "topic_fingerprint": fp("t1"),
             "structure_fingerprint": fp("st1"), "visual_fingerprint": fp("v1"),
             "audio_fingerprint": fp("a1"), "metadata_fingerprint": fp("m1")}
        h = {"creative_id": "x", "script_fingerprint": fp("s2"),
             "hook_fingerprint": fp("h2"), "topic_fingerprint": fp("t2"),
             "structure_fingerprint": fp("st2"), "visual_fingerprint": fp("v2"),
             "audio_fingerprint": fp("a2"), "metadata_fingerprint": fp("m2")}
        self.assertTrue(V(c, h)["allowed"])

if __name__ == "__main__":
    unittest.main()
```
