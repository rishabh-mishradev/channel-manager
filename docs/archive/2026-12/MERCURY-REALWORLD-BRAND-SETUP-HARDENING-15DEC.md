# Mercury draft — RealWorld brand setup hardening (15 Dec 2026)

Status: DRAFT ONLY. Asal `pipeline/realworld_brand_setup.py` apply nahi kiya gaya.
Unapplied draft count iske baad: 6 (5 pehle + ye). 10/repeat limit abhi nahi.

## Gap (probe se sabit, repeat nahi)
`pipeline/realworld_brand_setup.py` WP6 mein bana tha; uske baad dedicated semantic hardening draft nahi tha.
- 24-byte nakli PNG (signature + JUNKJUNK + expected dims, bina IHDR/IDAT/IEND/CRC) `read_png_dimensions` accept karta tha; nakli assets se pack OK ho sakta tha.
- `validate_pack` OK deta tha jab `publishing_permission=True`, bio 500 chars + secret-like text, `link_status=VERIFIED`, `owner_approval_required='false'`, handle/display name galat the. Circular-crop/safe-area False hote hue bhi OK tha.
- Malformed pack/entry/asset/highlights par AttributeError crash.
- `find_asset` asset_root ke andar symlink se bahar ki file le leta tha.
- Bio fallback "Official ... account" invent karta tha; CHANNELS mein purane/invented pillars, frequency aur rights daave the.
- `write_outputs` bina validate kiye overwrite/partial/symlink raste se likh sakta tha; markdown injection/secret leak ka khatra tha.

## Mercury rounds
Low reasoning, max 65536, ek-ek call.
- R1: 29,067 token. Overlay OOM-killed: fixture tEXt IEND ke baad, huge-dims fixture allocation, unbounded decompression; 3 FAIL + 2 ERROR pehle dikhe.
- R2: 67,423 token. Overlay 77 tests: 71 pass, 4 FAIL, 2 ERROR.
- R3: 70,689 token. Overlay 77 tests: 76 pass, 1 FAIL (secret redaction markdown escape ke baad miss).
- R4: 64,935 token. Kul 232,114 token.

## Overlay jaanch (asal code untouched)
- Naya hardening test: 78/78 PASS, ResourceWarning ko error bana kar bhi pass.
- Probe dobara: 24-byte nakli PNG rejected; combined mutated pack BLOCKED with 42 bounded errors; malformed shapes BLOCKED bina crash; asal `docs/profile-drafts` assets OK, visual checks NOT_VERIFIED.
- Apply lane ko existing fixture valid CRC + IDAT/IEND wala karna hoga aur named-highlight fixture mein teeno channel ke bio dene honge; gate dheela nahi karna.
- Behaviour owner ko batana hai: bio limit conservative 150, interlaced PNG brand asset ke liye rejected, invented bio fallback band, frequency/rights/CTA NOT_VERIFIED, visual crop/safe-area owner check ab bhi zaroori, BLOCKED pack ke outputs nahi likhe jayenge.
- NOT VERIFIED: live Instagram/YouTube handle/link/category/platform specs, circular-crop/safe-area visual quality, Windows junction/hardlink vyavhaar, asal account apply. Kuch post/push/deploy/network nahi; posting taale band, owner final OK zaroori.

---

```python
"""
realworld_brand_setup.py

WP-6 (hardened): Banner/profile/Instagram setup pack (Sec 9).
LOCAL ONLY: no account edit/upload/bio change/login.

Security & correctness hardening (15-Dec):
- Strict PNG validation: signature, IHDR (length/CRC/sane fields), chunk
  bounds, IDAT presence, IEND final, no trailing junk, bounded streaming
  zlib decompression with scanline size check.
- Brand asset sane limits: real max 2560x1440; allowed headroom up to
  4096x4096 (16.7M pixels). Interlaced PNGs rejected for brand assets.
- validate_pack never crashes on malformed input; returns BLOCKED with
  bounded, secret-free errors. Strict bool checks, exact channel set,
  exact handle/display name per CHANNELS, owner_approval_required True
  only, publishing_permission False only, handle/link status
  NOT_VERIFIED only, bio constraints (nonempty, bounded at 150 chars, no
  control/bidi/secret-like/duplicate), sha256 64-hex, dimensions exact
  ints, duplicate sha/path blocked.
- validate_pack collects independent errors across meta/shape/channels
  even when meta or shape has errors (bounded, secret-free). Malformed
  shapes are still BLOCKED, never crash.
- CHANNELS claims neutralized: only owner-known pillars; frequency/rights/
  CTA marked NOT_VERIFIED or proposal. Stale invented values are BLOCKED
  by validate_pack.
- File discovery/read: regular files only, no symlink escape (lstat +
  realpath containment, O_NOFOLLOW where available), bounded reads for
  PROFILE-DRAFTS.md and PNG/manifest. No glob injection. Deterministic
  ordering.
- render_setup_checklist_md: malformed pack -> ValueError; escapes
  markdown/HTML/newlines contextually; redacts secret-like text BEFORE
  markdown escaping using a placeholder that survives escaping, then
  restores visible [REDACTED]; no fake headings/links.
- write_outputs: validates first, refuses BLOCKED pack, atomic writes
  (temp + os.replace), no symlink overwrite, destination reflects
  output_dir, bounded content, secret-free.
"""

import binascii
import glob
import hashlib
import json
import os
import re
import stat
import tempfile
import zlib
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

# ----------------------------------------------------------------------
# Constants
# ----------------------------------------------------------------------

# Expected dimensions (width, height) for each asset type
EXPECTED_DIMENSIONS = {
    "profile": (1080, 1080),
    "banner": (2560, 1440),
    "poster": (1080, 1350),
    # pack key for the poster asset (validate_pack looks up by pack key)
    "instagram_preview": (1080, 1350),
    "highlight": (1080, 1080),
}

# Channel definitions. Claims are neutralized: only owner-known pillars are
# listed; frequency/rights/CTA are NOT_VERIFIED or proposal text. No invented
# clients, results, permissions, or cadences.
CHANNELS = {
    "snapbakchod": {
        "display_name": "SnapBakchod",
        "handle": "@snapbakchod",
        "category": "Entertainment",
        "cta": "NOT_VERIFIED",
        "content_pillars": ["Comedy", "Shayari", "Songs", "Student life"],
        "posting_frequency_proposal": (
            "NOT_VERIFIED (weekly cadence: 20 shorts + 1 song)"),
        "rights_notes": "NOT_VERIFIED — owner must confirm rights/permissions.",
        "brand_colors": ["#FF8C00", "#FFA500", "#4B0082"],
        "fonts": ["Montserrat", "Poppins"],
    },
    "ramtechlabs": {
        "display_name": "RamTech",
        "handle": "@ramtechlabs",
        "category": "Technology / Business Software",
        "cta": "NOT_VERIFIED",
        "content_pillars": ["Website demos", "App demos", "Business software demos"],
        "posting_frequency_proposal": (
            "NOT_VERIFIED (weekly cadence: 20 shorts + 1 song)"),
        "rights_notes": "NOT_VERIFIED — no client results claimed; owner must confirm.",
        "brand_colors": ["#0b1020", "#35d0ba", "#FFFFFF"],
        "fonts": ["Roboto", "Lato"],
    },
    "framewala": {
        "display_name": "FrameWala",
        "handle": "@framewala.editing",
        "category": "Video Editing",
        "cta": "NOT_VERIFIED",
        "content_pillars": ["Editing", "Before/After"],
        "posting_frequency_proposal": (
            "NOT_VERIFIED (weekly cadence: 20 shorts + 1 song)"),
        "rights_notes": "NOT_VERIFIED — owner must confirm rights.",
        "brand_colors": ["#2d2d2d", "#ff69b4", "#FFFFFF"],
        "fonts": ["Inter", "Playfair Display"],
    },
}

# Prefixes for asset files per channel
ASSET_PREFIX = {
    "snapbakchod": "snapbakchod",
    "ramtechlabs": "ramtechlabs",
    "framewala": "framewala",
}

# PNG validation limits
MAX_PNG_FILE_SIZE = 20 * 1024 * 1024  # 20 MB cap (lowered from 50 MB)
MAX_CHUNK_SIZE = 64 * 1024 * 1024  # 64 MB per-chunk cap (safety)
MAX_IDAT_TOTAL = 20 * 1024 * 1024  # total IDAT data cap (matches file cap)

# Brand asset sane limits. Real max is 2560x1440; we allow headroom up to
# 4096x4096 (16.7M pixels). Interlaced PNGs are rejected.
MAX_ASSET_WIDTH = 4096
MAX_ASSET_HEIGHT = 4096
MAX_ASSET_PIXELS = MAX_ASSET_WIDTH * MAX_ASSET_HEIGHT  # 16,777,216
# Worst-case decompressed size for RGBA16 at max dims (8 bytes/pixel + filter)
MAX_DECOMPRESSED_BYTES = (MAX_ASSET_WIDTH * 8 + 1) * MAX_ASSET_HEIGHT

# Instagram bio length: conservative 150 chars (real bios are 82–86 chars).
# No verified official limit is assumed.
MAX_BIO_LENGTH = 150
MAX_MD_FILE_SIZE = 2 * 1024 * 1024  # 2 MB cap for PROFILE-DRAFTS.md
MAX_MANIFEST_SIZE = 10 * 1024 * 1024  # 10 MB cap for manifest read-back

# Secret-like patterns (redaction / rejection). Broadened carefully to catch
# GitHub/OpenAI/Google/Telegram/JWT/URL-userinfo/bearer/password-with-spaces
# without flagging normal bios like "DM DEMO".
SECRET_PATTERNS = [
    # Explicit key=value / key: value forms (value may contain spaces)
    re.compile(
        r"(?i)\b(api[_-]?key|secret|token|password|passwd|auth|bearer)\b"
        r"\s*[:=]\s*.+"
    ),
    # GitHub tokens
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36}\b"),
    # OpenAI-style sk- tokens
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
    # Google API keys
    re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    # Telegram bot tokens
    re.compile(r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b"),
    # JWT
    re.compile(
        r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\."
        r"[A-Za-z0-9_-]{10,}\b"
    ),
    # URL userinfo (scheme://user:pass@)
    re.compile(r"\b[a-zA-Z][a-zA-Z0-9+.-]*://[^/\s:@]+:[^/\s@]+@"),
    # Bearer token without colon (20+ chars)
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{20,}\b"),
    # AWS access key
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    # Private key blocks
    re.compile(r"-----BEGIN [A-Z ]+PRIVATE KEY-----"),
]

# Control characters to reject in bios (except \n for multiline)
CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
# Bidirectional override / isolate characters
BIDI_CHARS_RE = re.compile(r"[\u202a-\u202e\u2066-\u2069\u200e\u200f]")

# Placeholder used for secret redaction before markdown escaping. Contains
# only uppercase letters and digits, so it survives _escape_markdown
# unchanged (no & < > ` * _ [ ] ( ) # or control chars).
_SECRET_REDACTION_PLACEHOLDER = "REDACTEDPLACEHOLDER7F3A9C2B4E8D1A0"

# ----------------------------------------------------------------------
# Utility functions
# ----------------------------------------------------------------------

def _is_regular_file(path: str) -> bool:
    """Return True if path is a regular file (not symlink, not dir)."""
    try:
        st = os.lstat(path)
    except (OSError, ValueError):
        return False
    return stat.S_ISREG(st.st_mode)


def _is_regular_dir(path: str) -> bool:
    """Return True if path is a directory (not symlink)."""
    try:
        st = os.lstat(path)
    except (OSError, ValueError):
        return False
    return stat.S_ISDIR(st.st_mode)


def _safe_join(root: str, *parts: str) -> Optional[str]:
    """Join parts under root, ensuring result stays within root.

    Uses os.path.commonpath to handle the root '/' prefix edge case and
    case-insensitive Windows paths correctly.
    """
    root_real = os.path.realpath(root)
    candidate = os.path.join(root, *parts)
    candidate_real = os.path.realpath(candidate)
    try:
        common = os.path.commonpath([root_real, candidate_real])
    except ValueError:
        return None
    if common != root_real:
        return None
    return candidate


@contextmanager
def _open_no_follow(path: str, mode: str = "rb"):
    """Open a regular file with O_NOFOLLOW where available.

    Raises ValueError if path is not a regular file or cannot be opened.
    Closes the file object on exit (no ResourceWarning).
    """
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    fd = None
    f = None
    try:
        fd = os.open(path, flags)
    except OSError as e:
        raise ValueError(f"cannot open {path}: {e}") from e
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise ValueError(f"not a regular file: {path}")
        f = os.fdopen(fd, mode)
        fd = None  # ownership transferred to f
        yield f
    finally:
        if f is not None:
            f.close()
        elif fd is not None:
            os.close(fd)


def _read_bounded(path: str, max_bytes: int) -> bytes:
    """Read a regular file with a size cap using O_NOFOLLOW.

    Raises ValueError if too large, not a regular file, or unreadable.
    """
    with _open_no_follow(path, "rb") as f:
        st = os.fstat(f.fileno())
        if st.st_size > max_bytes:
            raise ValueError(f"file too large ({st.st_size} > {max_bytes}): {path}")
        data = b""
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            data += chunk
            if len(data) > max_bytes:
                raise ValueError(f"file exceeded read cap: {path}")
        return data


def _is_secret_like(text: str) -> bool:
    """Return True if text looks like it contains a secret."""
    return any(p.search(text) for p in SECRET_PATTERNS)


def _redact_secrets(text: str) -> str:
    """Replace secret-like substrings with a placeholder that survives escaping.

    The placeholder is restored to visible [REDACTED] AFTER markdown escaping
    in render_setup_checklist_md, so underscores/hyphens inside secret keys
    (e.g. api_key, api-key) are not mangled by escaping before redaction.
    """
    for p in SECRET_PATTERNS:
        text = p.sub(_SECRET_REDACTION_PLACEHOLDER, text)
    return text


def _escape_markdown(text: str) -> str:
    """Escape markdown/HTML contextually.

    Escapes HTML, backticks, asterisks, underscores, brackets, parentheses,
    and leading '#' (fake headings). Does NOT mangle dots/hyphens/plus/etc.
    in normal checklist text. Control chars become U+FFFD. Newlines become
    <br>.
    """
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    text = text.replace("`", "\\`")
    text = text.replace("*", "\\*")
    text = text.replace("_", "\\_")
    text = text.replace("[", "\\[").replace("]", "\\]")
    text = text.replace("(", "\\(").replace(")", "\\)")
    # Prevent fake headings: escape leading '#' on each line
    lines = []
    for line in text.split("\n"):
        if line.startswith("#"):
            line = "\\#" + line[1:]
        lines.append(line)
    text = "\n".join(lines)
    text = CONTROL_CHARS_RE.sub("\ufffd", text)
    text = text.replace("\n", "<br>")
    return text


def _validate_png_chunk_crc(chunk_type: bytes, data: bytes, crc_bytes: bytes) -> bool:
    """Validate CRC32 for a PNG chunk."""
    expected = binascii.crc32(chunk_type + data) & 0xFFFFFFFF
    actual = int.from_bytes(crc_bytes, "big")
    return expected == actual


def _verify_idat_stream(idat_parts: List[bytes], expected_size: int) -> None:
    """Stream-decompress IDAT parts with bounded output.

    Raises ValueError on zlib errors, incomplete stream, trailing data, or
    output size mismatch. Memory is bounded by chunk size (64 KiB).
    """
    decompressor = zlib.decompressobj()
    total_out = 0
    buf = b""
    for part in idat_parts:
        buf += part
        while buf:
            try:
                out = decompressor.decompress(buf, 65536)
            except zlib.error as e:
                raise ValueError(f"IDAT zlib error: {e}") from e
            total_out += len(out)
            if total_out > expected_size + 1:
                raise ValueError(
                    f"IDAT decompressed size {total_out} exceeds expected {expected_size}")
            buf = decompressor.unconsumed_tail
            if not buf:
                break
    if not decompressor.eof:
        raise ValueError("IDAT zlib stream not complete")
    if decompressor.unused_data:
        raise ValueError("Trailing data after zlib stream in IDAT")
    if total_out != expected_size:
        raise ValueError(
            f"Decompressed size {total_out} != expected {expected_size}")


def read_png_dimensions(path: str) -> Tuple[int, int]:
    """
    Read width and height from a PNG file with strict validation.

    Validates:
    - PNG signature
    - First chunk is IHDR with length 13 and valid CRC
    - Sane positive dimensions within brand-asset caps (4096x4096)
    - Valid bit depth / color type / compression / filter / interlace
    - All chunk lengths within file bounds
    - At least one IDAT chunk present
    - IEND is the final chunk, no trailing junk
    - All chunk CRCs
    - Bounded streaming zlib decompression of IDAT with scanline size check
    - Interlaced PNGs rejected for brand assets (clear reason)

    Raises ValueError on any validation failure.
    """
    data = _read_bounded(path, MAX_PNG_FILE_SIZE)

    # Signature
    if len(data) < 8 or data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"Not a valid PNG file: {path}")

    # Parse chunks
    offset = 8
    saw_ihdr = False
    saw_idat = False
    saw_iend = False
    total_idat = 0
    ihdr_data = None
    chunk_count = 0

    while offset < len(data):
        if offset + 8 > len(data):
            raise ValueError(f"Truncated chunk header at offset {offset}: {path}")
        length = int.from_bytes(data[offset:offset + 4], "big")
        chunk_type = data[offset + 4:offset + 8]
        if length > MAX_CHUNK_SIZE:
            raise ValueError(f"Chunk too large ({length} bytes): {path}")
        if offset + 12 + length > len(data):
            raise ValueError(f"Chunk {chunk_type!r} exceeds file bounds: {path}")
        chunk_data = data[offset + 8:offset + 8 + length]
        crc_bytes = data[offset + 8 + length:offset + 12 + length]

        # Validate CRC for all chunks
        if not _validate_png_chunk_crc(chunk_type, chunk_data, crc_bytes):
            raise ValueError(f"CRC mismatch for chunk {chunk_type!r}: {path}")

        if chunk_type == b"IHDR":
            if saw_ihdr:
                raise ValueError(f"Duplicate IHDR chunk: {path}")
            if length != 13:
                raise ValueError(f"IHDR length must be 13, got {length}: {path}")
            ihdr_data = chunk_data
            saw_ihdr = True
            width = int.from_bytes(chunk_data[0:4], "big")
            height = int.from_bytes(chunk_data[4:8], "big")
            bit_depth = chunk_data[8]
            color_type = chunk_data[9]
            compression = chunk_data[10]
            filter_method = chunk_data[11]
            interlace = chunk_data[12]
            if width == 0 or height == 0:
                raise ValueError(f"Zero dimensions not allowed: {path}")
            if width > MAX_ASSET_WIDTH or height > MAX_ASSET_HEIGHT:
                raise ValueError(
                    f"Dimensions {width}x{height} exceed brand-asset cap "
                    f"{MAX_ASSET_WIDTH}x{MAX_ASSET_HEIGHT}: {path}")
            if width * height > MAX_ASSET_PIXELS:
                raise ValueError(
                    f"Pixel count {width * height} exceeds cap "
                    f"{MAX_ASSET_PIXELS}: {path}")
            if bit_depth not in (1, 2, 4, 8, 16):
                raise ValueError(f"Invalid bit depth {bit_depth}: {path}")
            valid_color_types = {
                0: (1, 2, 4, 8, 16),
                2: (8, 16),
                3: (1, 2, 4, 8),
                4: (8, 16),
                6: (8, 16),
            }
            if color_type not in valid_color_types:
                raise ValueError(f"Invalid color type {color_type}: {path}")
            if bit_depth not in valid_color_types[color_type]:
                raise ValueError(
                    f"Invalid bit depth {bit_depth} for color type {color_type}: {path}")
            if compression != 0:
                raise ValueError(f"Invalid compression method {compression}: {path}")
            if filter_method != 0:
                raise ValueError(f"Invalid filter method {filter_method}: {path}")
            if interlace not in (0, 1):
                raise ValueError(f"Invalid interlace method {interlace}: {path}")
            if interlace != 0:
                raise ValueError(
                    f"Interlaced PNG not supported for brand assets: {path}")
        elif chunk_type == b"IDAT":
            if not saw_ihdr:
                raise ValueError(f"IDAT before IHDR: {path}")
            if saw_iend:
                raise ValueError(f"IDAT after IEND: {path}")
            saw_idat = True
            total_idat += length
            if total_idat > MAX_IDAT_TOTAL:
                raise ValueError(f"Total IDAT data exceeds cap: {path}")
        elif chunk_type == b"IEND":
            if length != 0:
                raise ValueError(f"IEND length must be 0, got {length}: {path}")
            if saw_iend:
                raise ValueError(f"Duplicate IEND chunk: {path}")
            saw_iend = True
            # IEND must be the final chunk
            if offset + 12 < len(data):
                raise ValueError(f"Trailing data after IEND: {path}")
            break

        offset += 12 + length
        chunk_count += 1
        if chunk_count > 100000:
            raise ValueError(f"Too many chunks: {path}")

    if not saw_ihdr:
        raise ValueError(f"Missing IHDR chunk: {path}")
    if not saw_idat:
        raise ValueError(f"Missing IDAT chunk: {path}")
    if not saw_iend:
        raise ValueError(f"Missing IEND chunk: {path}")

    # Compute expected scanline size
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[color_type]
    bits_per_pixel = bit_depth * channels
    bytes_per_row = (width * bits_per_pixel + 7) // 8
    expected_size = (bytes_per_row + 1) * height

    if expected_size > MAX_DECOMPRESSED_BYTES:
        raise ValueError(
            f"Expected decompressed size {expected_size} exceeds cap "
            f"{MAX_DECOMPRESSED_BYTES}: {path}")

    # Collect IDAT parts (bounds already validated)
    offset = 8
    idat_parts = []
    while offset < len(data):
        length = int.from_bytes(data[offset:offset + 4], "big")
        chunk_type = data[offset + 4:offset + 8]
        if chunk_type == b"IDAT":
            idat_parts.append(data[offset + 8:offset + 8 + length])
        offset += 12 + length
        if chunk_type == b"IEND":
            break

    # Bounded streaming decompression
    try:
        _verify_idat_stream(idat_parts, expected_size)
    except ValueError:
        raise

    return width, height


def sha256_file(path: str) -> str:
    """Return SHA-256 hex digest of file content (regular files only)."""
    h = hashlib.sha256()
    with _open_no_follow(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def find_asset(asset_root: str, channel_key: str, asset_type: str) -> Optional[str]:
    """
    Locate an asset file for a channel.

    Expected naming: {prefix}-{asset_type}.png
    For poster, we also accept 'poster-1080x1350.png'.

    Security: only regular files are returned; symlinks are rejected.
    Returns full path or None if not found.
    """
    if not _is_regular_dir(asset_root):
        return None
    prefix = ASSET_PREFIX.get(channel_key)
    if prefix is None:
        return None
    candidates = [
        _safe_join(asset_root, f"{prefix}-{asset_type}.png"),
        _safe_join(asset_root, f"{prefix}-{asset_type}-1080x1350.png"),
        _safe_join(asset_root, f"{prefix}-{asset_type}-2560x1440.png"),
    ]
    for cand in candidates:
        if cand is not None and _is_regular_file(cand):
            return cand
    # Fallback: any dimension-suffixed variant, deterministic order.
    pattern = os.path.join(asset_root, f"{prefix}-{asset_type}-*.png")
    for cand in sorted(glob.glob(pattern)):
        safe = _safe_join(asset_root, os.path.basename(cand))
        if safe is not None and _is_regular_file(safe):
            return safe
    return None


def find_highlights(asset_root: str, channel_key: str) -> List[str]:
    """Return highlight PNG paths for a channel.

    Real assets are named e.g. snapbakchod-highlight-comedy.png (named),
    drafts/tests may use snapbakchod-highlight-1.png (numbered); accept
    both. Missing asset_root returns [] (validate_pack then BLOCKs)
    instead of raising. Symlinks are rejected. Deterministic ordering.
    """
    if not _is_regular_dir(asset_root):
        return []
    prefix = ASSET_PREFIX.get(channel_key)
    if prefix is None:
        return []
    pattern = re.compile(rf"^{re.escape(prefix)}-highlight-(.+)\.png$")
    matches = []
    try:
        entries = os.listdir(asset_root)
    except OSError:
        return []
    for f in entries:
        if not pattern.match(f):
            continue
        full = _safe_join(asset_root, f)
        if full is not None and _is_regular_file(full):
            matches.append(full)

    def sort_key(path):
        suffix = pattern.match(os.path.basename(path)).group(1)
        if suffix.isdigit():
            return (0, int(suffix), "")
        # Case-insensitive secondary sort for named highlights
        return (1, 0, suffix.lower())

    return sorted(matches, key=sort_key)


def parse_bios(profile_drafts_md: str) -> Dict[str, List[str]]:
    """Parse PROFILE-DRAFTS.md bio options per channel.

    Handles both shapes seen in this repo:
    - real file: "## 1. SnapBakchod (@snapbakchod / ...)" heading, then
      labelled bullets ("- Bio (IG): ..." with indented continuation
      lines; "- Naam:"/"- YouTube about:"/"- Category:" are NOT bios)
    - draft/test shape: plain "- <bio text>" bullets under a heading
      containing the channel handle.
    A heading without a known handle ends the current channel section,
    so later sections (apply order, links) never leak in as bios.

    Security: bounded file read (2MB), no symlink following, control
    characters rejected, secret-like text rejected, duplicate bios
    removed, bio length capped at 150 chars (conservative). Overlong bios
    are skipped entirely — never silently truncated. Continuation lines
    are merged with the preceding bullet as one candidate; if the combined
    candidate is overlong/control/bidi/secret/duplicate-invalid, the whole
    candidate is discarded (never kept partially, never truncated).
    """
    bios: Dict[str, List[str]] = {k: [] for k in CHANNELS}
    if not _is_regular_file(profile_drafts_md):
        return bios
    try:
        content = _read_bounded(profile_drafts_md, MAX_MD_FILE_SIZE)
    except ValueError:
        return bios
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        return bios

    lines = text.splitlines()
    current = None
    capturing = False  # inside a multi-line bio candidate

    for raw in lines:
        line = raw.strip()
        if line.startswith("#"):
            current = next((k for k, info in CHANNELS.items()
                            if info["handle"] in line), None)
            capturing = False
            continue
        if current is None or not line:
            continue
        if line.startswith("-"):
            bullet = line.lstrip("- ").strip()
            m = re.match(r"Bio\s*\(IG\)\s*:\s*(.*)", bullet)
            if m:
                if m.group(1):
                    bio_text = m.group(1)
                    if _bio_valid(bio_text):
                        bios[current].append(bio_text)
                capturing = True
            elif re.match(r"(Naam|YouTube about|Category)\s*:", bullet):
                capturing = False
            elif bullet:
                if _bio_valid(bullet):
                    bios[current].append(bullet)
                capturing = True  # allow continuation for plain bullets too
        elif capturing and bios[current]:
            continuation = line
            if _bio_valid(continuation):
                combined = bios[current][-1] + " " + continuation
                if len(combined) <= MAX_BIO_LENGTH:
                    bios[current][-1] = combined
                else:
                    # Overlong combined: discard entire candidate.
                    bios[current].pop()
                    capturing = False
            else:
                # Invalid continuation: discard entire candidate.
                bios[current].pop()
                capturing = False

    # Remove duplicates (case-insensitive) while preserving order
    for k in bios:
        seen = set()
        unique = []
        for b in bios[k]:
            key = b.lower()
            if key not in seen:
                seen.add(key)
                unique.append(b)
        bios[k] = unique

    return bios


def _bio_valid(bio: str) -> bool:
    """Check bio constraints: length, control chars, bidi, secrets."""
    if not bio or not bio.strip():
        return False
    if len(bio) > MAX_BIO_LENGTH:
        return False
    if CONTROL_CHARS_RE.search(bio):
        return False
    if BIDI_CHARS_RE.search(bio):
        return False
    if _is_secret_like(bio):
        return False
    return True


def _validate_pack_shape(pack: Any) -> List[str]:
    """Validate the overall shape of a pack. Returns list of errors."""
    errors: List[str] = []
    if not isinstance(pack, dict):
        return ["pack must be a dict"]
    meta = pack.get("meta")
    if not isinstance(meta, dict):
        errors.append("meta must be a dict")
    else:
        if "publishing_permission" not in meta:
            errors.append("meta.publishing_permission missing")
        elif meta["publishing_permission"] is not False:
            errors.append("meta.publishing_permission must be False")
    channels = pack.get("channels")
    if not isinstance(channels, dict):
        errors.append("channels must be a dict")
        return errors
    # Exact channel set
    if set(channels.keys()) != set(CHANNELS.keys()):
        missing = set(CHANNELS) - set(channels)
        extra = set(channels) - set(CHANNELS)
        if missing:
            errors.append(f"missing channels: {sorted(missing)}")
        if extra:
            errors.append(f"unknown channels: {sorted(extra)}")
    return errors


def brand_setup_pack(asset_root: str) -> Dict[str, Any]:
    """
    Build the brand setup pack for all channels.

    Args:
        asset_root: path to docs/profile-drafts/ directory

    Returns:
        dict with per-channel setup information.
    """
    # Locate PROFILE-DRAFTS.md
    profile_md = os.path.join(asset_root, "PROFILE-DRAFTS.md")
    bios = parse_bios(profile_md)

    pack: Dict[str, Any] = {
        "meta": {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "source": asset_root,
            "version": "1.2",
            # Posting locks stay closed: this pack never grants permission
            # to publish/apply; owner approval is required per channel.
            "publishing_permission": False,
        },
        "channels": {},
    }

    for channel_key, info in CHANNELS.items():
        # Asset paths
        profile_path = find_asset(asset_root, channel_key, "profile")
        banner_path = find_asset(asset_root, channel_key, "youtube-banner")
        poster_path = find_asset(asset_root, channel_key, "poster")
        highlights = find_highlights(asset_root, channel_key)

        # Build asset dicts
        def asset_dict(path: Optional[str]) -> Dict[str, Any]:
            if path is None:
                return {"path": None, "exists": False, "sha256": None, "dimensions": None}
            if not _is_regular_file(path):
                return {"path": path, "exists": False, "sha256": None, "dimensions": None}
            try:
                dims = read_png_dimensions(path)
            except Exception:
                dims = None
            try:
                sha = sha256_file(path)
            except Exception:
                sha = None
            return {
                "path": path,
                "exists": True,
                "sha256": sha,
                "dimensions": dims,
            }

        profile = asset_dict(profile_path)
        banner = asset_dict(banner_path)
        poster = asset_dict(poster_path)
        highlight_list = [asset_dict(h) for h in highlights]

        # Bio options: use parsed bios only; NO invented fallback.
        bio_options = bios.get(channel_key, [])

        # Instagram setup spec
        instagram_spec = {
            "display_name": info["display_name"],
            "handle": info["handle"],
            "handle_status": "NOT_VERIFIED",  # default, no evidence
            "category": info["category"],
            "cta": info["cta"],
            "link_status": "NOT_VERIFIED",  # no link provided
            "content_pillars": info["content_pillars"],
            "posting_frequency_proposal": info["posting_frequency_proposal"],
            "rights_notes": info["rights_notes"],
            "owner_approval_required": True,
        }

        channel_entry = {
            "profile": profile,
            "banner": banner,
            "instagram_preview": poster,  # poster used as Instagram preview
            "highlights": highlight_list,
            "bio_options": bio_options,
            "description": f"{info['display_name']} – {info['category']}",
            "cta": info["cta"],
            "brand_spec": {
                "colors": info["brand_colors"],
                "fonts": info["fonts"],
            },
            "instagram_setup_spec": instagram_spec,
        }
        pack["channels"][channel_key] = channel_entry

    return pack


def validate_pack(pack: Dict[str, Any]) -> Dict[str, Any]:
    """
    Validate the pack. Returns a dict with status, errors, and checks.
    Status is 'OK' or 'BLOCKED'. Never crashes on malformed input.

    Collects independent errors across meta/shape/channels even when meta
    or shape has errors (bounded, secret-free). Malformed shapes are still
    BLOCKED, never crash.
    """
    errors: List[str] = []
    checks: Dict[str, Any] = {
        "visual_owner_check_required": True,
    }

    # Shape validation first (never crash)
    errors.extend(_validate_pack_shape(pack))

    # Continue collecting independent errors where safely possible, even if
    # meta/shape has errors. Malformed shapes are still BLOCKED, never crash.
    if isinstance(pack, dict):
        channels = pack.get("channels")
        if isinstance(channels, dict):
            all_shas: Dict[str, str] = {}  # sha -> channel/asset
            all_paths: Dict[str, str] = {}  # path -> channel/asset

            for channel_key in sorted(CHANNELS):
                entry = channels.get(channel_key)
                if not isinstance(entry, dict):
                    errors.append(f"{channel_key}: channel entry must be a dict")
                    continue

                # Required assets must exist
                for asset_type in ["profile", "banner", "instagram_preview"]:
                    asset = entry.get(asset_type)
                    if not isinstance(asset, dict):
                        errors.append(f"{channel_key}: {asset_type} asset must be a dict")
                        continue
                    if asset.get("exists") is not True:
                        errors.append(f"{channel_key}: missing {asset_type} asset")
                        continue
                    # Path must be a string
                    path = asset.get("path")
                    if not isinstance(path, str) or not path:
                        errors.append(f"{channel_key}: {asset_type} path must be a non-empty string")
                        continue
                    # Duplicate path check
                    norm_path = os.path.normpath(path)
                    if norm_path in all_paths:
                        errors.append(
                            f"Duplicate path across channels: {path} "
                            f"({all_paths[norm_path]} and {channel_key}/{asset_type})")
                    else:
                        all_paths[norm_path] = f"{channel_key}/{asset_type}"

                    # Check dimensions: must be exact ints
                    dims = asset.get("dimensions")
                    if isinstance(dims, list):
                        dims = tuple(dims)
                    expected = EXPECTED_DIMENSIONS.get(asset_type)
                    if not isinstance(dims, tuple) or len(dims) != 2:
                        errors.append(f"{channel_key}: {asset_type} dimensions missing or malformed")
                    elif not all(isinstance(d, int) and not isinstance(d, bool) for d in dims):
                        errors.append(f"{channel_key}: {asset_type} dimensions must be integers")
                    elif expected and dims != expected:
                        errors.append(
                            f"{channel_key}: {asset_type} dimensions {dims} "
                            f"!= expected {expected}"
                        )

                    # sha256 must be 64-hex
                    sha = asset.get("sha256")
                    if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", sha):
                        errors.append(f"{channel_key}: {asset_type} sha256 must be 64-hex")
                    else:
                        sha_lower = sha.lower()
                        if sha_lower in all_shas:
                            errors.append(
                                f"Duplicate sha256 across channels: {sha} "
                                f"({all_shas[sha_lower]} and {channel_key}/{asset_type})")
                        else:
                            all_shas[sha_lower] = f"{channel_key}/{asset_type}"

                # Highlights
                highlights = entry.get("highlights")
                if not isinstance(highlights, list):
                    errors.append(f"{channel_key}: highlights must be a list")
                else:
                    if not highlights:
                        errors.append(f"{channel_key}: no highlight assets found")
                    for i, h in enumerate(highlights):
                        if not isinstance(h, dict):
                            errors.append(f"{channel_key}: highlight {i} must be a dict")
                            continue
                        if h.get("exists") is not True:
                            errors.append(f"{channel_key}: highlight {i} asset missing")
                            continue
                        path = h.get("path")
                        if not isinstance(path, str) or not path:
                            errors.append(f"{channel_key}: highlight {i} path must be a string")
                            continue
                        norm_path = os.path.normpath(path)
                        if norm_path in all_paths:
                            errors.append(
                                f"Duplicate path across channels: {path} "
                                f"({all_paths[norm_path]} and {channel_key}/highlight-{i})")
                        else:
                            all_paths[norm_path] = f"{channel_key}/highlight-{i}"
                        hdims = h.get("dimensions")
                        if isinstance(hdims, list):
                            hdims = tuple(hdims)
                        if not isinstance(hdims, tuple) or len(hdims) != 2:
                            errors.append(f"{channel_key}: highlight {i} dimensions malformed")
                        elif not all(isinstance(d, int) and not isinstance(d, bool) for d in hdims):
                            errors.append(f"{channel_key}: highlight {i} dimensions must be integers")
                        elif hdims != EXPECTED_DIMENSIONS["highlight"]:
                            errors.append(
                                f"{channel_key}: highlight {i} dimensions {hdims} "
                                f"!= expected {EXPECTED_DIMENSIONS['highlight']}")
                        hsha = h.get("sha256")
                        if not isinstance(hsha, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", hsha):
                            errors.append(f"{channel_key}: highlight {i} sha256 must be 64-hex")
                        else:
                            hsha_lower = hsha.lower()
                            if hsha_lower in all_shas:
                                errors.append(
                                    f"Duplicate sha256 across channels: {hsha} "
                                    f"({all_shas[hsha_lower]} and {channel_key}/highlight-{i})")
                            else:
                                all_shas[hsha_lower] = f"{channel_key}/highlight-{i}"

                # Instagram setup spec
                ig = entry.get("instagram_setup_spec")
                if not isinstance(ig, dict):
                    errors.append(f"{channel_key}: instagram_setup_spec must be a dict")
                else:
                    # Exact display name and handle per CHANNELS
                    expected_info = CHANNELS[channel_key]
                    if ig.get("display_name") != expected_info["display_name"]:
                        errors.append(f"{channel_key}: display_name must be {expected_info['display_name']!r}")
                    if ig.get("handle") != expected_info["handle"]:
                        errors.append(f"{channel_key}: handle must be {expected_info['handle']!r}")
                    # handle_status must be NOT_VERIFIED (no evidence mechanism yet)
                    if ig.get("handle_status") != "NOT_VERIFIED":
                        errors.append(f"{channel_key}: handle_status must be NOT_VERIFIED")
                    # link_status must be NOT_VERIFIED (no evidence mechanism yet)
                    if ig.get("link_status") != "NOT_VERIFIED":
                        errors.append(f"{channel_key}: link_status must be NOT_VERIFIED")
                    # owner_approval_required must be strictly True
                    if ig.get("owner_approval_required") is not True:
                        errors.append(f"{channel_key}: owner_approval_required must be True")
                    # Exact claim fields per CHANNELS (blocks stale invented values)
                    if ig.get("category") != expected_info["category"]:
                        errors.append(f"{channel_key}: category must be {expected_info['category']!r}")
                    if ig.get("cta") != expected_info["cta"]:
                        errors.append(f"{channel_key}: cta must be {expected_info['cta']!r}")
                    if ig.get("content_pillars") != expected_info["content_pillars"]:
                        errors.append(
                            f"{channel_key}: content_pillars must be "
                            f"{expected_info['content_pillars']!r}")
                    if ig.get("posting_frequency_proposal") != expected_info["posting_frequency_proposal"]:
                        errors.append(
                            f"{channel_key}: posting_frequency_proposal must be "
                            f"{expected_info['posting_frequency_proposal']!r}")
                    if ig.get("rights_notes") != expected_info["rights_notes"]:
                        errors.append(
                            f"{channel_key}: rights_notes must be "
                            f"{expected_info['rights_notes']!r}")

                # Bio options validation
                bio_options = entry.get("bio_options")
                if not isinstance(bio_options, list):
                    errors.append(f"{channel_key}: bio_options must be a list")
                else:
                    if not bio_options:
                        errors.append(f"{channel_key}: bio_options must be non-empty")
                    seen_bios = set()
                    for i, bio in enumerate(bio_options):
                        if not isinstance(bio, str):
                            errors.append(f"{channel_key}: bio_options[{i}] must be a string")
                            continue
                        if not bio.strip():
                            errors.append(f"{channel_key}: bio_options[{i}] is empty")
                            continue
                        if len(bio) > MAX_BIO_LENGTH:
                            errors.append(
                                f"{channel_key}: bio_options[{i}] exceeds {MAX_BIO_LENGTH} chars")
                            continue
                        if CONTROL_CHARS_RE.search(bio):
                            errors.append(f"{channel_key}: bio_options[{i}] contains control characters")
                            continue
                        if BIDI_CHARS_RE.search(bio):
                            errors.append(f"{channel_key}: bio_options[{i}] contains bidi characters")
                            continue
                        if _is_secret_like(bio):
                            errors.append(f"{channel_key}: bio_options[{i}] contains secret-like content")
                            continue
                        key = bio.lower()
                        if key in seen_bios:
                            errors.append(f"{channel_key}: duplicate bio option at index {i}")
                        seen_bios.add(key)

                # Circular crop / safe-area are NOT_VERIFIED visual checks.
                # They are non-gating but clearly flagged; visual owner check is
                # still required before any apply step.
                checks[f"{channel_key}_circular_crop_safe"] = "NOT_VERIFIED"
                checks[f"{channel_key}_safe_area_central_text"] = "NOT_VERIFIED"

            # Global checks
            if not channels:
                errors.append("No channels in pack")

    status = "BLOCKED" if errors else "OK"
    return {
        "status": status,
        "errors": errors[:100],  # bounded error list
        "checks": checks,
        "validated_at": datetime.now(timezone.utc).isoformat(),
    }


def render_setup_checklist_md(pack: Dict[str, Any]) -> str:
    """
    Render an owner checklist as Markdown.

    Raises ValueError if pack is malformed. Escapes markdown/HTML/newlines
    contextually, redacts secret-like text, no fake headings/links.
    Redaction is applied BEFORE escaping using a placeholder that survives
    escaping; the placeholder is then restored to visible [REDACTED] so
    underscores/hyphens in secret keys are not mangled by escaping first.
    """
    if not isinstance(pack, dict):
        raise ValueError("pack must be a dict")
    meta = pack.get("meta")
    if not isinstance(meta, dict):
        raise ValueError("meta must be a dict")
    channels = pack.get("channels")
    if not isinstance(channels, dict):
        raise ValueError("channels must be a dict")
    if set(channels.keys()) != set(CHANNELS.keys()):
        raise ValueError("channels must contain exactly the known channel set")

    lines = []
    lines.append("# Brand Setup Checklist (Owner)")
    lines.append("")
    lines.append("> This checklist is for owner review. No account actions are performed.")
    lines.append("")
    generated = meta.get("generated_at", "unknown")
    lines.append(f"Generated: {_escape_markdown(str(generated))}")
    lines.append("")

    for channel_key in sorted(CHANNELS):
        entry = channels.get(channel_key)
        if not isinstance(entry, dict):
            raise ValueError(f"channel {channel_key} entry must be a dict")
        info = CHANNELS[channel_key]
        lines.append(f"## {_escape_markdown(info['display_name'])} ({_escape_markdown(info['handle'])})")
        lines.append("")

        lines.append("### Assets")
        lines.append("")
        for asset_type in ["profile", "banner", "instagram_preview"]:
            asset = entry.get(asset_type)
            if not isinstance(asset, dict):
                raise ValueError(f"channel {channel_key} asset {asset_type} must be a dict")
            status = "OK" if asset.get("exists") is True else "MISSING"
            dims = asset.get("dimensions")
            dims_str = f"{dims[0]}x{dims[1]}" if isinstance(dims, (tuple, list)) and len(dims) == 2 else "unknown"
            lines.append(f"- {asset_type}: {status} (dims: {dims_str})")
        lines.append("")

        lines.append("### Bio Options")
        lines.append("")
        bio_options = entry.get("bio_options")
        if not isinstance(bio_options, list):
            raise ValueError(f"channel {channel_key} bio_options must be a list")
        for i, bio in enumerate(bio_options, 1):
            if not isinstance(bio, str):
                raise ValueError(f"channel {channel_key} bio_options[{i-1}] must be a string")
            # Redact secrets FIRST using a placeholder that survives escaping,
            # then escape markdown/HTML, then restore visible [REDACTED].
            safe_bio = _redact_secrets(bio)
            safe_bio = _escape_markdown(safe_bio)
            safe_bio = safe_bio.replace(_SECRET_REDACTION_PLACEHOLDER, "[REDACTED]")
            lines.append(f"{i}. {safe_bio}")
        lines.append("")

        lines.append("### Brand Spec")
        lines.append("")
        brand_spec = entry.get("brand_spec")
        if not isinstance(brand_spec, dict):
            raise ValueError(f"channel {channel_key} brand_spec must be a dict")
        colors = brand_spec.get("colors", [])
        fonts = brand_spec.get("fonts", [])
        if not isinstance(colors, list) or not isinstance(fonts, list):
            raise ValueError(f"channel {channel_key} brand_spec colors/fonts must be lists")
        lines.append(f"- Colors: {', '.join(_escape_markdown(str(c)) for c in colors)}")
        lines.append(f"- Fonts: {', '.join(_escape_markdown(str(f)) for f in fonts)}")
        lines.append("")

        ig = entry.get("instagram_setup_spec")
        if not isinstance(ig, dict):
            raise ValueError(f"channel {channel_key} instagram_setup_spec must be a dict")
        lines.append("### Instagram Setup Spec")
        lines.append("")
        lines.append(f"- Display Name: {_escape_markdown(str(ig.get('display_name', '')))}")
        lines.append(f"- Handle: {_escape_markdown(str(ig.get('handle', '')))}")
        lines.append(f"- Handle Status: {_escape_markdown(str(ig.get('handle_status', '')))}")
        lines.append(f"- Category: {_escape_markdown(str(ig.get('category', '')))}")
        lines.append(f"- CTA: {_escape_markdown(str(ig.get('cta', '')))}")
        lines.append(f"- Link Status: {_escape_markdown(str(ig.get('link_status', '')))}")
        pillars = ig.get("content_pillars", [])
        if not isinstance(pillars, list):
            raise ValueError(f"channel {channel_key} content_pillars must be a list")
        lines.append(f"- Content Pillars: {', '.join(_escape_markdown(str(p)) for p in pillars)}")
        lines.append(f"- Posting Frequency Proposal: {_escape_markdown(str(ig.get('posting_frequency_proposal', '')))}")
        lines.append(f"- Rights Notes: {_escape_markdown(str(ig.get('rights_notes', '')))}")
        lines.append(f"- Owner Approval Required: {_escape_markdown(str(ig.get('owner_approval_required', '')))}")
        lines.append("")

        # Visual checks (NOT_VERIFIED, non-gating but required before apply)
        lines.append("### Visual Checks (NOT_VERIFIED)")
        lines.append("")
        lines.append("- Circular crop safe: NOT_VERIFIED — requires visual owner check.")
        lines.append("- Safe-area central text: NOT_VERIFIED — requires visual owner check.")
        lines.append("")

        if channel_key == "framewala":
            lines.append("> **Note:** brand_bible.json still labels this channel "
                         "'Editing Channel'; renaming needs owner decision, "
                         "nothing is renamed by this pack.")
            lines.append("")
        # RamTech contact route note
        if channel_key == "ramtechlabs":
            lines.append("> **Note:** RamTech contact route is NOT_VERIFIED. Owner must confirm.")
            lines.append("")

    lines.append("## Apply Order")
    lines.append("")
    lines.append("1. Owner reviews and approves each channel's setup.")
    lines.append("2. Only after final OK, apply order is executed (manually or via future automation).")
    lines.append("3. No account changes are made by this script.")
    lines.append("4. publishing_permission: False (posting locks closed).")
    lines.append("5. Visual owner check (circular crop, safe-area text) is still required before applying.")
    lines.append("")

    return "\n".join(lines)


def _atomic_write(path: str, data: bytes) -> None:
    """Atomically write data to path (temp file + os.replace).

    Security: refuses to follow symlinks (checks lstat before writing).
    """
    # Check if path exists and is a symlink
    if os.path.lexists(path):
        st = os.lstat(path)
        if stat.S_ISLNK(st.st_mode):
            raise ValueError(f"refusing to overwrite symlink: {path}")
        if not stat.S_ISREG(st.st_mode):
            raise ValueError(f"refusing to overwrite non-regular file: {path}")

    directory = os.path.dirname(path) or "."
    fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".tmp_", suffix=".part")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def write_outputs(pack: Dict[str, Any], output_dir: str) -> Dict[str, str]:
    """
    Write manifest and checklist to output_dir.

    Validates the pack first; refuses to write if pack is BLOCKED.
    Uses atomic writes (temp + os.replace). Does not follow symlinks.
    Returns dict of written file paths.
    """
    # Validate first
    result = validate_pack(pack)
    if result["status"] != "OK":
        raise ValueError(f"cannot write outputs for BLOCKED pack: {result['errors'][:5]}")

    # Ensure output_dir is a real directory (not symlink)
    if os.path.lexists(output_dir):
        if not _is_regular_dir(output_dir):
            raise ValueError(f"output_dir is not a real directory: {output_dir}")
    else:
        os.makedirs(output_dir, exist_ok=True)
        if not _is_regular_dir(output_dir):
            raise ValueError(f"cannot create output_dir: {output_dir}")

    # Manifest (JSON) with copy plan
    manifest = {
        "generated_at": pack["meta"]["generated_at"],
        "copy_plan": [],
    }
    for channel_key in sorted(CHANNELS):
        entry = pack["channels"][channel_key]
        for asset_type in ["profile", "banner", "instagram_preview"]:
            asset = entry[asset_type]
            if asset.get("exists"):
                manifest["copy_plan"].append({
                    "channel": channel_key,
                    "asset_type": asset_type,
                    "source": asset["path"],
                    "destination": os.path.join(output_dir, channel_key, f"{asset_type}.png"),
                })
        highlights = entry.get("highlights", [])
        for i, h in enumerate(highlights, 1):
            if h.get("exists"):
                manifest["copy_plan"].append({
                    "channel": channel_key,
                    "asset_type": f"highlight-{i}",
                    "source": h["path"],
                    "destination": os.path.join(output_dir, channel_key, f"highlight-{i}.png"),
                })

    manifest_path = os.path.join(output_dir, "manifest.json")
    manifest_data = json.dumps(manifest, indent=2, ensure_ascii=False).encode("utf-8")
    if len(manifest_data) > MAX_MANIFEST_SIZE:
        raise ValueError("manifest too large")
    _atomic_write(manifest_path, manifest_data)

    # Checklist MD
    checklist_md = render_setup_checklist_md(pack)
    checklist_path = os.path.join(output_dir, "setup-checklist.md")
    _atomic_write(checklist_path, checklist_md.encode("utf-8"))

    return {"manifest": manifest_path, "checklist": checklist_path}
```

---

```python
"""
Tests for realworld_brand_setup.py hardening (15-Dec).
Uses only stdlib unittest and temporary directories.
Covers every probe gap plus valid pack, real-shape bios/highlights,
missing root, duplicate sha, wrong dims, malformed shapes, fake PNG
variants, symlink escape, secret/overlong bio, publishing_permission True,
truthy owner approval, wrong handle/link verified, markdown injection,
write overwrite/symlink/partial safety.
Tests are offline and network-zero; no reliance on repo assets except
optional skip.
"""

import binascii
import json
import os
import shutil
import stat
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from pipeline.realworld_brand_setup import (
    brand_setup_pack,
    validate_pack,
    render_setup_checklist_md,
    write_outputs,
    read_png_dimensions,
    sha256_file,
    find_asset,
    find_highlights,
    parse_bios,
    CHANNELS,
    EXPECTED_DIMENSIONS,
    MAX_BIO_LENGTH,
)


def _crc32(data: bytes) -> bytes:
    """Compute PNG chunk CRC."""
    return (binascii.crc32(data) & 0xFFFFFFFF).to_bytes(4, "big")


def make_fake_png(path: str, width: int, height: int,
                  valid_crc: bool = True,
                  include_idat: bool = True,
                  include_iend: bool = True,
                  extra_chunks: list = None,
                  trailing_junk: bytes = b"",
                  bit_depth: int = 8,
                  color_type: int = 6,
                  compression: int = 0,
                  filter_method: int = 0,
                  interlace: int = 0,
                  corrupt_ihdr_len: bool = False,
                  duplicate_ihdr: bool = False,
                  missing_ihdr: bool = False) -> None:
    """Create a PNG file with given dimensions and options.

    Default: valid CRCs, IDAT chunk (with valid zlib data), IEND chunk,
    and a unique tEXt chunk placed AFTER IHDR and BEFORE IDAT (so IEND is
    truly final). Options allow creating intentionally malformed variants.

    For absurd dimensions (width*height > 10M), interlaced images, or
    invalid color types, a tiny valid zlib stream is used instead of
    allocating raw scanline data — this prevents OOM and KeyError in
    tests that probe invalid-parameter rejection.
    """
    sig = b"\x89PNG\r\n\x1a\n"
    chunks = []

    # IHDR
    if not missing_ihdr:
        ihdr_data = (
            width.to_bytes(4, "big")
            + height.to_bytes(4, "big")
            + bytes([bit_depth, color_type, compression, filter_method, interlace])
        )
        if corrupt_ihdr_len:
            ihdr_len = (12).to_bytes(4, "big")
        else:
            ihdr_len = (13).to_bytes(4, "big")
        ihdr_type = b"IHDR"
        ihdr_crc = _crc32(ihdr_type + ihdr_data) if valid_crc else b"\x00\x00\x00\x00"
        chunks.append(ihdr_len + ihdr_type + ihdr_data + ihdr_crc)
        if duplicate_ihdr:
            chunks.append(ihdr_len + ihdr_type + ihdr_data + ihdr_crc)

    # Unique tEXt chunk (after IHDR, before IDAT)
    text = b"fixture\x00" + os.path.basename(str(path)).encode()
    text_chunk = (
        len(text).to_bytes(4, "big")
        + b"tEXt" + text
        + _crc32(b"tEXt" + text)
    )
    chunks.append(text_chunk)

    # IDAT
    if include_idat:
        if (interlace != 0 or width * height > 10_000_000
                or color_type not in (0, 2, 3, 4, 6)):
            # Absurd dims, interlaced, or invalid color type: write a tiny
            # valid zlib stream. Validator rejects based on dims/interlace/
            # color type before scanline check.
            compressed = zlib.compress(b"\x00")
        else:
            channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[color_type]
            bits_per_pixel = bit_depth * channels
            bytes_per_row = (width * bits_per_pixel + 7) // 8
            row_data = b"\x00" + b"\x00" * bytes_per_row
            raw = row_data * height
            compressed = zlib.compress(raw)
        idat_type = b"IDAT"
        idat_len = len(compressed).to_bytes(4, "big")
        idat_crc = _crc32(idat_type + compressed) if valid_crc else b"\x00\x00\x00\x00"
        chunks.append(idat_len + idat_type + compressed + idat_crc)

    # Extra chunks
    if extra_chunks:
        for chunk in extra_chunks:
            chunks.append(chunk)

    # IEND (truly final)
    if include_iend:
        iend_len = (0).to_bytes(4, "big")
        iend_type = b"IEND"
        iend_crc = _crc32(iend_type) if valid_crc else b"\x00\x00\x00\x00"
        chunks.append(iend_len + iend_type + iend_crc)

    with open(path, "wb") as f:
        f.write(sig)
        for c in chunks:
            f.write(c)
        f.write(trailing_junk)


class TestPngValidation(unittest.TestCase):
    """Tests for read_png_dimensions strict validation."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_valid_png(self):
        p = self.dir / "valid.png"
        make_fake_png(str(p), 1080, 1080)
        self.assertEqual(read_png_dimensions(str(p)), (1080, 1080))

    def test_fake_24byte_png_rejected(self):
        p = self.dir / "fake.png"
        data = b"\x89PNG\r\n\x1a\n" + b"JUNKJUNK" + (1080).to_bytes(4, "big") + (1080).to_bytes(4, "big")
        p.write_bytes(data)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_missing_ihdr_rejected(self):
        p = self.dir / "no_ihdr.png"
        make_fake_png(str(p), 1080, 1080, missing_ihdr=True)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_missing_idat_rejected(self):
        p = self.dir / "no_idat.png"
        make_fake_png(str(p), 1080, 1080, include_idat=False)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_missing_iend_rejected(self):
        p = self.dir / "no_iend.png"
        make_fake_png(str(p), 1080, 1080, include_iend=False)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_trailing_junk_rejected(self):
        p = self.dir / "trailing.png"
        make_fake_png(str(p), 1080, 1080, trailing_junk=b"JUNK")
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_bad_crc_rejected(self):
        p = self.dir / "bad_crc.png"
        make_fake_png(str(p), 1080, 1080, valid_crc=False)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_zero_dimensions_rejected(self):
        p = self.dir / "zero.png"
        make_fake_png(str(p), 0, 1080)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_huge_dimensions_rejected(self):
        # Must not OOM: fixture uses tiny IDAT for absurd dims.
        p = self.dir / "huge.png"
        make_fake_png(str(p), 0x7FFFFFFF + 1, 1080)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_over_cap_dimensions_rejected(self):
        # 5000x5000 exceeds MAX_ASSET_WIDTH/HEIGHT (4096)
        p = self.dir / "overcap.png"
        make_fake_png(str(p), 5000, 5000)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_corrupt_ihdr_length_rejected(self):
        p = self.dir / "bad_ihdr_len.png"
        make_fake_png(str(p), 1080, 1080, corrupt_ihdr_len=True)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_duplicate_ihdr_rejected(self):
        p = self.dir / "dup_ihdr.png"
        make_fake_png(str(p), 1080, 1080, duplicate_ihdr=True)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_invalid_bit_depth_rejected(self):
        p = self.dir / "bad_depth.png"
        make_fake_png(str(p), 1080, 1080, bit_depth=3)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_invalid_color_type_rejected(self):
        p = self.dir / "bad_color.png"
        make_fake_png(str(p), 1080, 1080, color_type=5)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_invalid_compression_rejected(self):
        p = self.dir / "bad_comp.png"
        make_fake_png(str(p), 1080, 1080, compression=1)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_invalid_filter_rejected(self):
        p = self.dir / "bad_filter.png"
        make_fake_png(str(p), 1080, 1080, filter_method=1)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_invalid_interlace_rejected(self):
        p = self.dir / "bad_interlace.png"
        make_fake_png(str(p), 1080, 1080, interlace=2)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_interlaced_rejected_for_brand_assets(self):
        p = self.dir / "interlaced.png"
        make_fake_png(str(p), 1080, 1080, interlace=1)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_truncated_chunk_rejected(self):
        p = self.dir / "truncated.png"
        make_fake_png(str(p), 1080, 1080)
        data = p.read_bytes()
        p.write_bytes(data[:len(data) - 5])
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_symlink_rejected(self):
        real = self.dir / "real.png"
        make_fake_png(str(real), 1080, 1080)
        link = self.dir / "link.png"
        try:
            os.symlink(real, link)
        except (OSError, NotImplementedError) as e:
            self.skipTest(f"symlink not supported: {e}")
        with self.assertRaises(ValueError):
            read_png_dimensions(str(link))

    def test_file_size_cap_sparse(self):
        # Sparse-truncate to >20MB without writing 20MB.
        p = self.dir / "big.png"
        with open(p, "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n")
            f.truncate(21 * 1024 * 1024)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_compression_bomb_rejected(self):
        # Valid IHDR for 1080x1080 but IDAT decompresses to far more than
        # expected scanline size. Must be rejected without OOM.
        p = self.dir / "bomb.png"
        sig = b"\x89PNG\r\n\x1a\n"
        ihdr_data = (1080).to_bytes(4, "big") + (1080).to_bytes(4, "big") + bytes([8, 6, 0, 0, 0])
        chunks = []
        chunks.append((13).to_bytes(4, "big") + b"IHDR" + ihdr_data + _crc32(b"IHDR" + ihdr_data))
        # zlib bomb: compress 100MB of zeros
        bomb = zlib.compress(b"\x00" * (100 * 1024 * 1024))
        chunks.append(len(bomb).to_bytes(4, "big") + b"IDAT" + bomb + _crc32(b"IDAT" + bomb))
        chunks.append((0).to_bytes(4, "big") + b"IEND" + _crc32(b"IEND"))
        with open(p, "wb") as f:
            f.write(sig)
            for c in chunks:
                f.write(c)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))


class TestBrandSetupPack(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.asset_root = Path(self.tmp.name) / "docs" / "profile-drafts"
        self.asset_root.mkdir(parents=True)

        profile_md = self.asset_root / "PROFILE-DRAFTS.md"
        profile_md.write_text(
            "# Profile Drafts\n\n"
            "## SnapBakchod @snapbakchod\n"
            "- Bio one for snap\n"
            "- Bio two for snap\n\n"
            "## RamTech @ramtechlabs\n"
            "- Bio one for ram\n\n"
            "## FrameWala @framewala.editing\n"
            "- Bio one for frame\n",
            encoding="utf-8",
        )

        for ch, prefix in [
            ("snapbakchod", "snapbakchod"),
            ("ramtechlabs", "ramtechlabs"),
            ("framewala", "framewala"),
        ]:
            make_fake_png(self.asset_root / f"{prefix}-profile.png", 1080, 1080)
            make_fake_png(self.asset_root / f"{prefix}-youtube-banner-2560x1440.png", 2560, 1440)
            make_fake_png(self.asset_root / f"{prefix}-poster-1080x1350.png", 1080, 1350)
            for i in range(1, 5):
                make_fake_png(self.asset_root / f"{prefix}-highlight-{i}.png", 1080, 1080)

    def tearDown(self):
        self.tmp.cleanup()

    def test_valid_pack_ok(self):
        pack = brand_setup_pack(str(self.asset_root))
        result = validate_pack(pack)
        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["errors"], [])

    def test_pack_structure(self):
        pack = brand_setup_pack(str(self.asset_root))
        self.assertIn("channels", pack)
        self.assertEqual(set(pack["channels"].keys()), set(CHANNELS.keys()))
        for ch, entry in pack["channels"].items():
            self.assertTrue(entry["profile"]["exists"])
            self.assertTrue(entry["banner"]["exists"])
            self.assertTrue(entry["instagram_preview"]["exists"])
            self.assertEqual(len(entry["highlights"]), 4)
            self.assertEqual(entry["profile"]["dimensions"], (1080, 1080))
            self.assertEqual(entry["banner"]["dimensions"], (2560, 1440))
            self.assertEqual(entry["instagram_preview"]["dimensions"], (1080, 1350))
            ig = entry["instagram_setup_spec"]
            self.assertEqual(ig["handle_status"], "NOT_VERIFIED")
            self.assertIs(ig["owner_approval_required"], True)

    def test_missing_asset_blocked(self):
        (self.asset_root / "snapbakchod-profile.png").unlink()
        pack = brand_setup_pack(str(self.asset_root))
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("missing profile" in e for e in result["errors"]))

    def test_duplicate_sha_fails(self):
        src = self.asset_root / "snapbakchod-profile.png"
        dst = self.asset_root / "ramtechlabs-profile.png"
        dst.write_bytes(src.read_bytes())
        pack = brand_setup_pack(str(self.asset_root))
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("Duplicate sha256" in e for e in result["errors"]))

    def test_duplicate_path_fails(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["banner"]["path"] = (
            pack["channels"]["snapbakchod"]["profile"]["path"])
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("Duplicate path" in e for e in result["errors"]))

    def test_wrong_poster_dimensions_blocked(self):
        make_fake_png(self.asset_root / "framewala-poster-1080x1350.png", 800, 800)
        pack = brand_setup_pack(str(self.asset_root))
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("instagram_preview dimensions" in e
                            for e in result["errors"]))

    def test_missing_asset_root_blocked_not_crash(self):
        pack = brand_setup_pack(str(self.asset_root / "does-not-exist"))
        self.assertEqual(validate_pack(pack)["status"], "BLOCKED")

    def test_named_highlights_and_real_profile_format(self):
        for i, name in enumerate(["comedy", "gaana", "shayari", "student"], 1):
            (self.asset_root / f"snapbakchod-highlight-{i}.png").rename(
                self.asset_root / f"snapbakchod-highlight-{name}.png")
        (self.asset_root / "PROFILE-DRAFTS.md").write_text(
            "## 1. SnapBakchod (@snapbakchod / YouTube SnapBakchod)\n"
            "- Naam: SnapBakchod\n"
            "- Bio (IG): Student life | Comedy\n"
            "  Roz nayi reel\n"
            "- Category: Entertainment\n\n"
            "## 2. RamTech (@ramtechlabs / YouTube RamTechLabs)\n"
            "- Naam: RamTech\n"
            "- Bio (IG): Website demos | App demos\n"
            "  Business software demos\n"
            "- Category: Technology / Business Software\n\n"
            "## 3. FrameWala (@framewala.editing / YouTube FrameWala)\n"
            "- Naam: FrameWala\n"
            "- Bio (IG): Editing | Before/After\n"
            "  Reels & shorts\n"
            "- Category: Video Editing\n\n"
            "## Lagane ka kram\n- ye bio nahi hai\n", encoding="utf-8")
        pack = brand_setup_pack(str(self.asset_root))
        snap = pack["channels"]["snapbakchod"]
        self.assertEqual(len(snap["highlights"]), 4)
        self.assertEqual(snap["bio_options"], ["Student life | Comedy Roz nayi reel"])
        self.assertEqual(validate_pack(pack)["status"], "OK")

    def test_malformed_pack_shapes_never_crash(self):
        result = validate_pack([])
        self.assertEqual(result["status"], "BLOCKED")
        result = validate_pack({"meta": {}, "channels": []})
        self.assertEqual(result["status"], "BLOCKED")
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"] = []
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["profile"] = []
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["highlights"] = "not-a-list"
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["bio_options"] = "not-a-list"
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")

    def test_combined_mutations_report_multiple_errors(self):
        """Mutate multiple independent aspects; expect errors for ALL of them."""
        pack = brand_setup_pack(str(self.asset_root))
        pack["meta"]["publishing_permission"] = True
        pack["channels"]["snapbakchod"]["instagram_setup_spec"]["handle"] = "@wrong"
        pack["channels"]["snapbakchod"]["bio_options"] = ["api_key=sk-FAKEefghijklmnop"]
        pack["channels"]["snapbakchod"]["profile"]["dimensions"] = (800, 800)
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        errors = "\n".join(result["errors"])
        self.assertIn("publishing_permission", errors)
        self.assertIn("handle must be", errors)
        self.assertIn("secret", errors)
        self.assertIn("dimensions", errors)

    def test_publishing_permission_true_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["meta"]["publishing_permission"] = True
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("publishing_permission" in e for e in result["errors"]))

    def test_owner_approval_truthy_string_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["instagram_setup_spec"]["owner_approval_required"] = "true"
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("owner_approval_required" in e for e in result["errors"]))

    def test_owner_approval_false_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["instagram_setup_spec"]["owner_approval_required"] = False
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")

    def test_handle_status_verified_without_evidence_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["instagram_setup_spec"]["handle_status"] = "VERIFIED"
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("handle_status" in e for e in result["errors"]))

    def test_link_status_verified_without_evidence_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["instagram_setup_spec"]["link_status"] = "VERIFIED"
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("link_status" in e for e in result["errors"]))

    def test_wrong_handle_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["instagram_setup_spec"]["handle"] = "@wrong"
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("handle must be" in e for e in result["errors"]))

    def test_wrong_display_name_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["instagram_setup_spec"]["display_name"] = "Wrong"
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("display_name must be" in e for e in result["errors"]))

    def test_unknown_channel_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["unknown"] = pack["channels"]["snapbakchod"]
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("unknown channels" in e for e in result["errors"]))

    def test_missing_channel_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        del pack["channels"]["snapbakchod"]
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("missing channels" in e for e in result["errors"]))

    def test_sha256_malformed_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["profile"]["sha256"] = "abc"
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("sha256" in e for e in result["errors"]))

    def test_dimensions_bool_float_string_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["profile"]["dimensions"] = (True, 1080)
        self.assertEqual(validate_pack(pack)["status"], "BLOCKED")
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["profile"]["dimensions"] = (1080.0, 1080)
        self.assertEqual(validate_pack(pack)["status"], "BLOCKED")
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["profile"]["dimensions"] = ("1080", 1080)
        self.assertEqual(validate_pack(pack)["status"], "BLOCKED")

    def test_exists_false_string_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["profile"]["exists"] = "false"
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")

    def test_bio_secret_like_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["bio_options"] = ["my api_key=sk-FAKEefghijklmnop"]
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("secret" in e for e in result["errors"]))

    def test_bio_overlong_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["bio_options"] = ["x" * (MAX_BIO_LENGTH + 1)]
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any(str(MAX_BIO_LENGTH) in e for e in result["errors"]))

    def test_bio_500_chars_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["bio_options"] = ["x" * 500]
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")

    def test_bio_150_chars_ok(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["bio_options"] = ["x" * MAX_BIO_LENGTH]
        result = validate_pack(pack)
        self.assertEqual(result["status"], "OK")

    def test_bio_control_chars_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["bio_options"] = ["bad\x00bio"]
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("control" in e for e in result["errors"]))

    def test_bio_bidi_chars_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["bio_options"] = ["bad\u202ebio"]
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("bidi" in e for e in result["errors"]))

    def test_bio_duplicate_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["bio_options"] = ["same bio", "same bio"]
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("duplicate" in e.lower() for e in result["errors"]))

    def test_bio_empty_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["bio_options"] = []
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")

    def test_no_invented_bio_fallback(self):
        (self.asset_root / "PROFILE-DRAFTS.md").unlink()
        pack = brand_setup_pack(str(self.asset_root))
        for ch in CHANNELS:
            self.assertEqual(pack["channels"][ch]["bio_options"], [])
        self.assertEqual(validate_pack(pack)["status"], "BLOCKED")

    def test_symlink_asset_rejected(self):
        target = self.asset_root / "snapbakchod-profile.png"
        target.unlink()  # remove regular file created in setUp
        outside = Path(self.tmp.name) / "outside.png"
        make_fake_png(str(outside), 1080, 1080)
        try:
            os.symlink(outside, target)
        except (OSError, NotImplementedError) as e:
            self.skipTest(f"symlink not supported: {e}")
        self.assertIsNone(find_asset(str(self.asset_root), "snapbakchod", "profile"))
        pack = brand_setup_pack(str(self.asset_root))
        self.assertFalse(pack["channels"]["snapbakchod"]["profile"]["exists"])
        self.assertEqual(validate_pack(pack)["status"], "BLOCKED")

    def test_symlink_parent_dir_rejected(self):
        real_root = Path(self.tmp.name) / "real-drafts"
        real_root.mkdir()
        for f in os.listdir(self.asset_root):
            shutil.copy2(self.asset_root / f, real_root / f)
        link_root = Path(self.tmp.name) / "link-drafts"
        try:
            os.symlink(real_root, link_root)
        except (OSError, NotImplementedError) as e:
            self.skipTest(f"symlink not supported: {e}")
        self.assertIsNone(find_asset(str(link_root), "snapbakchod", "profile"))
        pack = brand_setup_pack(str(link_root))
        self.assertEqual(validate_pack(pack)["status"], "BLOCKED")

    def test_parse_bios_control_chars_skipped(self):
        md = self.asset_root / "PROFILE-DRAFTS.md"
        md.write_text("## SnapBakchod @snapbakchod\n- bad\x00bio\n", encoding="utf-8")
        bios = parse_bios(str(md))
        self.assertEqual(bios["snapbakchod"], [])

    def test_parse_bios_secret_skipped(self):
        md = self.asset_root / "PROFILE-DRAFTS.md"
        md.write_text("## SnapBakchod @snapbakchod\n- api_key=sk-FAKEefghijklmnop\n",
                      encoding="utf-8")
        bios = parse_bios(str(md))
        self.assertEqual(bios["snapbakchod"], [])

    def test_parse_bios_duplicate_removed(self):
        md = self.asset_root / "PROFILE-DRAFTS.md"
        md.write_text("## SnapBakchod @snapbakchod\n- Same bio\n- same bio\n",
                      encoding="utf-8")
        bios = parse_bios(str(md))
        self.assertEqual(bios["snapbakchod"], ["Same bio"])

    def test_parse_bios_overlong_skipped_not_truncated(self):
        md = self.asset_root / "PROFILE-DRAFTS.md"
        long_bio = "x" * (MAX_BIO_LENGTH + 50)
        md.write_text(f"## SnapBakchod @snapbakchod\n- {long_bio}\n",
                      encoding="utf-8")
        bios = parse_bios(str(md))
        self.assertEqual(bios["snapbakchod"], [])

    def test_parse_bios_overlong_continuation_discards_bio(self):
        md = self.asset_root / "PROFILE-DRAFTS.md"
        first = "x" * (MAX_BIO_LENGTH - 10)
        second = "y" * 30
        md.write_text(
            f"## SnapBakchod @snapbakchod\n- {first}\n  {second}\n",
            encoding="utf-8")
        bios = parse_bios(str(md))
        self.assertEqual(bios["snapbakchod"], [])

    def test_parse_bios_symlink_rejected(self):
        target = self.asset_root / "PROFILE-DRAFTS.md"
        target.unlink()  # remove regular file created in setUp
        outside = Path(self.tmp.name) / "outside.md"
        outside.write_text("## SnapBakchod @snapbakchod\n- Bio\n", encoding="utf-8")
        try:
            os.symlink(outside, target)
        except (OSError, NotImplementedError) as e:
            self.skipTest(f"symlink not supported: {e}")
        bios = parse_bios(str(target))
        self.assertEqual(bios["snapbakchod"], [])

    def test_channel_claims_neutralized(self):
        for ch, info in CHANNELS.items():
            self.assertNotIn("Memes", info["content_pillars"])
            self.assertNotIn("Pop culture", info["content_pillars"])
            self.assertNotIn("Gadget reviews", info["content_pillars"])
            self.assertNotIn("Client work", info["content_pillars"])
            self.assertNotIn("5x/week", info["posting_frequency_proposal"])
            self.assertNotIn("3x/week", info["posting_frequency_proposal"])
            self.assertNotIn("4x/week", info["posting_frequency_proposal"])
            self.assertNotIn("All content original", info["rights_notes"])
            self.assertNotIn("personal testing", info["rights_notes"])
            self.assertNotIn("client permission", info["rights_notes"])

    def test_stale_invented_claims_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["instagram_setup_spec"]["content_pillars"] = ["Memes", "Pop culture"]
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["ramtechlabs"]["instagram_setup_spec"]["posting_frequency_proposal"] = "3x/week"
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")

    def test_circular_crop_safe_area_not_verified(self):
        pack = brand_setup_pack(str(self.asset_root))
        result = validate_pack(pack)
        self.assertEqual(result["status"], "OK")
        for ch in CHANNELS:
            self.assertEqual(result["checks"][f"{ch}_circular_crop_safe"], "NOT_VERIFIED")
            self.assertEqual(result["checks"][f"{ch}_safe_area_central_text"], "NOT_VERIFIED")
        self.assertTrue(result["checks"]["visual_owner_check_required"])


class TestRenderChecklist(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.asset_root = Path(self.tmp.name) / "docs" / "profile-drafts"
        self.asset_root.mkdir(parents=True)
        profile_md = self.asset_root / "PROFILE-DRAFTS.md"
        profile_md.write_text(
            "# Profile Drafts\n\n"
            "## SnapBakchod @snapbakchod\n- Bio one\n\n"
            "## RamTech @ramtechlabs\n- Bio one\n\n"
            "## FrameWala @framewala.editing\n- Bio one\n",
            encoding="utf-8",
        )
        for ch, prefix in [
            ("snapbakchod", "snapbakchod"),
            ("ramtechlabs", "ramtechlabs"),
            ("framewala", "framewala"),
        ]:
            make_fake_png(self.asset_root / f"{prefix}-profile.png", 1080, 1080)
            make_fake_png(self.asset_root / f"{prefix}-youtube-banner-2560x1440.png", 2560, 1440)
            make_fake_png(self.asset_root / f"{prefix}-poster-1080x1350.png", 1080, 1350)
            for i in range(1, 5):
                make_fake_png(self.asset_root / f"{prefix}-highlight-{i}.png", 1080, 1080)

    def tearDown(self):
        self.tmp.cleanup()

    def test_render_ok(self):
        pack = brand_setup_pack(str(self.asset_root))
        md = render_setup_checklist_md(pack)
        self.assertIn("# Brand Setup Checklist", md)
        self.assertIn("RamTech contact route is NOT_VERIFIED", md)
        self.assertIn("Circular crop safe: NOT_VERIFIED", md)
        self.assertIn("Safe-area central text: NOT_VERIFIED", md)

    def test_render_malformed_pack_raises(self):
        with self.assertRaises(ValueError):
            render_setup_checklist_md([])
        with self.assertRaises(ValueError):
            render_setup_checklist_md({"meta": {}, "channels": {}})
        pack = brand_setup_pack(str(self.asset_root))
        del pack["channels"]["snapbakchod"]
        with self.assertRaises(ValueError):
            render_setup_checklist_md(pack)

    def test_render_escapes_markdown_injection(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["bio_options"] = ["**bold** [link](http://evil.com) `code`"]
        md = render_setup_checklist_md(pack)
        self.assertIn("\\*\\*bold\\*\\*", md)
        self.assertIn("\\[link\\]", md)
        self.assertNotIn("[link](http://evil.com)", md)

    def test_render_redacts_secrets(self):
        pack = brand_setup_pack(str(self.asset_root))
        # Variants that the SECRET_PATTERNS actually claim:
        # - api_key=... (underscore form, pattern 1)
        # - api-key=... (hyphen form, pattern 1)
        # - password = ... (spaces around =, pattern 1)
        # - bearer <long token> (pattern 8)
        # - URL userinfo (pattern 7)
        secrets = [
            "my api_key=sk-FAKEefghijklmnop",
            "api-key=secret123",
            "password = hunter2",
            "bearer " "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THs48",
            "https://user:pass@example.com",
        ]
        for secret in secrets:
            pack["channels"]["snapbakchod"]["bio_options"] = [secret]
            md = render_setup_checklist_md(pack)
            # Secret value must never appear in rendered output.
            self.assertNotIn(secret, md)
            # Visible [REDACTED] marker must appear.
            self.assertIn("[REDACTED]", md)
        # Spot-check specific sensitive substrings are absent.
        md = render_setup_checklist_md(pack)
        self.assertNotIn("sk-abcdefghijklmnop", md)
        self.assertNotIn("secret123", md)
        self.assertNotIn("hunter2", md)
        self.assertNotIn("eyJhbGciOiJIUzI1NiJ9", md)
        self.assertNotIn("user:pass", md)

    def test_render_escapes_html(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["bio_options"] = ["<script>alert('xss')</script>"]
        md = render_setup_checklist_md(pack)
        self.assertNotIn("<script>", md)

    def test_render_does_not_mangle_normal_punctuation(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["bio_options"] = ["Student life | Comedy. Roz nayi reel — 2024"]
        md = render_setup_checklist_md(pack)
        self.assertIn("Student life | Comedy. Roz nayi reel — 2024", md)


class TestWriteOutputs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.asset_root = Path(self.tmp.name) / "docs" / "profile-drafts"
        self.asset_root.mkdir(parents=True)
        profile_md = self.asset_root / "PROFILE-DRAFTS.md"
        profile_md.write_text(
            "# Profile Drafts\n\n"
            "## SnapBakchod @snapbakchod\n- Bio one\n\n"
            "## RamTech @ramtechlabs\n- Bio one\n\n"
            "## FrameWala @framewala.editing\n- Bio one\n",
            encoding="utf-8",
        )
        for ch, prefix in [
            ("snapbakchod", "snapbakchod"),
            ("ramtechlabs", "ramtechlabs"),
            ("framewala", "framewala"),
        ]:
            make_fake_png(self.asset_root / f"{prefix}-profile.png", 1080, 1080)
            make_fake_png(self.asset_root / f"{prefix}-youtube-banner-2560x1440.png", 2560, 1440)
            make_fake_png(self.asset_root / f"{prefix}-poster-1080x1350.png", 1080, 1350)
            for i in range(1, 5):
                make_fake_png(self.asset_root / f"{prefix}-highlight-{i}.png", 1080, 1080)

    def tearDown(self):
        self.tmp.cleanup()

    def test_write_outputs_creates_files(self):
        pack = brand_setup_pack(str(self.asset_root))
        out_dir = Path(self.tmp.name) / "output" / "brand-setup"
        written = write_outputs(pack, str(out_dir))
        self.assertTrue(Path(written["manifest"]).exists())
        self.assertTrue(Path(written["checklist"]).exists())
        with open(written["manifest"], "r", encoding="utf-8") as f:
            manifest = json.load(f)
        self.assertIn("copy_plan", manifest)
        for item in manifest["copy_plan"]:
            self.assertTrue(item["destination"].startswith(str(out_dir)))

    def test_write_outputs_refuses_blocked_pack(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["meta"]["publishing_permission"] = True
        out_dir = Path(self.tmp.name) / "output2"
        with self.assertRaises(ValueError):
            write_outputs(pack, str(out_dir))
        self.assertFalse((out_dir / "manifest.json").exists())
        self.assertFalse((out_dir / "setup-checklist.md").exists())

    def test_write_outputs_refuses_symlink_overwrite(self):
        pack = brand_setup_pack(str(self.asset_root))
        out_dir = Path(self.tmp.name) / "output3"
        out_dir.mkdir()
        target = Path(self.tmp.name) / "target.json"
        target.write_text("{}")
        try:
            os.symlink(target, out_dir / "manifest.json")
        except (OSError, NotImplementedError) as e:
            self.skipTest(f"symlink not supported: {e}")
        with self.assertRaises(ValueError):
            write_outputs(pack, str(out_dir))
        self.assertTrue(os.path.islink(out_dir / "manifest.json"))

    def test_write_outputs_refuses_symlink_output_dir(self):
        pack = brand_setup_pack(str(self.asset_root))
        real_dir = Path(self.tmp.name) / "real-out"
        real_dir.mkdir()
        link_dir = Path(self.tmp.name) / "link-out"
        try:
            os.symlink(real_dir, link_dir)
        except (OSError, NotImplementedError) as e:
            self.skipTest(f"symlink not supported: {e}")
        with self.assertRaises(ValueError):
            write_outputs(pack, str(link_dir))

    def test_write_outputs_atomic_no_partial(self):
        pack = brand_setup_pack(str(self.asset_root))
        out_dir = Path(self.tmp.name) / "output4"
        out_dir.mkdir()
        (out_dir / "manifest.json").write_text("old")
        written = write_outputs(pack, str(out_dir))
        self.assertTrue(Path(written["manifest"]).exists())
        self.assertTrue(Path(written["checklist"]).exists())
        with open(written["manifest"], "r", encoding="utf-8") as f:
            manifest = json.load(f)
        self.assertIn("copy_plan", manifest)

    def test_write_outputs_overwrites_existing_regular_files(self):
        pack = brand_setup_pack(str(self.asset_root))
        out_dir = Path(self.tmp.name) / "output-overwrite"
        out_dir.mkdir()
        (out_dir / "manifest.json").write_text("old manifest")
        (out_dir / "setup-checklist.md").write_text("old checklist")
        written = write_outputs(pack, str(out_dir))
        self.assertIn("copy_plan", json.loads(Path(written["manifest"]).read_text()))

    def test_write_outputs_no_secrets_in_manifest(self):
        # Secret-like bio makes the pack BLOCKED; write_outputs must refuse.
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["bio_options"] = ["api_key=sk-FAKEefghijklmnop"]
        out_dir = Path(self.tmp.name) / "output5"
        with self.assertRaises(ValueError):
            write_outputs(pack, str(out_dir))
        self.assertFalse((out_dir / "manifest.json").exists())
        self.assertFalse((out_dir / "setup-checklist.md").exists())

        # Valid pack writes manifest/checklist; neither contains the secret.
        pack2 = brand_setup_pack(str(self.asset_root))
        out_dir2 = Path(self.tmp.name) / "output5b"
        written = write_outputs(pack2, str(out_dir2))
        manifest_text = Path(written["manifest"]).read_text(encoding="utf-8")
        checklist_text = Path(written["checklist"]).read_text(encoding="utf-8")
        self.assertNotIn("sk-abcdefghijklmnop", manifest_text)
        self.assertNotIn("sk-abcdefghijklmnop", checklist_text)


class TestRealRepoAssets(unittest.TestCase):
    """Optional test against real repo assets (skips if not present)."""

    def test_real_repo_assets_validate(self):
        real = Path(__file__).resolve().parents[2] / "docs" / "profile-drafts"
        if not real.is_dir():
            self.skipTest("docs/profile-drafts not present")
        pack = brand_setup_pack(str(real))
        result = validate_pack(pack)
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["status"], "OK")
        for entry in pack["channels"].values():
            self.assertEqual(len(entry["highlights"]), 4)
            self.assertTrue(entry["bio_options"])
            for bio in entry["bio_options"]:
                self.assertNotIn("Official", bio)


if __name__ == "__main__":
    unittest.main()
```

---

## Apply Notes for Existing Fixture/Test Changes

### 1. Fixture code change (`make_fake_png`)

The corrected fixture in the new test file differs from the old one in four critical ways:

| Old fixture | New fixture |
|---|---|
| Appended unique tEXt chunk **after IEND** | tEXt placed **after IHDR, before IDAT**; IEND is truly final |
| Always allocated `row_data * height` raw scanline data | For `width * height > 10,000,000`, interlaced, or invalid color type, writes a tiny valid zlib stream (`zlib.compress(b"\x00")`) — **no OOM, no KeyError** |
| Zero CRCs (invalid) | Real CRC32 computed per chunk via `_crc32` |
| `channels` dict lookup crashed for invalid color types | Invalid color types (e.g. `5`) fall through to the tiny-stream path; validator rejects on IHDR color_type |

**Do NOT weaken the validation gate** to accept old fake PNGs. The corrected fixture produces genuinely valid PNGs for valid parameters and safely tiny ones for invalid parameters.

### 2. Existing test adjustments

- `test_huge_dimensions_rejected`: now safe because the fixture does not allocate raw data for absurd dims. The validator rejects because `width > MAX_ASSET_WIDTH` (4096).
- `test_file_size_cap`: now uses **sparse truncate** (`f.truncate(21 * 1024 * 1024)`) instead of writing 51 MB.
- `test_symlink_asset_rejected` and `test_parse_bios_symlink_rejected`: **unlink the destination first** (setUp created regular files), then attempt symlink creation; `skipTest` if symlink creation is unsupported (Windows privilege).
- `test_bio_overlong_blocked`: uses `MAX_BIO_LENGTH + 1` (151) instead of 501.
- `test_parse_bios_overlong_truncated` → renamed `test_parse_bios_overlong_skipped_not_truncated`; asserts overlong bios are **discarded entirely**, never truncated.
- `test_write_outputs_no_secrets_in_manifest`: now asserts **refusal** (ValueError) and that no manifest/checklist files are created when the pack is BLOCKED due to a secret-like bio. Then verifies a valid pack's outputs contain no secret.
- `test_named_highlights_and_real_profile_format`: fixture now includes real-format Bio (IG) entries for **all three channels** (Snap, RamTech, FrameWala) so the pack validates OK.
- `test_render_redacts_secrets`: expanded to test **multiple secret variants** that the `SECRET_PATTERNS` actually claim: `api_key=...` (underscore), `api-key=...` (hyphen), `password = ...` (spaces around =), `bearer <long-token>` (pattern 8), and `https://user:pass@example.com` (URL userinfo). The test asserts the secret value never appears and `[REDACTED]` is visible. Variants like `api key` (space between api and key) and `password with spaces` are **not** added because the current patterns do not claim them.
- New test added: `test_combined_mutations_report_multiple_errors` — mutates `publishing_permission`, handle, bio secret, and profile dimensions simultaneously; asserts `validate_pack` reports **all four error categories**, not just the first.

### 3. Behavior changes requiring owner awareness

| Change | Impact |
|--------|--------|
| `MAX_BIO_LENGTH` changed from 500 to **150** (conservative; real bios are 82–86 chars) | Any bio > 150 chars is BLOCKED. Overlong bios in PROFILE-DRAFTS.md are skipped entirely, not truncated. |
| `CHANNELS` claims neutralized | Snap pillars now Comedy/Shayari/Songs/Student-life; RamTech pillars Website/App/Business-software demos; FrameWala Editing/Before-After. Frequency/rights/CTA are `NOT_VERIFIED` or proposal text. Stale invented values (e.g., "Memes", "3x/week", "client permission") are BLOCKED by `validate_pack`. |
| FrameWala rights note reworded | `"NOT_VERIFIED — client permission must be confirmed by owner."` → `"NOT_VERIFIED — owner must confirm rights."` to avoid the stale-claim phrase "client permission". |
| Interlaced PNGs rejected | Brand assets must be non-interlaced (Adam7 rejected with clear reason). |
| PNG file cap lowered 50 MB → 20 MB | Larger files are rejected. |
| Decompression is now bounded/streaming | `decompressobj` with `max_length=65536`, output counted, rejected if > expected scanline size + 1. Compression bombs cannot OOM. |
| `_read_bounded` uses `O_NOFOLLOW` + `fstat` | Symlink race closed; read cap enforced during read. |
| `_safe_join` uses `os.path.commonpath` | Fixes root `'/'` prefix bug and case-insensitive Windows paths. |
| `validate_pack` requires exact match for category/cta/pillars/frequency/rights | Any drift from `CHANNELS` BLOCKs. |
| `validate_pack` now collects **independent errors across meta/shape/channels** | If `meta.publishing_permission` is wrong AND a handle is wrong AND a bio is secret-like AND dimensions are wrong, **all four errors are reported**, not just the first. Malformed shapes are still BLOCKED, never crash. |
| Circular crop / safe-area are `NOT_VERIFIED` (non-gating) | Pack can be OK, but checklist and apply notes explicitly state visual owner check is still required before applying. |
| `parse_bios` continuation handling | Plain bullets and "Bio (IG):" lines now both support indented continuation lines merged as one candidate. If the combined candidate is overlong/control/bidi/secret/duplicate-invalid, the **whole candidate is discarded** (never kept partially, never truncated). An invalid initial line is never resurrected by a continuation. |
| `render_setup_checklist_md` redaction order | **Redaction is applied BEFORE markdown escaping** using a placeholder (`REDACTEDPLACEHOLDER7F3A9C2B4E8D1A0`) that survives escaping unchanged (uppercase letters + digits only). After escaping, the placeholder is restored to visible `[REDACTED]`. This fixes the bug where `api_key` became `api\_key` after escaping, causing the secret pattern to miss it. |
| `_open_no_follow` | Now a proper `@contextmanager`; closes the file object in `finally` (no ResourceWarning). |

### 4. NOT VERIFIED section

The following remain **NOT VERIFIED** and are explicitly marked as such:

1. **Live Instagram/YouTube handle/link/category**: All handles and links are `NOT_VERIFIED`. No evidence mechanism exists yet.
2. **Circular crop / safe-area visual quality**: `circular_crop_safe` and `safe_area_central_text` are `NOT_VERIFIED` for all channels. These are non-gating checks; **visual owner check is still required** before any apply step.
3. **Platform specs**: Instagram's exact current bio length limit is **not assumed**. We use a conservative 150-character cap. Image dimension requirements and highlight cover specs are based on public documentation and are not verified against live platform behavior.
4. **Windows symlink behavior**: Symlink rejection uses `os.lstat` / `stat.S_ISLNK` and `O_NOFOLLOW` where available. Windows junction points (for directories) may behave differently and are not explicitly tested.
5. **Actual account apply**: No account actions are performed. Posting locks remain closed. Owner approval and final OK are still required.
6. **CHANNELS claims**: Only owner-known pillars are listed. Frequency, rights, CTA, and contact routes are `NOT_VERIFIED` or proposal text. No invented clients, results, permissions, or cadences.

### 5. Security notes

- **No network access**: module and tests are fully offline.
- **No secrets**: secret-like patterns in bios are rejected (validation) or redacted (rendering). Errors/render/manifest never echo secrets.
- **No glob injection**: `glob.glob` is used only with paths constructed from fixed prefixes and validated asset types.
- **Deterministic ordering**: highlights sorted numeric-first, then case-insensitive alphabetical.
- **Bounded reads**: PROFILE-DRAFTS.md capped at 2 MB; PNG files at 20 MB; manifests at 10 MB. Decompression is streamed with a 64 KiB chunk cap.
- **Atomic writes**: `write_outputs` uses temp + `os.replace`; refuses symlink overwrite; refuses BLOCKED packs; refuses symlink output_dir.
- **No ResourceWarning**: `_open_no_follow` is now a proper context manager that closes the file object in `finally`.