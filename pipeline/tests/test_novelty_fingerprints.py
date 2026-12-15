import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import unittest
from novelty_fingerprints import (
    canonicalize_text, exact_fingerprint, structural_fingerprint,
    fingerprint_dimensions, NOT_AVAILABLE, FP_SCHEMA_VERSION,
)


class TestCanonicalize(unittest.TestCase):
    def test_hindi_whitespace_and_case(self):
        self.assertEqual(canonicalize_text("  कहानी   कहानी  "),
                         "कहानी कहानी")

    def test_hindi_combining_marks_preserved(self):
        self.assertEqual(canonicalize_text("कहानी"), "कहानी")
        self.assertEqual(canonicalize_text("नहीं"), "नहीं")
        self.assertIn("कहानी", canonicalize_text("यह कहानी है"))

    def test_negation_words_kept(self):
        self.assertEqual(canonicalize_text("mujhe nahi! mat karo."),
                         "mujhe nahi mat karo")

    def test_unicode_nfkc_fullwidth(self):
        self.assertEqual(canonicalize_text("ＡＢＣ"), "abc")

    def test_casefold_german(self):
        self.assertEqual(canonicalize_text("Straße"), "strasse")

    def test_numbers_kept(self):
        self.assertEqual(canonicalize_text("2 baar"), "2 baar")

    def test_names_kept(self):
        self.assertEqual(canonicalize_text("Rishabh ka"), "rishabh ka")

    def test_devanagari_digits(self):
        self.assertEqual(canonicalize_text("१२३"), "123")

    def test_zero_width_removed(self):
        self.assertEqual(canonicalize_text("a\u200bb"), "a b")

    def test_malformed_input_safe(self):
        self.assertEqual(canonicalize_text(None), "")
        self.assertEqual(canonicalize_text(123), "")

    def test_unsupported_version(self):
        with self.assertRaises(ValueError):
            canonicalize_text("x", version="nope")


class TestFingerprints(unittest.TestCase):
    def test_exact_fingerprint_stable(self):
        self.assertEqual(exact_fingerprint("abc"), exact_fingerprint("abc"))
        self.assertNotEqual(exact_fingerprint("abc"), exact_fingerprint("abd"))

    def test_structural_ordered(self):
        f1 = structural_fingerprint(["intro", "body"])
        f2 = structural_fingerprint(["body", "intro"])
        self.assertNotEqual(f1["value"], f2["value"])
        self.assertIsNone(structural_fingerprint(None))
        self.assertIsNone(structural_fingerprint([]))

    def test_empty_core_not_available(self):
        fp = fingerprint_dimensions()
        self.assertEqual(fp["script_fingerprint"]["value"], NOT_AVAILABLE)
        self.assertEqual(fp["hook_fingerprint"]["value"], NOT_AVAILABLE)
        self.assertEqual(fp["topic_fingerprint"]["value"], NOT_AVAILABLE)

    def test_empty_metadata_not_available(self):
        fp = fingerprint_dimensions(title="", caption="", cta="")
        self.assertEqual(fp["metadata_fingerprint"]["value"], NOT_AVAILABLE)
        fp2 = fingerprint_dimensions(title="abc", caption="", cta="")
        self.assertNotEqual(fp2["metadata_fingerprint"]["value"], NOT_AVAILABLE)

    def test_visual_audio_missing_not_available(self):
        fp = fingerprint_dimensions()
        self.assertEqual(fp["visual_fingerprint"]["value"], NOT_AVAILABLE)
        self.assertEqual(fp["audio_fingerprint"]["value"], NOT_AVAILABLE)

    def test_empty_frames_audio_not_available(self):
        fp = fingerprint_dimensions(visual_frames=[])
        self.assertEqual(fp["visual_fingerprint"]["value"], NOT_AVAILABLE)
        fp2 = fingerprint_dimensions(audio_bytes=b"")
        self.assertEqual(fp2["audio_fingerprint"]["value"], NOT_AVAILABLE)

    def test_visual_sha_validation(self):
        good = "sha256-" + "a" * 64
        fp = fingerprint_dimensions(visual_asset_sha=good)
        self.assertEqual(fp["visual_fingerprint"]["value"], good)
        for bad in ("sha256-ABC", "sha256-" + "A" * 64, "sha256-" + "a" * 63):
            with self.assertRaises(ValueError):
                fingerprint_dimensions(visual_asset_sha=bad)

    def test_audio_sha_validation(self):
        good = "sha256-" + "b" * 64
        fp = fingerprint_dimensions(audio_sha=good)
        self.assertEqual(fp["audio_fingerprint"]["value"], good)
        with self.assertRaises(ValueError):
            fingerprint_dimensions(audio_sha="sha256-BAD")

    def test_frames_payload_hash(self):
        fp = fingerprint_dimensions(visual_frames=[b"\x00\x01", b"\x02"])
        self.assertTrue(fp["visual_fingerprint"]["value"].startswith("sha256-"))

    def test_audio_bytes_hash(self):
        fp = fingerprint_dimensions(audio_bytes=b"\x00\x01\x02")
        self.assertTrue(fp["audio_fingerprint"]["value"].startswith("sha256-"))


if __name__ == "__main__":
    unittest.main()
