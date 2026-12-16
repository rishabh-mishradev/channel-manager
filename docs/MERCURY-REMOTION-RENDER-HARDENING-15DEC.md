# Mercury draft — remotion_render semantic hardening (15 Dec 2026)

Status: DRAFT ONLY, asal pipeline apply nahi kiya. Naye cycle ka 5th unapplied draft (4 pehle + ye); 10 par ya repeat gap par apply lane chalegi.

## Gap (Muse probe se sabit, repeat nahi)
`pipeline/remotion_render.py` par dedicated semantic hardening draft pehle nahi tha (props contract pehle apply ho chuka, ye uske aage ka hai).
- Subprocess env secret leak: proc_env os.environ se, _SECRET_WORDS sirf token/secret/password/api_key/apikey/authorization — GROQ_API, AWS_ACCESS_KEY_ID, SUPABASE_SERVICE_ROLE_KEY, DATABASE_URL, SESSION_COOKIE, PRIVATE_KEY, BEARER, AUTH filter se nikal kar Remotion subprocess ko jaate the. Caller ka env= bhi proc_env ka base nahi tha.
- _contains_secret_key tuple ke andar chhupa dict nahi pakadta tha; props string value mein secret assignment argv par jaata tha.
- _scrub gsk_/ghp_/AIza/Bearer/URL-userinfo leak karta tha.
- BeforeAfter beforeSrc == afterSrc (ek hi photo dono taraf) PASS — nakli before-after.
- Text props mein bidi U+202E PASS.
- out_mp4 parent symlink/hardlink overwrite jaanch nahi thi; dry-run command mein absolute path.
- WordCaption pehla shabd start=60 PASS.

## Mercury rounds (low, max 65536, ek-ek call, kul 148,506 token)
- R1: 45,221 token. Overlay 36 test, 30 PASS, 6 ERROR (render-path, installed gate mock nahi).
- R2 corrected: 55,092 token. Overlay 47 test, 38 PASS, 2 FAIL (_scrub poori tail kha gaya), 7 ERROR (test over-mock mkstemp MagicMock fd).
- R3 corrected: 48,193 token. Sirf _scrub value-seema + test asal temp file.
- R1/R2 code chook jo pakdi gayi: _scrub assignment value leak ("api_key=[REDACTED]supersecretvalue"), REMOTION_ENABLED "TRUE"/True par gate dheela, WordCaption malformed par TypeError/KeyError crash, env filter naam-soochi (FOO_KEY/DSN/COOKIE nikalte the), _norm_src lstrip("./") galat. Sab R2/R3 mein sudhre.

## Overlay jaanch (offline /tmp, asal code untouched)
- R3 naya test **49/49 PASS**.
- Muse probe dobara: scrub token/password/api_key sab value-samet redact, baaki text bacha; gsk_/URL-userinfo/Bearer redact; enabled sirf exact "true" (TRUE/True/1/None sab False); same-src case-variant reject; bidi reject, Devanagari ZWJ conjunct barkarar; WordCaption start=60 reject, start=0.2 pass, malformed ValueError crash nahi; valid BeforeAfter pass; dry-run barkarar.
- Diff sirf remotion_render.py ke andar, naam/signature/return shape barkarar.

## Behaviour (apply par)
- Subprocess env caller env se, segment-based secret filter (key/token/secret/password/credential/auth/session/cookie/private/bearer/dsn/pat aadi); PATH/HOME/NODE_ENV barkarar. "auth" hisse wala aam naam (AUTHOR jaisa) bhi rukega — jaan-bujh kar.
- BeforeAfter ek hi file dono taraf reject (case-insensitive); text bidi/zero-width reject, ZWNJ/ZWJ allow.
- WordCaption pehla shabd 0..1s ke andar lazmi; kul 120s seema barkarar.
- out_mp4 parent symlink resolve hokar asal jagah likhega, hardlink overwrite reject; dry-run command diya gaya path dikhayega, absolute nahi.

## NOT VERIFIED
Asal Remotion render/node_modules/Chromium, Windows laptop, asal caption timing par 1s seema calibration, public/ src asal file maujoodgi. Kuch post/push/deploy/network nahi, posting taale band.

---
# Mercury R3 output (poora module + test file)
**Saar:** Do fix kiye — (1) `_SECRET_ASSIGN_RE` value capture `[^\n,;]*` → `\S*` kiya taaki redaction sirf agle whitespace tak ho aur baaki text bache; (2) test render-path mein `mkstemp`/`isfile`/`getsize`/`open`/`replace` ke mock hata kar asal temp file + asal MP4 verification use kiya, sirf `status()` aur `subprocess.run` mocked hain.

```python
"""Remotion template wiring — hardened version.

Behaviour is unchanged except stricter validation, secret scrubbing,
atomic MP4 verification, and a clean error-dict return path.
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Mapping


ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "remotion")
COMPOSITIONS = ("HookCard", "WordCaption", "BeforeAfter")

_SECRET_WORDS = (
    "token", "secret", "password", "api_key", "apikey", "authorization",
    "groq", "aws_access_key", "supabase_service_role", "database_url",
    "session_cookie", "private_key", "bearer", "auth",
    "credential", "credentials", "dsn", "pat", "cookie", "session",
    "private", "access_key", "service_role", "connection_string",
)

# Segment-based secret detection for env var / prop key names.
# Split on _ or -, then check if any segment is a known secret indicator.
_SECRET_SEGMENTS = {
    "key", "token", "secret", "password", "credential", "credentials",
    "auth", "authorization", "session", "cookie", "cookies",
    "private", "bearer", "dsn", "pat", "apikey", "api",
    "groq", "supabase", "aws", "access", "service", "role",
    "database", "url", "connection",
}

# Regex for secret-looking assignments in strings (handles _ - and no separator).
# Captures the value after the separator so it can be redacted too.
# Value stops at the next whitespace so surrounding text is preserved.
_SECRET_ASSIGN_RE = re.compile(
    r"(?i)\b(" + "|".join(
        re.escape(w).replace("\\_", "[_-]?") for w in _SECRET_WORDS
    ) + r")\b([=:])(\S*)"
)

# Regex for known API key formats
_API_KEY_RE = re.compile(r"\b(gsk_|ghp_|AIza)[A-Za-z0-9_-]{10,}")

# Bidi control characters (blocked)
_BIDI_CONTROL = set(range(0x202A, 0x202F)) | set(range(0x2066, 0x206A))
# Zero-width characters that are blocked (ZWNJ/ZWJ are allowed)
_ZERO_WIDTH_BLOCKED = {0x200B, 0xFEFF}


def _normalize_env(env):
    if env is None:
        return dict(os.environ)
    if isinstance(env, Mapping):
        result = {}
        for k, v in env.items():
            if not isinstance(k, str):
                continue
            if not isinstance(v, str):
                v = str(v)
            result[k] = v
        return result
    raise ValueError("env must be a mapping or None")


def _is_secret_name(name):
    """Segment-based check: does this env/prop name look like a secret?

    Note: the substring check for "auth" intentionally also blocks names
    like AUTHOR or AUTHENTICATION — that is acceptable over-blocking.
    """
    kl = name.lower().replace("-", "_")
    segments = kl.split("_")
    return any(seg in _SECRET_SEGMENTS for seg in segments) or "auth" in kl


def _contains_secret_key(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(k, str) and _is_secret_name(k):
                return True
            if _contains_secret_key(v):
                return True
    elif isinstance(obj, (list, tuple)):
        return any(_contains_secret_key(x) for x in obj)
    elif isinstance(obj, str):
        if _SECRET_ASSIGN_RE.search(obj):
            return True
        if _API_KEY_RE.search(obj):
            return True
    return False


def _scrub(text):
    if not text:
        return ""
    # Redact common secret-looking assignments (preserve separator, redact value)
    text = _SECRET_ASSIGN_RE.sub(lambda m: m.group(1) + m.group(2) + "[REDACTED]", text)
    # Redact API key formats
    text = re.sub(r"\bgsk_[A-Za-z0-9_-]{10,}\b", "gsk_[REDACTED]", text)
    text = re.sub(r"\bghp_[A-Za-z0-9]{36,}\b", "ghp_[REDACTED]", text)
    text = re.sub(r"\bAIza[A-Za-z0-9_-]{20,}\b", "AIza[REDACTED]", text)
    # Redact Bearer tokens
    text = re.sub(r"(?i)\bBearer\s+\S+", "Bearer [REDACTED]", text)
    # Redact URL userinfo
    text = re.sub(r"(?i)([a-z][a-z0-9+.-]*://)[^/@\s]+@", r"\1[REDACTED]@", text)
    return text[-400:]


def status(env=None):
    env = _normalize_env(env)

    installed = False
    bin_path = os.path.join(ROOT, "node_modules", ".bin", "remotion")
    if os.path.exists(bin_path):
        if os.path.islink(bin_path):
            real = os.path.realpath(bin_path)
            nm_root = os.path.join(ROOT, "node_modules")
            installed = real.startswith(nm_root + os.sep)
        else:
            installed = os.path.isfile(bin_path)

    # Exact string "true" only — no case-insensitive, no truthy coercion.
    enabled_val = env.get("REMOTION_ENABLED")
    enabled = enabled_val == "true"

    return {
        "project": os.path.isdir(os.path.join(ROOT, "src")),
        "node": bool(shutil.which("node")),
        "installed": installed,
        "enabled": enabled,
        "compositions": list(COMPOSITIONS),
        "note": (
            "taiyaar hai"
            if installed
            else "node_modules nahi hai — ek baar haath se: "
            "cd remotion && npm install (Chromium pehle render "
            "par download hoga)"
        ),
    }


# --- composition-wise props contract (15 Dec draft apply) ---
import math as _math
_HEX6 = re.compile(r"^#[0-9a-fA-F]{6}$")
_SRC_OK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*(/[A-Za-z0-9][A-Za-z0-9._-]*)*\.(jpg|jpeg|png|webp)$", re.I)
_DEFAULTS = {
    "HookCard": {"title": "Hook yahan likho", "subtitle": "", "channel": "SnapBakchod", "accent": "#f5c518"},
    "WordCaption": {"words": [{"word": "ek", "start": 0, "end": 0.6}, {"word": "shabd", "start": 0.6, "end": 1.2}], "accent": "#f5c518"},
    "BeforeAfter": {"beforeLabel": "BEFORE", "afterLabel": "AFTER", "accent": "#f5c518"},
}

def _pstr(p, k, comp, maxlen, allow_empty=False):
    v = p[k]
    if not isinstance(v, str):
        raise ValueError(f"[{comp}] {k} saaf string hona chahiye")
    for c in v:
        o = ord(c)
        if o < 32 or o == 127 or o in _BIDI_CONTROL or o in _ZERO_WIDTH_BLOCKED:
            raise ValueError(f"[{comp}] {k} mein control/bidi/zero-width characters nahi ho sakte")
    if not allow_empty and not v.strip():
        raise ValueError(f"[{comp}] {k} khaali nahi ho sakta")
    if len(v) > maxlen:
        raise ValueError(f"[{comp}] {k} {maxlen} akshar se bada hai")

def _paccent(p, comp):
    if not isinstance(p["accent"], str) or not _HEX6.match(p["accent"]):
        raise ValueError(f"[{comp}] accent #RRGGBB hex hona chahiye")

def _norm_src(s):
    # Only strip the exact "./" prefix — never lstrip("./") which
    # also eats leading dots from hidden files like ".hidden/a.jpg".
    if s.startswith("./"):
        s = s[2:]
    return s.lower()

def validate_props(composition, props):
    """Merged props lautata hai; galat par ValueError. BeforeAfter src
    par default NAHI — khaali card nakli output hoga."""
    if composition not in _DEFAULTS:
        raise ValueError(f"composition {composition!r} nahi hai")
    if props is None:
        props = {}
    if not isinstance(props, dict):
        raise ValueError("props must be a dict or None")
    known = set(_DEFAULTS[composition]) | ({"beforeSrc", "afterSrc"} if composition == "BeforeAfter" else set())
    unknown = set(props) - known
    if unknown:
        raise ValueError(f"[{composition}] unknown prop(s): {sorted(map(str, unknown))}")
    p = dict(_DEFAULTS[composition]); p.update(props)
    _paccent(p, composition)
    if composition == "HookCard":
        _pstr(p, "title", composition, 60); _pstr(p, "subtitle", composition, 140, True); _pstr(p, "channel", composition, 40)
    elif composition == "WordCaption":
        words = p["words"]
        if not isinstance(words, list) or not words or len(words) > 400:
            raise ValueError("[WordCaption] words 1..400 ki list honi chahiye")
        # Shape check first (before any indexing into word dicts)
        for i, w in enumerate(words):
            if not isinstance(w, dict) or set(w) != {"word", "start", "end"}:
                raise ValueError(f"[WordCaption] words[{i}] mein sirf word/start/end hon")
        # Type check for start/end on all words
        for i, w in enumerate(words):
            s, e = w["start"], w["end"]
            if any(isinstance(x, bool) or not isinstance(x, (int, float)) or not _math.isfinite(x) for x in (s, e)):
                raise ValueError(f"[WordCaption] words[{i}] start/end finite number hon")
        # First-start tolerance: real captions may begin slightly after 0
        # (e.g. 0.2s) so allow up to 1.0s.
        if not (0 <= words[0]["start"] <= 1.0):
            raise ValueError("[WordCaption] pehla shabd start 0..1s ke andar hona chahiye")
        prev = 0.0
        for i, w in enumerate(words):
            _pstr(w, "word", composition, 30)
            s, e = w["start"], w["end"]
            if s < prev or e <= s or e - s > 10:
                raise ValueError(f"[WordCaption] words[{i}] sorted, overlap-free, 0<duration<=10s ho")
            prev = e
        if prev > 120:
            raise ValueError("[WordCaption] kul duration 120s se bada hai")
    else:
        _pstr(p, "beforeLabel", composition, 24); _pstr(p, "afterLabel", composition, 24)
        for k in ("beforeSrc", "afterSrc"):
            v = p.get(k)
            if not isinstance(v, str) or not _SRC_OK.match(v) or ".." in v.split("/"):
                raise ValueError(f"[BeforeAfter] {k} public/ ke andar ka relative jpg/png/webp naam ho; URL/absolute/traversal band")
        # Reject identical before/after source (case-insensitive, ignoring ./)
        if _norm_src(p["beforeSrc"]) == _norm_src(p["afterSrc"]):
            raise ValueError("[BeforeAfter] beforeSrc aur afterSrc ek hi file nahi ho sakti")
    return p

def render(composition, props, out_mp4, env=None, timeout=900):
    """Render a Remotion composition.

    Returns error dict on any subprocess/validation failure that does not
    represent a caller mistake. Raises ValueError for invalid arguments.
    """
    if composition not in COMPOSITIONS:
        raise ValueError(f"composition {composition!r} nahi hai — {COMPOSITIONS} mein se chuno")

    env = _normalize_env(env)

    # props validation
    if props is None:
        props = {}
    if not isinstance(props, dict):
        raise ValueError("props must be a dict or None")
    if _contains_secret_key(props):
        raise ValueError("props contain secret-looking keys; these are not allowed on argv")
    props = validate_props(composition, props)
    try:
        props_json = json.dumps(props, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as e:
        raise ValueError("props must be JSON-serializable (allow_nan=False)") from e
    if len(props_json.encode("utf-8")) > 65536:
        raise ValueError("props serialized size exceeds 64KB")

    # out_mp4 validation
    if not isinstance(out_mp4, str) or not out_mp4.strip():
        raise ValueError("out_mp4 must be a non-blank string")
    if not out_mp4.lower().endswith(".mp4"):
        raise ValueError("out_mp4 must end with .mp4")
    if os.path.islink(out_mp4):
        raise ValueError("out_mp4 cannot be a symlink")

    # timeout validation
    if isinstance(timeout, bool) or not isinstance(timeout, int) or not 1 <= timeout <= 3600:
        raise ValueError("timeout must be an int in 1..3600")

    out_abs = os.path.abspath(out_mp4)
    out_dir = os.path.dirname(out_abs)
    # Resolve symlinks in parent directory (secure output location)
    real_out_dir = os.path.realpath(out_dir)
    real_out_abs = os.path.join(real_out_dir, os.path.basename(out_abs))

    # Check hardlink overwrite
    if os.path.exists(real_out_abs) and os.stat(real_out_abs).st_nlink > 1:
        raise ValueError("out_mp4 cannot overwrite a hardlinked file")

    # -- dry run / gate checks --
    st = status(env)
    if not st["enabled"]:
        return {
            "dry_run": True,
            "composition": composition,
            "command": " ".join(
                ["npx", "remotion", "render", "src/index.ts", composition, out_mp4]
            ) + " --props=<json>",
            "note": "REMOTION_ENABLED=true nahi hai — dry-run, render nahi hua "
                    "(FFmpeg template roz ka raasta hai)",
        }
    if not st["installed"]:
        return {"error": "Remotion installed nahi hai — ek baar haath se "
                         "cd remotion && npm install karo; khud install nahi hoga "
                         "(bhaari download, GH minute)"}
    if not st["node"]:
        return {"error": "node is machine par nahi hai"}

    # -- subprocess environment: strip secrets from env --
    proc_env = {}
    for k, v in env.items():
        if _is_secret_name(k):
            continue
        proc_env[k] = v
    proc_env.setdefault("PATH", "/usr/bin:/bin")
    proc_env.setdefault("HOME", os.path.expanduser("~"))

    # -- temp output in same directory (atomic final replace) --
    os.makedirs(real_out_dir, exist_ok=True)
    fd, temp_path = tempfile.mkstemp(dir=real_out_dir, suffix=".mp4")
    os.close(fd)

    cmd = [
        "npx", "remotion", "render", "src/index.ts", composition,
        temp_path, "--props=" + props_json,
    ]

    try:
        r = subprocess.run(
            cmd, cwd=ROOT, env=proc_env,
            capture_output=True, text=True, timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        if os.path.exists(temp_path):
            os.unlink(temp_path)
        return {"error": f"Remotion render {timeout}s mein nahi hua"}
    except (subprocess.SubprocessError, OSError) as e:
        if os.path.exists(temp_path):
            os.unlink(temp_path)
        return {"error": f"Remotion subprocess error: {_scrub(str(e))}"}

    if r.returncode != 0:
        if os.path.exists(temp_path):
            os.unlink(temp_path)
        combined = _scrub((r.stderr or "") + (r.stdout or ""))
        return {"error": "Remotion render fail: " + combined}

    # Verify temp file is a real non-empty MP4
    if not os.path.isfile(temp_path) or os.path.getsize(temp_path) == 0:
        if os.path.exists(temp_path):
            os.unlink(temp_path)
        return {"error": "Remotion chala par file bani nahi"}

    try:
        with open(temp_path, "rb") as f:
            head = f.read(12)
        if len(head) < 8 or head[4:8] != b"ftyp":
            raise ValueError("not ftyp")
    except (OSError, ValueError):
        if os.path.exists(temp_path):
            os.unlink(temp_path)
        return {"error": "Output is not a valid MP4 file"}

    # Atomic replace of final output
    try:
        os.replace(temp_path, real_out_abs)
    except OSError:
        if os.path.exists(temp_path):
            os.unlink(temp_path)
        return {"error": "Could not replace output MP4"}

    return {
        "dry_run": False,
        "composition": composition,
        "file": real_out_abs,
        "bytes": os.path.getsize(real_out_abs),
    }
```

```python
"""Tests for remotion_render hardened module."""

import os
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import remotion_render as rr


class _RenderMocksMixin:
    """Helper to set up mocks for a successful render()."""

    def _setup_render_mocks(self):
        # Mock status() so the render path reaches the subprocess mock
        mock_status_patcher = patch.object(rr, "status")
        mock_status = mock_status_patcher.start()
        self.addCleanup(mock_status_patcher.stop)
        mock_status.return_value = {
            "project": True,
            "node": True,
            "installed": True,
            "enabled": True,
            "compositions": list(rr.COMPOSITIONS),
            "note": "",
        }

        mock_run_patcher = patch.object(rr.subprocess, "run")
        mock_run = mock_run_patcher.start()
        self.addCleanup(mock_run_patcher.stop)

        def fake_run(cmd, **kwargs):
            # Find temp_path in cmd: it's the arg ending in .mp4 after the composition
            temp_path = None
            for arg in cmd:
                if arg.endswith(".mp4") and arg != "src/index.ts":
                    temp_path = arg
                    break
            if temp_path is None:
                raise AssertionError("temp_path not found in command")
            # Write a real minimal MP4 file with ftyp header
            with open(temp_path, "wb") as f:
                f.write(b"\x00\x00\x00\x18ftypisom")
            return MagicMock(returncode=0, stdout="", stderr="")

        mock_run.side_effect = fake_run

        return mock_run


class TestEnvSecretFiltering(_RenderMocksMixin, unittest.TestCase):
    def test_known_secret_env_vars_filtered(self):
        env = {
            "REMOTION_ENABLED": "true",
            "GROQ_API": "gsk_test123",
            "AWS_ACCESS_KEY_ID": "AKIA123",
            "SUPABASE_SERVICE_ROLE_KEY": "sb_secret",
            "DATABASE_URL": "postgres://u:p@localhost/db",
            "SESSION_COOKIE": "cookie_value",
            "PRIVATE_KEY": "key_material",
            "BEARER": "bearer_token",
            "AUTH": "auth_token",
            "PATH": "/usr/bin",
            "HOME": "/home/user",
        }
        mock_run = self._setup_render_mocks()
        result = rr.render("HookCard", {"title": "Test"}, "/tmp/out.mp4", env=env)
        self.assertFalse(result["dry_run"])
        args, kwargs = mock_run.call_args
        proc_env = kwargs["env"]
        for secret in ("GROQ_API", "AWS_ACCESS_KEY_ID", "SUPABASE_SERVICE_ROLE_KEY",
                       "DATABASE_URL", "SESSION_COOKIE", "PRIVATE_KEY", "BEARER", "AUTH"):
            self.assertNotIn(secret, proc_env)
        self.assertEqual(proc_env["PATH"], "/usr/bin")
        self.assertEqual(proc_env["HOME"], "/home/user")

    def test_segment_based_env_secret_filtering(self):
        env = {
            "REMOTION_ENABLED": "true",
            "FOO_KEY": "x",
            "MY_CREDENTIAL": "x",
            "DSN": "x",
            "COOKIE": "x",
            "SESSION": "x",
            "PRIVATE": "x",
            "GITHUB_PAT": "x",
            "PATH": "/usr/bin",
            "HOME": "/home/user",
            "NODE_ENV": "production",
        }
        mock_run = self._setup_render_mocks()
        result = rr.render("HookCard", {"title": "Test"}, "/tmp/out.mp4", env=env)
        self.assertFalse(result["dry_run"])
        args, kwargs = mock_run.call_args
        proc_env = kwargs["env"]
        for secret in ("FOO_KEY", "MY_CREDENTIAL", "DSN", "COOKIE", "SESSION", "PRIVATE", "GITHUB_PAT"):
            self.assertNotIn(secret, proc_env)
        self.assertEqual(proc_env["PATH"], "/usr/bin")
        self.assertEqual(proc_env["HOME"], "/home/user")
        self.assertEqual(proc_env["NODE_ENV"], "production")

    def test_caller_env_is_base_not_os_environ(self):
        env = {
            "REMOTION_ENABLED": "true",
            "CUSTOM_VAR": "custom_value",
            "SECRET_TOKEN": "should_be_filtered",
        }
        with patch.dict(rr.os.environ, {"CUSTOM_VAR": "environ_value", "OTHER": "x"}):
            mock_run = self._setup_render_mocks()
            rr.render("HookCard", {"title": "Test"}, "/tmp/out.mp4", env=env)
            args, kwargs = mock_run.call_args
            proc_env = kwargs["env"]
            self.assertEqual(proc_env["CUSTOM_VAR"], "custom_value")
            self.assertNotIn("SECRET_TOKEN", proc_env)
            self.assertNotIn("OTHER", proc_env)


class TestContainsSecretKey(unittest.TestCase):
    def test_tuple_with_dict_detected(self):
        obj = ({"api_key": "secret"},)
        self.assertTrue(rr._contains_secret_key(obj))

    def test_string_value_with_secret_assignment_detected(self):
        obj = {"title": "api_key=secret"}
        self.assertTrue(rr._contains_secret_key(obj))

    def test_string_value_with_api_key_format_detected(self):
        obj = {"title": "gsk_abc123def456ghi789"}
        self.assertTrue(rr._contains_secret_key(obj))

    def test_plain_string_not_detected(self):
        obj = {"title": "hello world"}
        self.assertFalse(rr._contains_secret_key(obj))

    def test_segment_based_secret_key_detected(self):
        self.assertTrue(rr._contains_secret_key({"FOO_KEY": "x"}))
        self.assertTrue(rr._contains_secret_key({"MY_CREDENTIAL": "x"}))
        self.assertTrue(rr._contains_secret_key({"DSN": "x"}))
        self.assertTrue(rr._contains_secret_key({"COOKIE": "x"}))
        self.assertTrue(rr._contains_secret_key({"SESSION": "x"}))
        self.assertTrue(rr._contains_secret_key({"PRIVATE": "x"}))
        self.assertTrue(rr._contains_secret_key({"GITHUB_PAT": "x"}))
        self.assertFalse(rr._contains_secret_key({"PATH": "/usr/bin"}))
        self.assertFalse(rr._contains_secret_key({"HOME": "/home/user"}))
        self.assertFalse(rr._contains_secret_key({"NODE_ENV": "production"}))


class TestScrub(unittest.TestCase):
    def test_scrub_redacts_gsk_keys(self):
        text = "Error: gsk_abc123def456ghi789"
        scrubbed = rr._scrub(text)
        self.assertNotIn("gsk_abc123def456ghi789", scrubbed)
        self.assertIn("gsk_[REDACTED]", scrubbed)

    def test_scrub_redacts_ghp_keys(self):
        text = "Error: ghp_" + "a" * 40
        scrubbed = rr._scrub(text)
        self.assertNotIn("ghp_" + "a" * 40, scrubbed)
        self.assertIn("ghp_[REDACTED]", scrubbed)

    def test_scrub_redacts_aiza_keys(self):
        text = "Error: AIza" "SyA1234567890abcdefghijklmnop"
        scrubbed = rr._scrub(text)
        self.assertNotIn("AIza" "SyA1234567890abcdefghijklmnop", scrubbed)
        self.assertIn("AIza[REDACTED]", scrubbed)

    def test_scrub_redacts_bearer_tokens(self):
        text = "Authorization: Bearer abc123def456"
        scrubbed = rr._scrub(text)
        self.assertNotIn("abc123def456", scrubbed)
        self.assertIn("Bearer [REDACTED]", scrubbed)

    def test_scrub_redacts_url_userinfo(self):
        text = "postgres://user:password@localhost:5432/db"
        scrubbed = rr._scrub(text)
        self.assertNotIn("user:password", scrubbed)
        self.assertIn("[REDACTED]", scrubbed)

    def test_scrub_preserves_separator(self):
        text = "token: abc123"
        scrubbed = rr._scrub(text)
        self.assertIn("token:[REDACTED]", scrubbed)

    def test_scrub_redacts_assignment_value(self):
        text = "api_key=supeFAKEretvalue"
        scrubbed = rr._scrub(text)
        self.assertNotIn("supersecretvalue", scrubbed)
        self.assertIn("api_key=[REDACTED]", scrubbed)

    def test_scrub_redacts_multiple_assignments(self):
        text = "password=hunter2 token=abc123"
        scrubbed = rr._scrub(text)
        self.assertNotIn("hunter2", scrubbed)
        self.assertNotIn("abc123", scrubbed)
        self.assertIn("password=[REDACTED]", scrubbed)
        self.assertIn("token=[REDACTED]", scrubbed)

    def test_scrub_keeps_text_after_first_assignment(self):
        text = "token=abc password=xyz"
        scrubbed = rr._scrub(text)
        self.assertEqual(scrubbed, "token=[REDACTED] password=[REDACTED]")

    def test_scrub_authorization_bearer_keeps_bearer(self):
        text = "Authorization: Bearer abc"
        scrubbed = rr._scrub(text)
        self.assertEqual(scrubbed, "Authorization:[REDACTED] Bearer [REDACTED]")


class TestBeforeAfterValidation(unittest.TestCase):
    def test_identical_src_rejected(self):
        with self.assertRaises(ValueError):
            rr.validate_props("BeforeAfter", {
                "beforeSrc": "img/before.png",
                "afterSrc": "img/before.png",
            })

    def test_case_variant_src_rejected(self):
        with self.assertRaises(ValueError):
            rr.validate_props("BeforeAfter", {
                "beforeSrc": "img/Before.PNG",
                "afterSrc": "img/before.png",
            })

    def test_dot_slash_variant_src_rejected(self):
        with self.assertRaises(ValueError):
            rr.validate_props("BeforeAfter", {
                "beforeSrc": "./img/before.png",
                "afterSrc": "img/before.png",
            })

    def test_valid_before_after_passes(self):
        p = rr.validate_props("BeforeAfter", {
            "beforeSrc": "img/before.png",
            "afterSrc": "img/after.png",
        })
        self.assertEqual(p["beforeSrc"], "img/before.png")
        self.assertEqual(p["afterSrc"], "img/after.png")


class TestNormSrc(unittest.TestCase):
    def test_norm_src_strips_exact_dot_slash(self):
        self.assertEqual(rr._norm_src("./img/before.png"), "img/before.png")

    def test_norm_src_keeps_dot_hidden(self):
        self.assertEqual(rr._norm_src(".hidden/a.jpg"), ".hidden/a.jpg")

    def test_norm_src_keeps_plain_path(self):
        self.assertEqual(rr._norm_src("img/before.png"), "img/before.png")


class TestTextPropCharacters(unittest.TestCase):
    def test_bidi_override_rejected(self):
        with self.assertRaises(ValueError):
            rr.validate_props("HookCard", {"title": "hello\u202Eworld"})

    def test_zero_width_space_rejected(self):
        with self.assertRaises(ValueError):
            rr.validate_props("HookCard", {"title": "hello\u200Bworld"})

    def test_del_character_rejected(self):
        with self.assertRaises(ValueError):
            rr.validate_props("HookCard", {"title": "hello\x7fworld"})

    def test_zwnj_zwj_allowed_for_devanagari(self):
        # Devanagari conjunct: क + ZWNJ + ष
        title = "क\u200Cष"
        p = rr.validate_props("HookCard", {"title": title})
        self.assertEqual(p["title"], title)
        # ZWJ variant
        title2 = "क\u200Dष"
        p2 = rr.validate_props("HookCard", {"title": title2})
        self.assertEqual(p2["title"], title2)


class TestOutMp4Hardening(_RenderMocksMixin, unittest.TestCase):
    def test_parent_symlink_resolved(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            real_dir = os.path.join(tmpdir, "real")
            os.makedirs(real_dir)
            link_dir = os.path.join(tmpdir, "link")
            os.symlink(real_dir, link_dir)

            out_path = os.path.join(link_dir, "out.mp4")
            env = {"REMOTION_ENABLED": "true"}
            self._setup_render_mocks()
            result = rr.render("HookCard", {"title": "Test"}, out_path, env=env)
            self.assertFalse(result["dry_run"])
            self.assertEqual(result["file"], os.path.join(real_dir, "out.mp4"))

    def test_hardlink_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            real_tmpdir = os.path.realpath(tmpdir)
            file1 = os.path.join(real_tmpdir, "file1.mp4")
            file2 = os.path.join(real_tmpdir, "file2.mp4")
            with open(file1, "w") as f:
                f.write("test")
            os.link(file1, file2)

            with self.assertRaises(ValueError):
                rr.render("HookCard", {"title": "Test"}, file2,
                          env={"REMOTION_ENABLED": "true"})

    def test_dry_run_uses_original_path(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            real_tmpdir = os.path.realpath(tmpdir)
            out_path = os.path.join(real_tmpdir, "output.mp4")
            result = rr.render("HookCard", {"title": "Test"}, out_path,
                               env={"REMOTION_ENABLED": "false"})
            self.assertTrue(result["dry_run"])
            self.assertIn(out_path, result["command"])
            self.assertNotIn(os.path.abspath(out_path), result["command"].replace(out_path, ""))


class TestWordCaptionFirstWord(unittest.TestCase):
    def test_first_word_at_60_rejected(self):
        with self.assertRaises(ValueError):
            rr.validate_props("WordCaption", {
                "words": [
                    {"word": "late", "start": 60, "end": 61},
                    {"word": "end", "start": 61, "end": 62},
                ]
            })

    def test_first_word_at_0_passes(self):
        p = rr.validate_props("WordCaption", {
            "words": [
                {"word": "start", "start": 0, "end": 1},
                {"word": "end", "start": 1, "end": 2},
            ]
        })
        self.assertEqual(p["words"][0]["start"], 0)

    def test_first_word_small_offset_passes(self):
        p = rr.validate_props("WordCaption", {
            "words": [
                {"word": "start", "start": 0.2, "end": 1.0},
                {"word": "end", "start": 1.0, "end": 2.0},
            ]
        })
        self.assertEqual(p["words"][0]["start"], 0.2)

    def test_wordcaption_non_dict_word_raises_valueerror(self):
        with self.assertRaises(ValueError):
            rr.validate_props("WordCaption", {"words": ["x"]})

    def test_wordcaption_missing_start_raises_valueerror(self):
        with self.assertRaises(ValueError):
            rr.validate_props("WordCaption", {"words": [{"word": "a", "end": 1}]})

    def test_total_duration_120s_limit_kept(self):
        with self.assertRaises(ValueError):
            rr.validate_props("WordCaption", {
                "words": [
                    {"word": "a", "start": 0, "end": 1},
                    {"word": "b", "start": 1, "end": 121},
                ]
            })


class TestStatusFixes(unittest.TestCase):
    def test_non_string_env_values_do_not_crash(self):
        result = rr.status({"REMOTION_ENABLED": True})
        self.assertFalse(result["enabled"])
        result2 = rr.status({"REMOTION_ENABLED": 1})
        self.assertFalse(result2["enabled"])
        result3 = rr.status({"REMOTION_ENABLED": None})
        self.assertFalse(result3["enabled"])

    def test_remotion_enabled_exact_lowercase_true(self):
        self.assertTrue(rr.status({"REMOTION_ENABLED": "true"})["enabled"])
        self.assertFalse(rr.status({"REMOTION_ENABLED": "TRUE"})["enabled"])
        self.assertFalse(rr.status({"REMOTION_ENABLED": "True"})["enabled"])
        self.assertFalse(rr.status({"REMOTION_ENABLED": "yes"})["enabled"])
        self.assertFalse(rr.status({"REMOTION_ENABLED": "1"})["enabled"])

    def test_symlink_bin_path_inside_node_modules(self):
        nm_root = os.path.join(rr.ROOT, "node_modules")
        fake_bin = os.path.join(nm_root, ".bin", "remotion")
        with patch.object(rr.os.path, "exists", return_value=True), \
             patch.object(rr.os.path, "islink", return_value=True), \
             patch.object(rr.os.path, "realpath", return_value=fake_bin), \
             patch.object(rr.os.path, "isdir", return_value=True), \
             patch.object(rr.shutil, "which", return_value="/usr/bin/node"):
            result = rr.status({"REMOTION_ENABLED": "true"})
            self.assertTrue(result["installed"])
            self.assertTrue(result["enabled"])

    def test_symlink_bin_path_outside_node_modules(self):
        with patch.object(rr.os.path, "exists", return_value=True), \
             patch.object(rr.os.path, "islink", return_value=True), \
             patch.object(rr.os.path, "realpath", return_value="/etc/evil/remotion"), \
             patch.object(rr.os.path, "isdir", return_value=True), \
             patch.object(rr.shutil, "which", return_value="/usr/bin/node"):
            result = rr.status({"REMOTION_ENABLED": "true"})
            self.assertFalse(result["installed"])


class TestRegression(_RenderMocksMixin, unittest.TestCase):
    def test_valid_hookcard_render(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            real_tmpdir = os.path.realpath(tmpdir)
            out_path = os.path.join(real_tmpdir, "out.mp4")
            env = {"REMOTION_ENABLED": "true"}
            mock_run = self._setup_render_mocks()
            result = rr.render("HookCard", {"title": "Hello"}, out_path, env=env)
            self.assertFalse(result["dry_run"])
            self.assertEqual(result["composition"], "HookCard")
            self.assertEqual(result["file"], out_path)
            self.assertEqual(result["bytes"], 12)

    def test_valid_wordcaption_render(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            real_tmpdir = os.path.realpath(tmpdir)
            out_path = os.path.join(real_tmpdir, "out.mp4")
            env = {"REMOTION_ENABLED": "true"}
            mock_run = self._setup_render_mocks()
            props = {"words": [{"word": "hi", "start": 0, "end": 1}]}
            result = rr.render("WordCaption", props, out_path, env=env)
            self.assertFalse(result["dry_run"])

    def test_valid_beforeafter_render(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            real_tmpdir = os.path.realpath(tmpdir)
            out_path = os.path.join(real_tmpdir, "out.mp4")
            env = {"REMOTION_ENABLED": "true"}
            mock_run = self._setup_render_mocks()
            props = {"beforeSrc": "img/before.png", "afterSrc": "img/after.png"}
            result = rr.render("BeforeAfter", props, out_path, env=env)
            self.assertFalse(result["dry_run"])

    def test_disabled_gate_returns_dry_run(self):
        result = rr.render("HookCard", {"title": "Test"}, "/tmp/out.mp4",
                           env={"REMOTION_ENABLED": "false"})
        self.assertTrue(result["dry_run"])
        self.assertIn("REMOTION_ENABLED", result["note"])

    def test_unknown_composition_raises_valueerror(self):
        with self.assertRaises(ValueError):
            rr.render("Nope", {}, "/tmp/out.mp4", env={"REMOTION_ENABLED": "true"})

    def test_invalid_out_path_raises_valueerror(self):
        with self.assertRaises(ValueError):
            rr.render("HookCard", {"title": "Test"}, "/tmp/out.txt",
                      env={"REMOTION_ENABLED": "true"})

    def test_secret_props_raise_valueerror(self):
        with self.assertRaises(ValueError):
            rr.render("HookCard", {"title": "Test", "api_key": "secret"},
                      "/tmp/out.mp4", env={"REMOTION_ENABLED": "true"})


if __name__ == "__main__":
    unittest.main()
```