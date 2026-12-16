#!/usr/bin/env python3
"""Chotu co-pilot (15 Dec Mercury draft, asal code par splice).

Asal _llm(prompt) -> (provider, text) signature, evidence prompt mein,
sawal-dedupe par har duplicate id ko jawab, aiAnswers list, PENDING sahi.
Network/LLM asal call bilkul nahi — mock hi chalega.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import chotu_brain as cb  # noqa: E402
import nightly_pack  # noqa: E402

STATE = {
    "posts": [
        {"channel": "snap", "status": "READY", "title": "Shayari reel taiyaar"},
        {"channel": "snap", "status": "IDEA", "title": "Naya khayal"},
        {"channel": "ramtech", "status": "READY", "title": "Cafe demo"},
        {"channel": "ajnabi", "status": "READY", "title": "Gum channel"},
    ],
    "replies": [
        {"channel": "snap", "status": "PENDING", "text": "private text"},
        {"channel": "editing", "status": "PENDING"},
        {"channel": "snap", "status": "SENT"},
        {"channel": "snap", "status": "pending"},   # chhota = PENDING nahi
    ],
    "paused": {"editing": True, "snap": False},
    "trends": [{"channel": "snap", "topic": "intezaar shayari"}],
    "nightlyPrompts": [{"channel": "snap"}],
    "usage": {"Groq": {"calls": 3}},
}


class MockLLM:
    """Asal signature: sirf prompt. state= kwarg aaya toh TypeError."""

    def __init__(self, fail_substr=None):
        self.prompts = []
        self.fail_substr = fail_substr

    def __call__(self, prompt):
        assert isinstance(prompt, str)
        self.prompts.append(prompt)
        if self.fail_substr and self.fail_substr in prompt:
            raise RuntimeError("mock fail gsk_" + "A" * 20)
        return "groq", "Jawab evidence se: 1 ready hai."


class TestAnswerQueue(unittest.TestCase):
    def test_basic_evidence_prompt_mein_provider_return_se(self):
        llm = MockLLM()
        q = [{"id": "a1", "question": "Approval wale content ko behtar kaise karun?",
              "status": "pending"}]
        r = cb.answer_queue(q, state=STATE, llm=llm)
        self.assertEqual(r["status"], "DONE")
        self.assertEqual(len(r["aiAnswers"]), 1)
        self.assertEqual(r["aiAnswers"][0]["id"], "a1")
        self.assertEqual(r["aiAnswers"][0]["provider"], "groq")
        prompt = llm.prompts[0]
        self.assertIn("Approval wale content ko behtar kaise karun?", prompt)
        # Ginati sawal LLM par nahi, backend-state se (17 Dec)
        r2 = cb.answer_queue(
            [{"id": "g1", "question": "Approval kitne baaki hain?",
              "status": "pending"}], state=STATE, llm=llm)
        self.assertEqual(r2["aiAnswers"][0]["provider"], "backend-state")
        self.assertIn("READY+PENDING content: 3", r2["aiAnswers"][0]["answer"])
        self.assertIn("Shayari reel taiyaar", prompt)     # evidence gaya
        self.assertIn('"pending_replies": 2', prompt)     # PENDING sahi gina
        self.assertIn('"editing"', prompt)                # paused channel
        self.assertNotIn("private text", prompt)          # reply text nahi
        self.assertNotIn("Gum channel", prompt)           # ajnabi channel nahi

    def test_dedupe_sawal_par_har_id_ko_jawab(self):
        llm = MockLLM()
        q = [{"id": "a1", "question": "Aaj ka plan kya hai?", "status": "pending"},
             {"id": "a2", "question": "aaj ka plan kya hai", "status": "PENDING"},
             {"id": "a3", "question": "Dusra sawal?", "status": "pending"}]
        r = cb.answer_queue(q, state=STATE, llm=llm)
        self.assertEqual(r["status"], "DONE")
        self.assertEqual([a["id"] for a in r["aiAnswers"]], ["a1", "a2", "a3"])
        self.assertEqual(r["aiAnswers"][0]["answer"],
                         r["aiAnswers"][1]["answer"])
        self.assertEqual(len(llm.prompts), 2)             # duplicate par call nahi
        self.assertEqual(r["provider_calls"], {"groq": 2})

    def test_answered_chhodo_ajnabi_status_error(self):
        llm = MockLLM()
        q = [{"id": "a1", "question": "Purana?", "status": "answered"},
             {"id": "a2", "question": "Ajeeb?", "status": "ghumaa"},
             {"id": "a3", "question": "  ", "status": "pending"}]
        r = cb.answer_queue(q, state=STATE, llm=llm)
        self.assertEqual(r["aiAnswers"], [])
        self.assertEqual(r["status"], "FAILED")
        self.assertEqual([e["id"] for e in r["errors"]], ["a2", "a3"])
        self.assertEqual(llm.prompts, [])

    def test_ek_fail_baaki_chalein_error_scrub(self):
        llm = MockLLM(fail_substr="failwala")
        q = [{"id": "a1", "question": "failwala sawal", "status": "pending"},
             {"id": "a2", "question": "failwala sawal!", "status": "pending"},
             {"id": "a3", "question": "theek sawal", "status": "pending"}]
        r = cb.answer_queue(q, state=STATE, llm=llm)
        self.assertEqual(r["status"], "PARTIAL")
        self.assertEqual([a["id"] for a in r["aiAnswers"]], ["a3"])
        self.assertEqual([e["id"] for e in r["errors"]], ["a1", "a2"])
        self.assertNotIn("gsk_", r["errors"][0]["error"])  # key error mein nahi
        self.assertEqual(len(llm.prompts), 2)

    def test_khaali_aur_kharab_queue(self):
        self.assertEqual(cb.answer_queue([], llm=MockLLM())["status"], "DONE")
        r = cb.answer_queue("galat", llm=MockLLM())
        self.assertEqual(r["status"], "FAILED")
        self.assertEqual(r["aiAnswers"], [])


class TestValidateAction(unittest.TestCase):
    def setUp(self):
        self.state = {"owners": ["rishabh"],
                      "paused": {"snap": True, "ramtech": False}}

    def test_unknown_band(self):
        self.assertFalse(cb.validate_action("hack", "ramtech", "rishabh",
                                            self.state)[0])
        self.assertFalse(cb.validate_action("analysis", "ajnabi", "rishabh",
                                            self.state)[0])
        self.assertFalse(cb.validate_action("analysis", "ramtech", "rishabh",
                                            None)[0])

    def test_propose_chalu_channel_par(self):
        for action in ("queue_add", "analysis", "trend", "script_draft",
                       "approval_walk", "schedule_fill", "tomorrow_plan",
                       "competitor_research"):
            self.assertTrue(cb.validate_action(action, "ramtech", "koi",
                                               self.state)[0], action)

    def test_owner_action_bina_owner_band(self):
        for action in ("post", "delete", "money", "settings_change",
                       "upload", "reply_send", "account_change"):
            self.assertFalse(cb.validate_action(action, "ramtech", "koi",
                                                self.state)[0], action)
            self.assertTrue(cb.validate_action(action, "ramtech", "rishabh",
                                               self.state)[0], action)

    def test_paused_channel(self):
        # propose paused par band, owner ke liye bhi
        self.assertFalse(cb.validate_action("analysis", "snap", "rishabh",
                                            self.state)[0])
        # owner-action paused par sirf owner ke liye (pause hatana)
        self.assertTrue(cb.validate_action("settings_change", "snap",
                                           "rishabh", self.state)[0])
        self.assertFalse(cb.validate_action("settings_change", "snap",
                                            "koi", self.state)[0])
        # paused False = paused nahi
        self.assertTrue(cb.validate_action("analysis", "ramtech", "koi",
                                           self.state)[0])


class TestScrubEvidence(unittest.TestCase):
    def test_phone_email_scrub_tareekh_hash_bacha(self):
        out = cb._scrub("call +91 98765 43210, mail a@b.com, "
                        "tareekh 2026-12-15, hash " + "a" * 64)
        self.assertIn("[phone]", out)
        self.assertIn("[email]", out)
        self.assertIn("2026-12-15", out)
        self.assertIn("a" * 64, out)

    def test_evidence_asal_keys(self):
        ev = cb.evidence_pack(STATE)
        self.assertEqual(ev["channels"]["snap"]["total"], 2)
        self.assertEqual(ev["channels"]["snap"]["by_status"]["READY"], 1)
        self.assertEqual(ev["pending_replies"], 2)
        self.assertEqual(ev["paused_channels"], ["editing"])
        self.assertEqual(ev["nightly_prompts"], 1)
        self.assertEqual(cb.evidence_pack(None)["pending_replies"], 0)


class TestNightlyPackAIAnswers(unittest.TestCase):
    def setUp(self):
        self._orig = {name: getattr(nightly_pack, name) for name in
                      ("collect", "nightly_reply_drafts", "winner_flop",
                       "ops_report")}
        nightly_pack.collect = lambda: []
        nightly_pack.nightly_reply_drafts = lambda: ([], {"ok": True})
        nightly_pack.winner_flop = lambda rows: {"enough_data": False}
        nightly_pack.ops_report = lambda *a, **k: {"plans": []}

    def tearDown(self):
        for name, fn in self._orig.items():
            setattr(nightly_pack, name, fn)

    def _pack(self, **kw):
        return nightly_pack.build_pack(
            history=[], hook_history={}, topics={"snap": "shayari intezaar"},
            today="2026-12-15", use_llm=False, analytics={}, **kw)

    def test_ai_queue_diya_toh_aianswers_list(self):
        llm = MockLLM()
        pack = self._pack(
            ai_queue=[{"id": "a1", "question": "Kal ka plan kya rakhein?",
                       "status": "pending"},
                      {"id": "a2", "question": "kal ka plan kya rakhein",
                       "status": "pending"}],
            state=STATE, ai_llm=llm)
        self.assertIsInstance(pack["aiAnswers"], list)
        self.assertEqual([a["id"] for a in pack["aiAnswers"]], ["a1", "a2"])
        self.assertEqual(pack["aiAnswersStatus"], "DONE")
        self.assertEqual(pack["aiAnswersErrors"], [])
        self.assertEqual(len(llm.prompts), 1)      # dedupe, ek hi call
        self.assertEqual(pack["usage"]["Groq"]["calls"], 1)

    def test_ai_queue_na_diya_toh_skipped_flag_off(self):
        pack = self._pack()
        self.assertEqual(pack["aiAnswers"], [])
        self.assertEqual(pack["aiAnswersStatus"], "SKIPPED")


if __name__ == "__main__":
    unittest.main()
