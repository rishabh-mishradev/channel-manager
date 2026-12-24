# Mercury draft — make_batch_week1_snap.py legacy_paths pattern (15 Dec 2026)

**Status: DRAFT, apply-ready (apply-order ke saath). Asal pipeline mein apply NAHI kiya**
(apply workers chal rahe hain). Posting taale band, kuch post/deploy/push/network nahi hua.

## Gap (verify kiya)
`pipeline/make_batch_week1_snap.py` header mein hardcoded path:
`~/workspace/management_app/output/batch_week1`, `~/workspace/management_app/pipeline/edge_tts_tunnel.py`,
`/tmp/ttsvenv/bin/python`, teen `/usr/share/fonts/...` font.
Is VM par `/tmp/ttsvenv` **hai hi nahi** — pehli synth par fail hota; teenon font file maujood hain;
`output/batch_week1/assets` maujood hai. `SANS_B` define hai par script mein kahin use nahi hota
(grep se verify). Koi code/workflow/test is script ko reference nahi karta, sirf docs.
`pipeline/legacy_paths.py` asal pipeline mein abhi nahi hai — woh keep-newest draft
(`docs/MERCURY-LEGACY-KEEPNEWEST-PATHS-15DEC.md`) mein hai, isliye apply-order lazmi hai.

## Mercury kaam
Kul 3 Mercury call, 22,340 token (9,729 + 5,061 reject + 7,550).
- Round 1: header patch sahi; test 7/8 — `test_no_hardcoded` resolved font path par
  `/usr/share/fonts` dhoondh kar fail (font wahi rehte hain, check sirf source par hona chahiye tha);
  fake root `/tmp/fake_workspace` asal disk par ban gaya (makedirs side effect);
  fake env semantics asal API se alag (`BAD` invent, env ko string mana).
- Corrected round reject: Mercury ne `legacy_header.py` file aur fallback header invent kar diya.
- Round 3 (poora context dobara): test sahi aaya, 5/5 PASS. Muse ke chhote sudhaar:
  setUp mein managed env clear (bahari `CM_OUTPUT_ROOT` leak rokne ke liye, leak-test ke saath pass),
  exec ke baad env restore (subTest takkar rokne ke liye), script na mile toh SkipTest.

## Jaanch (asal run, /tmp sandbox copy par)
- Naya test **5/5 PASS** offline, koi directory nahi bani, fake root temp ke andar.
- Header asal draft `legacy_paths.py` ke saath exec karke verify: BASE/ASSETS/TUNNEL teeno
  maujood path, teenon font exact wahi purane path, `PY` = `sys.executable`
  (`/tmp/ttsvenv` na hone par fallback; asal TTS ke liye `CM_TTS_PYTHON` sahi venv par set karna hoga,
  warna synth loud fail hoga — chup nahi).
- Asal script render run nahi hua. Behaviour preservation: BASE/TUNNEL suffix aur font
  filename bilkul wahi, sirf PY toota-hua path se chalne-wale interpreter par gaya.

## 1. Header patch — pipeline/make_batch_week1_snap.py

Old header:
```python
import os, subprocess, sys, time
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageEnhance

W,H,FPS,SR=1080,1920,24,44100
BASE=os.path.expanduser("~/workspace/management_app/output/batch_week1")
ASSETS=os.path.join(BASE,"assets")
TUNNEL=os.path.expanduser("~/workspace/management_app/pipeline/edge_tts_tunnel.py")
PY="/tmp/ttsvenv/bin/python"
SERIF_B="/usr/share/fonts/truetype/noto/NotoSerifDevanagari-Bold.ttf"
SANS_B="/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf"
LAT_B="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
os.makedirs(os.path.join(ASSETS,"frames"),exist_ok=True)
```

New header (variable naam wahi, makedirs semantics wahi):
```python
import os, subprocess, sys, time
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageEnhance
import legacy_paths as lp

W,H,FPS,SR=1080,1920,24,44100
BASE=lp.output_dir("batch_week1")
ASSETS=os.path.join(BASE,"assets")
TUNNEL=lp.tunnel_path()
PY=lp.tts_python()
SERIF_B=lp.font_path("NotoSerifDevanagari-Bold.ttf")
SANS_B=lp.font_path("NotoSansDevanagari-Bold.ttf")  # unused, kept for compatibility/explicit
LAT_B=lp.font_path("DejaVuSans-Bold.ttf")
os.makedirs(os.path.join(ASSETS,"frames"),exist_ok=True)
```

**SANS_B faisla:** eager resolution rakha — baaki keep-newest script jaisa fail-loud bartav,
header simple. Trade-off saaf hai: `NotoSansDevanagari-Bold.ttf` na mile toh script shuru mein
rukega halanki font use nahi hota; par font gayab hona aam taur par poore Noto setup ke gayab
hone ka sanket hai, loud rukna sahi hai. Lazy karna variable ka type badal deta.

## 2. pipeline/tests/test_make_batch_week1_snap_paths.py (nayi file, poori)

```python
import ast
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

# We are located at pipeline/tests/test_make_batch_week1_snap_paths.py
SCRIPT_PATH = Path(__file__).resolve().parents[2] / "pipeline" / "make_batch_week1_snap.py"

# The three environment variables we manage
ENV_VARS = ("CM_OUTPUT_ROOT", "CM_TTS_PYTHON", "CM_FONT_DIR")


def _make_fake_legacy_paths(root):
    """Create and return a fake `legacy_paths` module with the given root."""
    mod = types.ModuleType("legacy_paths")

    def output_dir(name, env=None):
        if env is None:
            env = os.environ
        cm_root = env.get("CM_OUTPUT_ROOT")
        if cm_root:
            if cm_root != cm_root.strip() or any(ord(ch) < 32 for ch in cm_root):
                raise RuntimeError("CM_OUTPUT_ROOT has whitespace/control characters")
            return os.path.join(cm_root, name)
        return os.path.join(root, "output", name)

    def tunnel_path(env=None):
        return os.path.join(root, "pipeline", "edge_tts_tunnel.py")

    def tts_python(env=None):
        if env is None:
            env = os.environ
        tts = env.get("CM_TTS_PYTHON")
        if tts:
            if tts != tts.strip() or any(ord(ch) < 32 for ch in tts):
                raise RuntimeError("CM_TTS_PYTHON has whitespace/control characters")
            if not os.path.isfile(tts):
                raise RuntimeError("CM_TTS_PYTHON does not point to an existing file")
            return tts
        return sys.executable

    def font_path(filename, env_var=None, env=None):
        if env is None:
            env = os.environ
        font_dir = env.get("CM_FONT_DIR")
        if font_dir:
            if font_dir != font_dir.strip() or any(ord(ch) < 32 for ch in font_dir):
                raise RuntimeError("CM_FONT_DIR has whitespace/control characters")
            if not os.path.isdir(font_dir):
                raise RuntimeError("CM_FONT_DIR does not point to an existing directory")
            base = font_dir
        else:
            base = os.path.join(root, "fonts")
        return os.path.join(base, filename)

    mod.output_dir = output_dir
    mod.tunnel_path = tunnel_path
    mod.tts_python = tts_python
    mod.font_path = font_path
    return mod


def _extract_header(path):
    """Return the header of the script (everything before the first def/class)."""
    with open(path, "r", encoding="utf-8") as f:
        source = f.read()
    tree = ast.parse(source)
    lines = source.splitlines()
    first_stmt_line = len(lines) + 1  # default: entire file
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            first_stmt_line = min(first_stmt_line, node.lineno)
    return "\n".join(lines[: first_stmt_line - 1])


class TestMakeBatchWeek1SnapPaths(unittest.TestCase):
    def setUp(self):
        # Temporary directory for the fake root
        self._tmpdir_obj = tempfile.TemporaryDirectory()
        self.root = self._tmpdir_obj.name
        self.addCleanup(self._tmpdir_obj.cleanup)

        # Save original environment and sys.modules entry
        self._orig_env = {k: os.environ.get(k) for k in ENV_VARS}
        self._orig_module = sys.modules.get("legacy_paths")

        # Deterministic env: clear managed vars (restored in tearDown)
        for key in ENV_VARS:
            os.environ.pop(key, None)

        # Inject fake legacy_paths
        self.fake_lp = _make_fake_legacy_paths(self.root)
        sys.modules["legacy_paths"] = self.fake_lp

    def tearDown(self):
        # Restore environment variables
        for key, val in self._orig_env.items():
            if val is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = val

        # Restore original legacy_paths module (or remove if it didn't exist)
        if self._orig_module is not None:
            sys.modules["legacy_paths"] = self._orig_module
        else:
            sys.modules.pop("legacy_paths", None)

    def _get_header(self):
        if not SCRIPT_PATH.exists():
            self.skipTest("make_batch_week1_snap.py not found")
        return _extract_header(SCRIPT_PATH)

    def _execute_header(self, env_updates=None):
        """
        Extract and exec the header. Returns (namespace_dict, makedirs_mock).
        `env_updates` is a dict of env vars to set for the duration of exec.
        """
        header = self._get_header()
        namespace = {}

        # Patch os.makedirs so nothing is actually created
        saved = {k: os.environ.get(k) for k in ENV_VARS}
        try:
            with mock.patch("os.makedirs") as mock_mkdir:
                if env_updates:
                    for k, v in env_updates.items():
                        os.environ[k] = v
                exec(header, namespace)
                return namespace, mock_mkdir
        finally:
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def test_all_variables_resolve_with_defaults(self):
        ns, _ = self._execute_header()

        expected_base = os.path.join(self.root, "output", "batch_week1")
        self.assertEqual(ns["BASE"], expected_base)
        self.assertEqual(ns["ASSETS"], os.path.join(expected_base, "assets"))
        self.assertEqual(
            ns["TUNNEL"],
            os.path.join(self.root, "pipeline", "edge_tts_tunnel.py"),
        )
        self.assertEqual(ns["PY"], sys.executable)

        # Font paths
        self.assertEqual(
            ns["SERIF_B"],
            os.path.join(self.root, "fonts", "NotoSerifDevanagari-Bold.ttf"),
        )
        self.assertEqual(
            ns["SANS_B"],
            os.path.join(self.root, "fonts", "NotoSansDevanagari-Bold.ttf"),
        )
        self.assertEqual(
            ns["LAT_B"],
            os.path.join(self.root, "fonts", "DejaVuSans-Bold.ttf"),
        )

    def test_cm_output_root_override(self):
        # Use another temporary path for CM_OUTPUT_ROOT
        with tempfile.TemporaryDirectory() as cm_root:
            ns, _ = self._execute_header({"CM_OUTPUT_ROOT": cm_root})
            self.assertEqual(
                ns["BASE"], os.path.join(cm_root, "batch_week1")
            )

    def test_bad_env_vars_raise_runtime_error(self):
        bad_values = [
            {"CM_OUTPUT_ROOT": "   "},
            {"CM_TTS_PYTHON": "/nonexistent/python"},
            {"CM_FONT_DIR": "/nonexistent/dir"},
        ]
        for bad in bad_values:
            with self.subTest(bad=bad):
                with self.assertRaises(RuntimeError):
                    self._execute_header(bad)

    def test_no_hardcoded_paths_in_source(self):
        header_source = self._get_header()
        for forbidden in ("~/workspace", "/tmp/ttsvenv", "/usr/share/fonts"):
            self.assertNotIn(forbidden, header_source)

    def test_makedirs_mocked_and_called_correctly(self):
        ns, mock_mkdir = self._execute_header()
        expected_frames_dir = os.path.join(ns["ASSETS"], "frames")
        mock_mkdir.assert_called_once_with(expected_frames_dir, exist_ok=True)
        # Because we mocked os.makedirs, the directory should not exist
        self.assertFalse(os.path.isdir(expected_frames_dir))


if __name__ == "__main__":
    unittest.main()
```

## Apply notes
1. **Apply-order:** pehle keep-newest draft (`legacy_paths.py` + 4 header patch + uska test),
   phir ye header patch + ye test. Ulta lagaya toh script `ModuleNotFoundError` par rukega.
   Test fake module inject karta hai, isliye test asal `legacy_paths.py` bina bhi chalta hai,
   par asal script ko woh chahiye.
2. Galat env (`CM_OUTPUT_ROOT`/`CM_TTS_PYTHON`/`CM_FONT_DIR`) set ho toh script shuru mein
   RuntimeError par rukega — jaan-boojh kar hai, silent fallback nahi.
3. Asal TTS ke liye `CM_TTS_PYTHON` us venv par set karo jismein edge_tts hai.
4. Legacy guard draft (`CM_ALLOW_LEGACY_MAKE=1`) alag hai; dono saath lag sakte hain, takkar nahi.
5. Posting taale band — 17 Dec 2026 se pehle kuch nahi, tab bhi sirf final OK par.

## Agla gap
`make_reel.py` (documented script, legacy nahi) ke absolute-path jaanch, ya baaki legacy
scripton ka archive faisla (Rishabh ka).
