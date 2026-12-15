"""Long planner refill tests (15 Dec 2026, lane D)."""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import unittest
import long_video_planner as lvp


class LongPlannerRefillProbe(unittest.TestCase):
    def test_probe(self):
        import long_video_planner as lvp
        from datetime import datetime
        NOW = datetime(2026, 12, 15, 10, tzinfo=lvp.IST); ENV = {lvp.FLAG: "true"}
        def check(name, cond, extra=''):
            assert cond, (name, extra)
        def apply(st): return lvp.apply_monthly_long_plan(st, now=NOW, env=ENV)
        # empty + idempotent + publishing band
        st = {"posts": []}; r = apply(st)
        check("empty 16", len(r["added"]) == 16 and r["publishing_permission"] is False, r)
        check("empty ids 1-4", all(f"long-plan-2026-12-{c}-regular-{i}" in r["added"] for c in lvp.CHANNELS for i in range(1,5)))
        check("idempotent", apply(st)["added"] == [] and len(st["posts"]) == 16)
        # blocked regular refill 2,3,4,5
        st = {"posts":[{"id":"long-plan-2026-12-snap-regular-1","channel":"snap","format":"long","status":"blocked","month_key":"2026-12"}]}
        r = apply(st)
        check("blocked regular 16 added", len(r["added"]) == 16, r["added"])
        check("refill indices 2-5", all(f"long-plan-2026-12-snap-regular-{i}" in r["added"] for i in (2,3,4,5)))
        check("blocked id not reused", "long-plan-2026-12-snap-regular-1" not in r["added"])
        check("blocked second apply []", apply(st)["added"] == [])
        # manual non-long holder
        st = {"posts":[{"id":"long-plan-2026-12-snap-regular-1","channel":"snap","format":"reel","status":"idea","month_key":"2026-12"}]}
        check("manual holder 16", len(apply(st)["added"]) == 16)
        # slot_id field holder: no new duplicate slot_id
        st = {"posts":[{"id":"x1","slot_id":"long-plan-2026-12-snap-regular-1","channel":"snap","format":"long","status":"blocked","month_key":"2026-12"}]}
        r = apply(st); new = st["posts"][1:]
        check("slot_id holder 16", len(r["added"]) == 16)
        check("no new dup slot_id", all(p["slot_id"] != "long-plan-2026-12-snap-regular-1" for p in new))
        # blocked special refill
        st = {"posts":[{"id":"long-plan-2026-12-snap-special-1","channel":"snap","format":"long","kind":"monthly_special","status":"failed","month_key":"2026-12"}]}
        r = apply(st)
        check("blocked special 16", len(r["added"]) == 16 and "long-plan-2026-12-snap-special-1" not in r["added"], r["added"])
        check("special second []", apply(st)["added"] == [])
        # all special 1-4 every channel reserved
        st = {"posts":[{"id":f"long-plan-2026-12-{c}-special-{i}","channel":c,"format":"long","kind":"monthly_special","status":"blocked","month_key":"2026-12"} for c in lvp.CHANNELS for i in range(1,5)]}
        check("all special reserved 16", len(apply(st)["added"]) == 16)
        # filled 3 (2,3,4) + blocked 1 -> refill 5, added 13
        posts = [{"id":c,"slot_id":f"long-plan-2026-12-snap-regular-{i}","channel":"snap","format":"long","status":"ready","month_key":"2026-12"} for c,i in zip("abc",[2,3,4])]
        posts.append({"id":"long-plan-2026-12-snap-regular-1","channel":"snap","format":"long","status":"blocked","month_key":"2026-12"})
        st = {"posts":posts}; r = apply(st)
        check("filled3 blocked1 refill5", "long-plan-2026-12-snap-regular-5" in r["added"] and len(r["added"]) == 13, r["added"])
        # unhashable id no crash (counts as existing long, unknown month -> 16 missing... month absent)
        st = {"posts":[{"id":["a"],"channel":"snap","format":"long","status":"idea","month_key":"2026-12"}]}
        check("unhashable no crash 15", len(apply(st)["added"]) == 15)
        # flag off
        st = {"posts":[]}
        check("flag off", lvp.apply_monthly_long_plan(st, now=NOW, env={})["reason"] == "flag_off" and st["posts"] == [])


if __name__ == "__main__":
    unittest.main()
