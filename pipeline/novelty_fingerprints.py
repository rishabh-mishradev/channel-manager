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
