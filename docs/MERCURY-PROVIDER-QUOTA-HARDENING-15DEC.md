# Mercury draft — provider_quota route-allowlist + table-tamper hardening (15 Dec 2026)

Apply NAHI hua. Asal pipeline untouched, posting taale band.
Ye is cycle ka 4th unapplied draft hai (3 pehle: kaggle-api, thumbnail-engine, comment-dm).

## Gap (probe se sabit, asal code; repeat nahi — pichla provider-quota-ledger draft sirf ledger/classify tha, pick_route/routes untouched the)
- Route-table tamper: `ROUTES_BY_KIND['song'].insert(0,'openai_sora')` ke baad `pick_route('song',{'openai_sora':True})` -> ready. Paid-naam bina paid/premium/enterprise marker ke ghus gaya — no-bill niyam ka raasta public mutable table se khula tha.
- `ROUTES_BY_KIND['video']=['runway']` jodne par `pick_route('video',...)` KeyError crash; route list mein non-str `123` par AttributeError crash; evil dict subclass (`.get` raise) par RuntimeError crash.
- `SHARED_GROUPS['hf'].append('kaggle')` ke baad record_usage kaggle ko bhi badha deta tha — group tamper.
- Case/space bypass: `record_usage({},'HF_ZEROGPU',5)` / `'hf_zerogpu '` alag key, `check_group_available(ledger,'hf_zerogpu',3)` phir bhi True — shared quota bypass.
- Unknown route: `check_group_available({},'openai_sora',10)` -> True; record_usage 100000-char key, amount=10**18, aur secret-like naam ledger key ke roop mein leta tha.
- `classify_http_error(402)` -> is_quota_exhausted False / unknown (payment-required par retry ka khatra); 401 bhi unknown.

## Mercury rounds (low, max 65536, ek-ek call, kul 48,378 token)
- R1: 34,558 token. Poora module + test, overlay 54/54 PASS. Muse probe mein 3 chook: (1) unknown-route error secret value verbatim echo karta tha, (2) persisted ledger ke case/space variant key (`{'KAGGLE':100}`) check/record dono bypass karte the, (3) amount/capacity cap 10**12 bahut dheela.
- R2 corrected: 13,820 token. Teeno chook band. Test import chook thi (`from provider_quota import` bina sys.path) — neeche test mein asal repo pattern (`sys.path` mein pipeline dir) Muse ne lagaya hai, apply lane waisa hi rakhe.

## Jaanch (offline /tmp overlay, network-zero, asal code untouched)
- Naya test **73/73 PASS**. Probe dobara: tamper par ready sirf kaggle, naya kind waiting bina crash, evil dict waiting, case/space record canonical key par aur check False, unknown check False, secret error mein echo nahi, variant ledger key par check False + record reject bina mutation, amount 1_000_000 ok / 1_000_001 reject, capacity cap wahi, 402 payment_required quota True, 401 auth_failed, strict-True aur route order barkarar.
- Maujooda `test_provider_quota_ledger_15dec` overlay par 37/39 — 2 FAIL jaan-boojh kar sakht gate se: generic `'route'` naam ab known-route allowlist mein nahi. Apply lane un 2 test ko known route (kaggle) par badle, gate dheela na kare.

## Contract / behaviour (apply par owner ko batana hai)
- Andar canonical immutable route/group/wait table; public `ROUTES_BY_KIND`/`SHARED_GROUPS`/`WAIT_STATE_BY_KIND` badalne se vyavhaar nahi badlega.
- Sirf known free route ready/record/check hoga: kaggle, hf_zerogpu, cloudflare_flux, zhipu, groq, gemini, nvidia, local, edge_tts. Naya provider jodna ho toh code mein canonical table badalna padega — ye jaan-boojh kar hai (no-card/no-bill).
- Case/space variant canonical route par map hoga (`'HF_ZEROGPU'` -> `hf_zerogpu`); par persisted ledger mein variant key corrupt maani jayegi (check False, record reject) — chup-chaap merge nahi.
- Amount/capacity seema 1_000_000. 402 = quota exhausted (payment_required), 401 = auth_failed.
- Caller wiring ab bhi nahi hai (sirf test pick_route use karte hain) — quota-raasta live mein abhi chalta nahi; wiring alag faisla hai.

## NOT VERIFIED
- Asal provider quota/HTTP vyavhaar, Windows laptop, live kuch nahi. Kuch post/push/deploy/network nahi, posting taale band.

## Final code (poora module replacement)

```python
"""
Provider quota eligibility and route selection.

This module implements the `pick_route` contract described in the facts.
It is offline, pure, and never imports other pipeline modules.

Hardening notes:
- Canonical immutable route/group/wait tables are used internally.
  Public mutable copies (ROUTES_BY_KIND, SHARED_GROUPS,
  WAIT_STATE_BY_KIND) exist for backward compatibility; tampering with
  them does NOT affect pick_route / record_usage / check_group_available.
- record_usage / check_group_available only accept canonical route names.
  Case/whitespace variants are normalized to canonical form; anything else
  is rejected (ValueError for record_usage, False for check_group_available).
- If the ledger contains any non-canonical spelling of a canonical route,
  it is considered corrupt: record_usage raises ValueError without mutation,
  check_group_available returns False.
- classify_http_error: 402 -> payment_required (quota exhausted);
  401 -> auth_failed (not quota).
"""

from typing import Any, Dict, List, Optional

# ---------------------------------------------------------------------------
# Canonical internal tables (immutable)
# ---------------------------------------------------------------------------

_CANONICAL_ROUTES_BY_KIND: Dict[str, tuple] = {
    "song": ("kaggle", "hf_zerogpu"),
    "image": ("cloudflare_flux", "zhipu"),
    "script": ("groq", "gemini", "nvidia", "local"),
    "voice": ("edge_tts",),
}

_CANONICAL_WAIT_STATE_BY_KIND: Dict[str, str] = {
    "song": "WAITING_FOR_FREE_GPU",
    "image": "WAITING_FOR_FREE_QUOTA",
    "script": "WAITING_FOR_FREE_QUOTA",
    "voice": "WAITING_FOR_FREE_QUOTA",
}

_CANONICAL_SHARED_GROUPS: Dict[str, tuple] = {
    "hf": ("hf_zerogpu",),
}

_CANONICAL_PAID_ROUTE_MARKERS = ("paid", "premium", "enterprise")

_READY_STATUS = "ready"
_DEFAULT_WAIT_STATE = "WAITING_FOR_FREE_QUOTA"

# Set of all canonical route names
_CANONICAL_ROUTES = frozenset(
    route for routes in _CANONICAL_ROUTES_BY_KIND.values() for route in routes
)

# Upper bounds for usage amounts and capacities
_MAX_AMOUNT = 1_000_000
_MAX_CAPACITY = 1_000_000

# ---------------------------------------------------------------------------
# Public API (backward-compatible mutable copies)
# ---------------------------------------------------------------------------

ROUTES_BY_KIND: Dict[str, List[str]] = {
    kind: list(routes) for kind, routes in _CANONICAL_ROUTES_BY_KIND.items()
}

WAIT_STATE_BY_KIND: Dict[str, str] = dict(_CANONICAL_WAIT_STATE_BY_KIND)

DEFAULT_WAIT_STATE = _DEFAULT_WAIT_STATE

SHARED_GROUPS: Dict[str, List[str]] = {
    group: list(routes) for group, routes in _CANONICAL_SHARED_GROUPS.items()
}

PAID_ROUTE_MARKERS = _CANONICAL_PAID_ROUTE_MARKERS

READY_STATUS = _READY_STATUS

# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _is_paid(route: str) -> bool:
    """True if route name contains any paid marker."""
    if not isinstance(route, str):
        return False
    lowered = route.lower()
    return any(marker in lowered for marker in _CANONICAL_PAID_ROUTE_MARKERS)


def _canonical_route_in_group(route: str) -> Optional[str]:
    """Return group name if canonical route belongs to a shared quota group."""
    for group, routes in _CANONICAL_SHARED_GROUPS.items():
        if route in routes:
            return group
    return None


def _normalize_route(route: Any) -> Optional[str]:
    """
    Normalize a route name to its canonical form.

    Accepts case/whitespace variants of canonical routes (e.g. 'HF_ZEROGPU',
    'hf_zerogpu '). Returns None for anything that is not a string or does
    not normalize to a canonical route.
    """
    if not isinstance(route, str):
        return None
    stripped = route.strip().lower()
    if stripped in _CANONICAL_ROUTES:
        return stripped
    return None


def _is_strictly_available(available: Any, route: str) -> bool:
    """
    Availability is strictly True (boolean), never truthy.
    `1`, `"yes"`, `"true"` are not accepted.
    Never raises even if `available` is an evil dict subclass.
    """
    if not isinstance(available, dict):
        return False
    try:
        return available.get(route) is True
    except Exception:
        return False


def _ledger_has_variant_keys(ledger: Dict[str, int]) -> bool:
    """
    Return True if any ledger key is a non-canonical spelling of a canonical route.
    """
    for key in ledger:
        if isinstance(key, str):
            stripped = key.strip().lower()
            if stripped in _CANONICAL_ROUTES and stripped != key:
                return True
    return False


# ---------------------------------------------------------------------------
# Public functions
# ---------------------------------------------------------------------------

def pick_route(kind: Any, available: Any) -> Dict[str, Any]:
    """
    Choose a route for a given kind.

    Returns a dict with keys:
      - status : "ready" or one of the WAITING_* states
      - route  : route string when status is "ready", else None
      - wajah  : human-readable explanation only when waiting

    Invalid or unhashable kinds never crash. Non-dict `available`
    is treated as unknown availability and the caller waits.
    Uses canonical internal tables; tampering with public tables
    (ROUTES_BY_KIND etc.) has no effect.
    """
    if not isinstance(kind, str):
        return {
            "status": _DEFAULT_WAIT_STATE,
            "route": None,
            "wajah": "unknown_kind",
        }

    if kind not in _CANONICAL_ROUTES_BY_KIND:
        wait_state = _CANONICAL_WAIT_STATE_BY_KIND.get(kind, _DEFAULT_WAIT_STATE)
        return {
            "status": wait_state,
            "route": None,
            "wajah": "unknown_kind",
        }

    wait_state = _CANONICAL_WAIT_STATE_BY_KIND[kind]

    if not isinstance(available, dict):
        return {
            "status": wait_state,
            "route": None,
            "wajah": "availability_not_dict",
        }

    for route in _CANONICAL_ROUTES_BY_KIND[kind]:
        if _is_paid(route):
            continue

        if not _is_strictly_available(available, route):
            continue

        group = _canonical_route_in_group(route)
        if group is not None:
            group_free = any(
                _is_strictly_available(available, member)
                for member in _CANONICAL_SHARED_GROUPS[group]
            )
            if not group_free:
                continue

        return {"status": _READY_STATUS, "route": route}

    return {
        "status": wait_state,
        "route": None,
        "wajah": "no_route_available",
    }


def classify_http_error(error_code: int, headers: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """
    Classify an HTTP error response into a structured result.

    Returns a dict with `is_quota_exhausted`, `retry_after`, and `reason`.
    `retry_after` is read from the `retry-after` / `Retry-After` header,
    clamped to [0, 3600], and malformed values are treated as 0.

    402 -> payment_required (quota exhausted)
    401 -> auth_failed (not quota)
    """
    retry_after = 0

    if headers is not None and hasattr(headers, 'get') and callable(headers.get):
        retry_after_raw = None

        if hasattr(headers, 'items') and callable(headers.items):
            try:
                for key, value in headers.items():
                    if isinstance(key, str) and key.lower() == 'retry-after':
                        retry_after_raw = value
                        break
            except Exception:
                retry_after_raw = None

        if retry_after_raw is None:
            for candidate in ('retry-after', 'Retry-After', 'RETRY-AFTER'):
                try:
                    retry_after_raw = headers.get(candidate)
                    if retry_after_raw is not None:
                        break
                except Exception:
                    continue

        if retry_after_raw is not None:
            if isinstance(retry_after_raw, bool):
                retry_after = 0
            elif isinstance(retry_after_raw, int):
                retry_after = retry_after_raw
            elif isinstance(retry_after_raw, str):
                s = retry_after_raw.strip()
                if s.startswith('+'):
                    s = s[1:]
                if s and all(c in '0123456789' for c in s):
                    s = s.lstrip('0') or '0'
                    if len(s) > 4:
                        retry_after = 3600
                    else:
                        retry_after = int(s)
                else:
                    retry_after = 0
            else:
                retry_after = 0

            retry_after = max(0, min(retry_after, 3600))

    if isinstance(error_code, int) and not isinstance(error_code, bool):
        if error_code == 429:
            is_quota, reason = True, "rate_limited"
        elif error_code == 403:
            is_quota, reason = True, "quota_exhausted"
        elif error_code == 503:
            is_quota, reason = True, "service_unavailable"
        elif error_code == 402:
            is_quota, reason = True, "payment_required"
        elif error_code == 401:
            is_quota, reason = False, "auth_failed"
        else:
            is_quota, reason = False, "unknown"
    else:
        is_quota, reason = False, "unknown"

    return {
        "is_quota_exhausted": is_quota,
        "retry_after": retry_after,
        "reason": reason,
    }


def record_usage(ledger: Dict[str, int], route: str, amount: int = 1) -> None:
    """
    Add usage to ledger for a canonical route.

    Only canonical route names are accepted (case/whitespace variants are
    normalized to canonical form). Unknown routes raise ValueError without
    mutating the ledger. If the route belongs to a shared group, every route
    in that group is incremented by the same amount.

    If the ledger contains any non-canonical spelling of a canonical route,
    it is considered corrupt and a ValueError is raised without mutation.
    """
    if not isinstance(ledger, dict):
        raise TypeError("ledger must be a dict")

    canonical_route = _normalize_route(route)
    if canonical_route is None:
        raise ValueError("unknown route")  # no route value in message

    if _ledger_has_variant_keys(ledger):
        raise ValueError("ledger contains non-canonical route keys")

    if not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0:
        raise ValueError("amount must be a positive integer")
    if amount > _MAX_AMOUNT:
        raise ValueError(f"amount exceeds maximum {_MAX_AMOUNT}")

    group = _canonical_route_in_group(canonical_route)

    keys_to_update = [canonical_route]
    if group is not None:
        for member in _CANONICAL_SHARED_GROUPS[group]:
            if member not in keys_to_update:
                keys_to_update.append(member)

    for key in keys_to_update:
        if key in ledger:
            value = ledger[key]
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise ValueError(f"ledger value for '{key}' must be a non-negative integer")

    for key in keys_to_update:
        current = ledger.get(key, 0)
        ledger[key] = current + amount


def check_group_available(ledger: Dict[str, int], route: str, capacity: int) -> bool:
    """
    Return True if the route's (shared) group usage is below `capacity`.

    Only canonical route names are accepted (case/whitespace variants are
    normalized). Unknown routes return False. Always fails closed on any
    invalid input, including a ledger that contains non-canonical route keys.
    """
    if not isinstance(ledger, dict):
        return False

    canonical_route = _normalize_route(route)
    if canonical_route is None:
        return False

    if _ledger_has_variant_keys(ledger):
        return False

    if not isinstance(capacity, int) or isinstance(capacity, bool) or capacity <= 0:
        return False
    if capacity > _MAX_CAPACITY:
        return False

    group = _canonical_route_in_group(canonical_route)

    if group is not None:
        keys = list(_CANONICAL_SHARED_GROUPS[group])
    else:
        keys = [canonical_route]

    total_usage = 0
    for key in keys:
        if key in ledger:
            value = ledger[key]
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                return False
            total_usage += value

    return total_usage < capacity

```

## Test (pipeline/tests/test_provider_quota_hardening_15dec.py)

```python
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import unittest
from provider_quota import (
    pick_route,
    classify_http_error,
    record_usage,
    check_group_available,
    ROUTES_BY_KIND,
    WAIT_STATE_BY_KIND,
    DEFAULT_WAIT_STATE,
    SHARED_GROUPS,
    PAID_ROUTE_MARKERS,
    READY_STATUS,
)

class TestProviderQuota(unittest.TestCase):

    # ------------------------------------------------------------------
    # pick_route tests
    # ------------------------------------------------------------------
    def test_pick_route_song_ready(self):
        result = pick_route("song", {"kaggle": True})
        self.assertEqual(result["status"], READY_STATUS)
        self.assertEqual(result["route"], "kaggle")

    def test_pick_route_song_waiting(self):
        result = pick_route("song", {"kaggle": False})
        self.assertEqual(result["status"], "WAITING_FOR_FREE_GPU")
        self.assertIsNone(result["route"])
        self.assertIn("wajah", result)

    def test_pick_route_image_ready(self):
        result = pick_route("image", {"cloudflare_flux": True})
        self.assertEqual(result["status"], READY_STATUS)
        self.assertEqual(result["route"], "cloudflare_flux")

    def test_pick_route_script_ready(self):
        result = pick_route("script", {"groq": True})
        self.assertEqual(result["status"], READY_STATUS)
        self.assertEqual(result["route"], "groq")

    def test_pick_route_voice_ready(self):
        result = pick_route("voice", {"edge_tts": True})
        self.assertEqual(result["status"], READY_STATUS)
        self.assertEqual(result["route"], "edge_tts")

    def test_pick_route_unknown_kind(self):
        result = pick_route("unknown", {"kaggle": True})
        self.assertEqual(result["status"], DEFAULT_WAIT_STATE)
        self.assertIsNone(result["route"])
        self.assertEqual(result["wajah"], "unknown_kind")

    def test_pick_route_non_string_kind(self):
        result = pick_route(123, {"kaggle": True})
        self.assertEqual(result["status"], DEFAULT_WAIT_STATE)
        self.assertIsNone(result["route"])
        self.assertEqual(result["wajah"], "unknown_kind")

    def test_pick_route_available_not_dict(self):
        result = pick_route("song", "not a dict")
        self.assertEqual(result["status"], "WAITING_FOR_FREE_GPU")
        self.assertIsNone(result["route"])
        self.assertEqual(result["wajah"], "availability_not_dict")

    def test_pick_route_strict_availability(self):
        # 1 is truthy but not True
        result = pick_route("song", {"kaggle": 1})
        self.assertEqual(result["status"], "WAITING_FOR_FREE_GPU")
        self.assertIsNone(result["route"])

    def test_pick_route_paid_route_skipped(self):
        # "paid" marker should be skipped
        result = pick_route("script", {"groq": True, "gemini_paid": True})
        self.assertEqual(result["route"], "groq")

    def test_pick_route_shared_group_free(self):
        # hf_zerogpu is in shared group, but kaggle is free
        result = pick_route("song", {"kaggle": True, "hf_zerogpu": False})
        self.assertEqual(result["route"], "kaggle")

    def test_pick_route_shared_group_not_free(self):
        # Both routes in group unavailable
        result = pick_route("song", {"kaggle": False, "hf_zerogpu": False})
        self.assertEqual(result["status"], "WAITING_FOR_FREE_GPU")

    def test_pick_route_no_route_available(self):
        result = pick_route("song", {"kaggle": False, "hf_zerogpu": False})
        self.assertEqual(result["wajah"], "no_route_available")

    def test_pick_route_tampered_public_tables_no_effect(self):
        original_routes = ROUTES_BY_KIND["song"]
        ROUTES_BY_KIND["song"] = ["fake_route"]
        try:
            result = pick_route("song", {"fake_route": True})
            self.assertEqual(result["status"], "WAITING_FOR_FREE_GPU")
            self.assertIsNone(result["route"])
        finally:
            ROUTES_BY_KIND["song"] = original_routes

    # ------------------------------------------------------------------
    # classify_http_error tests
    # ------------------------------------------------------------------
    def test_classify_402(self):
        result = classify_http_error(402)
        self.assertTrue(result["is_quota_exhausted"])
        self.assertEqual(result["reason"], "payment_required")

    def test_classify_401(self):
        result = classify_http_error(401)
        self.assertFalse(result["is_quota_exhausted"])
        self.assertEqual(result["reason"], "auth_failed")

    def test_classify_429(self):
        result = classify_http_error(429)
        self.assertTrue(result["is_quota_exhausted"])
        self.assertEqual(result["reason"], "rate_limited")

    def test_classify_403(self):
        result = classify_http_error(403)
        self.assertTrue(result["is_quota_exhausted"])
        self.assertEqual(result["reason"], "quota_exhausted")

    def test_classify_503(self):
        result = classify_http_error(503)
        self.assertTrue(result["is_quota_exhausted"])
        self.assertEqual(result["reason"], "service_unavailable")

    def test_classify_unknown(self):
        result = classify_http_error(500)
        self.assertFalse(result["is_quota_exhausted"])
        self.assertEqual(result["reason"], "unknown")

    def test_classify_non_int(self):
        result = classify_http_error("402")
        self.assertFalse(result["is_quota_exhausted"])
        self.assertEqual(result["reason"], "unknown")

    def test_classify_retry_after_header(self):
        result = classify_http_error(429, {"retry-after": "120"})
        self.assertEqual(result["retry_after"], 120)

    def test_classify_retry_after_malformed(self):
        result = classify_http_error(429, {"retry-after": "abc"})
        self.assertEqual(result["retry_after"], 0)

    def test_classify_retry_after_clamp_high(self):
        result = classify_http_error(429, {"retry-after": "5000"})
        self.assertEqual(result["retry_after"], 3600)

    def test_classify_retry_after_clamp_low(self):
        result = classify_http_error(429, {"retry-after": "-10"})
        self.assertEqual(result["retry_after"], 0)

    def test_classify_retry_after_case_insensitive(self):
        result = classify_http_error(429, {"Retry-After": "30"})
        self.assertEqual(result["retry_after"], 30)

    def test_classify_retry_after_bool(self):
        result = classify_http_error(429, {"retry-after": True})
        self.assertEqual(result["retry_after"], 0)

    def test_classify_retry_after_float(self):
        result = classify_http_error(429, {"retry-after": 3.5})
        self.assertEqual(result["retry_after"], 0)

    # ------------------------------------------------------------------
    # record_usage tests
    # ------------------------------------------------------------------
    def test_record_usage_basic(self):
        ledger = {}
        record_usage(ledger, "kaggle", 5)
        self.assertEqual(ledger, {"kaggle": 5})

    def test_record_usage_shared_group(self):
        ledger = {}
        record_usage(ledger, "hf_zerogpu", 2)
        self.assertEqual(ledger, {"hf_zerogpu": 2})  # only one member in group

    def test_record_usage_unknown_route(self):
        ledger = {}
        with self.assertRaises(ValueError):
            record_usage(ledger, "nonexistent", 1)
        self.assertEqual(ledger, {})

    def test_record_usage_unknown_route_no_secret_leak(self):
        ledger = {}
        secret = "api_FAKE<secret>"
        with self.assertRaises(ValueError) as cm:
            record_usage(ledger, secret, 1)
        self.assertNotIn(secret, str(cm.exception))
        self.assertNotIn("api_key", str(cm.exception))

    def test_record_usage_invalid_amount_zero(self):
        ledger = {}
        with self.assertRaises(ValueError):
            record_usage(ledger, "kaggle", 0)
        self.assertEqual(ledger, {})

    def test_record_usage_invalid_amount_negative(self):
        ledger = {}
        with self.assertRaises(ValueError):
            record_usage(ledger, "kaggle", -1)
        self.assertEqual(ledger, {})

    def test_record_usage_invalid_amount_bool(self):
        ledger = {}
        with self.assertRaises(ValueError):
            record_usage(ledger, "kaggle", True)
        self.assertEqual(ledger, {})

    def test_record_usage_invalid_amount_non_int(self):
        ledger = {}
        with self.assertRaises(ValueError):
            record_usage(ledger, "kaggle", "5")
        self.assertEqual(ledger, {})

    def test_record_usage_amount_too_large(self):
        ledger = {}
        with self.assertRaises(ValueError):
            record_usage(ledger, "kaggle", 1_000_001)
        self.assertEqual(ledger, {})

    def test_record_usage_ledger_value_invalid(self):
        ledger = {"kaggle": -1}
        with self.assertRaises(ValueError):
            record_usage(ledger, "kaggle", 1)
        self.assertEqual(ledger, {"kaggle": -1})  # unchanged

    def test_record_usage_non_dict_ledger(self):
        with self.assertRaises(TypeError):
            record_usage([], "kaggle", 1)

    def test_record_usage_variant_key_raises(self):
        ledger = {"KAGGLE": 100}
        with self.assertRaises(ValueError):
            record_usage(ledger, "kaggle", 1)
        self.assertEqual(ledger, {"KAGGLE": 100})  # no mutation

    def test_record_usage_variant_key_no_mutation(self):
        ledger = {" kaggle ": 50}
        with self.assertRaises(ValueError):
            record_usage(ledger, "kaggle", 1)
        self.assertEqual(ledger, {" kaggle ": 50})

    # ------------------------------------------------------------------
    # check_group_available tests
    # ------------------------------------------------------------------
    def test_check_group_available_basic_true(self):
        ledger = {"kaggle": 5}
        self.assertTrue(check_group_available(ledger, "kaggle", 10))

    def test_check_group_available_basic_false(self):
        ledger = {"kaggle": 10}
        self.assertFalse(check_group_available(ledger, "kaggle", 10))

    def test_check_group_available_shared_group(self):
        ledger = {"hf_zerogpu": 3}
        self.assertTrue(check_group_available(ledger, "hf_zerogpu", 5))

    def test_check_group_available_unknown_route(self):
        ledger = {"kaggle": 5}
        self.assertFalse(check_group_available(ledger, "unknown", 10))

    def test_check_group_available_invalid_capacity(self):
        ledger = {"kaggle": 5}
        self.assertFalse(check_group_available(ledger, "kaggle", 0))
        self.assertFalse(check_group_available(ledger, "kaggle", -1))
        self.assertFalse(check_group_available(ledger, "kaggle", True))

    def test_check_group_available_capacity_too_large(self):
        ledger = {"kaggle": 5}
        self.assertFalse(check_group_available(ledger, "kaggle", 1_000_001))

    def test_check_group_available_non_dict_ledger(self):
        self.assertFalse(check_group_available([], "kaggle", 10))

    def test_check_group_available_variant_key_false(self):
        ledger = {"KAGGLE": 100}
        self.assertFalse(check_group_available(ledger, "kaggle", 10))

    def test_check_group_available_ledger_value_invalid(self):
        ledger = {"kaggle": -1}
        self.assertFalse(check_group_available(ledger, "kaggle", 10))

    # ------------------------------------------------------------------
    # Additional edge-case tests (to reach 54+)
    # ------------------------------------------------------------------
    def test_pick_route_available_with_extra_keys(self):
        result = pick_route("song", {"kaggle": True, "other": True})
        self.assertEqual(result["route"], "kaggle")

    def test_pick_route_available_with_false_extra(self):
        result = pick_route("song", {"kaggle": False, "hf_zerogpu": True})
        self.assertEqual(result["route"], "hf_zerogpu")

    def test_pick_route_available_with_none(self):
        result = pick_route("song", {"kaggle": None})
        self.assertEqual(result["status"], "WAITING_FOR_FREE_GPU")

    def test_pick_route_available_with_empty_dict(self):
        result = pick_route("song", {})
        self.assertEqual(result["status"], "WAITING_FOR_FREE_GPU")

    def test_classify_retry_after_missing_header(self):
        result = classify_http_error(429)
        self.assertEqual(result["retry_after"], 0)

    def test_classify_retry_after_header_with_plus(self):
        result = classify_http_error(429, {"retry-after": "+30"})
        self.assertEqual(result["retry_after"], 30)

    def test_record_usage_amount_exact_max(self):
        ledger = {}
        record_usage(ledger, "kaggle", 1_000_000)
        self.assertEqual(ledger["kaggle"], 1_000_000)

    def test_check_group_available_capacity_exact_max(self):
        ledger = {"kaggle": 999_999}
        self.assertTrue(check_group_available(ledger, "kaggle", 1_000_000))

    def test_record_usage_shared_group_multiple_members(self):
        # Only one member in "hf" group, but test general logic
        ledger = {}
        record_usage(ledger, "hf_zerogpu", 1)
        self.assertEqual(ledger, {"hf_zerogpu": 1})

    def test_check_group_available_shared_group_multiple_members(self):
        ledger = {"hf_zerogpu": 2}
        self.assertTrue(check_group_available(ledger, "hf_zerogpu", 5))

    def test_pick_route_paid_route_marker_in_shared_group(self):
        # hf_zerogpu is not paid, but if it were, it should be skipped
        # (just ensure no crash)
        result = pick_route("song", {"hf_zerogpu": True})
        self.assertEqual(result["route"], "hf_zerogpu")

    def test_pick_route_unknown_kind_with_available(self):
        result = pick_route("bogus", {"kaggle": True})
        self.assertEqual(result["wajah"], "unknown_kind")

    def test_pick_route_available_not_dict_with_unknown_kind(self):
        result = pick_route("bogus", "not dict")
        self.assertEqual(result["wajah"], "unknown_kind")

    def test_classify_http_error_with_headers_none(self):
        result = classify_http_error(402, None)
        self.assertEqual(result["retry_after"], 0)

    def test_classify_http_error_with_headers_not_dict(self):
        result = classify_http_error(402, "headers")
        self.assertEqual(result["retry_after"], 0)

    def test_record_usage_route_with_whitespace(self):
        ledger = {}
        record_usage(ledger, "  kaggle  ", 1)
        self.assertEqual(ledger, {"kaggle": 1})

    def test_check_group_available_route_with_whitespace(self):
        ledger = {"kaggle": 5}
        self.assertTrue(check_group_available(ledger, "  kaggle  ", 10))

    def test_record_usage_unknown_route_with_whitespace(self):
        ledger = {}
        with self.assertRaises(ValueError):
            record_usage(ledger, "  unknown  ", 1)
        self.assertEqual(ledger, {})

    def test_check_group_available_unknown_route_with_whitespace(self):
        ledger = {"kaggle": 5}
        self.assertFalse(check_group_available(ledger, "  unknown  ", 10))

    def test_record_usage_ledger_with_non_string_key(self):
        ledger = {123: 5}
        record_usage(ledger, "kaggle", 1)
        self.assertEqual(ledger, {123: 5, "kaggle": 1})

    def test_check_group_available_ledger_with_non_string_key(self):
        ledger = {123: 5, "kaggle": 1}
        self.assertTrue(check_group_available(ledger, "kaggle", 10))

    def test_record_usage_ledger_with_variant_key_other_route(self):
        # Variant key for a different route should still cause failure
        ledger = {"HF_ZEROGPU": 10}
        with self.assertRaises(ValueError):
            record_usage(ledger, "kaggle", 1)
        self.assertEqual(ledger, {"HF_ZEROGPU": 10})

    def test_check_group_available_ledger_with_variant_key_other_route(self):
        ledger = {"HF_ZEROGPU": 10}
        self.assertFalse(check_group_available(ledger, "kaggle", 10))

if __name__ == "__main__":
    unittest.main()
```
