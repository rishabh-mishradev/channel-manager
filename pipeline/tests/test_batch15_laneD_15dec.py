#!/usr/bin/env python3
"""Batch15 lane D offline tests (15 Dec 2026).

Covers both splices:
- pipeline/make_reel.py  (docs/MERCURY-MAKE-REEL-PATHS-15DEC.md)
- pipeline/make_batch_week1_snap.py header via legacy_paths, with the
  legacy_guard opt-in preserved (docs/MERCURY-LEGACY-BATCHSNAP-PATHS-15DEC.md)

Offline only: ffmpeg/render mocked, no network/post/deploy. The only
subprocess runs are make_reel.py CLI error paths (no render).
"""
import ast
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

PIPELINE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PIPELINE_DIR))

import make_reel as mr  # noqa: E402

BATCH_SCRIPT = PIPELINE_DIR / "make_batch_week1_snap.py"
ENV_VARS = ("CM_OUTPUT_ROOT", "CM_TTS_PYTHON", "CM_FONT_DIR", "CM_ALLOW_LEGACY_MAKE")


def _fake_ffmpeg_run(cmd, **kwargs):
    out_path = cmd[-1]
    parent = os.path.dirname(os.path.abspath(out_path))
    os.makedirs(parent, exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(b"fake mp4 bytes")
    return mock.MagicMock(returncode=0, stderr="")


class _EnvGuard(unittest.TestCase):
    def setUp(self):
        self._old_env = dict(os.environ)
        for k in ENV_VARS:
            os.environ.pop(k, None)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._old_env)


# ---------------------------------------------------------------- make_reel
class MakeReelFontTests(_EnvGuard):
    def test_devanagari_text_gets_devanagari_font_names(self):
        with mock.patch.object(mr, "_find_font_file",
                               return_value="/fake/NotoSansDevanagari-Bold.ttf") as mf, \
             mock.patch.object(mr.ImageFont, "truetype", return_value="FONT") as mt:
            self.assertEqual(mr.font(64, "नमस्ते दुनिया"), "FONT")
            names = mf.call_args[0][1]
            self.assertTrue(any("Devanagari" in n or "Nirmala" in n for n in names))
            mt.assert_called_once_with("/fake/NotoSansDevanagari-Bold.ttf", 64)

    def test_latin_text_gets_latin_font_names(self):
        with mock.patch.object(mr, "_find_font_file",
                               return_value="/fake/DejaVuSans-Bold.ttf") as mf, \
             mock.patch.object(mr.ImageFont, "truetype", return_value="FONT"):
            self.assertEqual(mr.font(64, "Hello world"), "FONT")
            names = mf.call_args[0][1]
            self.assertTrue(any("DejaVu" in n or "arial" in n.lower() for n in names))
            self.assertFalse(any("Devanagari" in n for n in names))

    def test_real_fonts_on_this_machine_if_present(self):
        # Real selection (no mock): Devanagari text must not resolve to DejaVu.
        try:
            dev = mr.font(64, "नमस्ते")
            lat = mr.font(64, "Hello")
        except RuntimeError:
            self.skipTest("no system fonts on this machine")
        self.assertIn("Devanagari", os.path.basename(dev.path))
        self.assertNotIn("Devanagari", os.path.basename(lat.path))

    def test_cm_font_dir_empty_and_control_char_raise(self):
        for bad in ("   ", "/bad\x01path"):
            os.environ["CM_FONT_DIR"] = bad
            with self.assertRaises(RuntimeError):
                mr.font(64, "test")

    def test_cm_font_dir_root_not_stripped_to_empty(self):
        self.assertEqual(mr._validate_font_dir("/"), "/")
        self.assertEqual(mr._validate_font_dir("/usr/share/fonts/"), "/usr/share/fonts")

    def test_cm_font_dir_nonexistent_raises_loud(self):
        with tempfile.TemporaryDirectory() as td:
            os.environ["CM_FONT_DIR"] = os.path.join(td, "no_such_subdir")
            with self.assertRaises(RuntimeError) as ctx:
                mr.font(64, "test")
            self.assertIn("CM_FONT_DIR", str(ctx.exception))

    def test_cm_font_dir_recursive_and_exclusive(self):
        real = mr._find_font_file(None, mr.LATIN_FONT_NAMES)
        if not real:
            self.skipTest("no real Latin font to copy")
        with tempfile.TemporaryDirectory() as td:
            nested = os.path.join(td, "deep", "deeper")
            os.makedirs(nested)
            shutil.copy(real, os.path.join(nested, os.path.basename(real)))
            os.environ["CM_FONT_DIR"] = td
            self.assertIsNotNone(mr.font(32, "Hello"))  # recursive find
            # Exclusive: only a Latin font inside -> Devanagari must fail loud,
            # not silently fall back to system fonts.
            with self.assertRaises(RuntimeError):
                mr.font(32, "नमस्ते")

    def test_no_font_found_raises_not_load_default(self):
        with mock.patch.object(mr, "_find_font_file", return_value=None):
            with self.assertRaises(RuntimeError) as ctx:
                mr.font(64, "some text")
            self.assertIn("No Latin font found", str(ctx.exception))
        src = (PIPELINE_DIR / "make_reel.py").read_text(encoding="utf-8")
        self.assertNotIn("load_default()", src.replace(
            "Never falls back to load_default()", ""))

    def test_has_devanagari_boundaries(self):
        self.assertTrue(mr._has_devanagari("नमस्ते"))
        self.assertTrue(mr._has_devanagari("Mix नमस्ते Latin"))
        self.assertFalse(mr._has_devanagari("Hello"))
        self.assertFalse(mr._has_devanagari(""))
        self.assertTrue(mr._has_devanagari("\u0900"))
        self.assertTrue(mr._has_devanagari("\u097f"))
        self.assertFalse(mr._has_devanagari("\u0899"))
        self.assertFalse(mr._has_devanagari("\u0980"))


class MakeReelPathTests(_EnvGuard):
    def setUp(self):
        super().setUp()
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = self._tmp.name

    def _mocked_make(self, out, **kw):
        frame = mock.MagicMock()
        frame.save = lambda p: None
        with mock.patch.object(mr, "frame", return_value=frame), \
             mock.patch.object(mr, "gradient", return_value=mock.MagicMock()), \
             mock.patch.object(mr.subprocess, "run", side_effect=_fake_ffmpeg_run), \
             mock.patch.object(mr.shutil, "which", return_value="/usr/bin/ffmpeg"):
            mr.make_reel("hook", "line one\nline two", out, **kw)

    def test_missing_music_raises_before_render(self):
        with mock.patch.object(mr, "frame") as mf:
            with self.assertRaises(FileNotFoundError):
                mr.make_reel("hook", "line1", os.path.join(self.tmp, "o.mp4"),
                             music=os.path.join(self.tmp, "nope.mp3"))
            mf.assert_not_called()

    def test_empty_text_raises(self):
        with self.assertRaises(ValueError):
            mr.make_reel("hook", "  \n ", os.path.join(self.tmp, "o.mp4"))

    def test_out_parent_dir_created(self):
        out = os.path.join(self.tmp, "a", "b", "c", "reel.mp4")
        self._mocked_make(out)
        self.assertTrue(os.path.isfile(out))

    def test_preexisting_frames_dir_untouched_and_tmpdir_cleaned(self):
        pre = os.path.join(self.tmp, "reel.mp4.frames")
        os.makedirs(pre)
        marker = os.path.join(pre, "keep.txt")
        Path(marker).write_text("do not delete")
        created = []
        real_mkdtemp = tempfile.mkdtemp

        def tracking_mkdtemp(*a, **kw):
            d = real_mkdtemp(dir=self.tmp)
            created.append(d)
            return d

        with mock.patch.object(mr.tempfile, "mkdtemp", side_effect=tracking_mkdtemp):
            self._mocked_make(os.path.join(self.tmp, "reel.mp4"))
        self.assertTrue(os.path.isfile(marker))          # old fixed dir untouched
        self.assertEqual(len(created), 1)
        self.assertFalse(os.path.exists(created[0]))      # unique tmpdir removed

    def test_tmpdir_cleanup_on_failure(self):
        created = []
        real_mkdtemp = tempfile.mkdtemp

        def tracking_mkdtemp(*a, **kw):
            d = real_mkdtemp(dir=self.tmp)
            created.append(d)
            return d

        with mock.patch.object(mr.tempfile, "mkdtemp", side_effect=tracking_mkdtemp), \
             mock.patch.object(mr, "frame", side_effect=RuntimeError("boom")), \
             mock.patch.object(mr, "gradient", return_value=mock.MagicMock()):
            with self.assertRaises(RuntimeError):
                mr.make_reel("hook", "line one", os.path.join(self.tmp, "r.mp4"))
        self.assertEqual(len(created), 1)
        self.assertFalse(os.path.exists(created[0]))

    def test_ffmpeg_missing_raises(self):
        frame = mock.MagicMock(); frame.save = lambda p: None
        with mock.patch.object(mr, "frame", return_value=frame), \
             mock.patch.object(mr, "gradient", return_value=mock.MagicMock()), \
             mock.patch.object(mr.shutil, "which", return_value=None):
            with self.assertRaises(RuntimeError) as ctx:
                mr.make_reel("hook", "line one", os.path.join(self.tmp, "r.mp4"))
            self.assertIn("ffmpeg", str(ctx.exception))

    def test_ffmpeg_zero_exit_but_no_output_raises(self):
        frame = mock.MagicMock(); frame.save = lambda p: None
        with mock.patch.object(mr, "frame", return_value=frame), \
             mock.patch.object(mr, "gradient", return_value=mock.MagicMock()), \
             mock.patch.object(mr.subprocess, "run",
                               return_value=mock.MagicMock(returncode=0, stderr="")), \
             mock.patch.object(mr.shutil, "which", return_value="/usr/bin/ffmpeg"):
            with self.assertRaises(RuntimeError) as ctx:
                mr.make_reel("hook", "line one", os.path.join(self.tmp, "r.mp4"))
            self.assertIn("ffmpeg", str(ctx.exception))


class MakeReelCliErrorTests(_EnvGuard):
    """Real CLI, error paths only — no render happens."""
    def _run(self, *args):
        env = {k: v for k, v in os.environ.items() if k not in ENV_VARS}
        env["CM_ALLOW_LEGACY_MAKE"] = "1"  # 15 Dec storage guard opt-in
        return subprocess.run(
            [sys.executable, str(PIPELINE_DIR / "make_reel.py"), *args],
            capture_output=True, text=True, env=env, timeout=60)

    def test_missing_batch_file_clean_error(self):
        r = self._run("--batch", "/nonexistent/batch.json")
        self.assertEqual(r.returncode, 1)
        self.assertIn("batch file not found", r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_invalid_batch_json_clean_error(self):
        with tempfile.TemporaryDirectory() as td:
            bad = os.path.join(td, "bad.json")
            Path(bad).write_text("{not valid json")
            r = self._run("--batch", bad)
            self.assertEqual(r.returncode, 1)
            self.assertIn("invalid JSON", r.stderr)
            self.assertNotIn("Traceback", r.stderr)

    def test_batch_missing_shayari_field_clean_error(self):
        with tempfile.TemporaryDirectory() as td:
            bf = os.path.join(td, "batch.json")
            Path(bf).write_text(json.dumps({"reels": [{"hook": "x"}]}))
            r = self._run("--batch", bf, "--outdir", os.path.join(td, "out"))
            self.assertEqual(r.returncode, 1)
            self.assertIn("shayari_hing", r.stderr)
            self.assertNotIn("Traceback", r.stderr)

    def test_missing_text_clean_error(self):
        r = self._run()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("--text is required", r.stderr)


# ------------------------------------------------- make_batch_week1_snap
def _make_fake_legacy_paths(root):
    mod = types.ModuleType("legacy_paths")

    def _check(name, val):
        if val != val.strip() or not val.strip() or any(ord(c) < 32 for c in val):
            raise RuntimeError(f"{name} has whitespace/control characters")

    def output_dir(name, env=None):
        env = os.environ if env is None else env
        cm = env.get("CM_OUTPUT_ROOT")
        if cm:
            _check("CM_OUTPUT_ROOT", cm)
            return os.path.join(cm, name)
        return os.path.join(root, "output", name)

    def tunnel_path(env=None):
        return os.path.join(root, "pipeline", "edge_tts_tunnel.py")

    def tts_python(env=None):
        env = os.environ if env is None else env
        tts = env.get("CM_TTS_PYTHON")
        if tts:
            _check("CM_TTS_PYTHON", tts)
            if not os.path.isfile(tts):
                raise RuntimeError("CM_TTS_PYTHON does not point to an existing file")
            return tts
        return sys.executable

    def font_path(filename, env_var=None, env=None):
        env = os.environ if env is None else env
        fd = env.get("CM_FONT_DIR")
        if fd:
            _check("CM_FONT_DIR", fd)
            if not os.path.isdir(fd):
                raise RuntimeError("CM_FONT_DIR does not point to an existing directory")
            return os.path.join(fd, filename)
        return os.path.join(root, "fonts", filename)

    mod.output_dir, mod.tunnel_path = output_dir, tunnel_path
    mod.tts_python, mod.font_path = tts_python, font_path
    return mod


def _make_fake_legacy_guard():
    """Same opt-in semantics as pipeline/legacy_guard.py, records calls."""
    mod = types.ModuleType("legacy_guard")
    mod.calls = []

    def require_legacy_optin(script_name, env=None):
        mod.calls.append(script_name)
        env = os.environ if env is None else env
        if env.get("CM_ALLOW_LEGACY_MAKE") != "1":
            raise RuntimeError(
                f"Legacy script {script_name} requires CM_ALLOW_LEGACY_MAKE=1")

    mod.require_legacy_optin = require_legacy_optin
    return mod


def _extract_header(path):
    source = Path(path).read_text(encoding="utf-8")
    tree = ast.parse(source)
    lines = source.splitlines()
    first = len(lines) + 1
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            first = min(first, node.lineno)
    return "\n".join(lines[:first - 1])


class BatchWeek1SnapPathsTests(_EnvGuard):
    def setUp(self):
        super().setUp()
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = self._tmp.name
        self._orig_modules = {k: sys.modules.get(k)
                              for k in ("legacy_paths", "legacy_guard")}
        self.fake_guard = _make_fake_legacy_guard()
        sys.modules["legacy_paths"] = _make_fake_legacy_paths(self.root)
        sys.modules["legacy_guard"] = self.fake_guard

    def tearDown(self):
        for k, v in self._orig_modules.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v
        super().tearDown()

    def _exec_header(self, env_updates=None):
        if not BATCH_SCRIPT.exists():
            self.skipTest("make_batch_week1_snap.py not found")
        header = _extract_header(BATCH_SCRIPT)
        ns = {"__file__": str(BATCH_SCRIPT)}
        saved = {k: os.environ.get(k) for k in ENV_VARS}
        try:
            os.environ["CM_ALLOW_LEGACY_MAKE"] = "1"
            if env_updates:
                os.environ.update(env_updates)
            with mock.patch("os.makedirs") as mock_mkdir:
                exec(header, ns)
            return ns, mock_mkdir
        finally:
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def test_guard_optin_preserved_and_enforced(self):
        src = BATCH_SCRIPT.read_text(encoding="utf-8")
        self.assertIn("from legacy_guard import require_legacy_optin", src)
        # guard runs before legacy_paths import / any path resolution
        self.assertLess(src.index("_require_legacy_optin("),
                        src.index("import legacy_paths as lp"))
        # without opt-in the header must refuse
        header = _extract_header(BATCH_SCRIPT)
        os.environ.pop("CM_ALLOW_LEGACY_MAKE", None)
        with mock.patch("os.makedirs"):
            with self.assertRaises(RuntimeError) as ctx:
                exec(header, {"__file__": str(BATCH_SCRIPT)})
        self.assertIn("CM_ALLOW_LEGACY_MAKE=1", str(ctx.exception))
        self.assertIn("make_batch_week1_snap.py", self.fake_guard.calls)

    def test_all_variables_resolve_with_defaults(self):
        ns, _ = self._exec_header()
        base = os.path.join(self.root, "output", "batch_week1")
        self.assertEqual(ns["BASE"], base)
        self.assertEqual(ns["ASSETS"], os.path.join(base, "assets"))
        self.assertEqual(ns["TUNNEL"],
                         os.path.join(self.root, "pipeline", "edge_tts_tunnel.py"))
        self.assertEqual(ns["PY"], sys.executable)
        self.assertEqual(ns["SERIF_B"], os.path.join(
            self.root, "fonts", "NotoSerifDevanagari-Bold.ttf"))
        self.assertEqual(ns["SANS_B"], os.path.join(
            self.root, "fonts", "NotoSansDevanagari-Bold.ttf"))
        self.assertEqual(ns["LAT_B"], os.path.join(
            self.root, "fonts", "DejaVuSans-Bold.ttf"))

    def test_cm_output_root_override(self):
        with tempfile.TemporaryDirectory() as cm_root:
            ns, _ = self._exec_header({"CM_OUTPUT_ROOT": cm_root})
            self.assertEqual(ns["BASE"], os.path.join(cm_root, "batch_week1"))

    def test_bad_env_vars_raise_runtime_error(self):
        for bad in ({"CM_OUTPUT_ROOT": "   "},
                    {"CM_TTS_PYTHON": "/nonexistent/python"},
                    {"CM_FONT_DIR": "/nonexistent/dir"}):
            with self.subTest(bad=bad):
                with self.assertRaises(RuntimeError):
                    self._exec_header(bad)

    def test_no_hardcoded_paths_in_header_source(self):
        header = _extract_header(BATCH_SCRIPT)
        for forbidden in ("~/workspace", "/tmp/ttsvenv", "/usr/share/fonts"):
            self.assertNotIn(forbidden, header)

    def test_makedirs_mocked_and_called_correctly(self):
        ns, mock_mkdir = self._exec_header()
        frames = os.path.join(ns["ASSETS"], "frames")
        mock_mkdir.assert_called_once_with(frames, exist_ok=True)
        self.assertFalse(os.path.isdir(frames))

    def test_real_legacy_paths_resolve_on_this_machine(self):
        spec = importlib.util.spec_from_file_location(
            "legacy_paths_real", PIPELINE_DIR / "legacy_paths.py")
        lp = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(lp)
        self.assertTrue(lp.output_dir("batch_week1").endswith(
            os.path.join("output", "batch_week1")))
        self.assertTrue(os.path.isfile(lp.tunnel_path()))
        self.assertTrue(os.path.isfile(lp.tts_python()))
        for name in ("NotoSerifDevanagari-Bold.ttf",
                     "NotoSansDevanagari-Bold.ttf", "DejaVuSans-Bold.ttf"):
            try:
                self.assertTrue(os.path.isfile(lp.font_path(name)))
            except RuntimeError:
                self.skipTest(f"font {name} not installed on this machine")


if __name__ == "__main__":
    unittest.main()
