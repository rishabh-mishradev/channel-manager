import os, sys, tempfile, unittest, json, math
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import effect_recipe as er


class TestEffectRecipe(unittest.TestCase):

    def test_combo_count_and_categories(self):
        self.assertGreaterEqual(er.combo_count(), 1000)
        self.assertEqual(len(er.CATEGORIES), 10)
        self.assertIn("party_edit", er.CATEGORIES)

    def test_pick_recipe_dedupe_same_category(self):
        hist, keys = [], []
        for i in range(50):
            r = er.pick_recipe(hist, category="wedding_cinematic", seed=f"r{i}")
            hist.append(r)
            keys.append(r["combo_key"])
        self.assertEqual(len(set(keys)), 50)
        r = er.pick_recipe(hist, category="wedding_cinematic", seed="r50")
        self.assertNotIn(r["combo_key"], keys[-50:])

    def test_pick_recipe_category_rotation(self):
        hist2, cats = [], []
        for i in range(50):
            r = er.pick_recipe(hist2, seed=f"s{i}")
            hist2.append(r)
            cats.append(r["category"])
        self.assertEqual(len(set(cats)), 10)
        self.assertEqual(len({h["combo_key"] for h in hist2}), 50)

    def test_trend_blueprint_haldi(self):
        b = er.trend_blueprint("haldi trending reel")
        self.assertEqual(b["category"], "haldi_edit")
        self.assertTrue(b["blueprint"])

    def test_record_snapshot_and_scores(self):
        state = {}
        hist2 = []
        for i in range(5):
            r = er.pick_recipe(hist2, seed=f"t{i}")
            hist2.append(r)
        er.append_history(state, hist2[0])
        er.record_snapshot(state, hist2[0], {"views": 5000, "shares": 20})
        self.assertTrue(state["framewalaHistory"])
        self.assertTrue(state["framewalaSnapshots"])
        scores = er.category_scores(state["framewalaSnapshots"])
        self.assertTrue(scores)
        # missing metrics become None
        snap = state["framewalaSnapshots"][0]
        self.assertIsNone(snap["likes"])
        self.assertIsNone(snap["retention"])

    def test_framewala_variety_integration(self):
        hist2 = []
        for i in range(5):
            r = er.pick_recipe(hist2, seed=f"v{i}")
            hist2.append(r)
        import framewala_variety as fv
        pick = fv.pick_next(hist2, seed="x")
        self.assertEqual(pick["recipe"]["combo_key"], pick["combo_key"])
        self.assertIn(pick["style"], er.CATEGORIES)

    def test_history_nested_recipe_bans(self):
        # nested recipe with full axes but no combo_key must ban the combo
        base = er.pick_recipe([], category="haldi_edit", seed="n1")
        nested = {k: base[k] for k in er.AXES}
        entry = {"category": "haldi_edit", "recipe": nested}
        hist = [entry]
        # same seed should not return same combo
        r = er.pick_recipe(hist, category="haldi_edit", seed="n1")
        self.assertNotEqual(r["combo_key"], base["combo_key"])

    def test_history_partial_axes_rejected(self):
        entry = {"category": "haldi_edit", "effect": "beat_pop",
                 "combo_key": "0000000000000000"}
        with self.assertRaises(ValueError):
            er._parse_history_entry(entry)

    def test_history_unknown_key_rejected(self):
        entry = {"category": "haldi_edit", "combo_key": "a" * 16,
                 "publish_now": True}
        with self.assertRaises(ValueError):
            er._parse_history_entry(entry)

    def test_history_axes_combo_mismatch_rejected(self):
        base = er.pick_recipe([], category="haldi_edit", seed="m1")
        entry = {"category": "haldi_edit", "combo_key": "0" * 16}
        entry.update({k: base[k] for k in er.AXES})
        with self.assertRaises(ValueError):
            er._parse_history_entry(entry)

    def test_trend_blueprint_secret_scrub(self):
        cases = [
            "haldi api_key: supersecretvalue",
            "haldi ghp_abc123secret",
            "haldi gsk_abc123secret",
            "haldi AIzaSyA1234567890",
            "haldi token=abc123",
            "haldi password=secret",
            "haldi bearer tok123",
            "haldi 123456789:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghij",
            "haldi https://user:pass123@example.com/x",
        ]
        for text in cases:
            b = er.trend_blueprint(text)
            self.assertNotIn("supersecretvalue", b["trend"])
            self.assertNotIn("pass123", b["trend"])
            self.assertNotIn("ghp_", b["trend"])
            self.assertNotIn("gsk_", b["trend"])
            self.assertNotIn("AIza", b["trend"])
            self.assertNotIn("abc123", b["trend"])
            self.assertNotIn("tok123", b["trend"])
            self.assertNotIn("ABCDEFGHIJKLMNOPQRSTUVWXYZ", b["trend"])

    def test_trend_blueprint_bidi_invisible_stripped(self):
        text = "haldi \u202Etrend\u202C \u200Btest"
        b = er.trend_blueprint(text)
        self.assertNotIn("\u202E", b["trend"])
        self.assertNotIn("\u200B", b["trend"])
        # Devanagari + ZWJ preserved
        text2 = "haldi \u0915\u0943\u0937\u094D\u0923 \u200D"
        b2 = er.trend_blueprint(text2)
        self.assertIn("\u0915\u0943\u0937\u094D\u0923", b2["trend"])
        self.assertIn("\u200D", b2["trend"])

    def test_record_snapshot_requires_full_recipe(self):
        state = {}
        partial = {"category": "haldi_edit", "effect": "beat_pop",
                   "combo_key": "0" * 16}
        with self.assertRaises(ValueError):
            er.record_snapshot(state, partial, {"views": 10})

    def test_record_snapshot_rejects_unknown_metrics(self):
        state = {}
        r = er.pick_recipe([], category="haldi_edit", seed="u1")
        with self.assertRaises(ValueError):
            er.record_snapshot(state, r, {"views": 10, "bogus": 1})

    def test_record_snapshot_rejects_likes_gt_views(self):
        state = {}
        r = er.pick_recipe([], category="haldi_edit", seed="u2")
        with self.assertRaises(ValueError):
            er.record_snapshot(state, r, {"views": 10, "likes": 11})

    def test_record_snapshot_validates_existing_snapshots(self):
        state = {}
        r = er.pick_recipe([], category="haldi_edit", seed="u3")
        er.record_snapshot(state, r, {"views": 10, "shares": 1})
        # corrupt existing snapshot
        state["framewalaSnapshots"][0]["category"] = "bogus"
        with self.assertRaises(ValueError):
            er.record_snapshot(state, r, {"views": 10, "shares": 1})
        # state unchanged
        self.assertEqual(state["framewalaSnapshots"][0]["category"], "bogus")
        self.assertEqual(len(state["framewalaSnapshots"]), 1)

    def test_category_scores_missing_metrics_excluded(self):
        state = {}
        r = er.pick_recipe([], category="haldi_edit", seed="c1")
        er.record_snapshot(state, r, {"views": 5000, "shares": 20})
        # add a snapshot with missing views
        r2 = er.pick_recipe([], category="haldi_edit", seed="c2")
        er.record_snapshot(state, r2, {"shares": 5})
        scores = er.category_scores(state["framewalaSnapshots"])
        # only the first snapshot contributes
        self.assertAlmostEqual(scores["haldi_edit"], min(3.0, (5000 + 200) / 10000.0))

    def test_category_scores_single_snapshot_capped(self):
        state = {}
        r = er.pick_recipe([], category="haldi_edit", seed="c3")
        er.record_snapshot(state, r, {"views": 10**12, "shares": 10**12})
        scores = er.category_scores(state["framewalaSnapshots"])
        self.assertLess(scores["haldi_edit"], 3.0)

    def test_category_scores_duplicate_combo_not_inflate(self):
        state = {}
        r = er.pick_recipe([], category="haldi_edit", seed="c4")
        er.record_snapshot(state, r, {"views": 5000, "shares": 20})
        er.record_snapshot(state, r, {"views": 5000, "shares": 20})
        scores = er.category_scores(state["framewalaSnapshots"])
        self.assertAlmostEqual(scores["haldi_edit"], min(3.0, (5000 + 200) / 10000.0))

    def test_append_history_validates_existing(self):
        state = {}
        r = er.pick_recipe([], category="haldi_edit", seed="a1")
        er.append_history(state, r)
        state["framewalaHistory"][0]["category"] = "bogus"
        with self.assertRaises(ValueError):
            er.append_history(state, r)
        self.assertEqual(len(state["framewalaHistory"]), 1)

    def test_recipe_key_rejects_unknown_and_disagreement(self):
        r = er.pick_recipe([], category="haldi_edit", seed="k1")
        with self.assertRaises(ValueError):
            er.recipe_key({**r, "publish_now": True})
        with self.assertRaises(ValueError):
            er.recipe_key({**r, "style": "party_edit"})

    def test_validate_recipe_manifest_duplicate_source(self):
        with tempfile.NamedTemporaryFile(delete=False) as f:
            f.write(b"data")
            path = f.name
        try:
            r = er.pick_recipe([], category="haldi_edit", seed="m1")
            res = er.validate_recipe_manifest(
                r, [{"path": path, "role": "before"},
                    {"path": path, "role": "after"}])
            self.assertFalse(res["ok"])
            self.assertTrue(any("duplicate" in p for p in res["problems"]))
        finally:
            os.unlink(path)

    def test_validate_recipe_manifest_role_validation(self):
        with tempfile.NamedTemporaryFile(delete=False) as f:
            f.write(b"data")
            path = f.name
        try:
            r = er.pick_recipe([], category="haldi_edit", seed="m2")
            res = er.validate_recipe_manifest(
                r, [{"path": path, "role": "bad role\nsecret"}])
            self.assertFalse(res["ok"])
            self.assertTrue(any("role" in p for p in res["problems"]))
        finally:
            os.unlink(path)

    def test_validate_recipe_manifest_unknown_asset_key(self):
        with tempfile.NamedTemporaryFile(delete=False) as f:
            f.write(b"data")
            path = f.name
        try:
            r = er.pick_recipe([], category="haldi_edit", seed="m3")
            res = er.validate_recipe_manifest(
                r, [{"path": path, "role": "before", "evil": 1}])
            self.assertFalse(res["ok"])
            self.assertTrue(any("Unknown" in p for p in res["problems"]))
        finally:
            os.unlink(path)

    def test_validate_recipe_manifest_never_raises(self):
        # evil inputs
        class EvilDict(dict):
            def get(self, *a, **k):
                raise RuntimeError("boom")
        res = er.validate_recipe_manifest(EvilDict(), [])
        self.assertIsInstance(res, dict)
        self.assertFalse(res["ok"])

    def test_evil_inputs_raise_valueerror(self):
        class EvilDict(dict):
            def get(self, *a, **k):
                raise RuntimeError("boom")
            def keys(self):
                raise RuntimeError("boom")
            def __contains__(self, key):
                raise RuntimeError("boom")
        with self.assertRaises(ValueError):
            er._parse_history_entry(EvilDict())
        with self.assertRaises(ValueError):
            er._validate_recipe(EvilDict())
        with self.assertRaises(ValueError):
            er.recipe_key(EvilDict())
        with self.assertRaises(ValueError):
            er.record_snapshot({}, er.pick_recipe([], category="haldi_edit", seed="e1"), EvilDict())
        # evil state dict must raise ValueError
        r = er.pick_recipe([], category="haldi_edit", seed="e2")
        with self.assertRaises(ValueError):
            er.append_history(EvilDict(), r)
        with self.assertRaises(ValueError):
            er.record_snapshot(EvilDict(), r, {"views": 10})
        # valid call succeeds
        state = {}
        er.append_history(state, r)
        self.assertIn("framewalaHistory", state)

    def test_pick_recipe_unique_means_not_in_banned(self):
        hist = []
        r1 = er.pick_recipe(hist, category="haldi_edit", seed="p1")
        hist.append(r1)
        r2 = er.pick_recipe(hist, category="haldi_edit", seed="p1")
        self.assertTrue(r2["unique"])
        self.assertNotEqual(r1["combo_key"], r2["combo_key"])

    def test_recipe_allows_metadata_keys(self):
        # pick_recipe output must be accepted by append_history and record_snapshot
        r = er.pick_recipe([], category="haldi_edit", seed="meta1")
        state = {}
        er.append_history(state, r)
        er.record_snapshot(state, r, {"views": 10})
        self.assertIn("cooldown_ok", r)
        self.assertIn("unique", r)

    def test_trend_blueprint_output_accepted_by_history(self):
        b = er.trend_blueprint("haldi trending")
        state = {}
        er.append_history(state, b)
        self.assertIn("trend", state["framewalaHistory"][0])
        self.assertIn("blueprint", state["framewalaHistory"][0])

    def test_line_variant_validation(self):
        # valid: line_variant=3 passes all three paths
        r = er.pick_recipe([], category="haldi_edit", seed="lv_good")
        r["line_variant"] = 3
        state = {}
        er.append_history(state, r)
        self.assertEqual(state["framewalaHistory"][0]["line_variant"], 3)
        er.record_snapshot(state, r, {"views": 10})
        # pick_recipe history parsing accepts entry carrying line_variant
        r2 = er.pick_recipe(state["framewalaHistory"], category="haldi_edit", seed="lv_next")
        self.assertIsInstance(r2, dict)
        self.assertIn("combo_key", r2)

        # invalid values rejected by append_history and record_snapshot
        for bad in (6, True, "3"):
            r_bad = er.pick_recipe([], category="haldi_edit", seed="lv_bad")
            r_bad["line_variant"] = bad
            with self.assertRaises(ValueError):
                er.append_history({}, r_bad)
            with self.assertRaises(ValueError):
                er.record_snapshot({}, r_bad, {"views": 10})

    def test_framewala_pick_dict_as_history(self):
        # asal caller: full pick dict history mein jata hai, agla pick chale
        import framewala_variety as fv
        hist, seen = [], []
        for i in range(10):
            pick = fv.pick_next(hist, seed=f"reel-{i}")
            self.assertNotIn(pick["combo_key"], seen)
            seen.append(pick["combo_key"])
            hist.append(pick)
        # nakli pick field type reject
        bad = dict(hist[0]); bad["lines"] = "not-a-list"
        with self.assertRaises(ValueError):
            er.pick_recipe([bad], category=bad["style"], seed="z")

    def test_append_history_scrubs_raw_secret_trend(self):
        # recipe mein raw secret trend ho toh state history mein scrubbed jaye
        r = er.pick_recipe([], category="haldi_edit", seed="scrub1")
        r["trend"] = "haldi api_key: supersecretvalue"
        state = {}
        er.append_history(state, r)
        self.assertNotIn("supersecretvalue", str(state))


if __name__ == "__main__":
    unittest.main()
