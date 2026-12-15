"""Provider quota ledger tests (15 Dec 2026, lane D)."""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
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
            provider_quota.record_usage(None, "kaggle", 1)
        with self.assertRaises(TypeError):
            provider_quota.record_usage([], "kaggle", 1)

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
            provider_quota.record_usage({}, "kaggle", "1")
        with self.assertRaises(ValueError):
            provider_quota.record_usage({}, "kaggle", 1.5)
        with self.assertRaises(ValueError):
            provider_quota.record_usage({}, "kaggle", True)
        with self.assertRaises(ValueError):
            provider_quota.record_usage({}, "kaggle", 0)
        with self.assertRaises(ValueError):
            provider_quota.record_usage({}, "kaggle", -1)

    def test_corrupt_ledger_value_raises_and_unchanged(self):
        for bad_value in ("x", True, -1):
            ledger = {"kaggle": bad_value}
            with self.assertRaises(ValueError):
                provider_quota.record_usage(ledger, "kaggle", 1)
            self.assertEqual(ledger, {"kaggle": bad_value})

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
            provider_quota.record_usage(ledger, "kaggle", 0)
        self.assertEqual(ledger, {})
        with self.assertRaises(ValueError):
            provider_quota.record_usage(ledger, "kaggle", "1")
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
        self.assertFalse(provider_quota.check_group_available(None, "kaggle", 10))
        self.assertFalse(provider_quota.check_group_available([], "kaggle", 10))
        self.assertFalse(provider_quota.check_group_available("x", "kaggle", 10))

    def test_route_invalid_returns_false(self):
        self.assertFalse(provider_quota.check_group_available({}, "", 10))
        self.assertFalse(provider_quota.check_group_available({}, 123, 10))
        self.assertFalse(provider_quota.check_group_available({}, None, 10))
        self.assertFalse(provider_quota.check_group_available({}, ["x"], 10))

    def test_capacity_invalid_returns_false(self):
        self.assertFalse(provider_quota.check_group_available({}, "kaggle", "10"))
        self.assertFalse(provider_quota.check_group_available({}, "kaggle", True))
        self.assertFalse(provider_quota.check_group_available({}, "kaggle", 0))
        self.assertFalse(provider_quota.check_group_available({}, "kaggle", -1))
        self.assertFalse(provider_quota.check_group_available({}, "kaggle", 1.5))

    def test_corrupt_value_returns_false(self):
        self.assertFalse(provider_quota.check_group_available({"kaggle": "x"}, "kaggle", 10))
        self.assertFalse(provider_quota.check_group_available({"kaggle": True}, "kaggle", 10))
        self.assertFalse(provider_quota.check_group_available({"kaggle": -1}, "kaggle", 10))
        self.assertFalse(provider_quota.check_group_available({"hf_zerogpu": "x"}, "hf_zerogpu", 10))

    def test_missing_counts_as_zero(self):
        self.assertTrue(provider_quota.check_group_available({}, "kaggle", 1))
        self.assertTrue(provider_quota.check_group_available({}, "hf_zerogpu", 1))

    def test_non_group_own_value(self):
        ledger = {"kaggle": 5}
        self.assertTrue(provider_quota.check_group_available(ledger, "kaggle", 10))
        self.assertFalse(provider_quota.check_group_available(ledger, "kaggle", 5))
        self.assertFalse(provider_quota.check_group_available(ledger, "kaggle", 4))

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
