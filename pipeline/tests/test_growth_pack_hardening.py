"""Hardening tests for growth_pack.py — sab 8 gaps cover karte hain."""
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from growth_pack import (
    HASHTAG_TIERS,
    _MAX_ID_LEN,
    _YT_TAG_BUDGET,
    _chapters,
    _clean_keywords,
    _ensure_instagram_location,
    _ensure_positive_id,
    _ensure_segments,
    _truncate_at_word_boundary,
    instagram_pack,
    private_reply_payload,
    youtube_pack,
)

MOCK_BRAND = {
    "snap": {"name": "Snap Bakchod", "cta": "Follow @snapbakchod", "comment_keyword": "snap"},
    "ramtech": {"name": "RamTech Labs", "cta": "Visit ramtech.in", "comment_keyword": "ramtech"},
    "editing": {"name": "Editing Reel", "cta": "DM for edits", "comment_keyword": "edit"},
}


class BaseBrandTest(unittest.TestCase):
    def setUp(self):
        self.brand_patcher = patch(
            "growth_pack.channel_brand", side_effect=lambda ch: MOCK_BRAND[ch]
        )
        self.mock_brand = self.brand_patcher.start()

    def tearDown(self):
        self.brand_patcher.stop()


# ── 1. Chapters ──────────────────────────────────────────────────────────

class TestChapters(BaseBrandTest):
    def test_single_segment_returns_empty(self):
        segs = [{"start_s": 0, "title": "A"}]
        self.assertEqual(_chapters(segs), [])

    def test_close_gaps_returns_empty(self):
        segs = [
            {"start_s": 0, "title": "A"},
            {"start_s": 2, "title": "B"},
            {"start_s": 4, "title": "C"},
        ]
        self.assertEqual(_chapters(segs), [])

    def test_fractional_start_rejected(self):
        with self.assertRaises(ValueError):
            _ensure_segments([{"start_s": 0.9, "title": "A"}])
        with self.assertRaises(ValueError):
            _ensure_segments([{"start_s": 1.1, "title": "A"}])

    def test_valid_three_chapters(self):
        segs = [
            {"start_s": 0, "title": "A"},
            {"start_s": 10, "title": "B"},
            {"start_s": 20, "title": "C"},
        ]
        chapters = _chapters(segs)
        self.assertEqual(len(chapters), 3)
        self.assertTrue(chapters[0].startswith("0:00"))

    def test_first_not_zero_prepends(self):
        segs = [
            {"start_s": 10, "title": "B"},
            {"start_s": 20, "title": "C"},
            {"start_s": 30, "title": "D"},
        ]
        chapters = _chapters(segs)
        self.assertEqual(len(chapters), 4)
        self.assertTrue(chapters[0].startswith("0:00"))
        self.assertIn("Shuruaat", chapters[0])

    def test_description_no_chapters_when_empty(self):
        result = youtube_pack(
            "snap", "topic", "hook", segments=[{"start_s": 0, "title": "A"}]
        )
        self.assertNotIn("Chapters:", result["description"])
        self.assertEqual(result["chapters"], [])

    def test_description_has_chapters_when_valid(self):
        segs = [
            {"start_s": 0, "title": "A"},
            {"start_s": 10, "title": "B"},
            {"start_s": 20, "title": "C"},
        ]
        result = youtube_pack("snap", "topic", "hook", segments=segs)
        self.assertIn("Chapters:", result["description"])
        self.assertEqual(len(result["chapters"]), 3)

    def test_float_integer_start_normalized(self):
        segs = [
            {"start_s": 0.0, "title": "A"},
            {"start_s": 10.0, "title": "B"},
            {"start_s": 20.0, "title": "C"},
        ]
        clean = _ensure_segments(segs)
        self.assertTrue(all(isinstance(s["start_s"], int) for s in clean))


# ── 2. Tags budget ───────────────────────────────────────────────────────

class TestTagsBudget(BaseBrandTest):
    def test_tags_within_budget(self):
        keywords = [f"keyword{i:03d}" + "x" * 40 for i in range(15)]
        result = youtube_pack("snap", "topic", "hook", keywords=keywords)
        tags = result["tags"]
        total_len = sum(len(t) for t in tags) + max(0, len(tags) - 1)
        self.assertLessEqual(total_len, _YT_TAG_BUDGET)

    def test_no_partial_tag(self):
        keywords = [f"keyword{i:03d}" + "x" * 40 for i in range(15)]
        result = youtube_pack("snap", "topic", "hook", keywords=keywords)
        tags = result["tags"]
        for tag in tags:
            self.assertIn(tag, keywords)

    def test_all_tags_fit_budget_kept(self):
        keywords = ["a", "b", "c", "d", "e"]
        result = youtube_pack("snap", "topic", "hook", keywords=keywords)
        self.assertEqual(result["tags"], ["a", "b", "c", "d", "e"])


# ── 3. Keyword punctuation ───────────────────────────────────────────────

class TestKeywordPunctuation(BaseBrandTest):
    def test_hyphen_exclamation_rejected(self):
        with self.assertRaises(ValueError):
            youtube_pack("snap", "topic", "hook", keywords=["hello-world!"])

    def test_slash_rejected(self):
        with self.assertRaises(ValueError):
            youtube_pack("snap", "topic", "hook", keywords=["a/b"])

    def test_html_rejected(self):
        with self.assertRaises(ValueError):
            youtube_pack("snap", "topic", "hook", keywords=["<script>"])

    def test_comma_rejected(self):
        with self.assertRaises(ValueError):
            youtube_pack("snap", "topic", "hook", keywords=["foo,bar"])

    def test_bidi_rejected(self):
        with self.assertRaises(ValueError):
            youtube_pack("snap", "topic", "hook", keywords=["\u202ehello"])

    def test_secret_pattern_rejected(self):
        with self.assertRaises(ValueError):
            youtube_pack("snap", "topic", "hook", keywords=["api_key=secret"])

    def test_devanagari_allowed(self):
        result = youtube_pack("snap", "topic", "hook", keywords=["हिन्दी"])
        self.assertIn("हिन्दी", result["tags"])

    def test_underscore_allowed(self):
        result = youtube_pack("snap", "topic", "hook", keywords=["hello_world"])
        self.assertIn("hello_world", result["tags"])


# ── 4. private_reply_payload ─────────────────────────────────────────────

class TestPrivateReplyPayload(unittest.TestCase):
    def test_multiline_allowed(self):
        result = private_reply_payload("123", "456", "Line 1\nLine 2")
        self.assertEqual(result["json"]["message"]["text"], "Line 1\nLine 2")

    def test_control_char_rejected(self):
        with self.assertRaises(ValueError):
            private_reply_payload("123", "456", "Hello\x00World")

    def test_carriage_return_rejected(self):
        with self.assertRaises(ValueError):
            private_reply_payload("123", "456", "Hello\rWorld")

    def test_phone_rejected(self):
        with self.assertRaises(ValueError):
            private_reply_payload("123", "456", "Call me at +91 98765 43210")

    def test_url_rejected(self):
        with self.assertRaises(ValueError):
            private_reply_payload("123", "456", "Check https://example.com")

    def test_www_url_rejected(self):
        with self.assertRaises(ValueError):
            private_reply_payload("123", "456", "Visit www.example.com now")

    def test_secret_rejected(self):
        with self.assertRaises(ValueError):
            private_reply_payload("123", "456", "My api_key=abc123")

    def test_no_comment_id_rejected(self):
        with self.assertRaises(ValueError):
            private_reply_payload("123", None, "Hello")

    def test_keyword_not_seen_rejected(self):
        with self.assertRaises(ValueError):
            private_reply_payload("123", "456", "Hello", keyword_seen=False)


# ── 5. IDs ───────────────────────────────────────────────────────────────

class TestIDs(unittest.TestCase):
    def test_leading_zero_rejected(self):
        with self.assertRaises(ValueError):
            _ensure_positive_id("000123", "ig_user_id")

    def test_long_id_rejected(self):
        long_id = "9" * 5000
        with self.assertRaises(ValueError):
            _ensure_positive_id(long_id, "ig_user_id")

    def test_zero_string_rejected(self):
        with self.assertRaises(ValueError):
            _ensure_positive_id("0", "ig_user_id")

    def test_zero_int_rejected(self):
        with self.assertRaises(ValueError):
            _ensure_positive_id(0, "ig_user_id")

    def test_positive_int_ok(self):
        self.assertEqual(_ensure_positive_id(123, "ig_user_id"), "123")

    def test_length_cap(self):
        with self.assertRaises(ValueError):
            _ensure_positive_id("9" * 33, "ig_user_id")

    def test_location_leading_zero_rejected(self):
        with self.assertRaises(ValueError):
            _ensure_instagram_location("000123", "Location")

    def test_location_zero_rejected(self):
        with self.assertRaises(ValueError):
            _ensure_instagram_location("0", "Location")

    def test_location_long_rejected(self):
        with self.assertRaises(ValueError):
            _ensure_instagram_location("9" * 33, "Location")

    def test_location_positive_int_ok(self):
        loc_id, loc_name = _ensure_instagram_location(123, "Location")
        self.assertEqual(loc_id, "123")
        self.assertEqual(loc_name, "Location")

    def test_id_cap_constant(self):
        self.assertEqual(_MAX_ID_LEN, 32)


# ── 6. Titles ────────────────────────────────────────────────────────────

class TestTitles(BaseBrandTest):
    def test_word_boundary_truncation(self):
        hook = (
            "This is a very long hook line that will definitely exceed ninety five "
            "characters and need to be truncated at a word boundary somewhere around here"
        )
        result = youtube_pack("snap", "topic", hook)
        title = result["titles"][0]
        self.assertLessEqual(len(title), 95)
        # Should not cut mid-word: last char should be a space or end of a word
        self.assertFalse(title[-1].isalnum() and len(title) == 95)

    def test_duplicate_titles_deduped(self):
        hook = "A" * 200
        topic = "A" * 200
        result = youtube_pack("snap", topic, hook)
        titles = result["titles"]
        self.assertEqual(len(titles), len(set(titles)))

    def test_short_hook_not_truncated(self):
        result = youtube_pack("snap", "topic", "Short hook")
        self.assertEqual(result["titles"][0], "Short hook")

    def test_truncate_at_word_boundary_direct(self):
        self.assertEqual(_truncate_at_word_boundary("hello world foo", 8), "hello")
        self.assertEqual(_truncate_at_word_boundary("hello world", 11), "hello world")
        self.assertEqual(_truncate_at_word_boundary("hello", 3), "hel")


# ── 7. bidi/control/secret in topic/hook/cover/alt ───────────────────────

class TestBidiControlSecret(BaseBrandTest):
    def test_topic_bidi_rejected(self):
        with self.assertRaises(ValueError):
            youtube_pack("snap", "\u202etopic", "hook")

    def test_hook_bidi_rejected(self):
        with self.assertRaises(ValueError):
            youtube_pack("snap", "topic", "\u202ehook")

    def test_hook_secret_rejected(self):
        with self.assertRaises(ValueError):
            youtube_pack("snap", "topic", "hook with api_key=secret")

    def test_topic_secret_rejected(self):
        with self.assertRaises(ValueError):
            youtube_pack("snap", "topic secret=xyz", "hook")

    def test_cover_bidi_rejected(self):
        with self.assertRaises(ValueError):
            instagram_pack("snap", "topic", "hook", cover_text="\u202ecover")

    def test_cover_secret_rejected(self):
        with self.assertRaises(ValueError):
            instagram_pack("snap", "topic", "hook", cover_text="cover api_key=x")

    def test_alt_bidi_via_topic_rejected(self):
        with self.assertRaises(ValueError):
            instagram_pack("snap", "\u202etopic", "hook")

    def test_alt_secret_via_hook_rejected(self):
        with self.assertRaises(ValueError):
            instagram_pack("snap", "topic", "hook password=secret")

    def test_control_in_topic_rejected(self):
        with self.assertRaises(ValueError):
            youtube_pack("snap", "topic\x00", "hook")


# ── 8. HASHTAG_TIERS mutation ────────────────────────────────────────────

class TestHashtagTiers(BaseBrandTest):
    def test_returned_hashtags_is_copy(self):
        original = [list(v) for v in HASHTAG_TIERS["snap"].values()]
        result = instagram_pack("snap", "topic", "hook")
        result["hashtags"].append("#hacked")
        result["hashtags"][0] = "#changed"
        current = [list(v) for v in HASHTAG_TIERS["snap"].values()]
        self.assertEqual(original, current)

    def test_module_tiers_unchanged_after_pack(self):
        before = {k: list(v) for k, v in HASHTAG_TIERS["ramtech"].items()}
        instagram_pack("ramtech", "topic", "hook")
        after = {k: list(v) for k, v in HASHTAG_TIERS["ramtech"].items()}
        self.assertEqual(before, after)


# ── Extra: _clean_keywords direct ────────────────────────────────────────

class TestCleanKeywordsDirect(unittest.TestCase):
    def test_keywords_none_defaults(self):
        result = _clean_keywords(None, "topic", "Brand")
        self.assertIsInstance(result, list)
        self.assertGreater(len(result), 0)

    def test_keywords_string_rejected(self):
        with self.assertRaises(ValueError):
            _clean_keywords("hello", "topic", "Brand")

    def test_duplicate_keywords_deduped(self):
        result = _clean_keywords(["abc", "ABC", "abc"], "topic", "Brand")
        self.assertEqual(result, ["abc"])

    def test_max_15_keywords(self):
        keywords = [f"kw{i}" for i in range(20)]
        result = _clean_keywords(keywords, "topic", "Brand")
        self.assertLessEqual(len(result), 15)


# ── Extra: _ensure_segments direct ───────────────────────────────────────

class TestEnsureSegmentsDirect(unittest.TestCase):
    def test_none_returns_empty(self):
        self.assertEqual(_ensure_segments(None), [])

    def test_not_list_rejected(self):
        with self.assertRaises(ValueError):
            _ensure_segments("not a list")

    def test_bool_start_rejected(self):
        with self.assertRaises(ValueError):
            _ensure_segments([{"start_s": True, "title": "A"}])

    def test_negative_start_rejected(self):
        with self.assertRaises(ValueError):
            _ensure_segments([{"start_s": -1, "title": "A"}])

    def test_duplicate_start_rejected(self):
        with self.assertRaises(ValueError):
            _ensure_segments(
                [{"start_s": 0, "title": "A"}, {"start_s": 0, "title": "B"}]
            )

    def test_unsorted_rejected(self):
        with self.assertRaises(ValueError):
            _ensure_segments(
                [{"start_s": 10, "title": "B"}, {"start_s": 0, "title": "A"}]
            )

    def test_nonfinite_rejected(self):
        with self.assertRaises(ValueError):
            _ensure_segments([{"start_s": float("inf"), "title": "A"}])
        with self.assertRaises(ValueError):
            _ensure_segments([{"start_s": float("nan"), "title": "A"}])


if __name__ == "__main__":
    unittest.main()
