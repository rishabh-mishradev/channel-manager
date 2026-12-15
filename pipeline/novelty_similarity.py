# pipeline/novelty_similarity.py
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

def _dim_available(fp):
    return (isinstance(fp, dict)
            and isinstance(fp.get("value"), str)
            and fp.get("value")
            and fp["value"] != "NOT_AVAILABLE")

def _is_sha256_hex(s):
    """True if s is a 64‑character hex string (SHA‑256)."""
    return len(s) == 64 and all(c in "0123456789abcdefABCDEF" for c in s)

def dimension_similarity(cand, hist, dim):
    """Returns (score, reason, detail). score None => dimension unavailable."""
    key = dim + "_fingerprint"
    c = cand.get(key)
    h = hist.get(key)
    if not _dim_available(c):
        return None, "NOT_AVAILABLE", "candidate dimension unavailable"
    if not _dim_available(h):
        return None, "NOT_AVAILABLE", "history dimension unavailable"
    if c["value"] == h["value"]:
        return 1.0, "EXACT_MATCH", f"{dim} exact fingerprint match"
    if dim in ("script", "hook", "topic", "structure", "metadata"):
        cc = cand.get(dim + "_canon")
        hc = hist.get(dim + "_canon")
        if not isinstance(cc, str) or not isinstance(hc, str):
            return 0.0, "NO_TEXT", "no canonical text"
        cset = set(cc.split())
        hset = set(hc.split())
        if not cset or not hset:
            return 0.0, "NO_TOKENS", "empty token sets"
        inter = cset & hset
        return len(inter) / len(cset | hset), "TOKEN_JACCARD", f"{dim} token Jaccard"
    return 0.0, "NO_ALG", "no algorithm for dimension"

def _hard_rules(cand, hist):
    """Returns (rule, reason). rule in {block, hold-review, advisory-derivative}."""
    if cand.get("master_id") and hist.get("creative_id") == cand.get("master_id"):
        return "advisory-derivative", "derivative of same master"
    cs, hs = cand.get("script_fingerprint"), hist.get("script_fingerprint")
    if (_dim_available(cs) and _dim_available(hs) and cs["value"] == hs["value"]):
        return "block", "exact script fingerprint match"

    cv, hv = cand.get("visual_fingerprint"), hist.get("visual_fingerprint")
    if (_dim_available(cv) and _dim_available(hv) and cv["value"] == hv["value"]):
        return "block", "exact visual reuse"

    ca, ha = cand.get("audio_fingerprint"), hist.get("audio_fingerprint")
    if _dim_available(ca) and _dim_available(ha) and ca["value"] == ha["value"]:
        cand_kind = cand.get("kind")
        hist_kind = hist.get("kind")
        if cand_kind in ("teaser", "song_teaser") and hist_kind in ("song", "long_song"):
            if cand.get("master_id") == hist.get("creative_id"):
                return "advisory-derivative", "same audio reused for linked teaser"
            return "hold-review", "same audio reused for teaser without master link"
        return "block", "exact audio reuse"

    ch, hh = cand.get("hook_fingerprint"), hist.get("hook_fingerprint")
    if (_dim_available(ch) and _dim_available(hh)
            and ch["value"] == hh["value"]
            and _dim_available(cs) and _dim_available(hs)
            and cs["value"] != hs["value"]):
        return "hold-review", "repeated opening hook"

    cst, hst = cand.get("structure_fingerprint"), hist.get("structure_fingerprint")
    if (_dim_available(cst) and _dim_available(hst)
            and cst["value"] == hst["value"]):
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

def _base_response(cand, hist, channel, policy_version):
    return {
        "candidate_id": cand.get("candidate_id") if isinstance(cand, dict) else None,
        "matched_creative_id": hist.get("creative_id") if isinstance(hist, dict) else None,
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

    # check channel‑specific primary requirements
    primary = PRIMARY_BY_CHANNEL.get(channel, ("script_fingerprint", "hook_fingerprint"))
    present = [dim for dim in primary if _dim_available(cand.get(dim))]
    if not present:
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
        verdict = "EXACT_DUPLICATE"
        if "visual" in rule_reason:
            verdict = "VISUAL_REUSE"
        elif "audio" in rule_reason:
            verdict = "AUDIO_REUSE"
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
        verdict = "TOPIC_OVERLAP" if scores.get("topic", {}).get("score", 0) >= 0.7 \
            else "DISTINCT"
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

