import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
# test_novelty_similarity.py
import unittest
from novelty_similarity import (
    novelty_verdict, dimension_similarity,
    _dim_available, POLICY_VERSION, WEIGHTS, BANDS, CORE
)

def _fp(value, kind="text"):
    return {"value": value, "kind": kind, "version": "fp-v1"}

def _cand(**kw):
    # builds a candidate dict with needed fields
    base = {
        "candidate_id": "c1",
        "kind": "clip",
    }
    base.update(kw)
    return base

def _hist(**kw):
    base = {
        "creative_id": "cr-1",
        "kind": "clip",
    }
    base.update(kw)
    return base

class TestDimensionSimilarity(unittest.TestCase):
    def test_exact_match(self):
        c = {"script_fingerprint": _fp("abc")}
        h = {"script_fingerprint": _fp("abc")}
        score, how, why = dimension_similarity(c, h, "script")
        self.assertEqual(score, 1.0)
        self.assertEqual(how, "EXACT_MATCH")

    def test_missing_candidate(self):
        c = {}
        h = {"script_fingerprint": _fp("abc")}
        score, how, _ = dimension_similarity(c, h, "script")
        self.assertIsNone(score)
        self.assertEqual(how, "NOT_AVAILABLE")

    def test_token_jaccard(self):
        c = {"script_fingerprint": _fp("x"),
             "script_canon": "hello world"}
        h = {"script_fingerprint": _fp("y"),
             "script_canon": "hello there"}
        score, how, _ = dimension_similarity(c, h, "script")
        self.assertAlmostEqual(score, 1.0/3.0)  # intersection {hello} / union {hello,world,there}
        self.assertEqual(how, "TOKEN_JACCARD")

class TestNoveltyVerdict(unittest.TestCase):
    def test_malformed(self):
        v = novelty_verdict(None, None)
        self.assertEqual(v["verdict"], "NOVELTY_CHECK_BLOCKED")
        self.assertFalse(v["allowed"])

    def test_missing_primary_snap(self):
        c = _cand(script_fingerprint=None, hook_fingerprint=None)
        h = _hist()
        v = novelty_verdict(c, h, channel="snap")
        self.assertEqual(v["verdict"], "INSUFFICIENT_DATA")
        self.assertIn("script", v["missing_dimensions"])

    def test_script_only_allowed_snap(self):
        c = _cand(script_fingerprint=_fp("script1"),
                  hook_fingerprint=None,
                  topic_fingerprint=_fp("topic1"),
                  structure_fingerprint=_fp("struct1"),
                  visual_fingerprint=_fp("vis1"),
                  audio_fingerprint=_fp("aud1"),
                  metadata_fingerprint=_fp("meta1"))
        h = _hist(script_fingerprint=_fp("script2"),
                  hook_fingerprint=_fp("hook2"),
                  topic_fingerprint=_fp("topic2"),
                  structure_fingerprint=_fp("struct2"),
                  visual_fingerprint=_fp("vis2"),
                  audio_fingerprint=_fp("aud2"),
                  metadata_fingerprint=_fp("meta2"))
        v = novelty_verdict(c, h, channel="snap")
        self.assertNotEqual(v["verdict"], "INSUFFICIENT_DATA")
        self.assertTrue(v["allowed"])  # distinct, no match

    def test_derivative_advisory(self):
        c = _cand(script_fingerprint=_fp("s1"), hook_fingerprint=_fp("h1"),
                  master_id="cr-1")
        h = _hist(script_fingerprint=_fp("s2"), hook_fingerprint=_fp("h2"),
                  creative_id="cr-1")
        v = novelty_verdict(c, h, channel="snap")
        self.assertEqual(v["reason_code"], "ADVISORY_DERIVATIVE")
        self.assertTrue(v["allowed_as_derivative"])
        self.assertFalse(v["allowed_as_new_master"])

    def test_audio_teaser_hold(self):
        c = _cand(script_fingerprint=_fp("s1"), hook_fingerprint=_fp("h1"),
                  audio_fingerprint=_fp("aud1"), kind="teaser")
        h = _hist(script_fingerprint=_fp("s2"), hook_fingerprint=_fp("h2"),
                  audio_fingerprint=_fp("aud1"), kind="song")
        v = novelty_verdict(c, h, channel="snap")
        self.assertEqual(v["verdict"], "AUDIO_REUSE")
        self.assertFalse(v["allowed"])

class TestMissingDimensionsExport(unittest.TestCase):
    def test_missing_non_primary(self):
        c = _cand(script_fingerprint=_fp("s1"), hook_fingerprint=_fp("h1"),
                  topic_fingerprint=None, structure_fingerprint=None,
                  visual_fingerprint=None, audio_fingerprint=None,
                  metadata_fingerprint=None)
        h = _hist(script_fingerprint=_fp("s2"), hook_fingerprint=_fp("h2"),
                  topic_fingerprint=_fp("t2"), structure_fingerprint=_fp("st2"),
                  visual_fingerprint=_fp("v2"), audio_fingerprint=_fp("a2"),
                  metadata_fingerprint=_fp("m2"))
        v = novelty_verdict(c, h, channel="snap")
        self.assertNotEqual(v["verdict"], "INSUFFICIENT_DATA")
        for dim in ("topic","structure","visual","audio","metadata"):
            self.assertIn(dim, v["missing_dimensions"])

if __name__ == "__main__":
    unittest.main()

