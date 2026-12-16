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
            "NOT_VERIFIED (weekly cadence: 19 shorts + 1 song long)"),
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
            "NOT_VERIFIED (weekly cadence: 19 shorts + 1 song long)"),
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
            "NOT_VERIFIED (weekly cadence: 19 shorts + 1 song long)"),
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
    # Apply adapt: int path os.lstat mein fd ban jata hai — type guard.
    if not isinstance(path, (str, os.PathLike)):
        return False
    try:
        st = os.lstat(path)
    except (OSError, ValueError):
        return False
    return stat.S_ISREG(st.st_mode)


def _is_regular_dir(path: str) -> bool:
    """Return True if path is a directory (not symlink)."""
    if not isinstance(path, (str, os.PathLike)):
        return False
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
    if os.path.islink(path):  # Windows par O_NOFOLLOW nahi hota
        raise ValueError(f"symlink not allowed: {path}")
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

    Escapes HTML, backticks, asterisks, word-edge underscores, brackets,
    parentheses, and leading '#' (fake headings). Does NOT mangle
    intraword underscores (NOT_VERIFIED), dots/hyphens/plus/etc.
    in normal checklist text. Control chars become U+FFFD. Newlines become
    <br>.
    """
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    text = text.replace("`", "\\`")
    text = text.replace("*", "\\*")
    # Apply adapt: intraword underscore (NOT_VERIFIED, api_key) markdown
    # emphasis nahi banta — use escape karke checklist mangled hoti thi.
    # Shabd-kinare wala "_" (_italic_) ab bhi escape hota hai.
    text = re.sub(r"(?<![A-Za-z0-9])_|_(?![A-Za-z0-9])", r"\\_", text)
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


def _verify_idat_stream(idat_parts: List[bytes], expected_size: int,
                        row_size: int = 0) -> None:
    """Stream-decompress IDAT parts with bounded output.

    Raises ValueError on zlib errors, incomplete stream, trailing data, or
    output size mismatch. Memory is bounded by chunk size (64 KiB).
    Apply adapt: har scanline ka filter byte (0..4) bhi jaancha jata hai —
    sirf size milne se nakli IDAT pass ho jata tha.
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
            if row_size and out:
                first = (-total_out) % row_size
                filters = out[first::row_size]
                if filters and max(filters) > 4:
                    raise ValueError("IDAT scanline filter byte 0..4 se bahar hai")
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
    saw_plte = False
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
        # Apply adapt: chunk type ASCII akshar hi ho, aur pehla chunk IHDR
        # hi ho (draft tEXt-pehle wala PNG bhi le leta tha, docstring ke
        # "first chunk IHDR" daave ke khilaf).
        if not chunk_type.isalpha():
            raise ValueError(f"Invalid chunk type {chunk_type!r}: {path}")
        if chunk_count == 0 and chunk_type != b"IHDR":
            raise ValueError(f"First chunk must be IHDR: {path}")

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
        elif chunk_type == b"PLTE":
            saw_plte = True
        elif chunk_type == b"IDAT":
            if not saw_ihdr:
                raise ValueError(f"IDAT before IHDR: {path}")
            # Apply adapt: palette (color type 3) bina PLTE ke nakli hai.
            if color_type == 3 and not saw_plte:
                raise ValueError(f"Palette PNG missing PLTE chunk: {path}")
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

    # Bounded streaming decompression (filter byte jaanch samet)
    _verify_idat_stream(idat_parts, expected_size, row_size=bytes_per_row + 1)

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
    # Apply adapt: asset_type glob/path injection na kare (draft docstring
    # "validated asset types" kehta tha, code jaanchta nahi tha).
    if not isinstance(asset_type, str) or not re.fullmatch(
            r"[a-z0-9][a-z0-9-]*", asset_type):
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
    # Apply adapt: candidate ka exact index rakho. Draft capturing+bios[-1]
    # se khaali/galat bio ke baad wali continuation line pichhle sahi bio
    # ko badal/uda sakti thi. awaiting = "Bio (IG):" khaali, agli line bio.
    capturing_idx = None
    awaiting_bio = False

    for raw in lines:
        line = raw.strip()
        if line.startswith("#"):
            current = next((k for k, info in CHANNELS.items()
                            if info["handle"] in line), None)
            capturing_idx = None
            awaiting_bio = False
            continue
        if current is None or not line:
            continue
        if line.startswith("-"):
            bullet = line.lstrip("- ").strip()
            m = re.match(r"Bio\s*\(IG\)\s*:\s*(.*)", bullet)
            capturing_idx = None
            awaiting_bio = False
            if m:
                if m.group(1):
                    if _bio_valid(m.group(1)):
                        bios[current].append(m.group(1))
                        capturing_idx = len(bios[current]) - 1
                else:
                    awaiting_bio = True
            elif re.match(r"(Naam|YouTube about|Category)\s*:", bullet):
                pass
            elif bullet:
                if _bio_valid(bullet):
                    bios[current].append(bullet)
                    capturing_idx = len(bios[current]) - 1
        elif awaiting_bio:
            awaiting_bio = False
            if _bio_valid(line):
                bios[current].append(line)
                capturing_idx = len(bios[current]) - 1
        elif capturing_idx is not None:
            if _bio_valid(line):
                combined = bios[current][capturing_idx] + " " + line
                if len(combined) <= MAX_BIO_LENGTH:
                    bios[current][capturing_idx] = combined
                else:
                    # Overlong combined: discard entire candidate.
                    bios[current].pop(capturing_idx)
                    capturing_idx = None
            else:
                # Invalid continuation: discard entire candidate.
                bios[current].pop(capturing_idx)
                capturing_idx = None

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
                    # Apply adapt: secret-like path manifest mein leak hota.
                    if _is_secret_like(path):
                        errors.append(f"{channel_key}: {asset_type} path secret-like hai")
                    # Duplicate path check
                    norm_path = os.path.normpath(path)
                    if norm_path in all_paths:
                        errors.append(
                            f"Duplicate path across channels: "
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
                    # Apply adapt: vishaal list par errors/memory bounded.
                    if len(highlights) > 50:
                        errors.append(f"{channel_key}: highlights 50 se zyada hain")
                    for i, h in enumerate(highlights[:50]):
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
                        if _is_secret_like(path):
                            errors.append(f"{channel_key}: highlight {i} path secret-like hai")
                        norm_path = os.path.normpath(path)
                        if norm_path in all_paths:
                            errors.append(
                                f"Duplicate path across channels: "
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
                    if len(bio_options) > 50:
                        errors.append(f"{channel_key}: bio_options 50 se zyada hain")
                    seen_bios = set()
                    for i, bio in enumerate(bio_options[:50]):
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

                # Apply adapt: brand_spec bhi exact — warna validate OK
                # pack render par ValueError de sakta tha (partial write).
                brand_spec = entry.get("brand_spec")
                expected_info = CHANNELS[channel_key]
                if not isinstance(brand_spec, dict):
                    errors.append(f"{channel_key}: brand_spec must be a dict")
                else:
                    if brand_spec.get("colors") != expected_info["brand_colors"]:
                        errors.append(f"{channel_key}: brand_spec colors CHANNELS se milne chahiye")
                    if brand_spec.get("fonts") != expected_info["fonts"]:
                        errors.append(f"{channel_key}: brand_spec fonts CHANNELS se milne chahiye")
                if entry.get("cta") != expected_info["cta"]:
                    errors.append(f"{channel_key}: cta CHANNELS se milna chahiye")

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


def _safe_text(value: Any) -> str:
    """Apply adapt: pack-derived har field redact+escape (draft sirf bio
    redact karta tha; ig/category/colors mein secret leak ho sakta tha)."""
    safe = _escape_markdown(_redact_secrets(str(value)))
    return safe.replace(_SECRET_REDACTION_PLACEHOLDER, "[REDACTED]")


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
    lines.append(f"Generated: {_safe_text(generated)}")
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
            # Apply adapt: dims ke tatva string hon toh injection na ho.
            dims_str = (f"{dims[0]}x{dims[1]}"
                        if isinstance(dims, (tuple, list)) and len(dims) == 2
                        and all(isinstance(d, int) and not isinstance(d, bool)
                                for d in dims)
                        else "unknown")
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
            safe_bio = _safe_text(bio)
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
        lines.append(f"- Colors: {', '.join(_safe_text(c) for c in colors)}")
        lines.append(f"- Fonts: {', '.join(_safe_text(f) for f in fonts)}")
        lines.append("")

        ig = entry.get("instagram_setup_spec")
        if not isinstance(ig, dict):
            raise ValueError(f"channel {channel_key} instagram_setup_spec must be a dict")
        lines.append("### Instagram Setup Spec")
        lines.append("")
        lines.append(f"- Display Name: {_safe_text(ig.get('display_name', ''))}")
        lines.append(f"- Handle: {_safe_text(ig.get('handle', ''))}")
        lines.append(f"- Handle Status: {_safe_text(ig.get('handle_status', ''))}")
        lines.append(f"- Category: {_safe_text(ig.get('category', ''))}")
        lines.append(f"- CTA: {_safe_text(ig.get('cta', ''))}")
        lines.append(f"- Link Status: {_safe_text(ig.get('link_status', ''))}")
        pillars = ig.get("content_pillars", [])
        if not isinstance(pillars, list):
            raise ValueError(f"channel {channel_key} content_pillars must be a list")
        lines.append(f"- Content Pillars: {', '.join(_safe_text(p) for p in pillars)}")
        lines.append(f"- Posting Frequency Proposal: {_safe_text(ig.get('posting_frequency_proposal', ''))}")
        lines.append(f"- Rights Notes: {_safe_text(ig.get('rights_notes', ''))}")
        lines.append(f"- Owner Approval Required: {_safe_text(ig.get('owner_approval_required', ''))}")
        lines.append("")

        # Visual checks (NOT_VERIFIED, non-gating but required before apply)
        lines.append("### Visual Checks (NOT_VERIFIED)")
        lines.append("")
        lines.append("- Circular crop safe: NOT_VERIFIED — requires visual owner check.")
        lines.append("- Safe-area central text: NOT_VERIFIED — requires visual owner check.")
        lines.append("")

        if channel_key == "framewala":
            # Apply adapt: asal module ka FINAL note barkarar rakha —
            # draft purani 'Editing Channel' renaming baat le aaya tha.
            lines.append("> **Note:** Channel name FrameWala is FINAL "
                         "(Rishabh, 15 Dec 2026) for YouTube; Instagram is "
                         "@framewala.editing. Internal id 'editing' stays "
                         "only so old data/history does not break.")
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
    # Apply adapt: output_dir type guard (int par lexists fd samajhta).
    if not isinstance(output_dir, (str, os.PathLike)) or not os.fspath(output_dir):
        raise ValueError("output_dir must be a non-empty path")
    output_dir = os.fspath(output_dir)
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
        "generated_at": pack["meta"].get("generated_at", "unknown"),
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
    # Apply adapt: checklist pehle render + dono destination pehle jaanch —
    # draft manifest likh kar checklist symlink par rukta tha (partial).
    checklist_data = render_setup_checklist_md(pack).encode("utf-8")
    if len(checklist_data) > MAX_MANIFEST_SIZE:
        raise ValueError("checklist too large")
    checklist_path = os.path.join(output_dir, "setup-checklist.md")
    for dest in (manifest_path, checklist_path):
        if os.path.lexists(dest):
            st = os.lstat(dest)
            if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
                raise ValueError(f"refusing to overwrite non-regular file: {dest}")
    _atomic_write(manifest_path, manifest_data)
    _atomic_write(checklist_path, checklist_data)

    return {"manifest": manifest_path, "checklist": checklist_path}
