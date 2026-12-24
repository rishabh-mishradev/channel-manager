# MERCURY LEGACY-PATHS HARDENING — draft (15 Dec 2026)

Status: DRAFT ONLY, asal pipeline apply NAHI kiya. Unapplied draft gin-ti iske saath 3 (2 pehle + ye); 10 par ya repeat gap par pehle apply lane.

## Gap (probe se sabit, untouched, repeat nahi)
`pipeline/legacy_paths.py`:
- `output_dir("../etc", env={})` -> `.../output/../etc` (output root se bahar)
- `output_dir("/etc/passwd", env={})` -> `/etc/passwd` (absolute root ko badal deta tha)
- `""`, `"  "`, `"."`, `".."`, `"a/b"`, `"a\\b"`, NUL wala naam sab accept; `None`/int par TypeError crash
- `output_dir("x", env=[])` non-mapping env chupchaap ignore
- `font_path("../secret.ttf")`, `"/etc/passwd"`, `""`, `None` saaf validation ke bina search
- `tts_python(env={"CM_TTS_PYTHON":"/bin/ls"})` -> `/bin/ls` (koi bhi executable python maan liya)

Callers jaanche: `make_shayari_v8`, `make_batch_week1_snap`, `make_editing_reel_week1`, `make_ramtech_week1`, `make_voice_song_v12` — naam `system_v8`/`batch_week1`/`system_v12`, font bare `.ttf` naam. Draft inhe barkarar rakhta hai.

## Mercury rounds (low, max 65536, ek-ek call)
- R1: 16,328 token. Overlay test 77/79 PASS. Chook: backslash POSIX par literal filename raha (behaviour daava dono separator), ek namumkin venv test, saal 2025 likha.
- Corrected R2: 15,484 token. Backslash har platform par separator normalize, `a\..\..\evil` fail, test theek, saal 2026.
- Kul: 31,812 token.

## Test (offline /tmp overlay, network-zero, asal pipeline untouched)
- Maujooda `test_legacy_paths.py` + naya hardening test: **80/80 PASS**
- Probe: `../etc`, `/etc/passwd`, `C:\evil`, UNC, `""`, whitespace, `.`/`..`, NUL, `None`, int, non-mapping env — sab RuntimeError; `system_v8`, `a/b`, `a\b` (normalize) theek; font traversal/absolute/empty/None RuntimeError; `/bin/ls` tts reject.

## Apply-ready
Haan draft ke roop mein — `legacy_paths.py` poori replacement + naya test `test_legacy_paths_hardening_15dec.py`, phir poori suite Windows laptop samet. Behaviour badlav owner ko batana hai: unsafe output naam/font naam ab RuntimeError, nested relative naam (`a/b`) ab bhi allowed, backslash separator normalize hoga, non-python executable `CM_TTS_PYTHON` mein reject, non-mapping env reject.

NOT VERIFIED: symlink escape (output/font dir ke andar symlink bahar ishara kare toh rok nahi), Windows extended-length path `\\?\C:\...`, voice/legacy-assets extension jaanch nahi, asal Windows laptop par chalna apply lane mein verify hoga.

Kuch post/deploy/push/network/secrets/migration nahi, posting taale band.

---

## Mercury corrected draft (verbatim)

```python
# pipeline/legacy_paths.py
"""Centralized path resolution for Channel Manager legacy pipeline scripts.

All functions are pure stdlib, offline, and accept an optional mapping-like
environment (e.g. ``os.environ`` or ``types.MappingProxyType``).

Hardening changes (15 Dec 2026):
- Env must be a Mapping or None; non-mapping raises RuntimeError.
- output_dir name and font filename are validated (relative, no traversal,
  no absolute paths, no control chars, no NUL).
- Backslashes in output_dir names are treated as separators on all platforms.
- tts_python rejects executables that do not look like Python interpreters.
- All failures raise RuntimeError (never TypeError).
"""

import os
import re
import sys
from collections.abc import Mapping


# Repository root: parent of the `pipeline/` directory containing this module.
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Module-level root, overridable for tests.
_ROOT = REPO_ROOT


def _current_root():
    """Return the effective root (repo root unless overridden in tests)."""
    return _ROOT


def _set_root_for_tests(path):
    """Inject a fake root for offline tests.

    This is not part of the public API, but tests need to call it.
    """
    global _ROOT
    _ROOT = str(path)


# ---------------------------------------------------------------------------
# internal validators
# ---------------------------------------------------------------------------


def _get_env(env):
    """Return os.environ if env is None, else validate it is a Mapping."""
    if env is None:
        return os.environ
    if not isinstance(env, Mapping):
        raise RuntimeError(
            f"Environment must be a mapping or None, got {type(env).__name__}."
        )
    return env


def _clean_env_value(value, name):
    """Validate an env value: non-empty, no control chars, must be str."""
    if value is None:
        raise RuntimeError(f"Internal error: env {name} is None")
    if not isinstance(value, str):
        raise RuntimeError(
            f"Environment variable {name} must be a string (got {type(value).__name__})."
        )
    stripped = value.strip()
    if not stripped:
        raise RuntimeError(f"Environment variable {name} cannot be empty or whitespace only.")
    if any(ord(ch) < 32 for ch in stripped):
        raise RuntimeError(f"Environment variable {name} contains control characters.")
    return stripped


def _validate_relative_segments(value, what):
    """Validate a relative path (possibly multi-segment) for safety.

    Accepts forward and backward slashes as separators. Rejects absolute paths,
    drive letters, UNC, empty/whitespace/control-char strings, and any segment
    that is empty, ".", or "..".
    """
    if not isinstance(value, str):
        raise RuntimeError(f"{what} must be a string, got {type(value).__name__}.")
    if not value:
        raise RuntimeError(f"{what} cannot be empty.")
    if value.strip() == "":
        raise RuntimeError(f"{what} cannot be whitespace only.")
    if any(ord(ch) < 32 for ch in value):
        raise RuntimeError(f"{what} contains control characters.")
    if "\x00" in value:
        raise RuntimeError(f"{what} contains NUL.")

    # Reject absolute paths, drive letters, and UNC.
    if os.path.isabs(value) or re.match(r"^[a-zA-Z]:", value) or value.startswith("\\\\"):
        raise RuntimeError(f"{what} must be a relative path.")

    # Split on both / and \ and validate each segment.
    parts = re.split(r"[\\/]", value)
    for part in parts:
        if part in ("", ".", ".."):
            raise RuntimeError(f"{what} contains invalid segment: {part!r}")
    return value


def _validate_basename(value, what):
    """Validate a bare filename (no separators, no traversal, no control chars)."""
    if not isinstance(value, str):
        raise RuntimeError(f"{what} must be a string, got {type(value).__name__}.")
    if not value:
        raise RuntimeError(f"{what} cannot be empty.")
    if value.strip() == "":
        raise RuntimeError(f"{what} cannot be whitespace only.")
    if any(ord(ch) < 32 for ch in value):
        raise RuntimeError(f"{what} contains control characters.")
    if "\x00" in value:
        raise RuntimeError(f"{what} contains NUL.")
    if "/" in value or "\\" in value:
        raise RuntimeError(f"{what} must be a bare filename (no path separators).")
    if value in (".", ".."):
        raise RuntimeError(f"{what} cannot be '.' or '..'.")
    return value


def _find_file_recursive(root, target):
    """Return first file named `target` under `root`, or None."""
    if os.name == "nt":  # case-insensitive on Windows
        target = target.lower()
        for dirpath, dirnames, filenames in os.walk(root):
            for fname in filenames:
                if fname.lower() == target:
                    return os.path.join(dirpath, fname)
    else:  # case-sensitive on POSIX
        for dirpath, dirnames, filenames in os.walk(root):
            for fname in filenames:
                if fname == target:
                    return os.path.join(dirpath, fname)
    return None


def _is_executable(path):
    return os.path.isfile(path) and os.access(path, os.X_OK)


def _is_python_executable(path):
    """Return True if the basename looks like a Python interpreter."""
    base = os.path.basename(path).lower()
    # Matches: python, python3, python3.11, pythonw, python.exe,
    #          python3.exe, python3.11.exe, pythonw.exe, etc.
    return re.match(r"^python(\d+(\.\d+)*)?(w)?(\.exe)?$", base) is not None


# ---------------------------------------------------------------------------
# public API
# ---------------------------------------------------------------------------


def output_dir(name, env=None):
    """Return the output directory for a given batch/version name.

    If ``CM_OUTPUT_ROOT`` is set, it is used as the parent directory;
    otherwise ``ROOT/output/<name>`` is used.
    Directory is NOT created.

    `name` must be a safe relative path (may contain '/' or '\\' as
    separators, but no absolute paths, no '..' or '.' segments, and no
    control characters). Backslashes are normalized to the platform's
    separator so that behaviour is identical on all OSes.
    """
    env = _get_env(env)
    name = _validate_relative_segments(name, "output directory name")
    # Normalize backslashes to platform separator.
    parts = re.split(r"[\\/]", name)
    normalized_name = os.path.join(*parts)
    key = "CM_OUTPUT_ROOT"
    if key in env:
        root = _clean_env_value(env[key], key)
        root = os.path.abspath(root)  # relative → absolute
        return os.path.join(root, normalized_name)
    return os.path.join(_current_root(), "output", normalized_name)


def legacy_assets(env=None):
    """Return path to the legacy shared assets directory (system_v5)."""
    env = _get_env(env)
    key = "CM_LEGACY_ASSETS"
    if key in env:
        val = _clean_env_value(env[key], key)
        val = os.path.abspath(val)  # relative → absolute
        if not os.path.isdir(val):
            raise RuntimeError(
                f"CM_LEGACY_ASSETS does not point to an existing directory: {val}"
            )
        return val
    return os.path.join(_current_root(), "output", "system_v5", "assets")


def tunnel_path(env=None):
    """Return absolute path to the edge_tts_tunnel.py script.

    The file must exist; otherwise a loud RuntimeError is raised.
    """
    env = _get_env(env)
    path = os.path.join(_current_root(), "pipeline", "edge_tts_tunnel.py")
    if not os.path.isfile(path):
        raise RuntimeError(
            f"Tunnel script not found at expected location: {path}"
        )
    return path


def tts_python(env=None):
    """Return a path to a working Python interpreter for local TTS.

    Priority:
    1. CM_TTS_PYTHON if set and valid (file or venv directory).
    2. /tmp/ttsvenv/bin/python if it exists and is executable.
    3. sys.executable (the current interpreter).

    Never returns a nonexistent path. The executable must look like a
    Python interpreter (basename python, python3, python3.x, python.exe,
    pythonw.exe variants).
    """
    env = _get_env(env)
    key = "CM_TTS_PYTHON"
    if key in env:
        val = _clean_env_value(env[key], key)
        val = os.path.abspath(val)  # relative → absolute
        if os.path.isdir(val):
            # It's a venv directory – look for the interpreter inside.
            candidates = []
            if sys.platform.startswith("win"):
                candidates.append(os.path.join(val, "Scripts", "python.exe"))
            else:
                candidates.append(os.path.join(val, "bin", "python"))
            for cand in candidates:
                if _is_executable(cand) and _is_python_executable(cand):
                    return cand
            raise RuntimeError(
                f"CM_TTS_PYTHON points to directory but no python executable found inside. "
                f"Searched: {candidates}."
            )
        if _is_executable(val) and _is_python_executable(val):
            return val
        raise RuntimeError(
            f"CM_TTS_PYTHON value does not point to an existing Python executable: {val}"
        )

    # Default fallback
    default = "/tmp/ttsvenv/bin/python"
    if _is_executable(default) and _is_python_executable(default):
        return default
    return sys.executable


def font_path(filename, env_var=None, env=None):
    """Locate a font file, searching a fixed set of directories.

    `env_var` can be set to an env variable name that provides an explicit
    override for this particular font. If `env_var` is given and the variable
    exists, it must point to an existing file; otherwise an error is raised.

    Without an explicit per‑font override, the search order is:
      1. CM_FONT_DIR (if set, recursive)
      2. ROOT/assets/fonts
      3. /usr/share/fonts/truetype/noto
      4. /usr/share/fonts/truetype/dejavu
      5. /usr/share/fonts
      6. ~/.local/share/fonts
      7. C:\\Windows\\Fonts (on Windows)

    The search under every existing directory is recursive for the exact
    filename. If not found, a loud RuntimeError is raised without silently
    substituting any other font.

    `filename` must be a bare basename (no path separators, no traversal).
    """
    env = _get_env(env)
    filename = _validate_basename(filename, "font filename")
    if env_var is not None:
        if env_var in env:
            override = _clean_env_value(env[env_var], env_var)
            override = os.path.abspath(override)  # relative → absolute
            if not os.path.isfile(override):
                raise RuntimeError(
                    f"Font override {env_var} does not point to an existing file: {override}"
                )
            return override

    search_dirs = []

    if "CM_FONT_DIR" in env:
        font_dir = _clean_env_value(env["CM_FONT_DIR"], "CM_FONT_DIR")
        font_dir = os.path.abspath(font_dir)  # relative → absolute
        if not os.path.isdir(font_dir):
            raise RuntimeError(
                f"CM_FONT_DIR does not point to an existing directory: {font_dir}"
            )
        search_dirs.append(font_dir)

    search_dirs.append(os.path.join(_current_root(), "assets", "fonts"))
    search_dirs.extend(
        [
            "/usr/share/fonts/truetype/noto",
            "/usr/share/fonts/truetype/dejavu",
            "/usr/share/fonts",
            os.path.expanduser("~/.local/share/fonts"),
        ]
    )
    # Windows fonts directory is always a candidate (even if missing on non‑Windows).
    search_dirs.append(r"C:\Windows\Fonts")

    # Search only existing directories, but remember all for error reporting.
    for d in search_dirs:
        if os.path.isdir(d):
            found = _find_file_recursive(d, filename)
            if found:
                return found

    raise RuntimeError(
        f"Font file '{filename}' not found. "
        f"All candidate directories: {search_dirs}. "
        "Set CM_FONT_DIR or specify a per-font environment variable."
    )


def voice_src(env=None):
    """Return path to the voice source (.ogg) file.

    If CM_VOICE_SRC is set, it must point to an existing file.
    Otherwise the legacy default path is used; if that does not exist,
    a loud error is raised asking the user to set CM_VOICE_SRC.
    """
    env = _get_env(env)
    key = "CM_VOICE_SRC"
    if key in env:
        val = _clean_env_value(env[key], key)
        val = os.path.abspath(val)  # relative → absolute
        if not os.path.isfile(val):
            raise RuntimeError(
                f"CM_VOICE_SRC does not point to an existing file: {val}"
            )
        return val

    legacy = os.path.expanduser("~/workspace/user/files/upload-8a92f3b5.ogg")
    if os.path.isfile(legacy):
        return legacy
    raise RuntimeError(
        f"Voice source file not found at expected legacy path: {legacy}. "
        "Set CM_VOICE_SRC to the correct .ogg file."
    )
```

```python
# pipeline/tests/test_legacy_paths_hardening_15dec.py
"""Offline unit tests for hardened pipeline/legacy_paths.py."""

import os
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import legacy_paths as lp


class LegacyPathsTestBase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = self.temp.name
        lp._set_root_for_tests(self.root)
        self.env = {}

    def tearDown(self):
        self.temp.cleanup()
        lp._set_root_for_tests(lp.REPO_ROOT)

    def _make_file(self, path, executable=False, content=""):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(content)
        if executable:
            os.chmod(path, 0o755)
        return path


# ---------------------------------------------------------------------------
# Original tests (must still pass)
# ---------------------------------------------------------------------------


class TestOutputDir(LegacyPathsTestBase):
    def test_default(self):
        expected = os.path.join(self.root, "output", "test_name")
        self.assertEqual(lp.output_dir("test_name", self.env), expected)

    def test_override(self):
        custom = os.path.join(self.root, "custom")
        self.env["CM_OUTPUT_ROOT"] = custom
        self.assertEqual(lp.output_dir("x", self.env), os.path.join(custom, "x"))

    def test_bad_env_value(self):
        self.env["CM_OUTPUT_ROOT"] = "   "
        with self.assertRaises(RuntimeError):
            lp.output_dir("x", self.env)

        self.env["CM_OUTPUT_ROOT"] = "a\x00b"
        with self.assertRaises(RuntimeError):
            lp.output_dir("x", self.env)


class TestLegacyAssets(LegacyPathsTestBase):
    def test_default(self):
        expected = os.path.join(self.root, "output", "system_v5", "assets")
        self.assertEqual(lp.legacy_assets(self.env), expected)

    def test_override(self):
        override = os.path.join(self.root, "elsewhere")
        os.makedirs(override)
        self.env["CM_LEGACY_ASSETS"] = override
        self.assertEqual(lp.legacy_assets(self.env), override)


class TestTunnelPath(LegacyPathsTestBase):
    def test_found(self):
        tunnel = os.path.join(self.root, "pipeline", "edge_tts_tunnel.py")
        self._make_file(tunnel)
        self.assertEqual(lp.tunnel_path(self.env), tunnel)

    def test_missing(self):
        with self.assertRaises(RuntimeError):
            lp.tunnel_path(self.env)


class TestTtsPython(LegacyPathsTestBase):
    def test_env_executable(self):
        exe = self._make_file(
            os.path.join(self.root, "venv", "bin", "python"), executable=True
        )
        self.env["CM_TTS_PYTHON"] = exe
        self.assertEqual(lp.tts_python(self.env), exe)

    def test_env_nonexistent(self):
        self.env["CM_TTS_PYTHON"] = os.path.join(self.root, "no", "python")
        with self.assertRaises(RuntimeError):
            lp.tts_python(self.env)

    def test_env_directory(self):
        if os.name == "nt":
            exe = self._make_file(
                os.path.join(self.root, "venv", "Scripts", "python.exe"), executable=True
            )
        else:
            exe = self._make_file(
                os.path.join(self.root, "venv", "bin", "python"), executable=True
            )
        self.env["CM_TTS_PYTHON"] = os.path.dirname(os.path.dirname(exe))
        self.assertEqual(lp.tts_python(self.env), exe)

    def test_fallback_to_sys_executable(self):
        with patch("legacy_paths._is_executable", return_value=False):
            with patch.object(lp.os.path, "isfile", return_value=False):
                result = lp.tts_python(self.env)
        self.assertEqual(result, sys.executable)

    def test_bad_env_value_control_chars(self):
        self.env["CM_TTS_PYTHON"] = "ab\x1fcd"
        with self.assertRaises(RuntimeError):
            lp.tts_python(self.env)


class TestFontPath(LegacyPathsTestBase):
    def _create_font(self, name, subdir="noto"):
        path = os.path.join(self.root, "assets", "fonts", subdir, name)
        return self._make_file(path)

    def test_found_in_assets(self):
        path = self._make_file(os.path.join(self.root, "assets", "fonts", "MyFont.ttf"))
        result = lp.font_path("MyFont.ttf", env=self.env)
        self.assertEqual(result, path)

    def test_found_in_cm_font_dir_recursive(self):
        font_dir = os.path.join(self.root, "ext_fonts")
        path = self._make_file(os.path.join(font_dir, "sub", "Deep", "MyFont.ttf"))
        self.env["CM_FONT_DIR"] = font_dir
        result = lp.font_path("MyFont.ttf", env=self.env)
        self.assertEqual(result, path)

    def test_font_override(self):
        path = self._create_font("Custom.ttf")
        self.env["CM_FONT_OVERRIDE"] = path
        result = lp.font_path("Custom.ttf", env_var="CM_FONT_OVERRIDE", env=self.env)
        self.assertEqual(result, path)

    def test_font_override_bad(self):
        self.env["CM_FONT_OVERRIDE"] = os.path.join(self.root, "missing.ttf")
        with self.assertRaises(RuntimeError):
            lp.font_path("Custom.ttf", env_var="CM_FONT_OVERRIDE", env=self.env)

    def test_missing_font(self):
        self.env["CM_FONT_DIR"] = os.path.join(self.root, "empty_fonts")
        os.makedirs(self.env["CM_FONT_DIR"])
        with self.assertRaises(RuntimeError):
            lp.font_path("DoesNotExist.ttf", env=self.env)

    def test_bad_font_dir_value(self):
        self.env["CM_FONT_DIR"] = "   "
        with self.assertRaises(RuntimeError):
            lp.font_path("Any.ttf", env=self.env)


class TestVoiceSrc(LegacyPathsTestBase):
    def test_env_good(self):
        voice = self._make_file(os.path.join(self.root, "voice.ogg"))
        self.env["CM_VOICE_SRC"] = voice
        self.assertEqual(lp.voice_src(self.env), voice)

    def test_env_bad(self):
        self.env["CM_VOICE_SRC"] = os.path.join(self.root, "missing.ogg")
        with self.assertRaises(RuntimeError):
            lp.voice_src(self.env)

    def test_default_legacy_missing(self):
        with patch.object(lp.os.path, "expanduser", return_value=os.path.join(self.root, "no_voice.ogg")):
            with self.assertRaises(RuntimeError):
                lp.voice_src(self.env)


class TestMappingEnv(LegacyPathsTestBase):
    def test_mapping_proxy(self):
        proxy = types.MappingProxyType({"CM_OUTPUT_ROOT": os.path.join(self.root, "custom")})
        result = lp.output_dir("name", proxy)
        self.assertEqual(result, os.path.join(self.root, "custom", "name"))


class TestCorrectedRound(LegacyPathsTestBase):
    def test_cm_font_dir_nonexistent_raises(self):
        self.env["CM_FONT_DIR"] = os.path.join(self.root, "nope")
        with self.assertRaises(RuntimeError):
            lp.font_path("DejaVuSans-Bold.ttf", env=self.env)

    def test_legacy_assets_override_nonexistent_raises(self):
        self.env["CM_LEGACY_ASSETS"] = os.path.join(self.root, "nope")
        with self.assertRaises(RuntimeError):
            lp.legacy_assets(self.env)

    def test_relative_output_root_becomes_absolute(self):
        self.env["CM_OUTPUT_ROOT"] = "rel_out"
        p = lp.output_dir("x", self.env)
        self.assertTrue(os.path.isabs(p))
        self.assertTrue(p.endswith(os.path.join("rel_out", "x")))

    @unittest.skipIf(os.name == "nt", "POSIX case-sensitive")
    def test_font_case_variant_no_match(self):
        self._make_file(os.path.join(self.root, "assets", "fonts", "MyFont.ttf"))
        with self.assertRaises(RuntimeError):
            lp.font_path("myfont.ttf", env=self.env)

    def test_missing_font_error_lists_candidates(self):
        try:
            lp.font_path("Ghost.ttf", env=self.env)
            self.fail("should raise")
        except RuntimeError as e:
            self.assertIn("/usr/share/fonts", str(e))
            self.assertIn(os.path.join(self.root, "assets", "fonts").replace("\\", "/"), str(e).replace("\\\\", "/"))


# ---------------------------------------------------------------------------
# New hardening tests
# ---------------------------------------------------------------------------


class TestOutputDirHardening(LegacyPathsTestBase):
    def test_rejects_absolute_name(self):
        with self.assertRaises(RuntimeError):
            lp.output_dir("/etc/passwd", self.env)

    def test_rejects_dotdot(self):
        with self.assertRaises(RuntimeError):
            lp.output_dir("../etc", self.env)

    def test_rejects_empty(self):
        with self.assertRaises(RuntimeError):
            lp.output_dir("", self.env)

    def test_rejects_whitespace(self):
        with self.assertRaises(RuntimeError):
            lp.output_dir("   ", self.env)

    def test_rejects_control_char(self):
        with self.assertRaises(RuntimeError):
            lp.output_dir("a\x01b", self.env)

    def test_rejects_nul(self):
        with self.assertRaises(RuntimeError):
            lp.output_dir("a\x00b", self.env)

    def test_rejects_non_string(self):
        with self.assertRaises(RuntimeError):
            lp.output_dir(None, self.env)
        with self.assertRaises(RuntimeError):
            lp.output_dir(123, self.env)

    def test_rejects_dot_segment(self):
        with self.assertRaises(RuntimeError):
            lp.output_dir("a/./b", self.env)

    def test_rejects_backslash_dotdot(self):
        with self.assertRaises(RuntimeError):
            lp.output_dir("..\\evil", self.env)

    def test_allows_nested_relative(self):
        result = lp.output_dir("system_v8/batch_week1/system_v12", self.env)
        expected = os.path.join(self.root, "output", "system_v8", "batch_week1", "system_v12")
        self.assertEqual(result, expected)

    def test_allows_backslash_nested(self):
        # Backslash must be treated as a separator on all platforms.
        result = lp.output_dir("a\\b", self.env)
        expected = os.path.join(self.root, "output", "a", "b")
        self.assertEqual(result, expected)

    def test_rejects_backslash_traversal(self):
        with self.assertRaises(RuntimeError):
            lp.output_dir("a\\..\\..\\evil", self.env)


class TestEnvValidationHardening(LegacyPathsTestBase):
    def test_non_mapping_env_raises(self):
        with self.assertRaises(RuntimeError):
            lp.output_dir("x", [])
        with self.assertRaises(RuntimeError):
            lp.legacy_assets([])
        with self.assertRaises(RuntimeError):
            lp.tunnel_path([])
        with self.assertRaises(RuntimeError):
            lp.tts_python([])
        with self.assertRaises(RuntimeError):
            lp.font_path("a.ttf", env=[])
        with self.assertRaises(RuntimeError):
            lp.voice_src([])


class TestFontPathHardening(LegacyPathsTestBase):
    def test_rejects_absolute_filename(self):
        with self.assertRaises(RuntimeError):
            lp.font_path("/etc/passwd", env=self.env)

    def test_rejects_path_with_separator(self):
        with self.assertRaises(RuntimeError):
            lp.font_path("sub/MyFont.ttf", env=self.env)
        with self.assertRaises(RuntimeError):
            lp.font_path("sub\\MyFont.ttf", env=self.env)

    def test_rejects_empty(self):
        with self.assertRaises(RuntimeError):
            lp.font_path("", env=self.env)

    def test_rejects_whitespace(self):
        with self.assertRaises(RuntimeError):
            lp.font_path("   ", env=self.env)

    def test_rejects_control_char(self):
        with self.assertRaises(RuntimeError):
            lp.font_path("a\x01.ttf", env=self.env)

    def test_rejects_nul(self):
        with self.assertRaises(RuntimeError):
            lp.font_path("a\x00.ttf", env=self.env)

    def test_rejects_non_string(self):
        with self.assertRaises(RuntimeError):
            lp.font_path(None, env=self.env)
        with self.assertRaises(RuntimeError):
            lp.font_path(123, env=self.env)

    def test_rejects_dot_or_dotdot(self):
        with self.assertRaises(RuntimeError):
            lp.font_path(".", env=self.env)
        with self.assertRaises(RuntimeError):
            lp.font_path("..", env=self.env)


class TestTtsPythonHardening(LegacyPathsTestBase):
    def test_rejects_non_python_executable(self):
        exe = self._make_file(os.path.join(self.root, "bin", "ls"), executable=True)
        self.env["CM_TTS_PYTHON"] = exe
        with self.assertRaises(RuntimeError):
            lp.tts_python(self.env)

    def test_accepts_python3(self):
        exe = self._make_file(os.path.join(self.root, "bin", "python3"), executable=True)
        self.env["CM_TTS_PYTHON"] = exe
        self.assertEqual(lp.tts_python(self.env), exe)

    def test_accepts_python3_11(self):
        exe = self._make_file(os.path.join(self.root, "bin", "python3.11"), executable=True)
        self.env["CM_TTS_PYTHON"] = exe
        self.assertEqual(lp.tts_python(self.env), exe)

    def test_accepts_pythonw_exe(self):
        exe = self._make_file(os.path.join(self.root, "bin", "pythonw.exe"), executable=True)
        self.env["CM_TTS_PYTHON"] = exe
        self.assertEqual(lp.tts_python(self.env), exe)

    def test_venv_without_python_raises(self):
        # A venv directory that lacks the expected interpreter must raise.
        venv_dir = os.path.join(self.root, "venv")
        os.makedirs(venv_dir)
        self.env["CM_TTS_PYTHON"] = venv_dir
        with self.assertRaises(RuntimeError):
            lp.tts_python(self.env)


if __name__ == "__main__":
    unittest.main()
```

**Behaviour-change list (15 Dec 2026):**

- `output_dir` now rejects unsafe names: absolute paths, drive letters, UNC, empty/whitespace/control-char strings, and any segment that is `"."` or `".."`. Multi-segment relative paths (e.g. `"system_v8/batch_week1/system_v12"`) are allowed, using both `/` and `\` as separators.
- Backslashes in `output_dir` names are normalized to the platform’s path separator, so `"a\\b"` yields `output/a/b` on POSIX and `output\a\b` on Windows. Traversal via `"a\\..\\..\\evil"` is rejected.
- `font_path` now requires a bare basename (no path separators, no traversal, no control characters).
- `tts_python` now only accepts executables whose basename looks like a Python interpreter (`python`, `python3`, `python3.x`, `python.exe`, `pythonw.exe`, etc.). Non-Python executables (e.g. `/bin/ls`) are rejected.
- All functions now raise `RuntimeError` if the `env` argument is not a `Mapping` or `None` (previously some would crash with `TypeError`).
- All validation failures raise `RuntimeError` (never `TypeError`).

**NOT VERIFIED:**

- Symlink escape: if the output root or font directory contains a symlink pointing outside, the current code does not explicitly prevent traversal through symlinks. This is noted but not handled in this patch.
- Windows-specific drive/UNC detection uses a simple regex; edge cases like `\\?\C:\...` (extended-length paths) are not explicitly handled.
- The `voice_src` and `legacy_assets` override paths are not checked for file extension sanity (e.g. `.ogg`, `.ttf`) – only existence is verified, as before.
- The `tunnel_path` function does not validate that the file is a Python script (only that it exists).