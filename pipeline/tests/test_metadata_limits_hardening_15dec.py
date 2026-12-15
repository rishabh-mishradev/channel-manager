import unittest

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from metadata_limits import (
    validate_youtube_metadata,
    validate_instagram_metadata,
)


class TestYouTubeMetadata(unittest.TestCase):
    """Regression + gap tests for validate_youtube_metadata."""

    # --- Regression: valid cases ---

    def test_valid_title_description_tags(self):
        res = validate_youtube_metadata("Hello World", "A description", ["tag1", "tag2"])
        self.assertTrue(res["ok"])
        self.assertEqual(res["clean"]["title"], "Hello World")
        self.assertEqual(res["clean"]["description"], "A description")
        self.assertEqual(res["clean"]["tags"], ["tag1", "tag2"])

    def test_description_none(self):
        res = validate_youtube_metadata("Title", None, [])
        self.assertTrue(res["ok"])
        self.assertEqual(res["clean"]["description"], "")

    def test_tags_none(self):
        res = validate_youtube_metadata("Title", "desc", None)
        self.assertTrue(res["ok"])
        self.assertEqual(res["clean"]["tags"], [])

    def test_description_newline_allowed(self):
        res = validate_youtube_metadata("Title", "line1\nline2", [])
        self.assertTrue(res["ok"])

    # --- Regression: limits ---

    def test_title_too_long(self):
        res = validate_youtube_metadata("x" * 101, "desc", [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("100" in p for p in res["problems"]))

    def test_title_empty(self):
        res = validate_youtube_metadata("   ", "desc", [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("khaali" in p for p in res["problems"]))

    def test_title_angle_brackets(self):
        res = validate_youtube_metadata("a < b", "desc", [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("< >" in p for p in res["problems"]))

    def test_description_too_long(self):
        res = validate_youtube_metadata("Title", "x" * 5001, [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("5000" in p for p in res["problems"]))

    def test_description_control_except_newline(self):
        res = validate_youtube_metadata("Title", "line1\x00line2", [])
        self.assertFalse(res["ok"])

    def test_tags_too_many(self):
        tags = [f"tag{i}" for i in range(101)]
        res = validate_youtube_metadata("Title", "desc", tags)
        self.assertFalse(res["ok"])
        self.assertTrue(any("100" in p for p in res["problems"]))

    def test_tags_budget_exceeded(self):
        # 10 tags × 50 chars = 500 + 9 separators = 509 > 500
        tags = ["a" * 50 for _ in range(10)]
        res = validate_youtube_metadata("Title", "desc", tags)
        self.assertFalse(res["ok"])
        self.assertTrue(any("500" in p for p in res["problems"]))

    def test_duplicate_tag(self):
        res = validate_youtube_metadata("Title", "desc", ["tag", "tag"])
        self.assertFalse(res["ok"])
        self.assertTrue(any("duplicate" in p for p in res["problems"]))

    def test_tag_with_angle_brackets(self):
        res = validate_youtube_metadata("Title", "desc", ["a<b"])
        self.assertFalse(res["ok"])

    def test_tag_not_string(self):
        res = validate_youtube_metadata("Title", "desc", [123])
        self.assertFalse(res["ok"])
        self.assertTrue(any("string" in p for p in res["problems"]))

    def test_tag_empty(self):
        res = validate_youtube_metadata("Title", "desc", [""])
        self.assertFalse(res["ok"])
        self.assertTrue(any("khaali" in p for p in res["problems"]))

    def test_title_not_string(self):
        res = validate_youtube_metadata(123, "desc", [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("string" in p for p in res["problems"]))

    def test_description_not_string(self):
        res = validate_youtube_metadata("Title", 123, [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("string" in p for p in res["problems"]))

    def test_tags_not_list(self):
        res = validate_youtube_metadata("Title", "desc", "notalist")
        self.assertFalse(res["ok"])
        self.assertTrue(any("tags" in p for p in res["problems"]))

    # --- Gap 1: bidi / zero-width in title ---

    def test_title_bidi_blocked(self):
        res = validate_youtube_metadata("evil\u202Etitle", "desc", [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("bidi" in p for p in res["problems"]))

    def test_title_zero_width_blocked(self):
        res = validate_youtube_metadata("evil\u200Btitle", "desc", [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("zero-width" in p for p in res["problems"]))

    # --- Gap 3: lone surrogate in title ---

    def test_title_lone_surrogate_blocked(self):
        res = validate_youtube_metadata("bad\ud800title", "desc", [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("surrogate" in p for p in res["problems"]))

    # --- Devanagari / emoji positive cases ---

    def test_title_devanagari_zwnj_allowed(self):
        res = validate_youtube_metadata("हिन्दी\u200cशब्द", "desc", [])
        self.assertTrue(res["ok"])

    def test_title_devanagari_zwj_allowed(self):
        res = validate_youtube_metadata("हिन्दी\u200dशब्द", "desc", [])
        self.assertTrue(res["ok"])

    def test_title_emoji_allowed(self):
        res = validate_youtube_metadata("Hello 🎵 World", "desc", [])
        self.assertTrue(res["ok"])

    def test_title_emoji_zwj_allowed(self):
        res = validate_youtube_metadata("Family 👨\u200d👩\u200d👧", "desc", [])
        self.assertTrue(res["ok"])

    def test_title_zwnj_without_devanagari_blocked(self):
        res = validate_youtube_metadata("abc\u200cdef", "desc", [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("ZWNJ" in p for p in res["problems"]))

    def test_title_zwj_without_devanagari_emoji_blocked(self):
        res = validate_youtube_metadata("abc\u200ddef", "desc", [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("ZWJ" in p for p in res["problems"]))

    # --- Clean empty when ok=False ---

    def test_clean_empty_when_ok_false(self):
        res = validate_youtube_metadata("valid", "desc", ["tag1", "tag2", "tag1"])
        self.assertFalse(res["ok"])
        self.assertIsNone(res["clean"]["title"])
        self.assertIsNone(res["clean"]["description"])
        self.assertEqual(res["clean"]["tags"], [])


class TestInstagramMetadata(unittest.TestCase):
    """Regression + gap tests for validate_instagram_metadata."""

    # --- Regression: valid cases ---

    def test_valid_caption_hashtags(self):
        res = validate_instagram_metadata("Hello world", ["tag1", "tag2"])
        self.assertTrue(res["ok"])
        self.assertEqual(res["clean"]["caption"], "Hello world")
        self.assertEqual(res["clean"]["hashtags"], ["tag1", "tag2"])

    def test_hashtags_none(self):
        res = validate_instagram_metadata("Caption", None)
        self.assertTrue(res["ok"])
        self.assertEqual(res["clean"]["hashtags"], [])

    def test_caption_newline_allowed(self):
        res = validate_instagram_metadata("line1\nline2", [])
        self.assertTrue(res["ok"])

    def test_extracted_hashtags_from_caption(self):
        res = validate_instagram_metadata("Check #hello and #world", [])
        self.assertTrue(res["ok"])
        self.assertEqual(res["clean"]["hashtags"], ["hello", "world"])

    def test_extracted_hashtag_trailing_punctuation(self):
        res = validate_instagram_metadata("Check #hello!", [])
        self.assertTrue(res["ok"])
        self.assertEqual(res["clean"]["hashtags"], ["hello"])

    def test_hashtag_with_hash_prefix(self):
        res = validate_instagram_metadata("Caption", ["#tag"])
        self.assertTrue(res["ok"])
        self.assertEqual(res["clean"]["hashtags"], ["tag"])

    # --- Regression: limits ---

    def test_caption_too_long(self):
        res = validate_instagram_metadata("x" * 2201, [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("2200" in p for p in res["problems"]))

    def test_caption_empty(self):
        res = validate_instagram_metadata("   ", [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("khaali" in p for p in res["problems"]))

    def test_hashtags_too_many(self):
        hashtags = [f"tag{i}" for i in range(31)]
        res = validate_instagram_metadata("Caption", hashtags)
        self.assertFalse(res["ok"])
        self.assertTrue(any("30" in p for p in res["problems"]))

    def test_hashtag_invalid_shape(self):
        res = validate_instagram_metadata("Caption", ["has space"])
        self.assertFalse(res["ok"])
        self.assertTrue(any("galat shape" in p for p in res["problems"]))

    def test_hashtag_not_list(self):
        res = validate_instagram_metadata("Caption", "notalist")
        self.assertFalse(res["ok"])
        self.assertTrue(any("hashtags" in p for p in res["problems"]))

    def test_caption_not_string(self):
        res = validate_instagram_metadata(123, [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("string" in p for p in res["problems"]))

    def test_hashtag_not_string(self):
        res = validate_instagram_metadata("Caption", [123])
        self.assertFalse(res["ok"])
        self.assertTrue(any("string" in p for p in res["problems"]))

    # --- Gap 2: control characters in caption ---

    def test_caption_control_blocked(self):
        res = validate_instagram_metadata("bad\x00caption", [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("control" in p for p in res["problems"]))

    def test_caption_bel_blocked(self):
        res = validate_instagram_metadata("bad\x07caption", [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("control" in p for p in res["problems"]))

    # --- Gap 1: bidi in caption ---

    def test_caption_bidi_blocked(self):
        res = validate_instagram_metadata("bad\u202Ecaption", [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("bidi" in p for p in res["problems"]))

    # --- Gap 3: lone surrogate in caption ---

    def test_caption_lone_surrogate_blocked(self):
        res = validate_instagram_metadata("bad\ud800caption", [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("surrogate" in p for p in res["problems"]))

    # --- Gap 4: bidi in hashtag ---

    def test_hashtag_bidi_blocked(self):
        res = validate_instagram_metadata("Caption", ["tag\u202Eevil"])
        self.assertFalse(res["ok"])
        self.assertTrue(any("galat shape" in p for p in res["problems"]))

    # --- Gap 5: emoji duplicate evasion ---

    def test_hashtag_emoji_duplicate(self):
        res = validate_instagram_metadata("Caption", ["music🎵", "music"])
        self.assertFalse(res["ok"])
        self.assertTrue(any("duplicate" in p for p in res["problems"]))

    def test_hashtag_extracted_emoji_duplicate(self):
        res = validate_instagram_metadata("Check #music🎵", ["music"])
        self.assertFalse(res["ok"])
        self.assertTrue(any("duplicate" in p for p in res["problems"]))

    def test_hashtag_trailing_punctuation_duplicate(self):
        res = validate_instagram_metadata("Caption", ["music!", "music"])
        self.assertFalse(res["ok"])
        self.assertTrue(any("duplicate" in p for p in res["problems"]))

    # --- Gap 6: hashtag length limit ---

    def test_hashtag_too_long(self):
        res = validate_instagram_metadata("Caption", ["x" * 31])
        self.assertFalse(res["ok"])
        self.assertTrue(any("30" in p for p in res["problems"]))

    def test_hashtag_extracted_too_long(self):
        caption = "#" + "x" * 31
        res = validate_instagram_metadata(caption, [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("30" in p for p in res["problems"]))

    # --- Devanagari / emoji positive cases ---

    def test_caption_devanagari_zwnj_allowed(self):
        res = validate_instagram_metadata("हिन्दी\u200cशब्द", [])
        self.assertTrue(res["ok"])

    def test_caption_emoji_allowed(self):
        res = validate_instagram_metadata("Hello 🎵 World", [])
        self.assertTrue(res["ok"])

    def test_caption_emoji_zwj_allowed(self):
        res = validate_instagram_metadata("Family 👨\u200d👩\u200d👧", [])
        self.assertTrue(res["ok"])

    def test_hashtag_emoji_allowed(self):
        res = validate_instagram_metadata("Caption", ["music🎵"])
        self.assertTrue(res["ok"])
        self.assertEqual(res["clean"]["hashtags"], ["music🎵"])

    def test_hashtag_all_emoji_not_duplicate(self):
        res = validate_instagram_metadata("Caption", ["🎵", "🎶"])
        self.assertTrue(res["ok"])
        self.assertEqual(res["clean"]["hashtags"], ["🎵", "🎶"])

    def test_hashtag_emoji_zwj_sequence_allowed(self):
        res = validate_instagram_metadata("Caption", ["👨\u200d👩\u200d👧"])
        self.assertTrue(res["ok"])
        self.assertEqual(res["clean"]["hashtags"], ["👨\u200d👩\u200d👧"])

    # --- Clean empty when ok=False ---

    def test_clean_empty_when_ok_false(self):
        res = validate_instagram_metadata("Caption", ["tag1", "tag1"])
        self.assertFalse(res["ok"])
        self.assertIsNone(res["clean"]["caption"])
        self.assertEqual(res["clean"]["hashtags"], [])

    def test_clean_empty_when_hashtags_too_many(self):
        hashtags = [f"tag{i}" for i in range(31)]
        res = validate_instagram_metadata("Caption", hashtags)
        self.assertFalse(res["ok"])
        self.assertIsNone(res["clean"]["caption"])
        self.assertEqual(res["clean"]["hashtags"], [])


if __name__ == "__main__":
    unittest.main()
