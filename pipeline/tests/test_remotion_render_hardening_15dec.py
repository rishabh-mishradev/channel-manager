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

    def _out_path(self):
        # /tmp hardcode nahi: render temp file out_mp4 ke hi
        # folder mein banata hai, /tmp full ho toh asal env
        # jaanch ENOSPC par girti thi. TMPDIR ka samman karo.
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        return os.path.join(os.path.realpath(tmpdir.name), "out.mp4")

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
        result = rr.render("HookCard", {"title": "Test"}, self._out_path(), env=env)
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
        result = rr.render("HookCard", {"title": "Test"}, self._out_path(), env=env)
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
            rr.render("HookCard", {"title": "Test"}, self._out_path(), env=env)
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
            # Windows short-name (RISHAB~1) vs long-name path ek hi
            # jagah hai — realpath se milao
            self.assertEqual(os.path.realpath(result["file"]),
                             os.path.realpath(os.path.join(real_dir, "out.mp4")))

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
        # Apply adapt (sakht): draft test absolute path dekar absolute-path
        # leak jaanchta tha (trivially pass). Relative path par asal jaanch.
        result = rr.render("HookCard", {"title": "Test"}, "rel_out.mp4",
                           env={"REMOTION_ENABLED": "false"})
        self.assertTrue(result["dry_run"])
        self.assertIn("rel_out.mp4", result["command"])
        self.assertNotIn(os.path.abspath("rel_out.mp4"), result["command"])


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


class TestApplyAdapt(unittest.TestCase):
    """Apply-lane adapt: draft ke chhute hue leak/case."""

    def test_scrub_spaced_assignment_no_leak(self):
        for text, secret in (("token: abc123", "abc123"),
                             ("password = hunter2", "hunter2"),
                             ("api_key: xyz789 baaki text", "xyz789")):
            scrubbed = rr._scrub(text)
            self.assertNotIn(secret, scrubbed, text)
            self.assertIn("[REDACTED]", scrubbed)
        self.assertIn("baaki text", rr._scrub("api_key: xyz789 baaki text"))

    def test_contains_spaced_assignment_detected(self):
        self.assertTrue(rr._contains_secret_key({"title": "password = hunter2"}))

    def test_substring_secret_name_still_blocked(self):
        # Purana substring behaviour barkarar (segment-only chhod deta tha).
        self.assertTrue(rr._contains_secret_key({"mytokenvalue": "x"}))
        self.assertTrue(rr._contains_secret_key({"secretkey": "x"}))
        self.assertFalse(rr._contains_secret_key({"PATH": "/usr/bin"}))

    def test_bidi_marks_rejected(self):
        for ch in ("\u200e", "\u200f", "\u061c"):
            with self.assertRaises(ValueError):
                rr.validate_props("HookCard", {"title": f"hello{ch}world"})


if __name__ == "__main__":
    unittest.main()
