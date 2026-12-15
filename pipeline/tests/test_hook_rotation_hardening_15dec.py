import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), ".."))
import json, math, os, tempfile, unittest
import hook_rotation as H

class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory(); self.p = os.path.join(self.d.name, "s.json")
    def tearDown(self): self.d.cleanup()
    def test_ws_channel_no_repeat(self):
        st = H.HookState(self.p)
        r1 = st.pick("snap", "mohabbat", seed=1); r2 = st.pick(" snap ", "mohabbat", seed=1)
        self.assertNotEqual(r1["hook_id"], r2["hook_id"]); self.assertEqual(list(st.data), ["snap"])
    def test_load_merge_canonical(self):
        json.dump({" snap ": [" sawaal ", "junk"], "ajnabee": ["galti"], "snap": ["galti"]}, open(self.p, "w"))
        self.assertEqual(H.HookState(self.p).data, {"snap": ["sawaal", "galti"]})
    def test_cycle13(self):
        r = H.next_hook("snap", "x", history=H.HOOK_IDS + [H.HOOK_IDS[0]], seed=2)
        self.assertEqual(r["cycle_used"], 2); self.assertEqual(r["repeat_blocked"], ["sawaal"])
        self.assertNotEqual(r["hook_id"], "sawaal")
    def test_cycle12_fresh(self):
        r = H.next_hook("snap", "x", history=H.HOOK_IDS[:], seed=2)
        self.assertEqual(r["cycle_used"], 1); self.assertEqual(r["repeat_blocked"], [])
        self.assertNotIn(r["hook_id"], H.HOOK_IDS[-3:])
    def test_padded_history(self):
        r = H.next_hook("snap", "x", history=[" sawaal "], seed=1)
        self.assertEqual(r["repeat_blocked"], ["sawaal"]); self.assertNotEqual(r["hook_id"], "sawaal")
    def test_directory_valueerror(self):
        with self.assertRaises(ValueError): H.HookState(self.d.name)
    def test_write_fail_rollback(self):
        st = H.HookState(os.path.join(self.d.name, "no", "s.json"))
        with self.assertRaises(OSError): st.pick("snap", "x", seed=1)
        self.assertEqual(st.data, {})
    def test_bidi_cleaned(self):
        r = H.next_hook("snap", "a\u202eb", seed=1)
        self.assertNotIn("\u202e", r["hook_line"])
    def test_twelve_distinct(self):
        st = H.HookState(self.p); got = [st.pick("snap", "t%d" % i, seed=i)["hook_id"] for i in range(12)]
        self.assertEqual(len(set(got)), 12)
    def test_corrupt(self):
        open(self.p, "w").write("{bad")
        with self.assertRaises(ValueError): H.HookState(self.p)
    def test_symlink(self):
        open(self.p, "w").write("{}"); link = os.path.join(self.d.name, "l.json"); os.symlink(self.p, link)
        with self.assertRaises(ValueError): H.HookState(link)
    def test_bad_channel(self):
        with self.assertRaises(ValueError): H.next_hook("ajnabee", "x")
    def test_bad_topic(self):
        with self.assertRaises((TypeError, ValueError)): H.next_hook("snap", "  ")
    def test_bad_seed(self):
        with self.assertRaises(TypeError): H.next_hook("snap", "x", seed=True)
    def test_analytics_garbage(self):
        r = H.next_hook("snap", "x", analytics={"sawaal": math.nan, "galti": math.inf, "kahani": True, "pov": "3"}, seed=1)
        self.assertIn(r["hook_id"], H.HOOK_IDS)
    def test_deterministic(self):
        a = H.next_hook("snap", "x", history=["galti"], seed=7); b = H.next_hook("snap", "x", history=["galti"], seed=7)
        self.assertEqual(a, b)
    def test_no_repeat_in_cycle(self):
        h = []
        for i in range(12):
            r = H.next_hook("ramtech", "billing", history=h, seed=i)
            self.assertNotIn(r["hook_id"], h); h.append(r["hook_id"])
    def test_recent3_blocked_new_cycle(self):
        r = H.next_hook("editing", "wedding", history=H.HOOK_IDS[:], seed=3)
        self.assertNotIn(r["hook_id"], H.HOOK_IDS[-3:])
    def test_history_cap_entries(self):
        json.dump({"snap": ["sawaal"] * 500}, open(self.p, "w"))
        self.assertLessEqual(len(H.HookState(self.p).data["snap"]), 200)
    def test_unknown_history_dropped(self):
        r = H.next_hook("snap", "x", history=["junk", 123, None], seed=1)
        self.assertEqual(r["cycle_used"], 1)
    def test_templates_all_channels(self):
        for ch in ("snap", "ramtech", "editing"):
            r = H.next_hook(ch, "topic", seed=1); self.assertIn("topic", r["hook_line"])
    def test_persist_roundtrip(self):
        st = H.HookState(self.p); r = st.pick("snap", "x", seed=1)
        self.assertEqual(H.HookState(self.p).data["snap"], [r["hook_id"]])

if __name__ == "__main__":
    unittest.main()
