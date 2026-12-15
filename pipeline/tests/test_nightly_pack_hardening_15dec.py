"""Unit tests for nightly_pack semantic hardening (batch22 pair2 apply).

Real nightly_pack import; external callers patched on the module in
setUp (no sys.modules pollution, no network, no real history writes
except where a test patches _save_history itself).
"""
import datetime
import json
import os
import stat
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import nightly_pack


def _generate_ok(channel, topic, **kwargs):
    return {
        "channel": channel,
        "topic": topic,
        "hash": f"hash_{channel}_1234567890abcdef",
        "repeat_90d": False,
        "source": "groq",
        "text": f"prompt for {channel}",
        "publishing_permission": False,
    }


def _next_hook_ok(channel, topic, **kwargs):
    return {"hook_id": f"hook_{channel}_abcdef123456", "channel": channel}


class NightlyPackBase(unittest.TestCase):
    def setUp(self):
        # MagicMock stand-ins for the names nightly_pack imported, plus
        # lazy-import modules (posting/chotu_brain/official_trends)
        # patched only for the duration of each test.
        self.analytics_api = MagicMock()
        self.comment_dm = MagicMock()
        self.dyn = MagicMock()
        self.hook_rot = MagicMock()
        self.off_trends = MagicMock()
        self.checklist = MagicMock()
        self.posting = MagicMock()
        self.chotu = MagicMock()

        self.analytics_api.pull_all.return_value = {"rows": []}
        self.analytics_api.winner_flop.return_value = {
            "enough_data": True, "rows": 0}
        self.comment_dm.nightly_reply_drafts.return_value = (
            [], {"ok": True})
        self.dyn.generate.side_effect = _generate_ok
        self.hook_rot.next_hook.side_effect = _next_hook_ok
        self.off_trends.collect.return_value = []
        self.off_trends.competitor_watchlist_ids.return_value = []
        self.checklist.ops_report.return_value = {"plans": []}
        self.posting.wiring_status.return_value = {"ok": True}
        self.chotu.answer_queue.return_value = {
            "aiAnswers": [], "errors": [], "status": "DONE"}

        patches = [
            patch.object(nightly_pack, "pull_all",
                         self.analytics_api.pull_all),
            patch.object(nightly_pack, "winner_flop",
                         self.analytics_api.winner_flop),
            patch.object(nightly_pack, "nightly_reply_drafts",
                         self.comment_dm.nightly_reply_drafts),
            patch.object(nightly_pack, "generate", self.dyn.generate),
            patch.object(nightly_pack, "next_hook",
                         self.hook_rot.next_hook),
            patch.object(nightly_pack, "collect", self.off_trends.collect),
            patch.object(nightly_pack, "ops_report",
                         self.checklist.ops_report),
            patch.dict(sys.modules, {"posting": self.posting,
                                     "chotu_brain": self.chotu,
                                     "official_trends": self.off_trends}),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def build(self, **kwargs):
        # default args that prevent _save_history (from_state=True)
        kwargs.setdefault("history", [])
        kwargs.setdefault("hook_history", {})
        return nightly_pack.build_pack(**kwargs)


# ---------------------------------------------------------------------------
# Gap 1: generate() result validation
# ---------------------------------------------------------------------------
class TestGenerateValidation(NightlyPackBase):
    def test_channel_mismatch_blocked(self):
        def _bad(channel, topic, **kw):
            return {"channel": "ramtech", "topic": topic,
                    "hash": "hash1234567890abcdef", "repeat_90d": False,
                    "source": "groq", "text": "wrong channel",
                    "publishing_permission": False}
        self.dyn.generate.side_effect = _bad
        pack = self.build()
        snap = next(p for p in pack["prompts"] if p["channel"] == "snap")
        self.assertEqual(snap["status"], "blocked")

    def test_topic_mismatch_blocked(self):
        def _bad(channel, topic, **kw):
            return {"channel": channel, "topic": "wrong topic",
                    "hash": "hash1234567890abcdef", "repeat_90d": False,
                    "source": "groq", "text": "wrong topic",
                    "publishing_permission": False}
        self.dyn.generate.side_effect = _bad
        pack = self.build()
        snap = next(p for p in pack["prompts"] if p["channel"] == "snap")
        self.assertEqual(snap["status"], "blocked")

    def test_publishing_permission_forced_false(self):
        def _pub(channel, topic, **kw):
            return {"channel": channel, "topic": topic,
                    "hash": "hash1234567890abcdef", "repeat_90d": False,
                    "source": "groq", "text": "prompt",
                    "publishing_permission": True}
        self.dyn.generate.side_effect = _pub
        pack = self.build()
        for p in pack["prompts"]:
            self.assertFalse(p.get("publishing_permission", False))

    def test_post_now_and_publish_stripped(self):
        def _post(channel, topic, **kw):
            return {"channel": channel, "topic": topic,
                    "hash": "hash1234567890abcdef", "repeat_90d": False,
                    "source": "groq", "text": "prompt",
                    "publishing_permission": False,
                    "post_now": True, "publish": {"platform": "x"}}
        self.dyn.generate.side_effect = _post
        pack = self.build()
        for p in pack["prompts"]:
            self.assertNotIn("post_now", p)
            self.assertNotIn("publish", p)
            self.assertNotIn("publishing", p)


# ---------------------------------------------------------------------------
# Gap 2: partial topics
# ---------------------------------------------------------------------------
class TestPartialTopics(NightlyPackBase):
    def test_all_channels_present(self):
        pack = self.build(topics={"snap": "custom snap topic"})
        channels = {p["channel"] for p in pack["prompts"]}
        self.assertEqual(channels, {"snap", "ramtech", "editing"})

    def test_missing_uses_default(self):
        pack = self.build(topics={"snap": "custom snap topic"})
        snap = next(p for p in pack["prompts"] if p["channel"] == "snap")
        ramtech = next(p for p in pack["prompts"] if p["channel"] == "ramtech")
        self.assertEqual(snap["topic"], "custom snap topic")
        self.assertEqual(ramtech["topic"], nightly_pack.TOPICS["ramtech"])


# ---------------------------------------------------------------------------
# Gap 3: date validation
# ---------------------------------------------------------------------------
class TestDateValidation(NightlyPackBase):
    def test_future_date_rejected(self):
        with self.assertRaises(ValueError):
            self.build(today="2999-01-01")

    def test_old_date_rejected(self):
        with self.assertRaises(ValueError):
            self.build(today="1990-01-01")

    def test_valid_date_accepted(self):
        pack = self.build(today="2025-01-15")
        self.assertEqual(len(pack["prompts"]), 3)

    def test_invalid_format_rejected(self):
        with self.assertRaises(ValueError):
            self.build(today="2025/01/15")


# ---------------------------------------------------------------------------
# Gap 4: history source truthfulness
# ---------------------------------------------------------------------------
class TestHistorySource(NightlyPackBase):
    def test_history_wrong_type_no_supabase_claim(self):
        with patch.object(nightly_pack, "_save_history"):
            pack = self.build(history="junk", hook_history=None)
        self.assertEqual(pack["historySource"], "repo-file-local")
        self.assertIn("Supabase state nahi mila", pack["historyNote"])

    def test_hook_history_wrong_type_no_supabase_claim(self):
        with patch.object(nightly_pack, "_save_history"):
            pack = self.build(history=None, hook_history="junk")
        self.assertEqual(pack["historySource"], "repo-file-local")

    def test_history_source_lie_without_history(self):
        with patch.object(nightly_pack, "_history_hashes", return_value=[]), \
             patch.object(nightly_pack, "_save_history"):
            pack = self.build(history=None, hook_history=None,
                              history_source="supabase-state")
        self.assertEqual(pack["historySource"], "repo-file-local")

    def test_valid_history_claims_supabase(self):
        pack = self.build(history=["abc123def456"], hook_history={})
        self.assertEqual(pack["historySource"], "supabase-state")


# ---------------------------------------------------------------------------
# Gap 5: sensitive values
# ---------------------------------------------------------------------------
class TestSensitiveValues(unittest.TestCase):
    def test_url_cookie_detected(self):
        with patch.dict(os.environ, {
            "DATABASE_URL": "postgres://user:pass@host/db",
            "SESSION_COOKIE": "sessionvalue123",
            "PATH": "/usr/bin:/bin",
            "HOME": "/home/user",
        }, clear=True):
            vals = nightly_pack._sensitive_values()
            self.assertIn("postgres://user:pass@host/db", vals)
            self.assertIn("sessionvalue123", vals)
            self.assertNotIn("/usr/bin:/bin", vals)
            self.assertNotIn("/home/user", vals)

    def test_common_names_not_detected(self):
        with patch.dict(os.environ, {
            "PATH": "/usr/bin:/bin",
            "HOME": "/home/user",
            "SHELL": "/bin/bash",
            "LANG": "en_US.UTF-8",
        }, clear=True):
            vals = nightly_pack._sensitive_values()
            self.assertEqual(vals, [])


class TestSecretPatternScrubbing(unittest.TestCase):
    def test_api_key_assignment_scrubbed(self):
        result = nightly_pack._scrub("api_key=sk-FAKE567890abcdef", [])
        self.assertNotIn("sk-1234567890abcdef", result)
        self.assertIn("[redacted]", result)

    def test_ghp_token_scrubbed(self):
        result = nightly_pack._scrub(
            "token ghp_abcdefghijklmnopqrstuvwxyz123456", [])
        self.assertNotIn("ghp_abcdefghijklmnopqrstuvwxyz123456", result)

    def test_bearer_token_scrubbed(self):
        result = nightly_pack._scrub(
            "Authorization: Bearer FAKEefghijklmnopqrstuvwxyz123456", [])
        self.assertNotIn("abcdefghijklmnopqrstuvwxyz123456", result)

    def test_url_userinfo_scrubbed(self):
        result = nightly_pack._scrub(
            "https://user:FAKEpassword123@example.com/path", [])
        self.assertNotIn("password123", result)


# ---------------------------------------------------------------------------
# Gap 6: hash validation
# ---------------------------------------------------------------------------
class TestValidHash(unittest.TestCase):
    def test_accepts_hex(self):
        self.assertTrue(nightly_pack._valid_hash("abc123def456"))

    def test_accepts_base64url(self):
        self.assertTrue(nightly_pack._valid_hash("abcDEF_123-456"))

    def test_rejects_bidi(self):
        self.assertFalse(nightly_pack._valid_hash("abc\u202Edef"))

    def test_rejects_space(self):
        self.assertFalse(nightly_pack._valid_hash("abc def"))

    def test_rejects_secret_pattern(self):
        self.assertFalse(nightly_pack._valid_hash(
            "ghp_abcdefghijklmnopqrstuvwxyz123456"))

    def test_rejects_control(self):
        self.assertFalse(nightly_pack._valid_hash("abc\x00def"))

    def test_rejects_empty(self):
        self.assertFalse(nightly_pack._valid_hash(""))

    def test_rejects_too_long(self):
        self.assertFalse(nightly_pack._valid_hash("a" * 129))

    def test_rejects_zero_width(self):
        self.assertFalse(nightly_pack._valid_hash("abc\u200Bdef"))


# ---------------------------------------------------------------------------
# Gap 7: hook scores
# ---------------------------------------------------------------------------
class TestHookScores(unittest.TestCase):
    def test_missing_metric_skipped(self):
        rows = [
            {"hook_id": "abc123", "views": 10, "shares": 2, "saves": 1},
            {"hook_id": "def456", "views": None, "shares": 1, "saves": 0},
        ]
        scores = nightly_pack._hook_scores(rows)
        self.assertEqual(scores, {"abc123": 10 + 40 + 20})
        self.assertNotIn("def456", scores)

    def test_all_missing_returns_none(self):
        rows = [
            {"hook_id": "abc123", "views": None, "shares": None, "saves": None},
            {"hook_id": "def456", "views": None, "shares": None, "saves": None},
        ]
        scores = nightly_pack._hook_scores(rows)
        self.assertIsNone(scores)

    def test_duplicates_skipped(self):
        rows = [
            {"hook_id": "abc123", "views": 10, "shares": 2, "saves": 1},
            {"hook_id": "abc123", "views": 10, "shares": 2, "saves": 1},
        ]
        scores = nightly_pack._hook_scores(rows)
        self.assertEqual(scores, {"abc123": 10 + 40 + 20})

    def test_non_numeric_metric_skipped(self):
        rows = [
            {"hook_id": "abc123", "views": "many", "shares": 1, "saves": 0},
        ]
        scores = nightly_pack._hook_scores(rows)
        self.assertIsNone(scores)


# ---------------------------------------------------------------------------
# Gap 8: scrub
# ---------------------------------------------------------------------------
class TestScrub(unittest.TestCase):
    def test_tuple_to_list(self):
        result = nightly_pack._scrub((1, 2, 3), [])
        self.assertEqual(result, [1, 2, 3])
        self.assertIsInstance(result, list)

    def test_set_to_sorted_list(self):
        result = nightly_pack._scrub({3, 1, 2}, [])
        self.assertEqual(result, [1, 2, 3])

    def test_bidi_removed(self):
        result = nightly_pack._scrub("hello\u202Eworld", [])
        self.assertEqual(result, "helloworld")

    def test_control_removed_except_newline_tab(self):
        result = nightly_pack._scrub("a\x00b\nc\td", [])
        self.assertEqual(result, "ab\nc\td")

    def test_devanagari_zwj_preserved(self):
        text = "क\u200Dष"  # क्ष with ZWJ
        result = nightly_pack._scrub(text, [])
        self.assertEqual(result, text)

    def test_dict_key_collision_handled(self):
        data = {"[redacted]": 1, "secret": 2}
        result = nightly_pack._scrub(data, ["secret"])
        self.assertIn("[redacted]", result)
        self.assertTrue(any(k.startswith("[redacted]") and k != "[redacted]"
                            for k in result))

    def test_sensitive_in_dict_key(self):
        data = {"api_key_secret": "value"}
        result = nightly_pack._scrub(data, ["secret"])
        self.assertIn("api_key_[redacted]", result)

    def test_multiple_occurrences(self):
        result = nightly_pack._scrub("secret and secret again", ["secret"])
        self.assertEqual(result, "[redacted] and [redacted] again")


# ---------------------------------------------------------------------------
# Gap 9: AI result status + provider_calls
# ---------------------------------------------------------------------------
class TestAIResult(NightlyPackBase):
    def _no_source_generate(self, channel, topic, **kw):
        return {"channel": channel, "topic": topic,
                "hash": f"hash_{channel}_1234567890abcdef",
                "repeat_90d": False, "source": None,
                "text": f"prompt for {channel}",
                "publishing_permission": False}

    def test_arbitrary_status_becomes_failed(self):
        self.dyn.generate.side_effect = self._no_source_generate
        self.chotu.answer_queue.return_value = {
            "aiAnswers": [], "errors": [], "status": "BOGUS",
            "provider_calls": {}}
        pack = self.build(ai_queue=[{"id": 1}])
        self.assertEqual(pack["aiAnswersStatus"], "FAILED")

    def test_provider_calls_capped(self):
        self.dyn.generate.side_effect = self._no_source_generate
        self.chotu.answer_queue.return_value = {
            "aiAnswers": [], "errors": [], "status": "DONE",
            "provider_calls": {"groq": 10**18}}
        pack = self.build(ai_queue=[{"id": 1}])
        self.assertNotIn("Groq", pack["usage"])

    def test_provider_calls_non_int_ignored(self):
        self.dyn.generate.side_effect = self._no_source_generate
        self.chotu.answer_queue.return_value = {
            "aiAnswers": [], "errors": [], "status": "DONE",
            "provider_calls": {"groq": "many"}}
        pack = self.build(ai_queue=[{"id": 1}])
        self.assertNotIn("Groq", pack["usage"])

    def test_provider_calls_valid_added(self):
        self.dyn.generate.side_effect = self._no_source_generate
        self.chotu.answer_queue.return_value = {
            "aiAnswers": [], "errors": [], "status": "DONE",
            "provider_calls": {"groq": 5}}
        pack = self.build(ai_queue=[{"id": 1}])
        self.assertIn("Groq", pack["usage"])
        self.assertEqual(pack["usage"]["Groq"]["calls"], 5)

    def test_provider_calls_bool_ignored(self):
        self.dyn.generate.side_effect = self._no_source_generate
        self.chotu.answer_queue.return_value = {
            "aiAnswers": [], "errors": [], "status": "DONE",
            "provider_calls": {"groq": True}}
        pack = self.build(ai_queue=[{"id": 1}])
        self.assertNotIn("Groq", pack["usage"])


# ---------------------------------------------------------------------------
# Gap 10: history file safety
# ---------------------------------------------------------------------------
class TestHistoryFileSafety(unittest.TestCase):
    def test_history_hashes_hardlink_safe(self):
        with patch("nightly_pack.os.path.islink", return_value=False), \
             patch("nightly_pack.os.stat") as mock_stat:
            st = MagicMock()
            st.st_nlink = 2
            st.st_size = 100
            st.st_mode = stat.S_IFREG
            mock_stat.return_value = st
            self.assertEqual(nightly_pack._history_hashes(), [])

    def test_history_hashes_fifo_safe(self):
        with patch("nightly_pack.os.path.islink", return_value=False), \
             patch("nightly_pack.os.stat") as mock_stat:
            st = MagicMock()
            st.st_nlink = 1
            st.st_size = 100
            st.st_mode = stat.S_IFIFO
            mock_stat.return_value = st
            self.assertEqual(nightly_pack._history_hashes(), [])

    def test_save_history_hardlink_skipped(self):
        with patch("nightly_pack.os.path.islink", return_value=False), \
             patch("nightly_pack.os.path.exists", return_value=True), \
             patch("nightly_pack.os.stat") as mock_stat, \
             patch("nightly_pack.os.replace") as mock_replace:
            st = MagicMock()
            st.st_nlink = 2
            st.st_mode = stat.S_IFREG
            mock_stat.return_value = st
            nightly_pack._save_history(["hash123"])
            mock_replace.assert_not_called()

    def test_save_history_symlink_parent_skipped(self):
        with patch("nightly_pack.os.path.islink") as mock_islink, \
             patch("nightly_pack.os.replace") as mock_replace:
            mock_islink.side_effect = [False, True]  # path, parent
            nightly_pack._save_history(["hash123"])
            mock_replace.assert_not_called()

    def test_save_history_fifo_skipped(self):
        with patch("nightly_pack.os.path.islink", return_value=False), \
             patch("nightly_pack.os.path.exists", return_value=True), \
             patch("nightly_pack.os.stat") as mock_stat, \
             patch("nightly_pack.os.replace") as mock_replace:
            st = MagicMock()
            st.st_nlink = 1
            st.st_mode = stat.S_IFIFO
            mock_stat.return_value = st
            nightly_pack._save_history(["hash123"])
            mock_replace.assert_not_called()


# ---------------------------------------------------------------------------
# Gap 11: caps
# ---------------------------------------------------------------------------
class TestCaps(NightlyPackBase):
    def test_trends_capped(self):
        self.off_trends.collect.return_value = [
            {"topic": f"t{i}"} for i in range(2500)]
        pack = self.build()
        self.assertEqual(len(pack["trends"]), 2000)
        self.assertIn("trendsCapped", pack.get("caps", {}))

    def test_reply_drafts_capped(self):
        self.comment_dm.nightly_reply_drafts.return_value = (
            [{"id": i} for i in range(6000)], {"ok": True})
        pack = self.build()
        self.assertEqual(len(pack["replyDrafts"]), 5000)
        self.assertIn("replyDraftsCapped", pack.get("caps", {}))

    def test_analytics_rows_capped(self):
        rows = [{"id": i} for i in range(6000)]
        pack = self.build(analytics={"rows": rows})
        self.assertEqual(len(pack["analytics"]["rows"]), 5000)
        self.assertIn("analyticsRowsCapped", pack.get("caps", {}))


# ---------------------------------------------------------------------------
# Gap 12: topic validation
# ---------------------------------------------------------------------------
class TestTopicValidation(NightlyPackBase):
    def test_bidi_topic_rejected(self):
        with self.assertRaises(ValueError):
            self.build(topics={"snap": "shayari\u202Eintezaar"})

    def test_secret_pattern_topic_rejected(self):
        with self.assertRaises(ValueError):
            self.build(topics={"snap": "ghp_abcdefghijklmnopqrstuvwxyz123456"})

    def test_devanagari_topic_accepted(self):
        pack = self.build(topics={"snap": "शायरी इंतज़ार"})
        self.assertEqual(len(pack["prompts"]), 3)

    def test_unknown_channel_rejected(self):
        with self.assertRaises(ValueError):
            self.build(topics={"unknown": "topic"})

    def test_empty_topic_rejected(self):
        with self.assertRaises(ValueError):
            self.build(topics={"snap": "   "})

    def test_too_long_topic_rejected(self):
        with self.assertRaises(ValueError):
            self.build(topics={"snap": "a" * 201})


# ---------------------------------------------------------------------------
# Apply adaptations (real-code verification)
# ---------------------------------------------------------------------------
class TestApplyAdaptations(NightlyPackBase):
    def test_partial_topics_caller_dict_not_mutated(self):
        topics = {"snap": "custom snap topic"}
        pack = self.build(topics=topics)
        self.assertEqual(topics, {"snap": "custom snap topic"})
        self.assertEqual(len(pack["prompts"]), 3)

    def test_topic_whitespace_normalized_not_blocked(self):
        # real generate() strips topic; pack must not call that mismatch
        pack = self.build(topics={"snap": "  shayari intezaar  "})
        snap = [p for p in pack["prompts"] if p["channel"] == "snap"][0]
        self.assertNotEqual(snap.get("status"), "blocked")
        self.assertEqual(snap["topic"], "shayari intezaar")

    def test_analytics_cap_does_not_mutate_caller(self):
        rows = [{"views": i} for i in range(6000)]
        analytics = {"rows": rows}
        pack = self.build(analytics=analytics)
        self.assertEqual(len(analytics["rows"]), 6000)
        self.assertLessEqual(len(pack["analytics"]["rows"]), 5000)
        self.assertIn("caps", pack)

    def test_short_secret_tokens_scrubbed(self):
        pack = self.build(analytics={"rows": [], "note":
                                     "gsk_abc123 ghp_abc123 AIzaSyXYZ"})
        blob = json.dumps(pack)
        for tok in ("gsk_abc123", "ghp_abc123", "AIzaSyXYZ"):
            self.assertNotIn(tok, blob)

    def test_scrub_unhashable_key_no_crash(self):
        out = nightly_pack._scrub({(1, 2): "v"}, [])
        self.assertEqual(list(out.values()), ["v"])


if __name__ == "__main__":
    unittest.main()
