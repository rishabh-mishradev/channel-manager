import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
# pipeline/test_novelty_fingerprints.py
import hashlib
import unittest

from novelty_fingerprints import (
    NORMALIZER_VERSION,
    FP_SCHEMA_VERSION,
    TEXT_SIMILARITY_VERSION,
    VISUAL_FP_VERSION,
    AUDIO_FP_VERSION,
    LEGACY_FP_VERSION,
    NOT_AVAILABLE,
    canonicalize_text,
    exact_fingerprint,
    legacy_exact_fingerprint,
    token_shingles,
    minhash_signature,
    structural_fingerprint,
    visual_fingerprint,
    audio_fingerprint,
    metadata_fingerprint,
    fingerprint_dimensions,
)

class TestConstants(unittest.TestCase):
    def test_versions(self):
        self.assertEqual(NORMALIZER_VERSION, "norm-v1")
        self.assertEqual(FP_SCHEMA_VERSION, "fp-v1")
        self.assertEqual(TEXT_SIMILARITY_VERSION, "sim-v1")
        self.assertEqual(VISUAL_FP_VERSION, "fp-v1")
        self.assertEqual(AUDIO_FP_VERSION, "fp-v1")
        self.assertEqual(LEGACY_FP_VERSION, "fp-legacy-v0")
        self.assertEqual(NOT_AVAILABLE, "NOT_AVAILABLE")

class TestCanonicalizeText(unittest.TestCase):
    def test_non_str_returns_empty(self):
        self.assertEqual(canonicalize_text(123, NORMALIZER_VERSION), "")
        self.assertEqual(canonicalize_text(None, NORMALIZER_VERSION), "")
        self.assertEqual(canonicalize_text([], NORMALIZER_VERSION), "")

    def test_wrong_version(self):
        with self.assertRaises(ValueError):
            canonicalize_text("hello", "bad-version")

    def test_hindi_combining_marks_preserved(self):
        text = "कर्म"
        canon = canonicalize_text(text, NORMALIZER_VERSION)
        self.assertIn("क", canon)
        self.assertIn("र्म", canon)  # combining marks preserved

    def test_devanagari_digits(self):
        canon = canonicalize_text("१२३", NORMALIZER_VERSION)
        self.assertEqual(canon, "123")

    def test_zero_width_to_space(self):
        canon = canonicalize_text("a\u200bb", NORMALIZER_VERSION)
        self.assertEqual(canon, "a b")

    def test_casefold_and_whitespace_collapse(self):
        canon = canonicalize_text("  Hello   WORLD  ", NORMALIZER_VERSION)
        self.assertEqual(canon, "hello world")

    def test_filtering_keeps_letters_numbers_marks(self):
        canon = canonicalize_text("abc123!@#", NORMALIZER_VERSION)
        self.assertEqual(canon, "abc123")

    def test_length_cap(self):
        long_text = "a" * 200001
        with self.assertRaises(ValueError):
            canonicalize_text(long_text, NORMALIZER_VERSION)

class TestExactFingerprint(unittest.TestCase):
    def test_valid(self):
        canon = canonicalize_text("Hello World", NORMALIZER_VERSION)
        expected = hashlib.sha256(canon.encode("utf-8")).hexdigest()
        self.assertEqual(exact_fingerprint(canon, FP_SCHEMA_VERSION), expected)

    def test_wrong_version(self):
        with self.assertRaises(ValueError):
            exact_fingerprint("abc", "bad")

    def test_non_str_raises_typeerror(self):
        with self.assertRaises(TypeError):
            exact_fingerprint(123, FP_SCHEMA_VERSION)

    def test_empty_string_hash(self):
        expected = hashlib.sha256(b"").hexdigest()
        self.assertEqual(exact_fingerprint("", FP_SCHEMA_VERSION), expected)

class TestLegacyExactFingerprint(unittest.TestCase):
    def test_first_16_hex(self):
        canon = "test"
        full = exact_fingerprint(canon, FP_SCHEMA_VERSION)
        self.assertEqual(legacy_exact_fingerprint(canon), full[:16])  # Muse splice

class TestTokenShingles(unittest.TestCase):
    def test_valid(self):
        canon = "a b c d"
        shingles = token_shingles(canon, 3)
        self.assertEqual(shingles, frozenset({("a", "b", "c"), ("b", "c", "d")}))

    def test_fewer_tokens_than_n(self):
        canon = "a b"
        shingles = token_shingles(canon, 5)
        self.assertEqual(shingles, frozenset({("a", "b")}))

    def test_empty_string(self):
        self.assertEqual(token_shingles("", 3), frozenset())

    def test_invalid_n(self):
        for bad_n in [0, -1, True, 2.5, "x", 17]:
            with self.subTest(n=bad_n):
                if isinstance(bad_n, bool) or not isinstance(bad_n, int):
                    with self.assertRaises(TypeError):
                        token_shingles("a b c", bad_n)
                else:
                    with self.assertRaises(ValueError):
                        token_shingles("a b c", bad_n)

    def test_non_str_raises_typeerror(self):
        with self.assertRaises(TypeError):
            token_shingles(123, 3)

class TestMinhashSignature(unittest.TestCase):
    def test_valid_deterministic(self):
        canon = "a b c d"
        sig1 = minhash_signature(canon, 64, seed=42)
        sig2 = minhash_signature(canon, 64, seed=42)
        self.assertEqual(sig1, sig2)
        self.assertEqual(len(sig1), 64)

    def test_empty_shingles_zeros(self):
        sig = minhash_signature("", 10, seed=1)
        self.assertEqual(sig, tuple([0] * 10))

    def test_seed_int_vs_str_same_hash(self):
        canon = "a b c"
        sig_int = minhash_signature(canon, 8, seed=42)
        sig_str = minhash_signature(canon, 8, seed="42")
        self.assertEqual(sig_int, sig_str)

    def test_invalid_num_hashes(self):
        for bad in [0, -5, True, "x", 100000]:
            with self.subTest(num=bad):
                if isinstance(bad, bool) or not isinstance(bad, int):
                    with self.assertRaises(TypeError):
                        minhash_signature("a b", bad)
                else:
                    with self.assertRaises(ValueError):
                        minhash_signature("a b", bad)

    def test_invalid_seed(self):
        with self.assertRaises(TypeError):
            minhash_signature("a b", seed=True)
        with self.assertRaises(TypeError):
            minhash_signature("a b", seed=[1, 2])

class TestStructuralFingerprint(unittest.TestCase):
    def test_none_returns_none(self):
        self.assertIsNone(structural_fingerprint(None))

    def test_empty_list_returns_none(self):
        self.assertIsNone(structural_fingerprint([]))

    def test_non_list_raises_typeerror(self):
        with self.assertRaises(TypeError):
            structural_fingerprint("not list")

    def test_all_empty_segments_returns_none(self):
        self.assertIsNone(structural_fingerprint(["", "  ", "!!!"]))

    def test_mixed_empty_and_real(self):
        result = structural_fingerprint(["", "hello"])
        self.assertEqual(result["version"], FP_SCHEMA_VERSION)
        expected = exact_fingerprint("\x1fhello", FP_SCHEMA_VERSION)
        self.assertEqual(result["value"], expected)

    def test_non_str_segment_raises_typeerror(self):
        with self.assertRaises(TypeError):
            structural_fingerprint(["ok", 123])

class TestVisualFingerprint(unittest.TestCase):
    def test_invalid_asset_sha(self):
        with self.assertRaises(ValueError):
            visual_fingerprint(asset_sha="sha256-xyz")

    def test_frames_not_list(self):
        with self.assertRaises(TypeError):
            visual_fingerprint(frames="not list")

    def test_empty_frames_not_available(self):
        result = visual_fingerprint(frames=[])
        self.assertEqual(result["value"], NOT_AVAILABLE)

    def test_single_frame_hash_unchanged(self):
        frame = b"hello"
        expected = "sha256-" + hashlib.sha256(frame).hexdigest()
        result = visual_fingerprint(frames=[frame])
        self.assertEqual(result["value"], expected)

    def test_multi_frame_boundary_collision_fixed(self):
        frames1 = [b"ab", b"c"]
        frames2 = [b"a", b"bc"]
        r1 = visual_fingerprint(frames=frames1)["value"]
        r2 = visual_fingerprint(frames=frames2)["value"]
        self.assertNotEqual(r1, r2)

    def test_both_given_agree(self):
        frame = b"data"
        sha = "sha256-" + hashlib.sha256(frame).hexdigest()
        result = visual_fingerprint(asset_sha=sha, frames=[frame])
        self.assertEqual(result["value"], sha)

    def test_both_given_disagree(self):
        frame = b"data"
        wrong_sha = "sha256-" + "0" * 64
        with self.assertRaises(ValueError):
            visual_fingerprint(asset_sha=wrong_sha, frames=[frame])

    def test_bytearray_and_memoryview_frames(self):
        frame = bytearray(b"abc")
        result = visual_fingerprint(frames=[frame])
        expected = visual_fingerprint(frames=[b"abc"])
        self.assertEqual(result, expected)

class TestAudioFingerprint(unittest.TestCase):
    def test_invalid_audio_sha(self):
        with self.assertRaises(ValueError):
            audio_fingerprint(audio_sha="bad")

    def test_audio_bytes_type(self):
        with self.assertRaises(TypeError):
            audio_fingerprint(audio_bytes="not bytes")

    def test_empty_audio_not_available(self):
        result = audio_fingerprint(audio_bytes=b"")
        self.assertEqual(result["value"], NOT_AVAILABLE)

    def test_valid_bytes(self):
        data = b"audio"
        expected = "sha256-" + hashlib.sha256(data).hexdigest()
        result = audio_fingerprint(audio_bytes=data)
        self.assertEqual(result["value"], expected)

    def test_both_given_agree(self):
        data = b"audio"
        sha = "sha256-" + hashlib.sha256(data).hexdigest()
        result = audio_fingerprint(audio_bytes=data, audio_sha=sha)
        self.assertEqual(result["value"], sha)

    def test_both_given_disagree(self):
        data = b"audio"
        wrong_sha = "sha256-" + "1" * 64
        with self.assertRaises(ValueError):
            audio_fingerprint(audio_bytes=data, audio_sha=wrong_sha)

    def test_bytearray_memoryview(self):
        data = bytearray(b"audio")
        result = audio_fingerprint(audio_bytes=data)
        expected = audio_fingerprint(audio_bytes=b"audio")
        self.assertEqual(result, expected)

class TestMetadataFingerprint(unittest.TestCase):
    def test_non_str_raises_typeerror(self):
        with self.assertRaises(TypeError):
            metadata_fingerprint("title", 123, None)

    def test_all_empty_not_available(self):
        result = metadata_fingerprint(None, "", "   ")
        self.assertEqual(result["value"], NOT_AVAILABLE)

    def test_valid(self):
        result = metadata_fingerprint("Hello", "World", None)
        expected = exact_fingerprint("hello|world|", FP_SCHEMA_VERSION)
        self.assertEqual(result["value"], expected)

class TestFingerprintDimensions(unittest.TestCase):
    def test_empty_script_hook_topic(self):
        result = fingerprint_dimensions(None, "", "   ")
        self.assertEqual(result["script_fingerprint"]["value"], NOT_AVAILABLE)
        self.assertEqual(result["hook_fingerprint"]["value"], NOT_AVAILABLE)
        self.assertEqual(result["topic_fingerprint"]["value"], NOT_AVAILABLE)

    def test_non_str_script_raises_typeerror(self):
        with self.assertRaises(TypeError):
            fingerprint_dimensions(123, "hook", "topic")

    def test_metadata_none(self):
        result = fingerprint_dimensions("a", "b", "c")
        self.assertEqual(result["metadata_fingerprint"]["value"], NOT_AVAILABLE)

    def test_structure_none(self):
        result = fingerprint_dimensions("a", "b", "c")
        self.assertEqual(result["structure_fingerprint"], None)

    def test_visual_audio_none(self):
        result = fingerprint_dimensions("a", "b", "c")
        self.assertEqual(result["visual_fingerprint"]["value"], NOT_AVAILABLE)
        self.assertEqual(result["audio_fingerprint"]["value"], NOT_AVAILABLE)

    def test_versions_present(self):
        result = fingerprint_dimensions("a", "b", "c")
        self.assertEqual(result["normalizer_version"], NORMALIZER_VERSION)
        self.assertEqual(result["fingerprint_schema_version"], FP_SCHEMA_VERSION)
        self.assertEqual(result["text_similarity_version"], TEXT_SIMILARITY_VERSION)

if __name__ == "__main__":
    unittest.main()
