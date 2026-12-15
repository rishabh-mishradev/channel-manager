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
            self.assertIn(os.path.join(self.root, "assets", "fonts").replace("\\", "/"), str(e).replace("\\\\", "/"))

if __name__ == "__main__":
    unittest.main()
