"""Phase 8 apply batch13 — offline, network-zero."""
import json, os, socket, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import analytics_api as A, analytics_learning as AL, nightly_pack, research_improvement as RI
socket.socket = lambda *a, **k: (_ for _ in ()).throw(AssertionError("network"))

passed = failed = 0
def check(name, cond):
    global passed, failed
    if cond: passed += 1; print("PASS", name)
    else: failed += 1; print("FAIL", name)

# normalize_rows null-preserving
rows = A.normalize_rows([{"video": "a", "reach": 50},
                         {"video": "b", "views": 0},
                         {"video": "c", "views": 100, "shares": 5}], "instagram")
by = {r["id"]: r for r in rows}
check("views reach se nahi bhara", by["a"]["views"] is None and by["a"]["reach"] == 50)
check("missing score None", by["a"]["score"] is None and by["a"]["score_partial"])
check("asal 0 bacha", by["b"]["views"] == 0)
check("score sorting", rows[0]["id"] == "c")
check("missing likes None", by["c"]["likes"] is None)

# winner_flop None-safe
check("winner None rows daava nahi",
      A.winner_flop([{"title": f"v{i}", "views": None} for i in range(8)])["enough_data"] is False)
many = [{"title": f"v{i}", "views": i * 100, "shares": i, "saves": 0,
         "comments": 0, "platform": "youtube"} for i in range(8)]
check("winner asal data", A.winner_flop(many)["enough_data"] is True)
check("winner score None mix",
      A.winner_flop(many + [{"title": "x", "score": None}])["enough_data"] is True)

# analytics_learning
s = AL.normalize_snapshot({"reach": 50, "views": 0}, "instagram", "snap",
                          "2026-12-15T11:00:00+00:00", "2026-12-15T12:00:00+00:00")
check("snapshot views/reach alag", s["metrics"]["views"] == 0 and s["metrics"]["reach"] == 50)
posts = [{"channel": "snap", "format": "shayari", "hook": "dard", "views": 2000,
          "retention": 25, "shares": 2, "saves": 1, "comments": 1,
          "subscribers_gained": 0} for _ in range(8)]
rep = AL.dashboard_report(posts, [s], [{"title": "T"}])
check("dashboard json + permission band",
      bool(json.dumps(rep)) and rep["publishing_permission"] is False)
check("weakness IDEA_ONLY", rep["weaknesses"] and
      all(w["status"] == "IDEA_ONLY" for w in rep["weaknesses"]))

# research loop module
briefs = RI.build_all_briefs(today="2026-12-15")
check("teeno brief, permission band", set(briefs) == {"snap", "ramtech", "editing"}
      and all(v["publishing_permission"] is False for v in briefs.values()))

# nightly wiring flag OFF/ON (collect stub, network zero)
nightly_pack.collect = lambda: [{"source": "youtube-data-api",
                                 "title": "shayari intezaar", "channel": "X"}]
os.environ.pop("RESEARCH_LOOP_ENABLED", None)
pack = nightly_pack.build_pack(history=[], hook_history={},
                               analytics={"rows": []}, use_llm=False)
check("flag default ON (pure local, quota zero)",
      pack["analyticsLearning"]["enabled"] is True
      and set(pack["researchBriefs"]) == {"snap", "ramtech", "editing"})
os.environ["RESEARCH_LOOP_ENABLED"] = "0"
pack = nightly_pack.build_pack(history=[], hook_history={},
                               analytics={"rows": []}, use_llm=False)
check("flag =0 par band", pack["analyticsLearning"]["enabled"] is False
      and pack["researchBriefs"] == {})
os.environ.pop("RESEARCH_LOOP_ENABLED", None)
os.environ["RESEARCH_LOOP_ENABLED"] = "1"
try:
    arows = [{"id": str(i), "channel": "snap", "platform": "youtube",
              "title": "shayari", "views": 2000, "retention": 25, "shares": 2,
              "saves": 1, "comments": 1, "subscribers": 0} for i in range(8)]
    competitor_state = {
        "snap": [{"channel_id": "UCsnap", "title": "Hindi shayari",
                  "views": 12000, "videos": 80,
                  "source": "youtube-data-api"}],
        "ramtech": [{"channel_id": "UCtech", "title": "Cafe QR ordering",
                     "views": 24000, "videos": 60,
                     "source": "youtube-data-api"}],
        "editing": [],
    }
    pack = nightly_pack.build_pack(history=[], hook_history={},
                                   analytics={"rows": arows}, use_llm=False,
                                   state={"competitors": competitor_state})
    check("flag ON dashboard+briefs", pack["analyticsLearning"]["enabled"] is True
          and set(pack["researchBriefs"]) == {"snap", "ramtech", "editing"})
    check("flag ON permission band",
          pack["analyticsLearning"]["dashboard"]["publishing_permission"] is False)
    check("research compares channel-specific persisted competitors",
          pack["researchBriefs"]["snap"]["source_status"]
          ["competitors"]["ok"] == 1
          and pack["researchBriefs"]["ramtech"]["source_status"]
          ["competitors"]["ok"] == 1
          and pack["researchBriefs"]["editing"]["source_status"]
          ["competitors"]["total"] == 0)
finally:
    os.environ.pop("RESEARCH_LOOP_ENABLED", None)

print("%d/%d PASS" % (passed, passed + failed))
sys.exit(1 if failed else 0)
