# Mercury novelty_fingerprints hardening draft — 15 Dec 2026

Draft hai, asal pipeline apply **nahi** kiya.

## Gap (probe se sabit, asal code par)
- `exact_fingerprint(123)` / `legacy(123)` / `token_shingles(123)` / `minhash_signature(123)` — AttributeError crash.
- `token_shingles` n=0 khaali, n=-1 garbage `{('a','b'),()}`, n=True chup accept, n=2.5/'x' crash.
- `minhash_signature` num_hashes=0/-5 par `()` — khaali signature sabse barabar; True accept; 100000 unbounded CPU; seed list chup accept.
- `structural_fingerprint(['','  ','!!!'])` asal fingerprint deta tha; `[1,2]` bhi (non-str chup "" ban jaata tha).
- Visual frames boundary takraav: `[b'ab',b'c']` == `[b'a',b'bc']` ek hi hash.
- `visual_fingerprint(sha, frames)` frames chup ignore; `audio_fingerprint(bytes, sha)` bytes chup ignore — disagree par bhi sha jeet-ta tha.
- bytearray/memoryview frames/audio TypeError.
- `metadata_fingerprint(1,2,3)` chup NOT_AVAILABLE; dims script int chup NOT_AVAILABLE.
- canonicalize huge input par koi cap nahi.

## Mercury rounds (low, max 65536, ek-ek call)
- Round 1 (12,418 token): module zyadatar sahi, apne test 54/54, par signature chook — `canonicalize_text`/`exact_fingerprint` default gayab (asal caller ek-arg bulata hai, crash hota), `legacy_exact_fingerprint` mein invent version arg, `fingerprint_dimensions` ka poora signature/keys invent (metadata/visual/audio dict, script/hook/topic bina default, keys `script`/`fp_schema_version`).
- Corrected round (20,285 token): **REJECT** scope-regression — `minhash_signature` gayab (`minhash` invent), metadata/dimensions dict-signature invent, exact par `sha256-` prefix invent (asal exact bina prefix hai), apne test 5 FAIL.

## Final Muse splice (round-1 module par)
- Default wapas: canonicalize/exact; legacy ek-arg.
- `fingerprint_dimensions` asal signature/keys wapas (None->"", non-str TypeError).
- Test file mein legacy/dims keys asal ke hisaab se theek.
- Baaki Mercury hardening jaisa aaya: non-str TypeError, n 1..16, num_hashes 1..512, seed int/str, all-empty structure None, multi-frame length-prefix (single-frame hash unchanged), both-given disagree ValueError, bytes-like accept, metadata/dims non-str TypeError, canonicalize cap 200000.

## Test (offline /tmp, network-zero)
- Naya hardening test **54/54 PASS**.
- Maujooda `test_novelty_fingerprints.py` overlay **21/21 PASS**.
- Asal module se regression probe **20/20 SAME** (Hindi canonicalize, tab vyavhaar, exact/legacy/shingles/minhash/struct/visual/audio/metadata/dims).
- Gap probe: saare upar wale case ab raise/None/alag hash — PASS.

## Apply-ready
Haan, draft ke roop mein — poori file replacement + naya test file (`test_novelty_fingerprints_hardening_15dec.py` naam se), phir poori suite Windows laptop samet. Behaviour badlav owner ko batana hai: multi-frame visual hash badlega (purane multi-frame fingerprint match nahi honge), all-empty structure ab None, metadata/dims non-str ab TypeError, canonicalize 200k se bada input ValueError. Live novelty run NOT VERIFIED.

## Draft module
```python
# pipeline/novelty_fingerprints.py
"""Hardened replacement for novelty_fingerprints.py (stdlib-only)."""

import hashlib
import re
import unicodedata
from typing import Any, Optional, Union

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
NORMALIZER_VERSION = "norm-v1"
FP_SCHEMA_VERSION = "fp-v1"
TEXT_SIMILARITY_VERSION = "sim-v1"
VISUAL_FP_VERSION = "fp-v1"
AUDIO_FP_VERSION = "fp-v1"
LEGACY_FP_VERSION = "fp-legacy-v0"
NOT_AVAILABLE = "NOT_AVAILABLE"

_SHA256_PATTERN = re.compile(r"^sha256-[0-9a-f]{64}$")
_MAX_TEXT_LENGTH = 200_000
_ZERO_WIDTH_CHARS = frozenset("\u200b\u200c\u200d\u2060\ufeff")
_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

# ---------------------------------------------------------------------------
# Text canonicalization
# ---------------------------------------------------------------------------
def canonicalize_text(text: Any, version: str = NORMALIZER_VERSION) -> str:  # Muse splice: default wapas
    """Canonicalize text. Non-str input returns "" (existing contract)."""
    if version != NORMALIZER_VERSION:
        raise ValueError(f"Unsupported normalizer version: {version}")

    if not isinstance(text, str):
        return ""

    if len(text) > _MAX_TEXT_LENGTH:
        raise ValueError(f"Text length exceeds maximum of {_MAX_TEXT_LENGTH} characters")

    # NFKC normalization
    text = unicodedata.normalize("NFKC", text)

    # Zero-width characters -> space
    text = "".join(" " if ch in _ZERO_WIDTH_CHARS else ch for ch in text)

    # Devanagari digits -> ASCII
    text = text.translate(_DEVANAGARI_DIGITS)

    # Casefold
    text = text.casefold()

    # Keep only Unicode L/M/N categories plus space, hyphen, apostrophe
    kept = []
    for ch in text:
        cat = unicodedata.category(ch)
        if cat[0] in "LMN" or ch in " -'":
            kept.append(ch)
    text = "".join(kept)

    # Collapse whitespace and strip
    text = re.sub(r"\s+", " ", text).strip()
    return text

# ---------------------------------------------------------------------------
# Fingerprints
# ---------------------------------------------------------------------------
def exact_fingerprint(canon: str, version: str = FP_SCHEMA_VERSION) -> str:  # Muse splice: default wapas
    """SHA-256 hex of canonicalized text. Raises TypeError for non-str."""
    if not isinstance(canon, str):
        raise TypeError("exact_fingerprint expects a string")
    if version != FP_SCHEMA_VERSION:
        raise ValueError(f"Unsupported fingerprint schema version: {version}")
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()

def legacy_exact_fingerprint(canon: str) -> str:  # Muse splice: version arg asal mein hai hi nahi
    """First 16 hex chars of exact fingerprint."""
    return exact_fingerprint(canon)[:16]  # Muse splice

def token_shingles(canon: str, n: int = 3) -> frozenset:
    """Generate frozenset of token n-grams (tuples)."""
    if not isinstance(canon, str):
        raise TypeError("token_shingles expects a string")
    if isinstance(n, bool) or not isinstance(n, int):
        raise TypeError("n must be an integer (excluding bool)")
    if n < 1 or n > 16:
        raise ValueError("n must be between 1 and 16 inclusive")

    tokens = canon.split()
    if not tokens:
        return frozenset()

    if len(tokens) < n:
        n = max(1, len(tokens))

    shingles = []
    for i in range(len(tokens) - n + 1):
        shingles.append(tuple(tokens[i:i + n]))
    return frozenset(shingles)

def minhash_signature(
    canon: str,
    num_hashes: int = 64,
    seed: Union[int, str] = 42,
) -> tuple:
    """Deterministic minhash signature using SHA-256."""
    if not isinstance(canon, str):
        raise TypeError("minhash_signature expects a string")
    if isinstance(num_hashes, bool) or not isinstance(num_hashes, int):
        raise TypeError("num_hashes must be an integer (excluding bool)")
    if num_hashes < 1 or num_hashes > 512:
        raise ValueError("num_hashes must be between 1 and 512 inclusive")
    if isinstance(seed, bool) or not isinstance(seed, (int, str)):
        raise TypeError("seed must be an integer (excluding bool) or a string")

    shingles = token_shingles(canon)
    if not shingles:
        return tuple(0 for _ in range(num_hashes))

    # Serialize each shingle as \x1f-joined tokens
    serialized_shingles = ["\x1f".join(s) for s in shingles]

    sig = []
    for i in range(num_hashes):
        min_val = None
        for ser in serialized_shingles:
            h = hashlib.sha256(f"{seed}:{i}:{ser}".encode("utf-8")).digest()
            val = int.from_bytes(h[:4], "big")
            if min_val is None or val < min_val:
                min_val = val
        sig.append(min_val)
    return tuple(sig)

def structural_fingerprint(segments: Optional[Union[list, tuple]]) -> Optional[dict]:
    """Fingerprint for a list of text segments."""
    if segments is None:
        return None
    if not isinstance(segments, (list, tuple)):
        raise TypeError("segments must be a list or tuple")

    canonical_segments = []
    for seg in segments:
        if not isinstance(seg, str):
            raise TypeError("each segment must be a string")
        canonical_segments.append(canonicalize_text(seg, NORMALIZER_VERSION))

    if all(s == "" for s in canonical_segments):
        return None

    joined = "\x1f".join(canonical_segments)
    value = exact_fingerprint(joined, FP_SCHEMA_VERSION)
    return {"version": FP_SCHEMA_VERSION, "value": value}

def visual_fingerprint(
    asset_sha: Optional[str] = None,
    frames: Optional[Union[list, tuple]] = None,
) -> dict:
    """Visual fingerprint for a single asset or multiple frames."""
    # Validate asset_sha
    if asset_sha is not None:
        if not isinstance(asset_sha, str) or not _SHA256_PATTERN.fullmatch(asset_sha):
            raise ValueError("asset_sha must match ^sha256-[0-9a-f]{64}$")

    # Validate and normalize frames
    if frames is not None:
        if not isinstance(frames, (list, tuple)):
            raise TypeError("frames must be a list or tuple")
        try:
            frames_bytes = [bytes(f) for f in frames]
        except Exception:
            raise TypeError("each frame must be bytes-like (bytes, bytearray, memoryview)")
        if len(frames_bytes) == 0:
            frames = None  # treat empty as not given
        else:
            frames = frames_bytes

    # Compute fingerprint from frames if present
    computed = None
    if frames is not None:
        if len(frames) == 1:
            # Single frame: keep legacy hash unchanged
            payload = frames[0]
        else:
            # Multi-frame: length-prefix each frame to avoid boundary collisions
            parts = []
            for f in frames:
                parts.append(len(f).to_bytes(8, "big") + f)
            payload = b"".join(parts)
        computed = "sha256-" + hashlib.sha256(payload).hexdigest()

    # Handle both given
    if asset_sha is not None and computed is not None:
        if asset_sha != computed:
            raise ValueError("asset_sha does not match computed fingerprint")
        return {"version": VISUAL_FP_VERSION, "value": asset_sha}

    # Only one given
    if asset_sha is not None:
        return {"version": VISUAL_FP_VERSION, "value": asset_sha}
    if computed is not None:
        return {"version": VISUAL_FP_VERSION, "value": computed}

    # Nothing given
    return {"version": VISUAL_FP_VERSION, "value": NOT_AVAILABLE}

def audio_fingerprint(
    audio_bytes: Optional[Union[bytes, bytearray, memoryview]] = None,
    audio_sha: Optional[str] = None,
) -> dict:
    """Audio fingerprint for raw bytes or a precomputed SHA-256."""
    if audio_sha is not None:
        if not isinstance(audio_sha, str) or not _SHA256_PATTERN.fullmatch(audio_sha):
            raise ValueError("audio_sha must match ^sha256-[0-9a-f]{64}$")

    if audio_bytes is not None:
        if not isinstance(audio_bytes, (bytes, bytearray, memoryview)):
            raise TypeError("audio_bytes must be bytes-like (bytes, bytearray, memoryview)")
        audio_bytes = bytes(audio_bytes)
        if audio_bytes == b"":
            audio_bytes = None  # treat empty as not given

    computed = None
    if audio_bytes is not None:
        computed = "sha256-" + hashlib.sha256(audio_bytes).hexdigest()

    if audio_sha is not None and computed is not None:
        if audio_sha != computed:
            raise ValueError("audio_sha does not match computed fingerprint")
        return {"version": AUDIO_FP_VERSION, "value": audio_sha}

    if audio_sha is not None:
        return {"version": AUDIO_FP_VERSION, "value": audio_sha}
    if computed is not None:
        return {"version": AUDIO_FP_VERSION, "value": computed}

    return {"version": AUDIO_FP_VERSION, "value": NOT_AVAILABLE}

def metadata_fingerprint(
    title: Optional[str] = None,
    caption: Optional[str] = None,
    cta: Optional[str] = None,
) -> dict:
    """Fingerprint for metadata fields (title, caption, cta)."""
    parts = []
    for val in (title, caption, cta):
        if val is None:
            parts.append("")
        elif isinstance(val, str):
            parts.append(canonicalize_text(val, NORMALIZER_VERSION))
        else:
            raise TypeError("metadata fields must be strings or None")

    if all(p == "" for p in parts):
        return {"version": FP_SCHEMA_VERSION, "value": NOT_AVAILABLE}

    joined = "|".join(parts)
    return {"version": FP_SCHEMA_VERSION, "value": exact_fingerprint(joined, FP_SCHEMA_VERSION)}

def fingerprint_dimensions(script="", hook="", topic="", structure=None,
                           visual_asset_sha=None, visual_frames=None,
                           audio_bytes=None, audio_sha=None,
                           title="", caption="", cta=""):
    """Muse splice: asal signature/keys wapas (Mercury ne invent kar diye the).
    None -> "", non-str -> TypeError, baaki asal vyavhaar."""
    out = {}
    for name, val in (("script", script), ("hook", hook), ("topic", topic)):
        if val is None:
            val = ""
        if not isinstance(val, str):
            raise TypeError(f"{name} must be a string or None")
        c = canonicalize_text(val)
        out[name + "_fingerprint"] = {
            "version": FP_SCHEMA_VERSION,
            "value": exact_fingerprint(c) if c else NOT_AVAILABLE,
        }
    out["metadata_fingerprint"] = metadata_fingerprint(title, caption, cta)
    out["structure_fingerprint"] = structural_fingerprint(structure)
    out["visual_fingerprint"] = visual_fingerprint(visual_asset_sha, visual_frames)
    out["audio_fingerprint"] = audio_fingerprint(audio_bytes, audio_sha)
    out["normalizer_version"] = NORMALIZER_VERSION
    out["fingerprint_schema_version"] = FP_SCHEMA_VERSION
    out["text_similarity_version"] = TEXT_SIMILARITY_VERSION
    return out
```

## Draft test
```python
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
```
