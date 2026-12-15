"""Offline hardening tests for pipeline/legacy_paths.py (15 Dec 2026).

Sirf naye hardening cases; asal behaviour ke test test_legacy_paths.py
mein hain (draft mein poori copy thi, apply par duplicate hata diya).
"""

import os
import sys
import tempfile
import unittest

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

    def test_rejects_drive_unc_extended(self):
        for bad in ("C:\\evil", "C:evil", "\\\\server\\share",
                    "\\\\?\\C:\\evil", "\\evil", "a//b", "a/b/"):
            with self.assertRaises(RuntimeError, msg=bad):
                lp.output_dir(bad, self.env)

    def test_rejects_whitespace_segment(self):
        for bad in ("a/ /b", " a", "a ", "a/ b"):
            with self.assertRaises(RuntimeError, msg=bad):
                lp.output_dir(bad, self.env)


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

    def test_rejects_whitespace_edge_and_bad_env_var(self):
        with self.assertRaises(RuntimeError):
            lp.font_path(" MyFont.ttf", env=self.env)
        with self.assertRaises(RuntimeError):
            lp.font_path("MyFont.ttf", env_var=123, env=self.env)
        with self.assertRaises(RuntimeError):
            lp.font_path("MyFont.ttf", env_var="  ", env=self.env)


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

    @unittest.skipIf(os.name == "nt", "POSIX venv layout")
    def test_venv_python3_only(self):
        exe = self._make_file(
            os.path.join(self.root, "venv", "bin", "python3"), executable=True)
        self.env["CM_TTS_PYTHON"] = os.path.join(self.root, "venv")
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
