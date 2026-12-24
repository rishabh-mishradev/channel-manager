#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Unit tests for approval_core.py (hardened).
Run: python -m unittest test_approval_core
"""

import os
import sys
import unittest
from datetime import datetime, timedelta, timezone

# Insert parent directory (pipeline) into sys.path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import socket
socket.socket.connect = lambda *a, **k: (_ for _ in ()).throw(AssertionError('network'))
from approval_core import (
    IST,
    DATE_BLOCK,
    DATE_BLOCK_DT,
    MAX_ATTEMPTS,
    FIELDS_FOR_FINGERPRINT,
    exact_file_fingerprint,
    approval_fingerprint,
    per_destination_approval,
    schedule_ist,
    publish_decision,
    dedup_key,
    duplicate_check,
    reconcile_outcome_unknown,
    reply_fingerprint,
    comment_dm_approval_gate,
    publish_ledger_view,
)


def make_post(**overrides):
    """Create a minimal valid post."""
    post = {
        "id": "p1",
        "title": "t",
        "script": "s",
        "caption": "",
        "description": "",
        "media_url": "",
        "video_url": "",
        "audio_url": "",
        "channel": "ch",
        "platform": "youtube",
        "scheduleDate": "2026-12-20",
        "scheduleTime": "10:00",
        "asset_id": "a1",
        "metadata_sha256": "",
        "rights": "",
        "source": "",
        "musicSource": "",
        "thumbnail_url": "",
        "thumbnail_sha256": "",
        "audio_sha256": "",
        "format": "",
        "asset_sha256": "a" * 64,
        "approval_records": {},
        "destinations": [],
    }
    post.update(overrides)
    return post


class TestExactFileFingerprint(unittest.TestCase):
    def test_missing_file(self):
        r = exact_file_fingerprint("/nonexistent/path")
        self.assertFalse(r["ok"])
        self.assertEqual(r["wajah"], "file missing")

    def test_directory(self):
        r = exact_file_fingerprint(os.path.dirname(__file__))
        self.assertFalse(r["ok"])
        self.assertEqual(r["wajah"], "is a directory")

    def test_empty_file(self):
        with open("/tmp/empty_test", "w") as f:
            pass
        r = exact_file_fingerprint("/tmp/empty_test")
        self.assertFalse(r["ok"])
        self.assertEqual(r["wajah"], "empty file")

    def test_bytes_path_rejected(self):
        r = exact_file_fingerprint(b"/tmp/whatever")
        self.assertFalse(r["ok"])
        self.assertEqual(r["wajah"], "path must be str or PathLike")

    def test_valid_file(self):
        with open("/tmp/valid_test", "w") as f:
            f.write("hello")
        r = exact_file_fingerprint("/tmp/valid_test")
        self.assertTrue(r["ok"])
        self.assertEqual(r["size_bytes"], 5)
        self.assertEqual(len(r["sha256_hex"]), 64)

    def test_size_race(self):
        # Simulate race by creating file then modifying after stat? Hard to test.
        # We'll just ensure normal read works.
        pass


class TestApprovalFingerprint(unittest.TestCase):
    def test_non_dict(self):
        self.assertEqual(approval_fingerprint(None), "")
        self.assertEqual(approval_fingerprint("abc"), "")

    def test_missing_media_sha(self):
        post = make_post(asset_sha256="")
        self.assertEqual(approval_fingerprint(post), "")

    def test_normal_string_fields(self):
        post = make_post()
        fp = approval_fingerprint(post)
        self.assertTrue(fp.startswith("sha256-"))
        self.assertEqual(len(fp), 7 + 64)

    def test_nul_in_field_returns_empty(self):
        post = make_post(title="a\x00b")
        self.assertEqual(approval_fingerprint(post), "")

    def test_non_string_field_hashes_twin(self):
        # batch12 contract: missing/None/int fields hash as before
        self.assertTrue(approval_fingerprint(make_post(title=123)))
        self.assertTrue(approval_fingerprint(make_post(title=None)))
        p = make_post(); del p["script"]; del p["rights"]
        self.assertTrue(approval_fingerprint(p))

    def test_ambiguous_string_field_returns_empty(self):
        for bad in ("null", "123", "true", '["a"]', '{"a":1}'):
            self.assertEqual(approval_fingerprint(make_post(title=bad)), "", bad)
        # int 123 aur "123" ab takra nahi sakte: "123" band hai
        self.assertNotEqual(approval_fingerprint(make_post(title=123)),
                            approval_fingerprint(make_post(title="123")))

    def test_collision_avoidance(self):
        # Two posts that would collide under old formula
        p1 = make_post(title="a\x00b", script="c")
        p2 = make_post(title="a", script="b\x00c")
        self.assertEqual(approval_fingerprint(p1), "")
        self.assertEqual(approval_fingerprint(p2), "")

    def test_destinations_not_list_returns_empty(self):
        post = make_post(destinations="notalist")
        self.assertEqual(approval_fingerprint(post), "")


class TestPerDestinationApproval(unittest.TestCase):
    def test_invalid_destination_types(self):
        post = make_post()
        r = per_destination_approval(post, "str")
        self.assertFalse(r["ok"])
        r = per_destination_approval(post, ("ch",))
        self.assertFalse(r["ok"])
        r = per_destination_approval(post, ("ch", "pl", "extra"))
        self.assertFalse(r["ok"])

    def test_non_dict_post(self):
        r = per_destination_approval("post", {"channel": "c", "platform": "p"})
        self.assertFalse(r["ok"])

    def test_channel_whitespace(self):
        post = make_post()
        r = per_destination_approval(post, {"channel": "  ", "platform": "p"})
        self.assertFalse(r["ok"])

    def test_approval_records_malformed(self):
        post = make_post(approval_records="bad")
        r = per_destination_approval(post, {"channel": "c", "platform": "p"})
        self.assertFalse(r["ok"])

    def test_fresh_approval(self):
        post = make_post()
        fp = approval_fingerprint(post)
        post["approval_records"] = {"c:p": {"approved": True, "fingerprint": fp}}
        r = per_destination_approval(post, {"channel": "c", "platform": "p"})
        self.assertTrue(r["ok"])
        self.assertTrue(r["approved"])

    def test_stale_approval(self):
        post = make_post()
        post["approval_records"] = {"c:p": {"approved": True, "fingerprint": "sha256-" + "0"*64}}
        r = per_destination_approval(post, {"channel": "c", "platform": "p"})
        self.assertFalse(r["ok"])
        self.assertEqual(r["wajah"], "stale approval")


class TestScheduleIst(unittest.TestCase):
    def test_now_string_fails(self):
        r = schedule_ist(make_post(), now="2026-12-20")
        self.assertFalse(r["ok"])
        self.assertEqual(r["wajah"], "now must be datetime")

    def test_strict_date(self):
        post = make_post(scheduleDate="2026-2-03")
        r = schedule_ist(post, now=datetime(2026, 12, 20, tzinfo=IST))
        self.assertFalse(r["ok"])
        self.assertEqual(r["wajah"], "bad date format")

    def test_strict_time(self):
        post = make_post(scheduleTime="10:0")
        r = schedule_ist(post, now=datetime(2026, 12, 20, tzinfo=IST))
        self.assertFalse(r["ok"])
        self.assertEqual(r["wajah"], "bad time format")

    def test_before_floor(self):
        post = make_post(scheduleDate="2026-12-16", scheduleTime="10:00")
        r = schedule_ist(post, now=datetime(2026, 12, 20, tzinfo=IST))
        self.assertFalse(r["ok"])
        self.assertEqual(r["wajah"], "before 17 Dec 2026")

    def test_not_due(self):
        post = make_post(scheduleDate="2026-12-21", scheduleTime="10:00")
        r = schedule_ist(post, now=datetime(2026, 12, 20, tzinfo=IST))
        self.assertFalse(r["ok"])
        self.assertEqual(r["wajah"], "not due yet")

    def test_due(self):
        post = make_post(scheduleDate="2026-12-20", scheduleTime="10:00")
        now = datetime(2026, 12, 20, 12, 0, tzinfo=IST)
        r = schedule_ist(post, now=now)
        self.assertTrue(r["ok"])
        self.assertEqual(r["due_dt"].hour, 10)


class TestPublishDecision(unittest.TestCase):
    def setUp(self):
        self.post = make_post()
        self.dest = {"channel": "ch", "platform": "youtube"}
        self.state = {"postingFinalOk": True, "posts": [self.post], "postingLedger": []}
        self.env = {"POSTING_ENABLED": "true"}

    def test_non_dict_post(self):
        r = publish_decision("post", self.dest, self.state, self.env)
        self.assertFalse(r["allowed"])

    def test_bad_destination(self):
        r = publish_decision(self.post, "bad", self.state, self.env)
        self.assertFalse(r["allowed"])

    def test_rights_whitespace(self):
        self.post["rights"] = " red "
        r = publish_decision(self.post, self.dest, self.state, self.env)
        self.assertFalse(r["allowed"])
        self.assertEqual(r["wajah"], "rights red")

    def test_rights_non_string(self):
        self.post["rights"] = 123
        r = publish_decision(self.post, self.dest, self.state, self.env)
        self.assertFalse(r["allowed"])
        self.assertEqual(r["wajah"], "rights malformed")

    def test_posting_enabled_bool(self):
        self.env["POSTING_ENABLED"] = True
        r = publish_decision(self.post, self.dest, self.state, self.env)
        self.assertFalse(r["allowed"])
        self.assertEqual(r["wajah"], "POSTING_ENABLED not true")

    def test_posting_enabled_whitespace(self):
        self.env["POSTING_ENABLED"] = " true "
        r = publish_decision(self.post, self.dest, self.state, self.env)
        self.assertFalse(r["allowed"])

    def test_posting_enabled_true(self):
        # Need to bypass other gates? We'll test only this gate by ensuring others pass.
        # We'll monkeypatch guardrails/posting to allow.
        import sys
        import types
        # Create fake modules
        guardrails = types.ModuleType("guardrails")
        def kill_switch_on(env=None):
            return False, ""
        guardrails.kill_switch_on = kill_switch_on
        sys.modules["guardrails"] = guardrails

        posting = types.ModuleType("posting")
        def posting_gate(today=None, state=None, env=None):
            return True, ""
        posting.posting_gate = posting_gate
        sys.modules["posting"] = posting

        # Also need approval and schedule to pass
        self.post["scheduleDate"] = "2026-12-20"
        self.post["scheduleTime"] = "10:00"
        now = datetime(2026, 12, 20, 12, 0, tzinfo=IST)
        fp = approval_fingerprint(self.post)
        self.post["approval_records"] = {"ch:youtube": {"approved": True, "fingerprint": fp}}
        r = publish_decision(self.post, self.dest, self.state, self.env, now=now)
        self.assertTrue(r["allowed"])
        # cleanup
        del sys.modules["guardrails"]
        del sys.modules["posting"]

    def test_kill_switch_on(self):
        import sys, types
        guardrails = types.ModuleType("guardrails")
        def kill_switch_on(env=None):
            return True, "on"
        guardrails.kill_switch_on = kill_switch_on
        sys.modules["guardrails"] = guardrails
        r = publish_decision(self.post, self.dest, self.state, self.env)
        self.assertFalse(r["allowed"])
        self.assertEqual(r["wajah"], "kill switch on")
        del sys.modules["guardrails"]

    def test_posting_final_ok_not_true(self):
        self.state["postingFinalOk"] = False
        r = publish_decision(self.post, self.dest, self.state, self.env)
        self.assertFalse(r["allowed"])
        self.assertEqual(r["wajah"], "postingFinalOk not True")

    def test_posting_gate_fail(self):
        import sys, types
        guardrails = types.ModuleType("guardrails")
        def kill_switch_on(env=None):
            return False, ""
        guardrails.kill_switch_on = kill_switch_on
        sys.modules["guardrails"] = guardrails
        posting = types.ModuleType("posting")
        def posting_gate(today=None, state=None, env=None):
            return False, "gate blocked"
        posting.posting_gate = posting_gate
        sys.modules["posting"] = posting
        r = publish_decision(self.post, self.dest, self.state, self.env)
        self.assertFalse(r["allowed"])
        self.assertIn("posting_gate", r["wajah"])
        del sys.modules["guardrails"]
        del sys.modules["posting"]

    def test_schedule_not_due(self):
        self.post["scheduleDate"] = "2026-12-21"
        self.post["scheduleTime"] = "10:00"
        now = datetime(2026, 12, 20, 12, 0, tzinfo=IST)
        r = publish_decision(self.post, self.dest, self.state, self.env, now=now)
        self.assertFalse(r["allowed"])
        self.assertEqual(r["wajah"], "not due yet")

    def test_duplicate_blocked(self):
        # Set up ledger with posted entry
        fp = approval_fingerprint(self.post)
        key = f"ch:youtube:{fp}"
        self.state["postingLedger"] = [{"post_id": self.post["id"], "platform": "youtube", "status": "posted", "attempts": 1}]
        # Need to ensure other gates pass (schedule, approval)
        self.post["scheduleDate"] = "2026-12-20"
        self.post["scheduleTime"] = "10:00"
        now = datetime(2026, 12, 20, 12, 0, tzinfo=IST)
        self.post["approval_records"] = {"ch:youtube": {"approved": True, "fingerprint": fp}}
        import sys, types
        guardrails = types.ModuleType("guardrails")
        def kill_switch_on(env=None): return False, ""
        guardrails.kill_switch_on = kill_switch_on
        sys.modules["guardrails"] = guardrails
        posting = types.ModuleType("posting")
        def posting_gate(today=None, state=None, env=None): return True, ""
        posting.posting_gate = posting_gate
        sys.modules["posting"] = posting
        r = publish_decision(self.post, self.dest, self.state, self.env, now=now)
        self.assertFalse(r["allowed"])
        self.assertIn("duplicate", r["wajah"])
        del sys.modules["guardrails"]
        del sys.modules["posting"]


class TestDedupKey(unittest.TestCase):
    def test_invalid_destination(self):
        post = make_post()
        self.assertIsNone(dedup_key(post, "bad"))
        self.assertIsNone(dedup_key(post, ("ch",)))
        self.assertIsNone(dedup_key(post, None))

    def test_valid(self):
        post = make_post()
        key = dedup_key(post, {"channel": "ch", "platform": "youtube"})
        self.assertIsNotNone(key)
        self.assertIn("ch:youtube:", key)


class TestDuplicateCheck(unittest.TestCase):
    def setUp(self):
        self.post = make_post()
        self.dest = {"channel": "ch", "platform": "youtube"}
        self.key = dedup_key(self.post, self.dest)

    def test_ledger_not_dict(self):
        r = duplicate_check(self.post, self.dest, {}, ledger=[])
        self.assertFalse(r["allowed"])
        self.assertEqual(r["wajah"], "ledger malformed")

    def test_record_not_dict(self):
        r = duplicate_check(self.post, self.dest, {}, ledger={self.key: "bad"})
        self.assertFalse(r["allowed"])
        self.assertEqual(r["wajah"], "ledger record malformed")

    def test_status_uppercase(self):
        r = duplicate_check(self.post, self.dest, {}, ledger={self.key: {"status": "POSTED", "attempts": 1}})
        self.assertFalse(r["allowed"])
        self.assertEqual(r["wajah"], "unknown ledger status")

    def test_status_non_string(self):
        r = duplicate_check(self.post, self.dest, {}, ledger={self.key: {"status": 123, "attempts": 1}})
        self.assertFalse(r["allowed"])

    def test_negative_attempts(self):
        r = duplicate_check(self.post, self.dest, {}, ledger={self.key: {"status": "failed_retryable", "attempts": -1}})
        self.assertFalse(r["allowed"])
        self.assertEqual(r["wajah"], "max attempts")

    def test_float_attempts(self):
        r = duplicate_check(self.post, self.dest, {}, ledger={self.key: {"status": "failed_retryable", "attempts": 1.5}})
        self.assertFalse(r["allowed"])

    def test_retryable_below_max(self):
        r = duplicate_check(self.post, self.dest, {}, ledger={self.key: {"status": "failed_retryable", "attempts": 2}})
        self.assertTrue(r["allowed"])
        self.assertEqual(r["wajah"], "retryable")

    def test_max_attempts(self):
        r = duplicate_check(self.post, self.dest, {}, ledger={self.key: {"status": "failed_retryable", "attempts": 3}})
        self.assertFalse(r["allowed"])

    def test_new(self):
        r = duplicate_check(self.post, self.dest, {}, ledger={})
        self.assertTrue(r["allowed"])


class TestReconcileOutcomeUnknown(unittest.TestCase):
    def test_non_dict_record(self):
        self.assertEqual(reconcile_outcome_unknown("bad"), "owner_review")

    def test_status_not_outcome_unknown(self):
        self.assertEqual(reconcile_outcome_unknown({"status": "posted"}), "posted")

    def test_invalid_url(self):
        self.assertEqual(reconcile_outcome_unknown({"status": "outcome_unknown"}, "notaurl"), "owner_review")

    def test_http_url(self):
        self.assertEqual(reconcile_outcome_unknown({"status": "outcome_unknown"}, "http://example.com"), "posted")

    def test_https_url(self):
        self.assertEqual(reconcile_outcome_unknown({"status": "outcome_unknown"}, "https://youtube.com/watch?v=123"), "posted")

    def test_non_string_url(self):
        self.assertEqual(reconcile_outcome_unknown({"status": "outcome_unknown"}, 123), "owner_review")


class TestReplyFingerprint(unittest.TestCase):
    def test_ints_rejected(self):
        self.assertEqual(reply_fingerprint(123, 456), "")

    def test_whitespace_text(self):
        self.assertEqual(reply_fingerprint("   ", 1), "")

    def test_valid(self):
        fp = reply_fingerprint("hello", 123)
        self.assertTrue(fp.startswith("sha256-"))
        self.assertEqual(len(fp), 7 + 64)

    def test_comment_id_str(self):
        fp = reply_fingerprint("hello", "123")
        self.assertTrue(fp.startswith("sha256-"))


class TestCommentDmApprovalGate(unittest.TestCase):
    def test_approval_state_none(self):
        self.assertEqual(comment_dm_approval_gate("text", 1, None), (False, "approval_state malformed"))

    def test_record_non_dict(self):
        fp = reply_fingerprint("text", 1)
        self.assertEqual(comment_dm_approval_gate("text", 1, {fp: "bad"}), (False, "not approved"))

    def test_approved(self):
        fp = reply_fingerprint("text", 1)
        self.assertEqual(comment_dm_approval_gate("text", 1, {fp: {"approved": True}}), (True, "ok"))


class TestPublishLedgerView(unittest.TestCase):
    def test_duplicate_post_ids(self):
        p1 = make_post(id="1", title="a")
        p2 = make_post(id="1", title="b")
        state = {"posts": [p1, p2], "postingLedger": [{"post_id": "1", "platform": "youtube", "status": "posted", "attempts": 1}]}
        view = publish_ledger_view(state)
        # 25 Dec loophole band: ambiguous entry gayab nahi hoti,
        # placeholder + dono roop outcome_unknown par rukte hain.
        self.assertEqual(
            view["__ambiguous__:1:youtube"]["status"],
            "outcome_unknown")
        self.assertEqual(len(view), 3)

    def test_malformed_attempts(self):
        p = make_post(id="1")
        state = {"posts": [p], "postingLedger": [{"post_id": "1", "platform": "youtube", "status": "failed_retryable", "attempts": "bad"}]}
        view = publish_ledger_view(state)
        self.assertEqual(len(view), 1)
        key = list(view.keys())[0]
        self.assertEqual(view[key]["attempts"], MAX_ATTEMPTS)

    def test_normal_view(self):
        p = make_post(id="1")
        state = {"posts": [p], "postingLedger": [{"post_id": "1", "platform": "youtube", "status": "posted", "attempts": 1}]}
        view = publish_ledger_view(state)
        self.assertEqual(len(view), 1)
        key = list(view.keys())[0]
        self.assertEqual(view[key]["status"], "posted")


if __name__ == "__main__":
    unittest.main()
