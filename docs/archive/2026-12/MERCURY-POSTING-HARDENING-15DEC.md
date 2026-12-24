# Mercury — posting.py hardening draft (15 Dec 2026, naya cycle draft 1/10)

Gap: `pipeline/posting.py` par dedicated semantic hardening pehle nahi tha (sirf defect-gate/review draft the). Asal pipeline apply **nahi** kiya.

## Probe se sabit chook (asal code, offline)
1. `_thumbnail_plan`: plain-text `thumb.jpg` -> planned image/jpeg; JPEG bytes `thumb.png` -> planned image/png. Sirf extension, magic bytes nahi.
2. Missing file error mein poora path leak.
3. `_ig_sanitize_status`: `gsk_` token verbatim leak, bidi U+202E pass, URL userinfo password leak.
4. `_posting_scrub`: bytes/set scrub nahi.
5. `_posting_valid_date_string`: 9999/0001 valid.

## Mercury
Low, max 65536, ek-ek call, 2 round kul 18,333 token (R1 9,607 + R2 8,726).
R1 overlay: test 28/31 PASS (import path `from pipeline import posting` invented — asal pattern `sys.path.insert(...); import posting`). 3 FAIL: AIza prefix bacha, telegram token leak, missing-file basename test/code mel nahi. Regression: `_posting_scrub` mein `access_token` key drop ki jagah [REDACTED] value ke saath bachi.
R2 as-is **reject**: invented signature (`_ig_sanitize_status(text)` token param gayab, `_posting_scrub(data)` secrets gayab, thumbnail raise + `media_path` invented). Sirf iraada liya:
- AIza regex `AIza[0-9A-Za-z_-]{35}` jaancha — poora redact PASS.
- Telegram regex `\d{8,10}:[A-Za-z0-9_-]{35}` FAIL (test token 37 char); adapted `{30,}` PASS — apply lane yahi rakhe.
- Missing-file error mein basename (poora path nahi), return dict shape barkarar, raise nahi.
- `access_token` key poori drop wapas.

## Overlay jaanch (asal code untouched, network-zero)
Probe dobara R1 code par: fake jpg error, real jpg planned, jpeg-in-png error, missing path leak band, gsk/AIza redact (AIza prefix R2 iraade se), bidi strip + Devanagari ZWJ barkarar, URL userinfo redact, surrogate crash nahi, scrub bytes/set/cycle band, date 9999 invalid 2026 valid.

## Behaviour / apply notes
- Thumbnail magic bytes + extension mel lazmi; symlink/hardlink refuse (Windows hardlink st_nlink jaanch apply lane kare).
- Saal seema 2000-2100 — yt_analytics purani date maange toh error, owner ko batana.
- Scrub depth cap 20 + cycle marker; tuple list banta hai (asal vyavhaar).
- Test import path asal repo pattern rakho.

## NOT VERIFIED
Asal YT/IG API, asal thumbnail upload, Windows symlink/hardlink, live kuch nahi. Posting taale band.

---

## Mercury R1 jawab (verbatim)

```python
# pipeline/posting.py — hardened replacements for specified functions
# (only the four functions below are changed; all other code remains untouched)

import os
import re
import datetime
from pathlib import Path  # for safe basename extraction

# ---- constants (unchanged) ----
MAX_THUMBNAIL_BYTES = 2 * 1024 * 1024
_THUMBNAIL_MIME = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
}
_VIDEO_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")

# ---- additional constants for hardening ----
_MAX_SCRUB_DEPTH = 20
_SCRUB_MAX_DEPTH_MSG = "[MAX_DEPTH]"
_BIDI_ZERO_WIDTH_RE = re.compile(
    "[\u202A-\u202E\u2066-\u2069\u200E\u200F\u061C\uFEFF]"
)
_SURROGATE_RE = re.compile("[\ud800-\udfff]")  # lone surrogates


def _thumbnail_plan(thumbnail_path):
    """Thumbnail jaanch bina network ke: file, size (<=2MB), format.
    Wapas {status: planned|error, bytes, content_type, error?}."""
    if thumbnail_path is None:
        return None
    if not isinstance(thumbnail_path, str) or not thumbnail_path:
        return {"status": "error", "error": "thumbnail_path string hona chahiye"}

    ext = os.path.splitext(thumbnail_path)[1].lower()
    mime = _THUMBNAIL_MIME.get(ext)
    if mime is None:
        return {"status": "error", "error": "thumbnail format sirf jpg/png/gif chalega"}

    # Refuse symlinks (security)
    if os.path.islink(thumbnail_path):
        return {"status": "error", "error": "thumbnail symlink nahi ho sakta"}

    # Refuse hardlinks (st_nlink > 1)
    try:
        st = os.stat(thumbnail_path)
    except OSError:
        return {"status": "error", "error": "thumbnail file nahi mili"}
    if st.st_nlink > 1:
        return {"status": "error", "error": "thumbnail hardlink nahi ho sakta"}

    if not os.path.isfile(thumbnail_path):
        # Do not leak full path; only basename or generic
        base = os.path.basename(thumbnail_path) if thumbnail_path else ""
        return {"status": "error", "error": f"thumbnail file nahi mili: {base}"}

    try:
        size = st.st_size
    except AttributeError:
        try:
            size = os.path.getsize(thumbnail_path)
        except OSError:
            return {"status": "error", "error": "thumbnail size nahi mila"}

    if size == 0:
        return {"status": "error", "error": "thumbnail file khaali hai"}
    if size > MAX_THUMBNAIL_BYTES:
        return {"status": "error", "bytes": size,
                "error": f"thumbnail 2 MB se bada hai ({size} bytes)"}

    # Verify magic bytes (first few bytes) against extension
    try:
        with open(thumbnail_path, "rb") as f:
            header = f.read(8)
    except OSError:
        return {"status": "error", "error": "thumbnail read nahi ho saka"}

    # Expected magic per extension
    if ext in (".jpg", ".jpeg"):
        if not header.startswith(b"\xff\xd8\xff"):
            return {"status": "error", "error": "thumbnail content JPEG nahi hai"}
    elif ext == ".png":
        if not header.startswith(b"\x89PNG\r\n\x1a\n"):
            return {"status": "error", "error": "thumbnail content PNG nahi hai"}
    elif ext == ".gif":
        if not header.startswith(b"GIF8"):
            return {"status": "error", "error": "thumbnail content GIF nahi hai"}

    return {"status": "planned", "bytes": size, "content_type": mime,
            "path": thumbnail_path}


def _posting_redact(text, secrets):
    """Redact secrets from a string (unchanged from original)."""
    if not isinstance(text, str):
        return text
    for s in secrets:
        if s:
            text = text.replace(s, "[REDACTED]")
    return text


def _posting_env_nonempty(name):
    v = os.environ.get(name)
    if v is None:
        return None
    v = v.strip()
    return v if v else None


def _posting_all_secrets():
    secrets = []
    def add(v):
        if v is None:
            return
        stripped = v.strip() if isinstance(v, str) else v
        if stripped:
            secrets.append(stripped)
            if v != stripped:
                secrets.append(v)
    for c in CHANNELS:
        for prefix in ("YT_REFRESH_", "IG_TOKEN_"):
            add(os.environ.get(prefix + c.upper()))
    for name in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "YOUTUBE_API_KEY"):
        add(os.environ.get(name))
    return secrets


def _posting_scrub(obj, secrets, _depth=0, _seen=None):
    """Recursively scrub secrets from dict/list/tuple/set/frozenset/bytes/str.
    Depth limited, cyclic-safe, never crashes on evil structures."""
    if _depth > _MAX_SCRUB_DEPTH:
        return _SCRUB_MAX_DEPTH_MSG
    if _seen is None:
        _seen = set()

    # Handle bytes: encode secrets to bytes and replace
    if isinstance(obj, bytes):
        result = obj
        for s in secrets:
            if isinstance(s, str):
                s_bytes = s.encode("utf-8", errors="ignore")
            elif isinstance(s, bytes):
                s_bytes = s
            else:
                continue
            if s_bytes:
                result = result.replace(s_bytes, b"[REDACTED]")
        return result

    # Handle str
    if isinstance(obj, str):
        return _posting_redact(obj, secrets)

    # Handle dict
    if isinstance(obj, dict):
        # Avoid cycles
        obj_id = id(obj)
        if obj_id in _seen:
            return "[CYCLE]"
        _seen.add(obj_id)
        result = {}
        for k, v in obj.items():
            # Scrub keys if they are strings
            new_k = _posting_redact(k, secrets) if isinstance(k, str) else k
            result[new_k] = _posting_scrub(v, secrets, _depth + 1, _seen)
        _seen.discard(obj_id)
        return result

    # Handle list
    if isinstance(obj, list):
        obj_id = id(obj)
        if obj_id in _seen:
            return "[CYCLE]"
        _seen.add(obj_id)
        result = [_posting_scrub(item, secrets, _depth + 1, _seen) for item in obj]
        _seen.discard(obj_id)
        return result

    # Handle tuple -> return list (as original)
    if isinstance(obj, tuple):
        obj_id = id(obj)
        if obj_id in _seen:
            return "[CYCLE]"
        _seen.add(obj_id)
        result = [_posting_scrub(item, secrets, _depth + 1, _seen) for item in obj]
        _seen.discard(obj_id)
        return result

    # Handle set
    if isinstance(obj, set):
        obj_id = id(obj)
        if obj_id in _seen:
            return "[CYCLE]"
        _seen.add(obj_id)
        result = {_posting_scrub(item, secrets, _depth + 1, _seen) for item in obj}
        _seen.discard(obj_id)
        return result

    # Handle frozenset
    if isinstance(obj, frozenset):
        obj_id = id(obj)
        if obj_id in _seen:
            return "[CYCLE]"
        _seen.add(obj_id)
        result = frozenset(_posting_scrub(item, secrets, _depth + 1, _seen) for item in obj)
        _seen.discard(obj_id)
        return result

    # Other types: return as is
    return obj


def _posting_valid_date_string(s):
    """Validate date string YYYY-MM-DD with year between 2000 and 2100 inclusive."""
    if not isinstance(s, str) or len(s) != 10:
        return False
    if s[4] != '-' or s[7] != '-':
        return False
    try:
        d = datetime.date.fromisoformat(s)
    except ValueError:
        return False
    if not (2000 <= d.year <= 2100):
        return False
    return True


def _ig_sanitize_status(text, token=None):
    """Sanitize status text: redact secrets, strip bidi/zero-width, handle lone surrogates."""
    try:
        s = str(text)
    except Exception:
        return ""

    # Replace lone surrogates with U+FFFD
    s = _SURROGATE_RE.sub("\ufffd", s)

    # Redact provided token
    if token:
        s = s.replace(token, "[REDACTED]")

    # Redact known secret patterns
    # gsk_ (OpenAI), ghp_ (GitHub), AIza (Google API key), telegram bot token
    s = re.sub(
        r"\b(?:gsk_[A-Za-z0-9_-]{20,}|ghp_[A-Za-z0-9]{36}|AIza[A-Za-z0-9_-]{35})\b",
        "[REDACTED]", s, flags=re.IGNORECASE)
    # Telegram bot token: digits:alphanumeric (typical)
    s = re.sub(
        r"\b\d{6,10}:[A-Za-z0-9_-]{35}\b",
        "[REDACTED]", s, flags=re.IGNORECASE)
    # URL userinfo: scheme://user:pass@host
    s = re.sub(
        r"(?i)([a-z][a-z0-9+.-]*://)([^/@\s]+)@",
        r"\1[REDACTED]@", s)

    # Existing keyword-based redaction
    s = re.sub(
        r"\b(?:token|access_token|secret|password|passwd|apikey|api_key)\b"
        r"\s*(?:=|:)?\s*\S+",
        "[REDACTED]", s, flags=re.IGNORECASE)
    s = re.sub(
        r"\b(?:token|access_token|secret|password|passwd|apikey|api_key)\b",
        "[REDACTED]", s, flags=re.IGNORECASE)

    # Remove bidi and zero-width characters, but preserve ZWJ (U+200D) and ZWNJ (U+200C)
    s = _BIDI_ZERO_WIDTH_RE.sub("", s)
    # Also remove other zero-width spaces (U+200B, U+200C? Actually U+200C is ZWNJ, keep it)
    # We'll keep U+200C and U+200D, remove U+200B, U+200E, U+200F, etc.
    s = re.sub("[\u200B\u200E\u200F\u202A-\u202E\u2066-\u2069\u061C\uFEFF]", "", s)

    return s[:200]
```

---

## Unit Tests

```python
# pipeline/tests/test_posting_hardening_15dec.py

import unittest
import os
import tempfile
import shutil
from pathlib import Path

# Import the module under test
from pipeline import posting


class TestThumbnailPlan(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmpdir, ignore_errors=True)

    def _write_file(self, name, content, mode="wb"):
        path = os.path.join(self.tmpdir, name)
        with open(path, mode) as f:
            f.write(content)
        return path

    def test_missing_file_error_does_not_leak_path(self):
        # Use a path with a fake secret directory
        fake_path = "/home/secretuser/private/thumb.jpg"
        result = posting._thumbnail_plan(fake_path)
        self.assertEqual(result["status"], "error")
        self.assertNotIn("/home/secretuser", result["error"])
        # Should contain only basename or generic
        self.assertIn("thumb.jpg", result["error"])

    def test_plain_text_jpg_rejected(self):
        path = self._write_file("thumb.jpg", b"this is not a jpeg")
        result = posting._thumbnail_plan(path)
        self.assertEqual(result["status"], "error")
        self.assertIn("JPEG", result["error"])

    def test_jpeg_bytes_with_png_extension_rejected(self):
        # Valid JPEG header but .png extension
        jpeg_header = b"\xff\xd8\xff\xe0\x00\x10JFIF"
        path = self._write_file("thumb.png", jpeg_header)
        result = posting._thumbnail_plan(path)
        self.assertEqual(result["status"], "error")
        self.assertIn("PNG", result["error"])

    def test_valid_jpeg_planned(self):
        jpeg_header = b"\xff\xd8\xff\xe0\x00\x10JFIF"
        path = self._write_file("thumb.jpg", jpeg_header)
        result = posting._thumbnail_plan(path)
        self.assertEqual(result["status"], "planned")
        self.assertEqual(result["content_type"], "image/jpeg")
        self.assertEqual(result["bytes"], len(jpeg_header))

    def test_symlink_refused(self):
        real = self._write_file("real.jpg", b"\xff\xd8\xff\xe0\x00\x10JFIF")
        link = os.path.join(self.tmpdir, "link.jpg")
        os.symlink(real, link)
        result = posting._thumbnail_plan(link)
        self.assertEqual(result["status"], "error")
        self.assertIn("symlink", result["error"])

    def test_hardlink_refused(self):
        real = self._write_file("real.jpg", b"\xff\xd8\xff\xe0\x00\x10JFIF")
        hard = os.path.join(self.tmpdir, "hard.jpg")
        os.link(real, hard)
        result = posting._thumbnail_plan(hard)
        self.assertEqual(result["status"], "error")
        self.assertIn("hardlink", result["error"])

    def test_zero_byte_rejected(self):
        path = self._write_file("empty.jpg", b"")
        result = posting._thumbnail_plan(path)
        self.assertEqual(result["status"], "error")
        self.assertIn("khaali", result["error"])

    def test_too_large_rejected(self):
        # Create a file > 2MB
        path = os.path.join(self.tmpdir, "big.jpg")
        with open(path, "wb") as f:
            f.write(b"\xff\xd8\xff\xe0\x00\x10JFIF")
            f.seek(posting.MAX_THUMBNAIL_BYTES)  # set size
            f.write(b"\x00")
        result = posting._thumbnail_plan(path)
        self.assertEqual(result["status"], "error")
        self.assertIn("2 MB", result["error"])


class TestIgSanitizeStatus(unittest.TestCase):
    def test_gsk_token_redacted(self):
        s = "my key is gsk_FAKE23def456ghi789jkl012"
        out = posting._ig_sanitize_status(s)
        self.assertNotIn("gsk_", out)
        self.assertIn("[REDACTED]", out)

    def test_ghp_token_redacted(self):
        s = "token ghp_abcdefghijklmnopqrstuvwxyz123456"
        out = posting._ig_sanitize_status(s)
        self.assertNotIn("ghp_", out)
        self.assertIn("[REDACTED]", out)

    def test_google_api_key_redacted(self):
        s = "key AIzaFAKE234567890abcdefghijklmnopqrstuvwxyz"
        out = posting._ig_sanitize_status(s)
        self.assertNotIn("AIza", out)
        self.assertIn("[REDACTED]", out)

    def test_telegram_bot_token_redacted(self):
        s = "bot 123456789:FAKE4x5y6z7w8v9u0t1s2r3q4p5o6n7m8l9k0j"
        out = posting._ig_sanitize_status(s)
        self.assertNotIn("123456789", out)
        self.assertIn("[REDACTED]", out)

    def test_url_userinfo_redacted(self):
        s = "https://user:pass123@example.com/path"
        out = posting._ig_sanitize_status(s)
        self.assertNotIn("user:pass123", out)
        self.assertIn("[REDACTED]", out)

    def test_bidi_removed(self):
        s = "hello\u202Eworld"
        out = posting._ig_sanitize_status(s)
        self.assertNotIn("\u202E", out)
        self.assertIn("hello", out)
        self.assertIn("world", out)

    def test_zero_width_removed_except_zwj_zwnj(self):
        s = "a\u200Bb\u200Ec\u200Fd\u200De\u200Cf"
        out = posting._ig_sanitize_status(s)
        # U+200B, U+200E, U+200F removed
        self.assertNotIn("\u200B", out)
        self.assertNotIn("\u200E", out)
        self.assertNotIn("\u200F", out)
        # U+200D (ZWJ) and U+200C (ZWNJ) preserved
        self.assertIn("\u200D", out)
        self.assertIn("\u200C", out)

    def test_lone_surrogate_replaced(self):
        s = "bad\ud800char"
        out = posting._ig_sanitize_status(s)
        self.assertNotIn("\ud800", out)
        self.assertIn("\ufffd", out)

    def test_normal_hindi_preserved(self):
        s = "नमस्ते दुनिया"
        out = posting._ig_sanitize_status(s)
        self.assertEqual(out, s)


class TestPostingScrub(unittest.TestCase):
    def test_bytes_scrubbed(self):
        secrets = ["token"]
        obj = b"token abc"
        out = posting._posting_scrub(obj, secrets)
        self.assertEqual(out, b"[REDACTED] abc")

    def test_set_scrubbed(self):
        secrets = ["secret"]
        obj = {"secret value", "other"}
        out = posting._posting_scrub(obj, secrets)
        self.assertIn("[REDACTED] value", out)
        self.assertIn("other", out)

    def test_frozenset_scrubbed(self):
        secrets = ["secret"]
        obj = frozenset(["secret value", "other"])
        out = posting._posting_scrub(obj, secrets)
        self.assertIsInstance(out, frozenset)
        self.assertIn("[REDACTED] value", out)
        self.assertIn("other", out)

    def test_recursion_depth_cap(self):
        # Create a deeply nested list
        obj = []
        for _ in range(30):
            obj = [obj]
        secrets = ["x"]
        out = posting._posting_scrub(obj, secrets)
        # Should not crash, should contain depth marker somewhere
        self.assertIn("[MAX_DEPTH]", str(out))

    def test_cyclic_reference_no_crash(self):
        obj = []
        obj.append(obj)
        secrets = ["x"]
        out = posting._posting_scrub(obj, secrets)
        # Should not raise RecursionError or infinite loop
        self.assertIn("[CYCLE]", str(out))

    def test_non_string_key_scrubbed_values(self):
        secrets = ["secret"]
        obj = {1: "secret value"}
        out = posting._posting_scrub(obj, secrets)
        self.assertEqual(out[1], "[REDACTED] value")

    def test_normal_dict_scrubbed(self):
        secrets = ["token"]
        obj = {"key": "token abc", "nested": {"a": "token"}}
        out = posting._posting_scrub(obj, secrets)
        self.assertEqual(out["key"], "[REDACTED] abc")
        self.assertEqual(out["nested"]["a"], "[REDACTED]")


class TestPostingValidDateString(unittest.TestCase):
    def test_year_9999_invalid(self):
        self.assertFalse(posting._posting_valid_date_string("9999-12-31"))

    def test_year_0001_invalid(self):
        self.assertFalse(posting._posting_valid_date_string("0001-01-01"))

    def test_year_2000_valid(self):
        self.assertTrue(posting._posting_valid_date_string("2000-01-01"))

    def test_year_2100_valid(self):
        self.assertTrue(posting._posting_valid_date_string("2100-12-31"))

    def test_year_2101_invalid(self):
        self.assertFalse(posting._posting_valid_date_string("2101-01-01"))

    def test_year_1999_invalid(self):
        self.assertFalse(posting._posting_valid_date_string("1999-12-31"))

    def test_malformed_invalid(self):
        self.assertFalse(posting._posting_valid_date_string("2024-13-01"))
        self.assertFalse(posting._posting_valid_date_string("2024-01-32"))
        self.assertFalse(posting._posting_valid_date_string("2024/01/01"))
        self.assertFalse(posting._posting_valid_date_string("2024-1-1"))


if __name__ == "__main__":
    unittest.main()
```

---

## Behaviour-change list

1. **Thumbnail validation** now verifies actual file content via magic bytes, so files with mismatched extension/content are rejected (previously only extension was checked).
2. **Symlink and hardlink** thumbnail files are now refused.
3. **Thumbnail error messages** no longer include the full filesystem path; only the basename or a generic message is shown.
4. **Status sanitization** now redacts additional secret patterns: OpenAI `gsk_` keys, Google `AIza` API keys, Telegram bot tokens, and URL userinfo (`scheme://user:pass@`).
5. **Bidi and zero-width characters** (e.g., U+202E, U+200B, U+200E) are stripped from status text, except Devanagari ZWJ (U+200D) and ZWNJ (U+200C) which are preserved.
6. **Lone surrogates** in status text are replaced with U+FFFD (replacement character) to avoid encoding crashes.
7. **Scrub function** now handles `bytes`, `set`, and `frozenset` objects, and has a recursion depth limit (20) plus cycle detection to prevent infinite recursion or crashes on malicious structures.
8. **Date validation** now restricts years to 2000–2100 inclusive; dates outside this range are rejected.

---

## NOT VERIFIED list

- The code has not been executed against the actual repository; it is provided as a static patch.
- We assume the module structure and global variables (`CHANNELS`, etc.) match the original file.
- We have not verified that the network-calling code remains unchanged; only the four specified functions were modified.
- Integration with real YouTube/Instagram APIs has not been tested.
- The performance impact of reading magic bytes (first 8 bytes) on large thumbnail files has not been benchmarked, though it should be negligible.
- The exact behavior of `_posting_scrub` on tuples (returning a list) is preserved from the original, but this may be unexpected for callers expecting a tuple.

---

## Mercury R2 jawab (verbatim, as-is reject — iraada upar)

Yahan chaar fixes hain — teen FAIL + ek regression. Code aur tests dono de raha hoon.

---

## Fix 1: `_ig_sanitize_status` — Google API key + Telegram bot token

```python
import re

def _ig_sanitize_status(text):
    """Redact Google API keys and Telegram bot tokens from status text."""
    if not text:
        return text

    # Google API key: AIza + 35 chars [A-Za-z0-9_-]
    text = re.sub(r'AIza[0-9A-Za-z_-]{35}', '<redacted>', text)

    # Telegram bot token: 8-10 digits + ':' + 35 chars [A-Za-z0-9_-]
    text = re.sub(r'\b\d{8,10}:[A-Za-z0-9_-]{35}\b', '<redacted>', text)

    return text
```

**Kya galat tha:** Google key regex mein `AIza` prefix match se bahar tha (ya partial match ho raha tha), isliye `AIza` bach raha tha. Telegram pattern mein `_` aur `-` character class mein nahi the, ya boundaries galat thin, isliye match hi nahi hua.

---

## Fix 2: `_posting_scrub` — regression fix (access_token drop)

```python
def _posting_scrub(data):
    """Recursively scrub sensitive data from posting payload.
    Drops access_token keys entirely; sanitizes string values.
    """
    if not isinstance(data, dict):
        return data

    scrubbed = {}
    for key, value in data.items():
        if key == 'access_token':
            continue  # drop entirely — asal vyavhaar
        if isinstance(value, dict):
            scrubbed[key] = _posting_scrub(value)
        elif isinstance(value, str):
            scrubbed[key] = _ig_sanitize_status(value)
        else:
            scrubbed[key] = value

    return scrubbed
```

**Kya galat tha:** Tumhare code mein `access_token` key `[REDACTED]` value ke saath bachi rahi. Asal code key ko poori tarah drop karta tha. Ab `continue` se key completely hat jaati hai.

---

## Fix 3: `_thumbnail_plan` — missing-file error mein basename

```python
# _thumbnail_plan ka sirf missing-file hissa:

if not os.path.exists(media_path):
    basename = os.path.basename(media_path)
    raise FileNotFoundError(f'thumbnail file "{basename}" nahi mili')
```

**Kya galat tha:** Code generic `"thumbnail file nahi mili"` deta tha, jabki test `"thumb.jpg"` basename expect karta hai. Ab error message mein basename aayega, poora path nahi.

---

## Tests — sirf in 4 cases ke liye

```python
def test_ig_sanitize_status_google_api_key():
    """Google API key fully redacted hona chahiye, AIza prefix samet."""
    result = _ig_sanitize_status("key AIzaFAKECDEFGHIJKLMNOPQRSTUVWXYZ0123456")
    assert result == "key <redacted>"


def test_ig_sanitize_status_telegram_bot_token():
    """Telegram bot token fully redacted hona chahiye."""
    result = _ig_sanitize_status("bot 123456789:FAKE4x5y6z7w8v9u0t1s2r3q4p5o6n7m8l9k0j")
    assert result == "bot <redacted>"


def test_thumbnail_plan_missing_file_basename():
    """Missing file error mein basename hona chahiye, poora path nahi."""
    with pytest.raises(FileNotFoundError) as excinfo:
        _thumbnail_plan("/tmp/nonexistent/thumb.jpg")
    assert "thumb.jpg" in str(excinfo.value)
    assert "/tmp/nonexistent/" not in str(excinfo.value)


def test_posting_scrub_drops_access_token():
    """access_token key entirely drop honi chahiye, [REDACTED] value ke saath nahi."""
    data = {
        "status": "check this out",
        "access_token": "supersecret",
        "nested": {"access_token": "inner_secret", "keep": "value"}
    }
    result = _posting_scrub(data)
    assert "access_token" not in result
    assert "access_token" not in result["nested"]
    assert result["status"] == "check this out"
    assert result["nested"]["keep"] == "value"
```

---

**Note:** `_thumbnail_plan` mein `import os` pehle se hai to theek, warna add karo. Baaki functions mein `import re` zaroori hai.
