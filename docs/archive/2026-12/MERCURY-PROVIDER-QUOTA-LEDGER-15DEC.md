# Mercury draft — provider_quota ledger double-count + fail-closed (15 Dec 2026)

Apply NAHI hua. Asal pipeline untouched, posting taale band.

## Gap (probe se sabit, asal code)
- `record_usage` shared-group route ko double-count karta tha: `record_usage({},"hf_zerogpu",1)` -> `{"hf_zerogpu": 2}` (route + group member jo wahi hai). Capacity aadhi ho jaati thi, `check_group_available(led,"hf_zerogpu",2)` pehle hi record par False.
- Crash: `amount="1"` TypeError, `route=["x"]` TypeError, ledger value `"x"` TypeError; `amount=True` chup-chaap accept.
- `check_group_available` crash: ledger None AttributeError, value `"x"`/capacity `"1"` TypeError.
- `classify_http_error` crash: headers `[]` AttributeError; `error_code=429.0` ko 429 maana.
- Caller wiring abhi nahi hai (sirf phase6 test pick_route use karta hai) — isliye ye quota-raasta live mein abhi chalta hi nahi; draft apply ke saath caller wiring alag faisla hai.

## Mercury rounds (low, max 65536, ek-ek call)
- Round 1: 18,922 token. Teen function replacement + 27 test, /tmp splice 27/27 PASS. Chook Muse probe mein: Retry-After `"²"` (isdigit True) int() crash, `"9"*5000` int-max-digits crash, Arabic-Indic digit 123 accept.
- Corrected round: 3,190 token. Sirf ASCII digit, leading-zero strip, >4 digit par bina int() clamp 3600. 12 naye test.
- Kul /tmp jaanch: 39/39 PASS + pick_route overlay probe PASS (kaggle ready, truthy 1 waiting, hf ledger 1, huge retry 3600). Network-zero (pure module).

## Contract
- record_usage: sab validate pehle, error par ledger bilkul unchanged; corrupt existing value (non-int/bool/negative) ValueError — reset karke fresh quota kabhi nahi; group member har key ek hi baar.
- check_group_available: koi bhi invalid input -> False (fail-closed), crash kabhi nahi.
- classify_http_error: error_code sirf asal int (bool/float/str -> unknown, is_quota False); headers non-dict -> {}; retry-after case-insensitive, ASCII digit/+ /whitespace, clamp [0,3600], HTTP-date -> 0.

## Final code (teen function replacement; pick_route/routes/groups untouched)

```python
def classify_http_error(error_code: int, headers: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """
    Classify an HTTP error response into a structured result.

    Returns a dict with `is_quota_exhausted`, `retry_after`, and `reason`.
    `retry_after` is read from the `retry-after` / `Retry-After` header,
    clamped to [0, 3600], and malformed values are treated as 0.
    """
    retry_after = 0

    # Parse retry_after from headers if dict-like (never crash)
    if headers is not None and hasattr(headers, 'get') and callable(headers.get):
        retry_after_raw = None

        # Try to find case-insensitive key via items() if available
        if hasattr(headers, 'items') and callable(headers.items):
            try:
                for key, value in headers.items():
                    if isinstance(key, str) and key.lower() == 'retry-after':
                        retry_after_raw = value
                        break
            except Exception:
                retry_after_raw = None

        # Fallback to direct get attempts for common case variants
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
                # Accept only ASCII digits (0-9), no superscripts, Arabic-Indic, etc.
                if s and all(c in '0123456789' for c in s):
                    # Strip leading zeros, but keep at least one digit
                    s = s.lstrip('0') or '0'
                    # Clamp to 3600 without int() on huge strings
                    if len(s) > 4:
                        retry_after = 3600
                    else:
                        retry_after = int(s)
                else:
                    retry_after = 0
            else:
                retry_after = 0

            retry_after = max(0, min(retry_after, 3600))

    # Determine quota status (fail-closed for non-int / bool error_code)
    if isinstance(error_code, int) and not isinstance(error_code, bool):
        if error_code == 429:
            is_quota, reason = True, "rate_limited"
        elif error_code == 403:
            is_quota, reason = True, "quota_exhausted"
        elif error_code == 503:
            is_quota, reason = True, "service_unavailable"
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
    Add usage to ledger for a route.
    If the route belongs to a shared group, every route in that group
    is incremented by the same amount (without double-counting the route).
    """
    # Validate ledger
    if not isinstance(ledger, dict):
        raise TypeError("ledger must be a dict")

    # Validate route
    if not isinstance(route, str) or len(route) == 0:
        raise ValueError("route must be a non-empty string")

    # Validate amount (bool rejected)
    if not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0:
        raise ValueError("amount must be a positive integer")

    # Determine group membership
    group = _route_in_group(route)

    # Collect all keys to update (route + distinct group members)
    keys_to_update = [route]
    if group is not None:
        for member in SHARED_GROUPS[group]:
            if member not in keys_to_update:
                keys_to_update.append(member)

    # Validate existing values before any mutation (corrupt ledger must not reset)
    for key in keys_to_update:
        if key in ledger:
            value = ledger[key]
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise ValueError(f"ledger value for '{key}' must be a non-negative integer")

    # Now mutate (each key exactly once)
    for key in keys_to_update:
        current = ledger.get(key, 0)
        ledger[key] = current + amount


def check_group_available(ledger: Dict[str, int], route: str, capacity: int) -> bool:
    """
    Return True if the route's (shared) group usage is below `capacity`.
    For non-group routes, only the route's own usage is checked.
    Always fails closed (returns False) on any invalid input.
    """
    # Fail-closed validation
    if not isinstance(ledger, dict):
        return False
    if not isinstance(route, str) or len(route) == 0:
        return False
    if not isinstance(capacity, int) or isinstance(capacity, bool) or capacity <= 0:
        return False

    # Determine group membership
    group = _route_in_group(route)

    # Collect relevant keys
    if group is not None:
        keys = list(SHARED_GROUPS[group])
    else:
        keys = [route]

    # Validate existing values and compute total (missing = 0)
    total_usage = 0
    for key in keys:
        if key in ledger:
            value = ledger[key]
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                return False
            total_usage += value

    return total_usage < capacity
```

## Test file (39 case: round1 27 + corrected 12)

```python
# ---------------------------- test_provider_quota.py ----------------------------
import unittest
import provider_quota


class TestRecordUsage(unittest.TestCase):
    def test_double_count_regression(self):
        ledger = {}
        provider_quota.record_usage(ledger, "hf_zerogpu", 1)
        self.assertEqual(ledger, {"hf_zerogpu": 1})

    def test_capacity_after_records(self):
        ledger = {}
        self.assertTrue(provider_quota.check_group_available(ledger, "hf_zerogpu", 2))
        provider_quota.record_usage(ledger, "hf_zerogpu", 1)
        self.assertTrue(provider_quota.check_group_available(ledger, "hf_zerogpu", 2))
        provider_quota.record_usage(ledger, "hf_zerogpu", 1)
        self.assertFalse(provider_quota.check_group_available(ledger, "hf_zerogpu", 2))

    def test_ledger_not_dict_raises_typeerror(self):
        with self.assertRaises(TypeError):
            provider_quota.record_usage(None, "route", 1)
        with self.assertRaises(TypeError):
            provider_quota.record_usage([], "route", 1)

    def test_route_invalid_raises_valueerror(self):
        with self.assertRaises(ValueError):
            provider_quota.record_usage({}, 123, 1)
        with self.assertRaises(ValueError):
            provider_quota.record_usage({}, "", 1)
        with self.assertRaises(ValueError):
            provider_quota.record_usage({}, ["x"], 1)
        with self.assertRaises(ValueError):
            provider_quota.record_usage({}, None, 1)

    def test_amount_invalid_raises_valueerror(self):
        with self.assertRaises(ValueError):
            provider_quota.record_usage({}, "route", "1")
        with self.assertRaises(ValueError):
            provider_quota.record_usage({}, "route", 1.5)
        with self.assertRaises(ValueError):
            provider_quota.record_usage({}, "route", True)
        with self.assertRaises(ValueError):
            provider_quota.record_usage({}, "route", 0)
        with self.assertRaises(ValueError):
            provider_quota.record_usage({}, "route", -1)

    def test_corrupt_ledger_value_raises_and_unchanged(self):
        for bad_value in ("x", True, -1):
            ledger = {"route": bad_value}
            with self.assertRaises(ValueError):
                provider_quota.record_usage(ledger, "route", 1)
            self.assertEqual(ledger, {"route": bad_value})

        # Group route corrupt value
        ledger = {"hf_zerogpu": "x"}
        with self.assertRaises(ValueError):
            provider_quota.record_usage(ledger, "hf_zerogpu", 1)
        self.assertEqual(ledger, {"hf_zerogpu": "x"})

    def test_ledger_unchanged_on_any_error(self):
        ledger = {}
        with self.assertRaises(ValueError):
            provider_quota.record_usage(ledger, "", 1)
        self.assertEqual(ledger, {})
        with self.assertRaises(ValueError):
            provider_quota.record_usage(ledger, "route", 0)
        self.assertEqual(ledger, {})
        with self.assertRaises(ValueError):
            provider_quota.record_usage(ledger, "route", "1")
        self.assertEqual(ledger, {})

    def test_non_group_route_only_itself(self):
        ledger = {"other": 5}
        provider_quota.record_usage(ledger, "kaggle", 1)
        self.assertEqual(ledger, {"other": 5, "kaggle": 1})

    def test_group_route_only_affects_group_members(self):
        ledger = {"kaggle": 5}
        provider_quota.record_usage(ledger, "hf_zerogpu", 1)
        self.assertEqual(ledger, {"kaggle": 5, "hf_zerogpu": 1})


class TestCheckGroupAvailable(unittest.TestCase):
    def test_ledger_invalid_returns_false(self):
        self.assertFalse(provider_quota.check_group_available(None, "route", 10))
        self.assertFalse(provider_quota.check_group_available([], "route", 10))
        self.assertFalse(provider_quota.check_group_available("x", "route", 10))

    def test_route_invalid_returns_false(self):
        self.assertFalse(provider_quota.check_group_available({}, "", 10))
        self.assertFalse(provider_quota.check_group_available({}, 123, 10))
        self.assertFalse(provider_quota.check_group_available({}, None, 10))
        self.assertFalse(provider_quota.check_group_available({}, ["x"], 10))

    def test_capacity_invalid_returns_false(self):
        self.assertFalse(provider_quota.check_group_available({}, "route", "10"))
        self.assertFalse(provider_quota.check_group_available({}, "route", True))
        self.assertFalse(provider_quota.check_group_available({}, "route", 0))
        self.assertFalse(provider_quota.check_group_available({}, "route", -1))
        self.assertFalse(provider_quota.check_group_available({}, "route", 1.5))

    def test_corrupt_value_returns_false(self):
        self.assertFalse(provider_quota.check_group_available({"route": "x"}, "route", 10))
        self.assertFalse(provider_quota.check_group_available({"route": True}, "route", 10))
        self.assertFalse(provider_quota.check_group_available({"route": -1}, "route", 10))
        self.assertFalse(provider_quota.check_group_available({"hf_zerogpu": "x"}, "hf_zerogpu", 10))

    def test_missing_counts_as_zero(self):
        self.assertTrue(provider_quota.check_group_available({}, "route", 1))
        self.assertTrue(provider_quota.check_group_available({}, "hf_zerogpu", 1))

    def test_non_group_own_value(self):
        ledger = {"route": 5}
        self.assertTrue(provider_quota.check_group_available(ledger, "route", 10))
        self.assertFalse(provider_quota.check_group_available(ledger, "route", 5))
        self.assertFalse(provider_quota.check_group_available(ledger, "route", 4))

    def test_group_total_sum_of_members(self):
        ledger = {"hf_zerogpu": 3}
        self.assertTrue(provider_quota.check_group_available(ledger, "hf_zerogpu", 5))
        self.assertFalse(provider_quota.check_group_available(ledger, "hf_zerogpu", 3))
        self.assertFalse(provider_quota.check_group_available(ledger, "hf_zerogpu", 2))


class TestClassifyHttpError(unittest.TestCase):
    def test_headers_list_no_crash(self):
        result = provider_quota.classify_http_error(429, [])
        self.assertEqual(result["retry_after"], 0)
        self.assertTrue(result["is_quota_exhausted"])
        self.assertEqual(result["reason"], "rate_limited")

    def test_error_code_float_treated_as_unknown(self):
        result = provider_quota.classify_http_error(429.0)
        self.assertFalse(result["is_quota_exhausted"])
        self.assertEqual(result["reason"], "unknown")

    def test_error_code_string_treated_as_unknown(self):
        result = provider_quota.classify_http_error("429")
        self.assertFalse(result["is_quota_exhausted"])
        self.assertEqual(result["reason"], "unknown")

    def test_error_code_bool_treated_as_unknown(self):
        result = provider_quota.classify_http_error(True)
        self.assertFalse(result["is_quota_exhausted"])
        self.assertEqual(result["reason"], "unknown")

    def test_error_code_none_treated_as_unknown(self):
        result = provider_quota.classify_http_error(None)
        self.assertFalse(result["is_quota_exhausted"])
        self.assertEqual(result["reason"], "unknown")

    def test_mapping(self):
        self.assertEqual(provider_quota.classify_http_error(429)["reason"], "rate_limited")
        self.assertEqual(provider_quota.classify_http_error(403)["reason"], "quota_exhausted")
        self.assertEqual(provider_quota.classify_http_error(503)["reason"], "service_unavailable")
        self.assertTrue(provider_quota.classify_http_error(429)["is_quota_exhausted"])
        self.assertTrue(provider_quota.classify_http_error(403)["is_quota_exhausted"])
        self.assertTrue(provider_quota.classify_http_error(503)["is_quota_exhausted"])
        self.assertFalse(provider_quota.classify_http_error(404)["is_quota_exhausted"])
        self.assertEqual(provider_quota.classify_http_error(404)["reason"], "unknown")

    def test_retry_after_parsing(self):
        # int
        self.assertEqual(provider_quota.classify_http_error(429, {"retry-after": 5})["retry_after"], 5)
        # str digits
        self.assertEqual(provider_quota.classify_http_error(429, {"retry-after": "5"})["retry_after"], 5)
        # str with whitespace
        self.assertEqual(provider_quota.classify_http_error(429, {"retry-after": "  5  "})["retry_after"], 5)
        # str with leading +
        self.assertEqual(provider_quota.classify_http_error(429, {"retry-after": "+5"})["retry_after"], 5)
        # float string -> 0
        self.assertEqual(provider_quota.classify_http_error(429, {"retry-after": "1.5"})["retry_after"], 0)
        # negative string -> 0
        self.assertEqual(provider_quota.classify_http_error(429, {"retry-after": "-5"})["retry_after"], 0)
        # negative int -> 0
        self.assertEqual(provider_quota.classify_http_error(429, {"retry-after": -5})["retry_after"], 0)
        # bool -> 0
        self.assertEqual(provider_quota.classify_http_error(429, {"retry-after": True})["retry_after"], 0)
        # float -> 0
        self.assertEqual(provider_quota.classify_http_error(429, {"retry-after": 5.5})["retry_after"], 0)
        # HTTP-date -> 0
        self.assertEqual(provider_quota.classify_http_error(429, {"retry-after": "Wed, 21 Oct 2015 07:28:00 GMT"})["retry_after"], 0)
        # empty string -> 0
        self.assertEqual(provider_quota.classify_http_error(429, {"retry-after": ""})["retry_after"], 0)
        # None -> 0
        self.assertEqual(provider_quota.classify_http_error(429, {"retry-after": None})["retry_after"], 0)
        # missing header -> 0
        self.assertEqual(provider_quota.classify_http_error(429, {})["retry_after"], 0)

    def test_retry_after_clamping(self):
        self.assertEqual(provider_quota.classify_http_error(429, {"retry-after": 5000})["retry_after"], 3600)
        self.assertEqual(provider_quota.classify_http_error(429, {"retry-after": -10})["retry_after"], 0)
        self.assertEqual(provider_quota.classify_http_error(429, {"retry-after": "5000"})["retry_after"], 3600)
        self.assertEqual(provider_quota.classify_http_error(429, {"retry-after": "-10"})["retry_after"], 0)

    def test_case_insensitive_keys(self):
        self.assertEqual(provider_quota.classify_http_error(429, {"Retry-After": "5"})["retry_after"], 5)
        self.assertEqual(provider_quota.classify_http_error(429, {"RETRY-AFTER": "5"})["retry_after"], 5)
        self.assertEqual(provider_quota.classify_http_error(429, {"rEtRy-AfTeR": "5"})["retry_after"], 5)

    def test_headers_none(self):
        result = provider_quota.classify_http_error(429)
        self.assertEqual(result["retry_after"], 0)
        self.assertTrue(result["is_quota_exhausted"])
        self.assertEqual(result["reason"], "rate_limited")

    def test_retry_after_parsed_even_if_error_code_invalid(self):
        result = provider_quota.classify_http_error("429", {"retry-after": "5"})
        self.assertEqual(result["retry_after"], 5)
        self.assertFalse(result["is_quota_exhausted"])
        self.assertEqual(result["reason"], "unknown")


if __name__ == '__main__':
    unittest.main()

import unittest
from provider_quota import classify_http_error

class TestRetryAfterParsing(unittest.TestCase):
    def test_superscript_crash(self):
        # "²" is a superscript digit, isdigit() True but int() fails
        result = classify_http_error(429, {"Retry-After": "²"})
        self.assertEqual(result["retry_after"], 0)

    def test_huge_digit_string(self):
        # 5000 nines would overflow int() max digits
        huge = "9" * 5000
        result = classify_http_error(429, {"Retry-After": huge})
        self.assertEqual(result["retry_after"], 3600)

    def test_arabic_indic_digits(self):
        # Arabic-Indic digits (e.g., ١٢٣) are not ASCII digits
        result = classify_http_error(429, {"Retry-After": "١٢٣"})
        self.assertEqual(result["retry_after"], 0)

    def test_leading_plus(self):
        result = classify_http_error(429, {"Retry-After": "+120"})
        self.assertEqual(result["retry_after"], 120)

    def test_leading_zeros_clamp(self):
        result = classify_http_error(429, {"Retry-After": "0003601"})
        self.assertEqual(result["retry_after"], 3600)

    def test_leading_zeros_normal(self):
        result = classify_http_error(429, {"Retry-After": "0000120"})
        self.assertEqual(result["retry_after"], 120)

    def test_all_zeros(self):
        result = classify_http_error(429, {"Retry-After": "0000"})
        self.assertEqual(result["retry_after"], 0)

    def test_empty_string(self):
        result = classify_http_error(429, {"Retry-After": ""})
        self.assertEqual(result["retry_after"], 0)

    def test_whitespace_only(self):
        result = classify_http_error(429, {"Retry-After": "   "})
        self.assertEqual(result["retry_after"], 0)

    def test_mixed_digits_and_letters(self):
        result = classify_http_error(429, {"Retry-After": "12ab"})
        self.assertEqual(result["retry_after"], 0)

    def test_int_value_unchanged(self):
        result = classify_http_error(429, {"Retry-After": 120})
        self.assertEqual(result["retry_after"], 120)

    def test_bool_value_treated_as_zero(self):
        result = classify_http_error(429, {"Retry-After": True})
        self.assertEqual(result["retry_after"], 0)

if __name__ == "__main__":
    unittest.main()
```

## Apply-ready shartein
- Asal file dobara padh kar teen-function splice, test file pipeline/tests/ mein (import path asal suite jaisa), poori suite.
- Caller wiring (record_usage/check_group_available/classify_http_error asal generation raaste mein) alag lane hai — provider order (HF-first banam Kaggle-first) owner faisla pending hai, uske bina wiring nahi.
- Live provider quota/429 vyavhaar NOT VERIFIED.

Agla gap: worker_router quota/lease-input hardening (probe mein channel list crash, lease_expires_at str crash, per_channel str crash, duplicate id do baar select) ya apply lane.
