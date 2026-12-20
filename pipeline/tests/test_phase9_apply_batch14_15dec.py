"""Phase 9 apply batch14 — shadow harness, offline, network-zero.

Asal 7-din shadow run yahan NAHI chalta; injected nakli day_runner
se harness ki jaanch hai. PASS ka matlab harness sahi hai, system
7 din chala ye saboot NAHI.

Network block (socket.socket override) is TestCase ke setUp/tearDown
ke andar lagaya gaya hai, module import ke time nahi. Pehla version
module level par socket.socket badal deta tha, to discovery ke baaki
har test bhi fail ho jaata (19 Dec jad) aur harness ka module-level
sys.exit bhi unittest ke reporter ko galat ERROR bana deta tha.
"""
import os
import socket
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import shadow_run as S


def _run_body():
    """Har assertion ka body; (passed, failed, failures_name) return.

    Isko socket-block ke andar hi chalana hai. Har check (name, cond)
    evaluate hota hai; fail ke naam failures me rehte hain.
    """
    passed = failed = 0
    failures = []

    def check(name, cond):
        nonlocal passed, failed
        if cond:
            passed += 1
        else:
            failed += 1
            failures.append(name)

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
                6: [mk(19, "snap", "long_song")]}
        return plan[i]

    def variant(day, **kw):
        def runner(i, iso):
            items = perfect(i, iso)
            if i == day:
                items[0] = dict(items[0], **kw)
            return items
        return runner

    def malformed(i, iso):
        items = perfect(i, iso)
        if i == 0:
            items[0] = "bakwaas"
        return items

    def crash(i, iso):
        if i == 3:
            raise RuntimeError("boom")
        return perfect(i, iso)

    r = S.run_shadow(7, perfect, start_date="2026-12-17")
    check("perfect PASS 18+1 posting 0 permission band",
          r["verdict"] == "PASS" and r["totals"]["short"] == 18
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
    check("malformed FAIL no crash",
          S.run_shadow(7, malformed,
                       start_date="2026-12-17")["verdict"] == "FAIL")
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
    check("quota jod", r["totals"]["quota"] == {"groq": 19})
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
    check("map_job uploaded barkarar",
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

    return passed, failed, failures


class Phase9ShadowHarnessTest(unittest.TestCase):
    """Shadow harness ko unittest ke andar: socket block setUp/tearDown
    me, teardown me restore — poore process ke baaki tests ka saboot
    na toote. Har check failures me collect hota hai; ek hi assertion
    me fail ke naam print hote hain.

    Iska maqsad: asli shadow logic ka jaanch rakhna, plus discovery
    ke baaki kisi test ko galat network-block na dena aur module-level
    sys.exit na ho.
    """

    def setUp(self):
        self._orig_socket = socket.socket
        socket.socket = lambda *a, **k: (_ for _ in ()).throw(
            AssertionError("network"))

    def tearDown(self):
        socket.socket = self._orig_socket

    def test_phase9_shadow_harness(self):
        passed, failed, failures = _run_body()
        self.assertEqual(
            [], failures,
            f"{failed}/{passed + failed} FAIL:\n" + "\n".join(failures))


if __name__ == "__main__":
    p, f, names = _run_body()
    print(f"{p}/{p + f} PASS")
    if names:
        print("FAIL:", *names, sep="\n  ")
    sys.exit(1 if f else 0)