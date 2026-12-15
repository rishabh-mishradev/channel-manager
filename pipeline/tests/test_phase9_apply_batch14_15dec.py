"""Phase 9 apply batch14 — shadow harness, offline, network-zero.

Asal 7-din shadow run yahan NAHI chalta; injected nakli day_runner
se harness ki jaanch hai. PASS ka matlab harness sahi hai, system
7 din chala ye saboot NAHI.
"""
import os, socket, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import shadow_run as S
socket.socket = lambda *a, **k: (_ for _ in ()).throw(
    AssertionError("network"))

passed = failed = 0
def check(name, cond):
    global passed, failed
    if cond: passed += 1; print("PASS", name)
    else: failed += 1; print("FAIL", name)

def mk(n, ch="snap", kind="short", status="ready"):
    return {"channel": ch, "kind": kind, "script": f"script {n}",
            "visual": f"visual {n}", "audio": f"audio {n}",
            "photo_shas": [f"p{n:063d}"], "media_sha": f"m{n:063d}",
            "status": status, "quota_used": {"groq": 1}}

def perfect(i, iso):
    plan = {0: [mk(0), mk(1, "ramtech"), mk(2, "editing")],
            1: [mk(3), mk(4, "ramtech"), mk(5, "editing")],
            2: [mk(6), mk(7, "ramtech"), mk(8, "editing")],
            3: [mk(9), mk(10, "ramtech"), mk(11, "editing")],
            4: [mk(12), mk(13, "ramtech"), mk(14, "editing")],
            5: [mk(15), mk(16, "ramtech"), mk(17, "editing")],
            6: [mk(18), mk(19, "editing"), mk(20, "snap", "long_song")]}
    return plan[i]

def variant(day, **kw):
    def runner(i, iso):
        items = perfect(i, iso)
        if i == day:
            items[0] = dict(items[0], **kw)
        return items
    return runner

r = S.run_shadow(7, perfect, start_date="2026-12-17")
check("perfect PASS 20+1 posting 0 permission band",
      r["verdict"] == "PASS" and r["totals"]["short"] == 20
      and r["totals"]["long_song"] == 1 and r["posting_attempts"] == 0
      and r["publishing_permission"] is False)
check("6 din FAIL", S.run_shadow(6, perfect)["verdict"] == "FAIL")
check("bool din FAIL", S.run_shadow(True, perfect)["verdict"] == "FAIL")
check("repeat script canonical FAIL",
      S.run_shadow(7, variant(6, script="  SCRIPT   0 "),
                   start_date="2026-12-17")["verdict"] == "FAIL")
check("repeat photo sha FAIL",
      S.run_shadow(7, variant(6, photo_shas=[f"p{0:063d}"]),
                   start_date="2026-12-17")["verdict"] == "FAIL")
check("history raw repeat FAIL",
      S.run_shadow(7, perfect, history=[mk(0)],
                   start_date="2026-12-17")["verdict"] == "FAIL")
check("history internal dup PASS",
      S.run_shadow(7, perfect, history=[mk(99), mk(99)],
                   start_date="2026-12-17")["verdict"] == "PASS")
# history mein raw nahi, sirf sig — naya raw usi sig se pakda jaye
hist_sig = [{"channel": "snap",
             "script_sig": S._legacy_sig("script 0")}]
check("history sig-only repeat FAIL",
      S.run_shadow(7, perfect, history=hist_sig,
                   start_date="2026-12-17")["verdict"] == "FAIL")
check("posted FAIL",
      S.run_shadow(7, variant(0, status="posted"),
                   start_date="2026-12-17")["verdict"] == "FAIL")
check("uploaded FAIL",
      S.run_shadow(7, variant(0, status="uploaded"),
                   start_date="2026-12-17")["verdict"] == "FAIL")
check("khaali script FAIL",
      S.run_shadow(7, variant(0, script="  "),
                   start_date="2026-12-17")["verdict"] == "FAIL")
check("unknown/unhashable channel FAIL no crash",
      S.run_shadow(7, variant(0, channel=["snap"]),
                   start_date="2026-12-17")["verdict"] == "FAIL")
def malformed(i, iso):
    items = perfect(i, iso)
    if i == 0:
        items[0] = "bakwaas"
    return items
check("malformed FAIL no crash",
      S.run_shadow(7, malformed,
                   start_date="2026-12-17")["verdict"] == "FAIL")
def crash(i, iso):
    if i == 3:
        raise RuntimeError("boom")
    return perfect(i, iso)
rc = S.run_shadow(7, crash, start_date="2026-12-17")
check("runner crash FAIL baaki din chale",
      rc["verdict"] == "FAIL" and len(rc["days"]) == 7)
check("failed item PARTIAL",
      S.run_shadow(7, variant(0, status="failed"),
                   start_date="2026-12-17")["verdict"] == "PARTIAL")
check("blocked item PARTIAL",
      S.run_shadow(7, variant(0, status="blocked"),
                   start_date="2026-12-17")["verdict"] == "PARTIAL")
check("quota negative FAIL",
      S.run_shadow(7, variant(0, quota_used={"groq": -1}),
                   start_date="2026-12-17")["verdict"] == "FAIL")
check("quota bool FAIL",
      S.run_shadow(7, variant(0, quota_used={"groq": True}),
                   start_date="2026-12-17")["verdict"] == "FAIL")
r2 = S.run_shadow(7, perfect, env={"POSTING_ENABLED": "true"},
                  state={"postingFinalOk": True},
                  start_date="2026-12-17")
check("lock khula warning, PASS phir bhi, posting 0",
      r2["verdict"] == "PASS" and len(r2["warnings"]) == 7
      and r2["posting_attempts"] == 0)
r3 = S.run_shadow(7, perfect, env={"POSTING_ENABLED": "false"},
                  state={}, start_date="2026-12-10")
check("lock band warning nahi", r3["warnings"] == [])
check("report text verdict",
      "PASS" in S.shadow_report_text(r)
      and "NOT VERIFIED" in S.shadow_report_text(None))
check("quota jod", r["totals"]["quota"] == {"groq": 21})
check("galat start_date FAIL",
      S.run_shadow(7, perfect, start_date="bakwaas")["verdict"] == "FAIL")
check("history list nahi FAIL",
      S.run_shadow(7, perfect, history="bakwaas",
                   start_date="2026-12-17")["verdict"] == "FAIL")

# flag + caller wiring helpers
check("flag default OFF", S.shadow_enabled({}) is False
      and S.shadow_enabled({"SHADOW_RUN_ENABLED": "true"}) is False
      and S.shadow_enabled({"SHADOW_RUN_ENABLED": "1"}) is True
      and S.shadow_enabled("bakwaas") is False)
off = S.shadow_status({})
check("status OFF NOT_EXECUTED permission band",
      off["enabled"] is False and off["verdict"] == "NOT_EXECUTED"
      and off["publishing_permission"] is False)
on = S.shadow_status({"SHADOW_RUN_ENABLED": "1"},
                     [{"channel": "snap", "kind": "shayari",
                       "generation_status": "done"}])
check("status ON bhi NOT_EXECUTED (asal run nahi)",
      on["enabled"] is True and on["verdict"] == "NOT_EXECUTED"
      and on["today_items_mapped"] == 1)
job = S.map_job({"channel": "snap", "kind": "song_long_yt",
                 "generation_status": "WAITING_FOR_LYRICS",
                 "snap_plan": {"lines": ["line ek", "line do"]},
                 "song_outputs": {"long": {"sha256": "AB" * 32}}})
check("map_job long+waiting+lines+sha",
      job["kind"] == "long_song" and job["status"] == "waiting"
      and job["script"] == "line ek line do"
      and job["media_sha"] == "AB" * 32)
check("map_job uploaded barkarar (harness FAIL karega)",
      S.map_job({"channel": "snap", "kind": "reels",
                 "generation_status": "uploaded"})["status"] == "uploaded")
check("map_job malformed no crash",
      S.map_job("bakwaas")["channel"] is None)
state = {"noveltyLedger": [
    {"channel": "snap", "script_sig": f"s{i}", "seq": i}
    for i in range(70)] + [
    {"channel": "ramtech", "topic_sig": "t1", "seq": 1},
    {"channel": "unknown", "script_sig": "x", "seq": 1},
    "bakwaas"]}
hist = S.history_from_state(state)
check("history last-60 per channel, malformed bahar",
      len(hist) == 60 and hist[0]["script_sig"] == "s10"
      and hist[-1]["script_sig"] == "s69")
check("history malformed state khaali",
      S.history_from_state(None) == []
      and S.history_from_state({"noveltyLedger": "x"}) == [])

print(f"{passed}/{passed + failed} PASS")
sys.exit(1 if failed else 0)
