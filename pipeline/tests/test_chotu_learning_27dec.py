"""Chotu learning evidence (27 Dec 2026) — behavior tests.

Pehle nightly Chotu ke evidence pack mein system ki seekhi hui baat
(qualityLearning), atke jobs ka asal error aur AI queue ka haal nahi
jata tha, isliye jawab "data nahi mila" ya andaza deta tha. Ye test
pin karta hai ki ab wahi state se evidence banta hai aur prompt mein
jata hai — bina secrets leak kiye.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))

import chotu_brain as cb  # noqa: E402


STATE = {
    "posts": [
        {"id": "p1", "channel": "snap", "status": "READY", "title": "Shayari"},
        {"id": "p2", "channel": "snap", "status": "READY", "title": "Do"},
    ],
    "generation_jobs": [
        {"id": "song-1", "channel": "snap", "generation_kind": "song",
         "generation_status": "WAITING_FOR_VOCAL_REVIEW",
         "generation_error": "line 4 overlap; token=supersecret123"},
        {"id": "job-2", "channel": "ramtech", "generation_kind": "reel",
         "generation_status": "DONE"},
        {"id": "job-3", "channel": "editing", "generation_kind": "reel",
         "generation_status": "BLOCKED", "generation_error": "photo gate fail"},
    ],
    "qualityLearning": {
        "channels": {
            "snap": {"decision": "Agli video song family par",
                     "next_action": "song family, naya topic",
                     "winning_format": "song/song",
                     "avoid_formats": ["bakchodi/comedy"],
                     "directives": ["'song/song' chala — usi family ka naya topic"]},
        },
        "owner_feedback": [
            {"channel": "snap", "decision": "reject",
             "reason": "Dobara button", "format": "shayari"},
            {"channel": "snap", "decision": "approve",
             "reason": "Final OK", "format": "song"},
        ],
    },
    "aiQueue": [
        {"id": "q1", "status": "pending", "question": "Naya format?"},
        {"id": "q2", "status": "answered", "question": "Song ka haal?",
         "answer": "Song WAITING_FOR_VOCAL_REVIEW hai", "provider": "groq"},
    ],
    "replies": [],
    "paused": {},
    "trends": [],
    "chotuMemory": ["FrameWala mein tez transition pasand hai"],
}


class TestLearningEvidence(unittest.TestCase):
    def test_evidence_mein_learning_aur_stuck_jobs_aate_hain(self):
        ev = cb.evidence_pack(STATE)
        self.assertIn("snap", ev["quality_learning"])
        self.assertEqual(ev["quality_learning"]["snap"]["winning_format"],
                         "song/song")
        self.assertIn("'song/song' chala",
                      ev["quality_learning"]["snap"]["directives"][0])
        self.assertEqual(len(ev["owner_feedback_recent"]), 2)
        self.assertEqual(ev["owner_feedback_recent"][0]["decision"], "reject")
        self.assertEqual(ev["generation_by_status"].get(
            "WAITING_FOR_VOCAL_REVIEW"), 1)
        stuck_ids = [j["id"] for j in ev["stuck_jobs"]]
        self.assertEqual(stuck_ids, ["song-1", "job-3"])
        self.assertIn("line 4 overlap", ev["stuck_jobs"][0]["error"])
        self.assertEqual(ev["ai_queue_pending"], 1)
        self.assertEqual(len(ev["recent_ai_answers"]), 1)

    def test_secrets_learning_evidence_mein_nahi_leak(self):
        ev = cb.evidence_pack(STATE)
        dumped = str(ev)
        self.assertNotIn("supersecret123", dumped)

    def test_prompt_mein_seekhi_hui_baat_aur_stuck_error_jati_hai(self):
        ev = cb.evidence_pack(STATE)
        prompt = cb.build_prompt("Song kyun atka hai, aage kya karun?",
                                 ev)
        self.assertIn("song/song", prompt)
        self.assertIn("song-1", prompt)
        self.assertIn("line 4 overlap", prompt)
        self.assertIn("FrameWala mein tez transition pasand hai", prompt)
        self.assertNotIn("supersecret123", prompt)
        self.assertIn("quality_learning", prompt)

    def test_state_khaali_ho_toh_evidence_fail_safe(self):
        ev = cb.evidence_pack({})
        self.assertEqual(ev["stuck_jobs"], [])
        self.assertEqual(ev["quality_learning"], {})
        self.assertEqual(ev["recent_ai_answers"], [])
        self.assertEqual(ev["ai_queue_pending"], 0)

    def test_quality_learning_malformed_fail_safe(self):
        state = {"qualityLearning": {"channels": {"snap": "galat"},
                                     "owner_feedback": "galat"},
                 "generation_jobs": [1, "x", None],
                 "aiQueue": "galat"}
        ev = cb.evidence_pack(state)
        self.assertEqual(ev["quality_learning"], {})
        self.assertEqual(ev["owner_feedback_recent"], [])
        self.assertEqual(ev["recent_ai_answers"], [])
        self.assertEqual(ev["stuck_jobs"], [])


if __name__ == "__main__":
    unittest.main()
