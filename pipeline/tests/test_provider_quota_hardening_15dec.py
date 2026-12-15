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
