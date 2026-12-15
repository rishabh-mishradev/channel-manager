import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from novelty_similarity import novelty_verdict as V, dimension_similarity as D

def fp(v, version="fp-v1"):
    return {"value": v, "version": version}

BC = {"candidate_id": "c", "kind": "clip",
      "script_fingerprint": fp("s1"), "hook_fingerprint": fp("h1")}
BH = {"creative_id": "cr1", "kind": "clip",
      "script_fingerprint": fp("s2"), "hook_fingerprint": fp("h2")}
WORDS = " ".join("w%d" % i for i in range(20))
WORDS2 = " ".join(["w%d" % i for i in range(19)] + ["x"])  # jaccard 19/21

class TestHardening(unittest.TestCase):
    def test_derivative_diff_advisory(self):
        v = V({**BC, "master_id": "cr1"}, BH)
        self.assertEqual(v["reason_code"], "ADVISORY_DERIVATIVE")
        self.assertTrue(v["allowed_as_derivative"])
        self.assertFalse(v["allowed_as_new_master"])
    def test_derivative_exact_script_blocks(self):
        v = V({**BC, "master_id": "cr1", "script_fingerprint": fp("same")},
              {**BH, "script_fingerprint": fp("same")})
        self.assertEqual(v["verdict"], "EXACT_DUPLICATE"); self.assertFalse(v["allowed"])
    def test_derivative_visual_advisory(self):
        v = V({**BC, "master_id": "cr1", "visual_fingerprint": fp("v")},
              {**BH, "visual_fingerprint": fp("v")})
        self.assertTrue(v["allowed_as_derivative"])
    def test_channel_list_blocked_no_crash(self):
        self.assertEqual(V(BC, BH, channel=["snap"])["verdict"], "NOVELTY_CHECK_BLOCKED")
    def test_channel_upper_blocked(self):
        self.assertEqual(V(BC, BH, channel="RAMTECH")["verdict"], "NOVELTY_CHECK_BLOCKED")
    def test_policy_list_blocked(self):
        self.assertEqual(V(BC, BH, policy_version=["x"])["verdict"], "NOVELTY_CHECK_BLOCKED")
    def test_dimension_malformed(self):
        self.assertIsNone(D({}, {}, 123)[0]); self.assertIsNone(D(None, {}, "script")[0])
        self.assertIsNone(D({}, {}, "bogus")[0])
    def test_hist_empty_insufficient(self):
        v = V(BC, {"creative_id": "x"})
        self.assertEqual(v["verdict"], "INSUFFICIENT_DATA"); self.assertFalse(v["allowed"])
    def test_script_jaccard_near_duplicate(self):
        v = V({**BC, "script_canon": WORDS}, {**BH, "script_canon": WORDS2})
        self.assertEqual(v["verdict"], "NEAR_DUPLICATE"); self.assertFalse(v["allowed"])
    def test_hook_jaccard_blocked(self):
        v = V({**BC, "hook_canon": WORDS}, {**BH, "hook_canon": WORDS2})
        self.assertEqual(v["verdict"], "TOPIC_OVERLAP"); self.assertFalse(v["allowed"])
    def test_topic_jaccard_blocked(self):
        v = V({**BC, "topic_fingerprint": fp("t"), "topic_canon": WORDS},
              {**BH, "topic_fingerprint": fp("t2"), "topic_canon": WORDS2})
        self.assertEqual(v["verdict"], "TOPIC_OVERLAP"); self.assertFalse(v["allowed"])
    def test_hook_exact_script_missing_blocked(self):
        v = V({"hook_fingerprint": fp("h")},
              {"script_fingerprint": fp("s"), "hook_fingerprint": fp("h")})
        self.assertFalse(v["allowed"])
    def test_whitespace_primary_insufficient(self):
        self.assertEqual(V({"script_fingerprint": fp("  ")}, BH)["verdict"], "INSUFFICIENT_DATA")
    def test_sha_case_exact(self):
        v = V({**BC, "script_fingerprint": fp("A" * 64)},
              {**BH, "script_fingerprint": fp("a" * 64)})
        self.assertEqual(v["verdict"], "EXACT_DUPLICATE")
    def test_oversized_script_canon_blocked(self):
        v = V({**BC, "script_canon": "x " * 11000}, {**BH, "script_canon": "y"})
        self.assertEqual(v["verdict"], "NOVELTY_CHECK_BLOCKED")
    def test_teaser_strip_lower(self):
        v = V({**BC, "kind": " Teaser ", "audio_fingerprint": fp("a")},
              {**BH, "kind": "song", "audio_fingerprint": fp("a")})
        self.assertEqual(v["verdict"], "AUDIO_REUSE"); self.assertFalse(v["allowed"])
    def test_non_str_ids_none(self):
        v = V({**BC, "candidate_id": 123}, {**BH, "creative_id": ["x"]})
        self.assertIsNone(v["candidate_id"]); self.assertIsNone(v["matched_creative_id"])
    def test_distinct_real_allowed(self):
        v = V(BC, BH); self.assertTrue(v["allowed"]); self.assertEqual(v["verdict"], "DISTINCT")
    def test_malformed_blocked(self):
        self.assertEqual(V(None, None)["verdict"], "NOVELTY_CHECK_BLOCKED")
    def test_script_only_distinct_allowed(self):
        c = {"script_fingerprint": fp("s1"), "topic_fingerprint": fp("t1"),
             "structure_fingerprint": fp("st1"), "visual_fingerprint": fp("v1"),
             "audio_fingerprint": fp("a1"), "metadata_fingerprint": fp("m1")}
        h = {"creative_id": "x", "script_fingerprint": fp("s2"),
             "hook_fingerprint": fp("h2"), "topic_fingerprint": fp("t2"),
             "structure_fingerprint": fp("st2"), "visual_fingerprint": fp("v2"),
             "audio_fingerprint": fp("a2"), "metadata_fingerprint": fp("m2")}
        self.assertTrue(V(c, h)["allowed"])

if __name__ == "__main__":
    unittest.main()
