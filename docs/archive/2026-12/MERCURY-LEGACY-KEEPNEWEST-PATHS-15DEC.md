# Mercury draft — keep-newest legacy scripts absolute-path sudhaar (15 Dec 2026)

**Status: DRAFT, apply-ready. Asal pipeline mein apply NAHI kiya** (apply workers chal rahe hain).
Posting taale band, kuch post/deploy/push/network nahi hua.

## Gap (verify kiya)
4 keep-newest script — `make_voice_song_v12.py`, `make_shayari_v8.py`,
`make_editing_reel_week1.py`, `make_ramtech_week1.py` — mein hardcoded path:
`~/workspace/management_app/...`, `/tmp/ttsvenv/bin/python`, `/usr/share/fonts/...`,
`~/workspace/user/files/upload-8a92f3b5.ogg`.
Is VM par `/tmp/ttsvenv/bin/python` **hai hi nahi** (pehli synth par fail hota);
7 font file asal path par maujood hain; voice file maujood hai.
`pipeline/legacy_guard.py` abhi asal code mein nahi hai (alag draft), ye draft uspar nirbhar nahi.

## Mercury kaam
Kul 6 Mercury call, 70,020 token (14,223 + 31,696 length-khaali + 4,914 + 4,961 + 7,090 + test round 7,136).
- Round 1: `legacy_paths.py` + 4 header patch + test. Probe 21/22 — test ka font path galat
  (`output/assets/fonts` vs asal `assets/fonts`); `CM_FONT_DIR`/`CM_LEGACY_ASSETS` galat env
  chup-chaap fallback, font case-insensitive, error mein candidate list adhoori.
- Corrected round length par khaali aaya; do micro round reject hue (voice default path invent,
  function naam badle `get_*`, tunnel path invent, Mapping env toota).
- Phir round-1 code dekar sirf 6 sudhaar karwaye — woh sahi aaya, diff jaancha.
- Test ka naya round bhi reject (galat exception type ValueError/FileNotFoundError,
  `CM_ASSETS_DIR` invent, galat path ummeed, 4 fail + 16 error). Round-1 test par Muse ne
  chhote sudhaar kiye: font path theek, 5 naye test jode, override dir banana.

## Jaanch (asal run, /tmp copy par)
- Test **27/27 PASS** (offline).
- Behaviour-preservation probe asal repo root par: output dir, legacy assets, tunnel,
  7 font, voice_src — sab **wahi purane path** mile.
- `tts_python` ab `/usr/bin/python3` deta hai kyunki `/tmp/ttsvenv` nahi hai; par system
  python mein `edge_tts`/`websockets` **installed nahi** — asal TTS run se pehle
  `CM_TTS_PYTHON` sahi venv par set karna hoga, warna synth loud fail hoga (chup nahi).
- Asal script render run nahi hua.

## Design
Ek naya `pipeline/legacy_paths.py`: ROOT `__file__` se (cwd/home nahi), env override
(`CM_OUTPUT_ROOT`, `CM_LEGACY_ASSETS`, `CM_TTS_PYTHON`, `CM_FONT_DIR`, `CM_VOICE_SRC`,
per-font env), galat env = loud RuntimeError, font kabhi substitute nahi (Devanagari tofu
khatra), POSIX par exact case match, Windows `Scripts/python.exe` + `C:\Windows\Fonts`.
Import `import legacy_paths as lp` dono tareeke chalta hai (`python pipeline/make_X.py`
aur pipeline/ ke andar se), kyunki script ki directory sys.path par aati hai.

## 1. pipeline/legacy_paths.py (nayi file, poori)

```python
"""Centralized path resolution for Channel Manager legacy pipeline scripts.

All functions are pure stdlib, offline, and accept an optional mapping-like
environment (e.g. ``os.environ`` or ``types.MappingProxyType``).
"""

import os
import sys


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


# ---------------------------------------------------------------------------
# public API
# ---------------------------------------------------------------------------


def output_dir(name, env=None):
    """Return the output directory for a given batch/version name.

    If ``CM_OUTPUT_ROOT`` is set, it is used as the parent directory;
    otherwise ``ROOT/output/<name>`` is used.
    Directory is NOT created.
    """
    env = os.environ if env is None else env
    key = "CM_OUTPUT_ROOT"
    if key in env:
        root = _clean_env_value(env[key], key)
        root = os.path.abspath(root)  # relative → absolute
        return os.path.join(root, name)
    return os.path.join(_current_root(), "output", name)


def legacy_assets(env=None):
    """Return path to the legacy shared assets directory (system_v5)."""
    env = os.environ if env is None else env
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
    env = os.environ if env is None else env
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

    Never returns a nonexistent path.
    """
    env = os.environ if env is None else env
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
                if _is_executable(cand):
                    return cand
            raise RuntimeError(
                f"CM_TTS_PYTHON points to directory but no python executable found inside. "
                f"Searched: {candidates}."
            )
        if _is_executable(val):
            return val
        raise RuntimeError(
            f"CM_TTS_PYTHON value does not point to an existing executable: {val}"
        )

    # Default fallback
    default = "/tmp/ttsvenv/bin/python"
    if _is_executable(default):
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
    """
    env = os.environ if env is None else env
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
    env = os.environ if env is None else env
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

## 2. Header patches (4 script)

**Common import snippet (add after the existing `import` line in each script):**

```python
import legacy_paths as lp
```

This works because Python automatically adds the script’s directory (`pipeline/`) to `sys.path` both when running `python pipeline/make_X.py` from the repo root and when running `python make_X.py` from inside `pipeline/`.

### Patch 1 — `pipeline/make_voice_song_v12.py`

Old header:
```python
import os, subprocess, sys
W, H, FPS, SR = 1080, 1920, 24, 44100
BASE = os.path.expanduser("~/workspace/management_app/output/system_v12")
ASSETS = os.path.join(BASE, "assets")
VOICE_SRC = os.path.expanduser("~/workspace/user/files/upload-8a92f3b5.ogg")
LAT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
os.makedirs(os.path.join(BASE, "frames"), exist_ok=True)
```

New header:
```python
import os, subprocess, sys
import legacy_paths as lp
W, H, FPS, SR = 1080, 1920, 24, 44100
BASE = lp.output_dir("system_v12")
ASSETS = os.path.join(BASE, "assets")
VOICE_SRC = lp.voice_src()
LAT_B = lp.font_path("DejaVuSans-Bold.ttf")
os.makedirs(os.path.join(BASE, "frames"), exist_ok=True)
```

### Patch 2 — `pipeline/make_shayari_v8.py`

Old header:
```python
import os, subprocess, sys
W, H, FPS, SR = 1080, 1920, 24, 44100
BASE = os.path.expanduser("~/workspace/management_app/output/system_v8")
ASSETS = os.path.join(BASE, "assets")
V5A = os.path.expanduser("~/workspace/management_app/output/system_v5/assets")
TUNNEL = os.path.expanduser("~/workspace/management_app/pipeline/edge_tts_tunnel.py")
PY = "/tmp/ttsvenv/bin/python"
SERIF_B = "/usr/share/fonts/truetype/noto/NotoSerifDevanagari-Bold.ttf"
LAT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
os.makedirs(ASSETS, exist_ok=True); os.makedirs(os.path.join(BASE, "frames"), exist_ok=True)
```

New header:
```python
import os, subprocess, sys
import legacy_paths as lp
W, H, FPS, SR = 1080, 1920, 24, 44100
BASE = lp.output_dir("system_v8")
ASSETS = os.path.join(BASE, "assets")
V5A = lp.legacy_assets()
TUNNEL = lp.tunnel_path()
PY = lp.tts_python()
SERIF_B = lp.font_path("NotoSerifDevanagari-Bold.ttf")
LAT_B = lp.font_path("DejaVuSans-Bold.ttf")
os.makedirs(ASSETS, exist_ok=True); os.makedirs(os.path.join(BASE, "frames"), exist_ok=True)
```

### Patch 3 — `pipeline/make_editing_reel_week1.py`

Old header:
```python
import os, subprocess, sys, json
W, H, FPS, SR = 1080, 1920, 30, 44100
HOME = os.path.expanduser("~")
BASE = os.path.join(HOME, "workspace/management_app/output/batch_week1")
ASSETS = os.path.join(BASE, "assets_editing")
STOCK = os.path.join(HOME, "workspace/management_app/output/system_v5/assets")
TUNNEL = os.path.join(HOME, "workspace/management_app/pipeline/edge_tts_tunnel.py")
PY = "/tmp/ttsvenv/bin/python"
FONT_B = "/usr/share/fonts/truetype/noto/NotoSans-ExtraBold.ttf"
FONT_BLK = "/usr/share/fonts/truetype/noto/NotoSans-Black.ttf"
OUT = os.path.join(BASE, "editing_reel.mp4")
os.makedirs(ASSETS, exist_ok=True)
```

New header:
```python
import os, subprocess, sys, json
import legacy_paths as lp
W, H, FPS, SR = 1080, 1920, 30, 44100
HOME = os.path.expanduser("~")
BASE = lp.output_dir("batch_week1")
ASSETS = os.path.join(BASE, "assets_editing")
STOCK = lp.legacy_assets()
TUNNEL = lp.tunnel_path()
PY = lp.tts_python()
FONT_B = lp.font_path("NotoSans-ExtraBold.ttf")
FONT_BLK = lp.font_path("NotoSans-Black.ttf")
OUT = os.path.join(BASE, "editing_reel.mp4")
os.makedirs(ASSETS, exist_ok=True)
```

### Patch 4 — `pipeline/make_ramtech_week1.py`

Old header:
```python
import math, os, subprocess, time
W, H, FPS, SR = 1080, 1920, 24, 44100
BASE = os.path.expanduser("~/workspace/management_app/output/batch_week1")
ASSETS = os.path.join(BASE, "assets")
TUNNEL = os.path.expanduser("~/workspace/management_app/pipeline/edge_tts_tunnel.py")
PY = "/tmp/ttsvenv/bin/python"
FB = "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"
FR = "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"
os.makedirs(ASSETS, exist_ok=True); os.makedirs(os.path.join(BASE, "frames"), exist_ok=True)
```

New header:
```python
import math, os, subprocess, time
import legacy_paths as lp
W, H, FPS, SR = 1080, 1920, 24, 44100
BASE = lp.output_dir("batch_week1")
ASSETS = os.path.join(BASE, "assets")
TUNNEL = lp.tunnel_path()
PY = lp.tts_python()
FB = lp.font_path("NotoSans-Bold.ttf")
FR = lp.font_path("NotoSans-Regular.ttf")
os.makedirs(ASSETS, exist_ok=True); os.makedirs(os.path.join(BASE, "frames"), exist_ok=True)
```

---

## 3. pipeline/tests/test_legacy_paths.py (nayi file, poori)

```python
"""Offline unit tests for pipeline/legacy_paths.py."""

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
        # Restore original root (computed from __file__)
        lp._set_root_for_tests(lp.REPO_ROOT)

    def _make_file(self, path, executable=False, content=""):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(content)
        if executable:
            os.chmod(path, 0o755)
        return path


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
        # Ensure the /tmp/ttsvenv/bin/python path does not exist.
        with patch("legacy_paths._is_executable", return_value=False):
            # We need to also make sure the default path does not exist.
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
        # Force the legacy path not to exist.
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
            self.assertIn(os.path.join(self.root, "assets", "fonts"), str(e))

if __name__ == "__main__":
    unittest.main()
```

## Apply notes
1. Pehle `legacy_paths.py`, phir 4 header patch, phir test file; test chalao.
2. Galat env set ho toh script shuru mein hi RuntimeError par rukega — jaan-boojh kar hai,
   silent fallback nahi.
3. Asal TTS ke liye `CM_TTS_PYTHON` us venv par set karo jismein edge_tts hai.
4. `make_batch_week1_snap.py` is draft mein nahi hai (keep-newest list mein nahi tha);
   wahi pattern uspar bhi lagega agar Rishabh use rakhe.
5. Legacy guard draft (`CM_ALLOW_LEGACY_MAKE=1`) alag hai; dono saath lag sakte hain,
   takkar nahi.
6. Posting taale band — 17 Dec 2026 se pehle kuch nahi, tab bhi sirf final OK par.
