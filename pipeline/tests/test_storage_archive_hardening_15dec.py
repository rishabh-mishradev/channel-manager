"""Hardening tests for pipeline/storage_archive.py — network zero, fake opener."""
import unittest
import tempfile
import os
import json
import re
import collections.abc
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from datetime import datetime, timezone

try:
    from pipeline.storage_archive import (
        route_for, archive_status, telegram_archive, retention_plan,
        archive_file, manifest_verify, BOT_LIMIT, ROUTES
    )
except ImportError:
    from storage_archive import (
        route_for, archive_status, telegram_archive, retention_plan,
        archive_file, manifest_verify, BOT_LIMIT, ROUTES
    )

VALID_TOKEN = "123:ABCdefGHIJklMNOpqrSTUvwxYZ"
VALID_CHAT = "-1001234567890"
VALID_ENV = {"TG_BOT_TOKEN": VALID_TOKEN, "TG_ARCHIVE_CHAT_ID": VALID_CHAT}

FAKE_MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 100


def _make_file(suffix=".mp4", content=FAKE_MP4):
    f = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
    if content is not None:
        f.write(content)
    f.close()
    return f.name


class TestSecretFilenameBlocked(unittest.TestCase):
    def test_env_file_blocked(self):
        path = _make_file(suffix=".env", content=b"GROQ_API_KEY=sk-test123\n")
        try:
            calls = []
            def fake_opener(url, body, headers):
                calls.append(url)
                return {"ok": True, "result": {"message_id": 1}}
            with self.assertRaises(RuntimeError):
                telegram_archive(path, env=VALID_ENV, opener=fake_opener)
            self.assertEqual(calls, [], "opener must not be called for secret file")
        finally:
            os.unlink(path)

    def test_pem_file_blocked(self):
        path = _make_file(suffix=".pem", content=b"-----BEGIN FAKEPRIVATE KEY-----\nAAAA\n".replace(b"FAKE", b""))
        try:
            calls = []
            def fake_opener(url, body, headers):
                calls.append(url)
                return {"ok": True, "result": {"message_id": 1}}
            with self.assertRaises(RuntimeError):
                telegram_archive(path, env=VALID_ENV, opener=fake_opener)
            self.assertEqual(calls, [])
        finally:
            os.unlink(path)

    def test_key_file_blocked(self):
        path = _make_file(suffix=".key", content=b"secret-key-material")
        try:
            with self.assertRaises(RuntimeError):
                telegram_archive(path, env=VALID_ENV, opener=lambda u, b, h: {"ok": True, "result": {"message_id": 1}})
        finally:
            os.unlink(path)

    def test_id_rsa_blocked(self):
        path = _make_file(suffix="", content=b"id_rsa private key")
        # rename to id_rsa
        renamed = os.path.join(os.path.dirname(path), "id_rsa")
        os.rename(path, renamed)
        try:
            with self.assertRaises(RuntimeError):
                telegram_archive(renamed, env=VALID_ENV, opener=lambda u, b, h: {"ok": True, "result": {"message_id": 1}})
        finally:
            if os.path.exists(renamed):
                os.unlink(renamed)

    def test_credentials_file_blocked(self):
        path = _make_file(suffix="", content=b"user=admin pass=secret")
        renamed = os.path.join(os.path.dirname(path), "credentials.txt")
        os.rename(path, renamed)
        try:
            with self.assertRaises(RuntimeError):
                telegram_archive(renamed, env=VALID_ENV, opener=lambda u, b, h: {"ok": True, "result": {"message_id": 1}})
        finally:
            if os.path.exists(renamed):
                os.unlink(renamed)

    def test_route_for_secret_returns_blocked(self):
        kind, _ = route_for(".env")
        self.assertEqual(kind, "blocked")
        kind, _ = route_for("keys/server.pem")
        self.assertEqual(kind, "blocked")
        kind, _ = route_for("id_rsa")
        self.assertEqual(kind, "blocked")
        kind, _ = route_for("credentials.json")
        self.assertEqual(kind, "blocked")

    def test_archive_file_secret_blocked(self):
        path = _make_file(suffix=".env", content=b"GROQ_API_KEY=sk-test123\n")
        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                manifest = os.path.join(tmpdir, "manifest.json")
                with self.assertRaises(RuntimeError):
                    archive_file(path, manifest_path=manifest, env={"ARCHIVE_ENABLED": "false"})
        finally:
            os.unlink(path)


class TestCaptionScrub(unittest.TestCase):
    def test_caption_api_key_scrubbed(self):
        path = _make_file()
        try:
            captured = {}
            def fake_opener(url, body, headers):
                captured["body"] = body
                return {"ok": True, "result": {"message_id": 1}}
            telegram_archive(path, caption="api_key=gsk_FAKEefghijklmnopqrstuvwxyz", env=VALID_ENV, opener=fake_opener)
            body_str = captured["body"].decode("utf-8", errors="replace")
            self.assertNotIn("gsk_FAKEefghijklmnopqrstuvwxyz", body_str)
            self.assertIn("<redacted>", body_str)
        finally:
            os.unlink(path)

    def test_caption_bidi_stripped(self):
        path = _make_file()
        try:
            captured = {}
            def fake_opener(url, body, headers):
                captured["body"] = body
                return {"ok": True, "result": {"message_id": 1}}
            telegram_archive(path, caption="hello \u202eEVIL", env=VALID_ENV, opener=fake_opener)
            body_str = captured["body"].decode("utf-8", errors="replace")
            self.assertNotIn("\u202e", body_str)
            self.assertIn("hello", body_str)
        finally:
            os.unlink(path)

    def test_caption_devanagari_preserved(self):
        path = _make_file()
        try:
            captured = {}
            def fake_opener(url, body, headers):
                captured["body"] = body
                return {"ok": True, "result": {"message_id": 1}}
            telegram_archive(path, caption="नमस्ते दुनिया", env=VALID_ENV, opener=fake_opener)
            body_str = captured["body"].decode("utf-8", errors="replace")
            self.assertIn("नमस्ते दुनिया", body_str)
        finally:
            os.unlink(path)

    def test_caption_zwj_preserved(self):
        path = _make_file()
        try:
            captured = {}
            def fake_opener(url, body, headers):
                captured["body"] = body
                return {"ok": True, "result": {"message_id": 1}}
            # ZWJ U+200D in Devanagari conjunct
            caption = "क्\u200dष"
            telegram_archive(path, caption=caption, env=VALID_ENV, opener=fake_opener)
            body_str = captured["body"].decode("utf-8", errors="replace")
            self.assertIn("\u200d", body_str)
        finally:
            os.unlink(path)


class TestOpenerValidation(unittest.TestCase):
    def test_opener_ok_false_string_rejected(self):
        path = _make_file()
        try:
            def fake_opener(url, body, headers):
                return {"ok": "false"}
            with self.assertRaises(RuntimeError):
                telegram_archive(path, env=VALID_ENV, opener=fake_opener)
        finally:
            os.unlink(path)

    def test_opener_ok_true_no_result_rejected(self):
        path = _make_file()
        try:
            def fake_opener(url, body, headers):
                return {"ok": True}
            with self.assertRaises(RuntimeError):
                telegram_archive(path, env=VALID_ENV, opener=fake_opener)
        finally:
            os.unlink(path)

    def test_opener_ok_true_result_no_message_id_rejected(self):
        path = _make_file()
        try:
            def fake_opener(url, body, headers):
                return {"ok": True, "result": {}}
            with self.assertRaises(RuntimeError):
                telegram_archive(path, env=VALID_ENV, opener=fake_opener)
        finally:
            os.unlink(path)

    def test_opener_ok_true_message_id_string_rejected(self):
        path = _make_file()
        try:
            def fake_opener(url, body, headers):
                return {"ok": True, "result": {"message_id": "123"}}
            with self.assertRaises(RuntimeError):
                telegram_archive(path, env=VALID_ENV, opener=fake_opener)
        finally:
            os.unlink(path)

    def test_opener_ok_true_valid_result_accepted(self):
        path = _make_file()
        try:
            def fake_opener(url, body, headers):
                return {"ok": True, "result": {"message_id": 42}}
            result = telegram_archive(path, env=VALID_ENV, opener=fake_opener)
            self.assertTrue(result["ok"])
            self.assertEqual(result["result"]["message_id"], 42)
            self.assertFalse(result["send_copy"])
        finally:
            os.unlink(path)


class TestEmptyFileRejected(unittest.TestCase):
    def test_empty_mp4_rejected(self):
        path = _make_file(content=b"")
        try:
            with self.assertRaises(RuntimeError):
                telegram_archive(path, env=VALID_ENV, opener=lambda u, b, h: {"ok": True, "result": {"message_id": 1}})
        finally:
            os.unlink(path)

    def test_empty_file_archive_file_rejected(self):
        path = _make_file(content=b"")
        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                manifest = os.path.join(tmpdir, "manifest.json")
                with self.assertRaises(RuntimeError):
                    archive_file(path, manifest_path=manifest, env={"ARCHIVE_ENABLED": "false"})
        finally:
            os.unlink(path)


class TestTokenChatValidation(unittest.TestCase):
    def test_token_injection_rejected(self):
        path = _make_file()
        try:
            calls = []
            def fake_opener(url, body, headers):
                calls.append(url)
                return {"ok": True, "result": {"message_id": 1}}
            bad_env = {"TG_BOT_TOKEN": VALID_TOKEN + "/../../getMe?x=",
                       "TG_ARCHIVE_CHAT_ID": VALID_CHAT}
            with self.assertRaises(RuntimeError):
                telegram_archive(path, env=bad_env, opener=fake_opener)
            self.assertEqual(calls, [], "opener must not be called for invalid token")
        finally:
            os.unlink(path)

    def test_token_short_rejected(self):
        path = _make_file()
        try:
            bad_env = {"TG_BOT_TOKEN": "123:short",
                       "TG_ARCHIVE_CHAT_ID": VALID_CHAT}
            with self.assertRaises(RuntimeError):
                telegram_archive(path, env=bad_env, opener=lambda u, b, h: {"ok": True, "result": {"message_id": 1}})
        finally:
            os.unlink(path)

    def test_chat_id_non_numeric_rejected(self):
        path = _make_file()
        try:
            bad_env = {"TG_BOT_TOKEN": VALID_TOKEN,
                       "TG_ARCHIVE_CHAT_ID": "abc123"}
            with self.assertRaises(RuntimeError):
                telegram_archive(path, env=bad_env, opener=lambda u, b, h: {"ok": True, "result": {"message_id": 1}})
        finally:
            os.unlink(path)

    def test_chat_id_too_short_rejected(self):
        path = _make_file()
        try:
            bad_env = {"TG_BOT_TOKEN": VALID_TOKEN,
                       "TG_ARCHIVE_CHAT_ID": "-1"}
            with self.assertRaises(RuntimeError):
                telegram_archive(path, env=bad_env, opener=lambda u, b, h: {"ok": True, "result": {"message_id": 1}})
        finally:
            os.unlink(path)


class TestEvilEnv(unittest.TestCase):
    class EvilEnv(collections.abc.Mapping):
        def __getitem__(self, key):
            raise KeyError(key)
        def __iter__(self):
            return iter(())
        def __len__(self):
            return 0
        def get(self, key, default=None):
            raise RuntimeError("boom")

    def test_archive_status_no_crash(self):
        result = archive_status(self.EvilEnv())
        self.assertIs(result["enabled"], False)
        self.assertIs(result["token"], False)
        self.assertIs(result["chat_id"], False)
        self.assertIn("fail closed", result["note"])

    def test_archive_file_evil_env_no_crash(self):
        path = _make_file(suffix=".txt", content=b"hello")
        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                manifest = os.path.join(tmpdir, "manifest.json")
                # Should not crash; env read fails → treated as empty
                result = archive_file(path, manifest_path=manifest, env=self.EvilEnv())
                self.assertEqual(result["master_status"], "route-only")
        finally:
            os.unlink(path)


class TestChannelJobIdScrub(unittest.TestCase):
    def test_channel_bidi_stripped(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            manifest = os.path.join(tmpdir, "manifest.json")
            path = os.path.join(tmpdir, "test.txt")
            with open(path, "w") as f:
                f.write("hello")
            result = archive_file(path, manifest_path=manifest,
                                  env={"ARCHIVE_ENABLED": "false"},
                                  channel="my_channel\u202eEVIL",
                                  job_id="job_123")
            self.assertNotIn("\u202e", result["channel"])
            self.assertEqual(result["job_id"], "job_123")

    def test_channel_secret_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            manifest = os.path.join(tmpdir, "manifest.json")
            path = os.path.join(tmpdir, "test.txt")
            with open(path, "w") as f:
                f.write("hello")
            with self.assertRaises(RuntimeError):
                archive_file(path, manifest_path=manifest,
                             env={"ARCHIVE_ENABLED": "false"},
                             channel="api_key=gsk_FAKEefghijklmnopqrstuvwxyz",
                             job_id="job_123")

    def test_jobid_secret_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            manifest = os.path.join(tmpdir, "manifest.json")
            path = os.path.join(tmpdir, "test.txt")
            with open(path, "w") as f:
                f.write("hello")
            with self.assertRaises(RuntimeError):
                archive_file(path, manifest_path=manifest,
                             env={"ARCHIVE_ENABLED": "false"},
                             channel="ok_channel",
                             job_id="token=abc123secret")

    def test_manifest_contains_scrubbed_values(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            manifest = os.path.join(tmpdir, "manifest.json")
            path = os.path.join(tmpdir, "test.txt")
            with open(path, "w") as f:
                f.write("hello")
            archive_file(path, manifest_path=manifest,
                         env={"ARCHIVE_ENABLED": "false"},
                         channel="ch\u202eX",
                         job_id="job_1")
            with open(manifest, encoding="utf-8") as f:
                entries = json.load(f)
            self.assertNotIn("\u202e", entries[0]["channel"])
            self.assertEqual(entries[0]["job_id"], "job_1")


class TestNowValidation(unittest.TestCase):
    def test_now_string_9999_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            manifest = os.path.join(tmpdir, "manifest.json")
            with open(manifest, "w") as f:
                json.dump([], f)
            with self.assertRaises(RuntimeError):
                retention_plan(manifest, now="9999")

    def test_now_int_9999_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            manifest = os.path.join(tmpdir, "manifest.json")
            with open(manifest, "w") as f:
                json.dump([], f)
            with self.assertRaises(RuntimeError):
                retention_plan(manifest, now=9999)

    def test_now_datetime_9999_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            manifest = os.path.join(tmpdir, "manifest.json")
            with open(manifest, "w") as f:
                json.dump([], f)
            with self.assertRaises(RuntimeError):
                retention_plan(manifest, now=datetime(9999, 1, 1, tzinfo=timezone.utc))

    def test_now_valid_accepted(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            manifest = os.path.join(tmpdir, "manifest.json")
            with open(manifest, "w") as f:
                json.dump([], f)
            result = retention_plan(manifest, now="2024-01-15T00:00:00Z")
            self.assertEqual(result["total"], 0)


class TestHardlinkManifest(unittest.TestCase):
    def test_retention_plan_hardlink_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            manifest = os.path.join(tmpdir, "manifest.json")
            with open(manifest, "w") as f:
                json.dump([], f)
            hardlink = os.path.join(tmpdir, "manifest_hl.json")
            os.link(manifest, hardlink)
            with self.assertRaises(RuntimeError):
                retention_plan(hardlink)

    def test_archive_file_hardlink_manifest_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            manifest = os.path.join(tmpdir, "manifest.json")
            with open(manifest, "w") as f:
                json.dump([], f)
            hardlink = os.path.join(tmpdir, "manifest_hl.json")
            os.link(manifest, hardlink)
            file_path = os.path.join(tmpdir, "test.txt")
            with open(file_path, "w") as f:
                f.write("hello")
            with self.assertRaises(RuntimeError):
                archive_file(file_path, manifest_path=hardlink,
                             env={"ARCHIVE_ENABLED": "false"})

    def test_archive_file_hardlink_source_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            manifest = os.path.join(tmpdir, "manifest.json")
            file_path = os.path.join(tmpdir, "test.txt")
            with open(file_path, "w") as f:
                f.write("hello")
            hardlink = os.path.join(tmpdir, "test_hl.txt")
            os.link(file_path, hardlink)
            with self.assertRaises(RuntimeError):
                archive_file(hardlink, manifest_path=manifest,
                             env={"ARCHIVE_ENABLED": "false"})


class TestRegression(unittest.TestCase):
    def test_route_for_text(self):
        kind, route = route_for("notes.md")
        self.assertEqual(kind, "text")
        self.assertEqual(route, ROUTES["text"])

    def test_route_for_video_small(self):
        kind, _ = route_for("video.mp4", 1024 * 1024)
        self.assertEqual(kind, "video_final")

    def test_route_for_video_large(self):
        kind, _ = route_for("video.mp4", BOT_LIMIT + 1)
        self.assertEqual(kind, "assets")

    def test_route_for_assets(self):
        kind, _ = route_for("logo.png")
        self.assertEqual(kind, "assets")

    def test_archive_status_valid(self):
        result = archive_status(VALID_ENV)
        self.assertTrue(result["enabled"] is False)  # ARCHIVE_ENABLED not set
        self.assertTrue(result["token"])
        self.assertTrue(result["chat_id"])
        self.assertEqual(result["chat_source"], "TG_ARCHIVE_CHAT_ID")

    def test_archive_status_enabled_exact_true(self):
        env = dict(VALID_ENV)
        env["ARCHIVE_ENABLED"] = "true"
        result = archive_status(env)
        self.assertTrue(result["enabled"])
        env["ARCHIVE_ENABLED"] = "True"
        result = archive_status(env)
        self.assertTrue(result["enabled"])
        env["ARCHIVE_ENABLED"] = "TRUE"
        result = archive_status(env)
        self.assertTrue(result["enabled"])
        env["ARCHIVE_ENABLED"] = "1"
        result = archive_status(env)
        self.assertFalse(result["enabled"])
        env["ARCHIVE_ENABLED"] = "yes"
        result = archive_status(env)
        self.assertFalse(result["enabled"])

    def test_archive_file_idempotent_sha(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            manifest = os.path.join(tmpdir, "manifest.json")
            file_path = os.path.join(tmpdir, "test.txt")
            with open(file_path, "w") as f:
                f.write("hello world")
            env = {"ARCHIVE_ENABLED": "false"}
            result1 = archive_file(file_path, manifest_path=manifest, env=env)
            result2 = archive_file(file_path, manifest_path=manifest, env=env)
            # Apply-lane sudhaar: route-only "already archived" NAHI hai —
            # enabled hone par upgrade ka raasta khula rehna chahiye.
            # Dobara route-only, par manifest mein entry ek hi.
            self.assertEqual(result2["master_status"], "route-only")
            with open(manifest, encoding="utf-8") as f:
                self.assertEqual(len(json.load(f)), 1)

    def test_archive_file_corrupt_manifest_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            manifest = os.path.join(tmpdir, "manifest.json")
            with open(manifest, "w") as f:
                f.write("{not valid json")
            file_path = os.path.join(tmpdir, "test.txt")
            with open(file_path, "w") as f:
                f.write("hello")
            with self.assertRaises(RuntimeError):
                archive_file(file_path, manifest_path=manifest,
                             env={"ARCHIVE_ENABLED": "false"})

    def test_retention_2_years(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            manifest = os.path.join(tmpdir, "manifest.json")
            file_path = os.path.join(tmpdir, "test.txt")
            with open(file_path, "w") as f:
                f.write("hello")
            now = datetime(2024, 1, 15, tzinfo=timezone.utc)
            result = archive_file(file_path, manifest_path=manifest,
                                  env={"ARCHIVE_ENABLED": "false"}, now=now)
            self.assertEqual(result["retention_until"], "2026-01-15T00:00:00+00:00")

    def test_retention_plan_candidates(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            manifest = os.path.join(tmpdir, "manifest.json")
            entries = [
                {"file": "old.txt", "retention_until": "2023-01-01T00:00:00+00:00"},
                {"file": "new.txt", "retention_until": "2027-01-01T00:00:00+00:00"},
                {"file": "unknown.txt"},
            ]
            with open(manifest, "w", encoding="utf-8") as f:
                json.dump(entries, f)
            result = retention_plan(manifest, now="2024-06-01T00:00:00Z")
            self.assertEqual(len(result["cleanup_candidates"]), 1)
            self.assertEqual(result["cleanup_candidates"][0]["file"], "old.txt")
            self.assertEqual(len(result["unknown_retention"]), 1)
            self.assertEqual(result["active_count"], 1)
            self.assertEqual(result["total"], 3)
            self.assertFalse(result["deletes_anything"])

    def test_telegram_archive_happy_path(self):
        path = _make_file()
        try:
            captured = {}
            def fake_opener(url, body, headers):
                captured["url"] = url
                captured["body"] = body
                return {"ok": True, "result": {"message_id": 42}}
            result = telegram_archive(path, caption="test caption", env=VALID_ENV, opener=fake_opener)
            self.assertTrue(result["ok"])
            self.assertEqual(result["result"]["message_id"], 42)
            self.assertFalse(result["send_copy"])
            self.assertIn("api.telegram.org", captured["url"])
            body_str = captured["body"].decode("utf-8", errors="replace")
            self.assertIn("test caption", body_str)
        finally:
            os.unlink(path)

    def test_archive_file_telegram_success(self):
        path = _make_file()
        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                manifest = os.path.join(tmpdir, "manifest.json")
                env = {"ARCHIVE_ENABLED": "true", **VALID_ENV}
                def fake_opener(url, body, headers):
                    return {"ok": True, "result": {"message_id": 7}}
                result = archive_file(path, manifest_path=manifest, env=env, opener=fake_opener)
                self.assertEqual(result["master_status"], "telegram-master")
                self.assertEqual(result["telegram_message_id"], 7)
                self.assertEqual(result["status"], "telegram-archive ho gaya")
        finally:
            os.unlink(path)

    def test_archive_file_telegram_fail_records_failed(self):
        path = _make_file()
        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                manifest = os.path.join(tmpdir, "manifest.json")
                env = {"ARCHIVE_ENABLED": "true", **VALID_ENV}
                def fake_opener(url, body, headers):
                    return {"ok": False, "description": "bad request"}
                result = archive_file(path, manifest_path=manifest, env=env, opener=fake_opener)
                self.assertEqual(result["master_status"], "telegram-failed")
                self.assertIn("telegram fail", result["status"])
        finally:
            os.unlink(path)

    def test_manifest_verify_corrupt_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            manifest = os.path.join(tmpdir, "manifest.json")
            with open(manifest, "w") as f:
                f.write("{bad")
            with self.assertRaises(RuntimeError):
                manifest_verify(manifest)


class TestApplyLaneFixes(unittest.TestCase):
    """15 Dec apply-lane jaanch: chauda secret-naam + upgrade raasta."""

    def test_creds_and_friends_blocked(self):
        for name in ("creds.json", "my_creds.txt", "client_secret.json",
                     "bot_token.json", "token.txt", "secret_notes.md",
                     "passwords.csv", "api_key.json", "private_key.pem",
                     ".env.local", "prod.env", "id_ed25519", ".htpasswd",
                     "keys/creds.json", "a\\bot_token.txt"):
            kind, _ = route_for(name)
            self.assertEqual(kind, "blocked", name)

    def test_ordinary_names_not_blocked(self):
        for name, want in (("tokenizer_notes.md", "text"),
                           ("reel.mp4", "video_final"),
                           ("script.md", "text"),
                           ("logo.png", "assets")):
            self.assertEqual(route_for(name)[0], want, name)

    def test_route_only_upgrades_when_enabled(self):
        path = _make_file()
        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                manifest = os.path.join(tmpdir, "manifest.json")
                r1 = archive_file(path, manifest_path=manifest,
                                  env={"ARCHIVE_ENABLED": "false"})
                self.assertEqual(r1["master_status"], "route-only")
                env = {"ARCHIVE_ENABLED": "true", **VALID_ENV}
                r2 = archive_file(
                    path, manifest_path=manifest, env=env,
                    opener=lambda u, b, h: {"ok": True,
                                            "result": {"message_id": 9}})
                self.assertEqual(r2["master_status"], "telegram-master")
                self.assertEqual(r2["telegram_message_id"], 9)
                # Ab asal saboot hai — teesri baar idempotent.
                calls = []
                r3 = archive_file(
                    path, manifest_path=manifest, env=env,
                    opener=lambda u, b, h: calls.append(1) or
                    {"ok": True, "result": {"message_id": 10}})
                self.assertIn("already archived", r3["status"])
                self.assertEqual(calls, [])
                with open(manifest, encoding="utf-8") as f:
                    self.assertEqual(len(json.load(f)), 1)
        finally:
            os.unlink(path)

    def test_secret_channel_blocked_even_if_already_archived(self):
        path = _make_file()
        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                manifest = os.path.join(tmpdir, "manifest.json")
                env = {"ARCHIVE_ENABLED": "true", **VALID_ENV}
                archive_file(path, manifest_path=manifest, env=env,
                             opener=lambda u, b, h: {"ok": True,
                                                     "result": {"message_id": 1}})
                with self.assertRaises(RuntimeError):
                    archive_file(path, manifest_path=manifest, env=env,
                                 channel="api_key=gsk_FAKEefghijklmnopqrstuvwxyz")
        finally:
            os.unlink(path)

    def test_numeric_job_id_ok(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            manifest = os.path.join(tmpdir, "manifest.json")
            path = os.path.join(tmpdir, "test.txt")
            with open(path, "w") as f:
                f.write("hello")
            result = archive_file(path, manifest_path=manifest,
                                  env={"ARCHIVE_ENABLED": "false"},
                                  channel="snap", job_id=12345)
            self.assertEqual(result["job_id"], "12345")

    def test_caption_bot_token_scrubbed(self):
        path = _make_file()
        try:
            captured = {}
            def fake_opener(url, body, headers):
                captured["body"] = body
                return {"ok": True, "result": {"message_id": 1}}
            telegram_archive(path, caption="leak 123456789:FAKEefGHIJklMNOpqrSTUvwxYZabcd",
                             env=VALID_ENV, opener=fake_opener)
            self.assertNotIn("ABCdefGHIJklMNOpqrSTUvwxYZabcd",
                             captured["body"].decode("utf-8", "replace"))
        finally:
            os.unlink(path)


if __name__ == "__main__":
    unittest.main()
