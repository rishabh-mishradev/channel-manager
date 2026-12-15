"""Canonical fingerprints for novelty checks.

Versioned deterministic extraction. Stdlib only. No network / no secrets.

Fingerprint versions (this bulk):
- normalizer_version = "norm-v1"
- fingerprint_schema_version = "fp-v1"
- text_similarity_version = "sim-v1"
- visual_fingerprint_version = "fp-v1" (asset hash only when image data available)
- audio_fingerprint_version = "fp-v1"
- legacy 16-hex = "fp-legacy-v0" (computed for old entries)
"""
import hashlib
import re
import unicodedata

NORMALIZER_VERSION = "norm-v1"
FP_SCHEMA_VERSION = "fp-v1"
TEXT_SIMILARITY_VERSION = "sim-v1"
VISUAL_FP_VERSION = "fp-v1"
AUDIO_FP_VERSION = "fp-v1"
LEGACY_FP_VERSION = "fp-legacy-v0"

NOT_AVAILABLE = "NOT_AVAILABLE"

_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\ufeff]")
_WS_RE = re.compile(r"\s+")
_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_SHA256_RE = re.compile(r"^sha256-[0-9a-f]{64}$")


def _is_keep_char(ch):
    """Keep Unicode letters/marks/numbers plus space/hyphen/apostrophe."""
    if ch in (" ", "-", "'"):
        return True
    return unicodedata.category(ch).startswith(("L", "M", "N"))


def canonicalize_text(text, version=NORMALIZER_VERSION):
    """Versioned canonical text. Hindi-safe: combining marks preserved."""
    if version != NORMALIZER_VERSION:
        raise ValueError(f"unsupported normalizer version: {version}")
    if not isinstance(text, str):
        return ""
    t = unicodedata.normalize("NFKC", text)
    t = _ZERO_WIDTH_RE.sub(" ", t)
    t = t.translate(_DEVANAGARI_DIGITS)
    t = t.casefold()
    t = "".join(ch for ch in t if _is_keep_char(ch))
    t = _WS_RE.sub(" ", t)
    return t.strip()


def _stable_hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def exact_fingerprint(canon_text, version=FP_SCHEMA_VERSION):
    if version != FP_SCHEMA_VERSION:
        raise ValueError(f"unsupported fingerprint schema version: {version}")
    return _stable_hash(canon_text)


def legacy_exact_fingerprint(canon_text):
    """16-hex legacy signature (backward compatible with old gate)."""
    return _stable_hash(canon_text)[:16]


def token_shingles(canon_text, n=3):
    tokens = [t for t in canon_text.split() if t]
    if len(tokens) < n:
        n = max(1, len(tokens))
    if n == 0:
        return frozenset()
    return frozenset(
        tuple(tokens[i:i + n]) for i in range(len(tokens) - n + 1)
    )


def minhash_signature(canon_text, num_hashes=64, seed=42):
    """Deterministic MinHash-style signature (SHA-256 based)."""
    shingles = token_shingles(canon_text, n=3)
    if not shingles:
        return tuple([0] * num_hashes)
    sig = []
    for i in range(num_hashes):
        best = None
        for sh in shingles:
            serialized = "\x1f".join(sh)
            h = hashlib.sha256(
                f"{seed}:{i}:".encode("utf-8") + serialized.encode("utf-8")
            ).digest()
            val = int.from_bytes(h[:4], "big")
            if best is None or val < best:
                best = val
        sig.append(best)
    return tuple(sig)


def structural_fingerprint(ordered_segments):
    """Structural fingerprint from ordered narrative/scene pattern."""
    if ordered_segments in (None, []):
        return None
    if not isinstance(ordered_segments, (list, tuple)):
        raise TypeError("ordered_segments must be list/tuple")
    parts = [canonicalize_text(seg) for seg in ordered_segments]
    return {"version": FP_SCHEMA_VERSION,
            "value": exact_fingerprint("\x1f".join(parts))}


def visual_fingerprint(asset_sha=None, frames=None):
    """Visual hash. sha256- + 64 lowercase hex required; empty => NOT_AVAILABLE."""
    if asset_sha is not None:
        if not _SHA256_RE.match(asset_sha if isinstance(asset_sha, str) else ""):
            raise ValueError("asset_sha must be 'sha256-' + 64 lowercase hex")
        return {"version": VISUAL_FP_VERSION, "value": asset_sha}
    if frames is not None:
        if not isinstance(frames, (list, tuple)):
            raise TypeError("frames must be list/tuple of bytes")
        payload = b""
        for f in frames:
            if not isinstance(f, bytes):
                raise TypeError("each frame must be bytes")
            payload += f
        if not payload:
            return {"version": VISUAL_FP_VERSION, "value": NOT_AVAILABLE}
        return {"version": VISUAL_FP_VERSION,
                "value": "sha256-" + hashlib.sha256(payload).hexdigest()}
    return {"version": VISUAL_FP_VERSION, "value": NOT_AVAILABLE}


def audio_fingerprint(audio_bytes=None, audio_sha=None):
    """Audio hash. sha256- + 64 lowercase hex required; empty bytes => NOT_AVAILABLE."""
    if audio_sha is not None:
        if not _SHA256_RE.match(audio_sha if isinstance(audio_sha, str) else ""):
            raise ValueError("audio_sha must be 'sha256-' + 64 lowercase hex")
        return {"version": AUDIO_FP_VERSION, "value": audio_sha}
    if audio_bytes is not None:
        if not isinstance(audio_bytes, bytes):
            raise TypeError("audio_bytes must be bytes or None")
        if not audio_bytes:
            return {"version": AUDIO_FP_VERSION, "value": NOT_AVAILABLE}
        return {"version": AUDIO_FP_VERSION,
                "value": "sha256-" + hashlib.sha256(audio_bytes).hexdigest()}
    return {"version": AUDIO_FP_VERSION, "value": NOT_AVAILABLE}


def metadata_fingerprint(title="", caption="", cta=""):
    parts = [canonicalize_text(x) for x in (title, caption, cta)]
    if not any(parts):
        return {"version": FP_SCHEMA_VERSION, "value": NOT_AVAILABLE}
    return {"version": FP_SCHEMA_VERSION,
            "value": exact_fingerprint("|".join(parts))}


def fingerprint_dimensions(script="", hook="", topic="", structure=None,
                           visual_asset_sha=None, visual_frames=None,
                           audio_bytes=None, audio_sha=None,
                           title="", caption="", cta=""):
    """Produce dimension fingerprints. Empty core/metadata => NOT_AVAILABLE."""
    out = {}
    for name, val in (("script", script), ("hook", hook), ("topic", topic)):
        c = canonicalize_text(val)
        if c:
            out[name + "_fingerprint"] = {
                "version": FP_SCHEMA_VERSION, "value": exact_fingerprint(c),
            }
        else:
            out[name + "_fingerprint"] = {
                "version": FP_SCHEMA_VERSION, "value": NOT_AVAILABLE,
            }
    out["metadata_fingerprint"] = metadata_fingerprint(title, caption, cta)
    out["structure_fingerprint"] = structural_fingerprint(structure)
    out["visual_fingerprint"] = visual_fingerprint(visual_asset_sha, visual_frames)
    out["audio_fingerprint"] = audio_fingerprint(audio_bytes, audio_sha)
    out["normalizer_version"] = NORMALIZER_VERSION
    out["fingerprint_schema_version"] = FP_SCHEMA_VERSION
    out["text_similarity_version"] = TEXT_SIMILARITY_VERSION
    return out

