import datetime, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
D = datetime.date(2026, 12, 17)

def test_blank_date_block():
    import channel_manifest as cm
    for blank in ("", "   "):
        ok, why = cm.posting_allowed(today=D, env={
            "POSTING_ENABLED": "true", "POSTING_NOT_BEFORE": blank}, state={"postingFinalOk": True})
        assert not ok and "khaali" in why, why
    ok, _ = cm.posting_allowed(today=D, env={"POSTING_ENABLED": "true"}, state={"postingFinalOk": True})
    assert ok

def test_blank_schedule_date_block():
    import generation_jobs as gj
    st = {"posts": [{"id": "p1", "channel": "snap", "status": "APPROVED",
                     "scheduleDate": "", "destinations": ["youtube"],
                     "approval_fingerprint": "sha256-" + "a" * 64}],
          "generation_jobs": []}
    plans = gj.posting_plans(st, today=D)
    assert plans and plans[0]["status"] == "blocked" \
        and "scheduleDate khaali" in plans[0]["error"], plans

def test_ramtech_ledger_ek():
    import ramtech_p0 as rp
    st = {"noveltyLedger": [], "ramtechLedger": [
        {"job_id": "old", "topic_sig": rp._sig("Cafe")}]}
    assert not rp.ledger_check(st, topic="Cafe")["ok"]  # purana bhi pakda
    assert "ramtechLedger" not in st
    rp.ledger_record(st, topic="Clinic", job_id="j1")
    rp.ledger_record(st, topic="Clinic", job_id="j1")  # duplicate band
    assert len([e for e in st["noveltyLedger"]
                if e.get("job_id") == "j1"]) == 1
    assert "ramtechLedger" not in st

def test_waiting_resume_duplicate_band():
    import supabase_sync as ss
    st = {"posts": [], "generation_jobs": [
        {"id": "j1", "post_id": "p1", "generation_status": "WAITING_FOR_FREE_GPU"},
        {"id": "j2", "post_id": "p1", "generation_status": "queued"}]}
    assert ss.resume_waiting(st, "j1", env={"GROQ_API_KEY":"x"})["resumed"]
    assert not ss.resume_waiting(st, "j1", env={"GROQ_API_KEY":"x"})["resumed"]  # dobara = no-op
    q = ss.find_queued_jobs(st)
    assert len(q) == 1, q  # ek post, ek hi kaam

def test_final_ok_propagation():
    os.environ["POSTING_ENABLED"] = "true"
    os.environ.pop("POSTING_NOT_BEFORE", None)
    import posting
    st = {"postingFinalOk": True}
    # do taale AND (Audit B): app Final OK + POSTING_ENABLED dono
    assert posting.posting_gate(today=D, state=st)[0]
    assert not posting.posting_gate(today=datetime.date(2026, 12, 16),
                                    state=st)[0]
    # direct entry par bhi state pahuncha: dry-run note final-OK wala nahi
    r = posting.yt_upload("snap", "t", "d", [], today=D, state=st,
                          opener=lambda *a, **k: {"error": "stub"})
    assert "final OK nahi" not in str(r.get("note") or ""), r
    r2 = posting.ig_post_reel("snap", "https://x/v.mp4", "c", today=D,
                              state=st,
                              opener=lambda *a, **k: (_ for _ in ()).throw(
                                  AssertionError("network")))
    assert "final OK nahi" not in str(r2.get("note") or ""), r2

if __name__ == "__main__":
    for n, f in sorted(globals().items()):
        if n.startswith("test_"): f(); print("PASS", n)
