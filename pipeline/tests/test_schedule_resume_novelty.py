import datetime, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))

def _st(time="19:00", date="2026-12-17"):
    return {"posts": [{"id": "p1", "channel": "snap", "status": "APPROVED",
                       "scheduleDate": date, "scheduleTime": time,
                       "destinations": ["youtube"],
                       "approval_fingerprint": "sha256-" + "a" * 64}],
            "generation_jobs": []}

def test_schedule_time_enforce():
    import generation_jobs as gj
    now = datetime.datetime(2026, 12, 17, 18, 0, tzinfo=IST)
    plans = gj.posting_plans(_st(), today=now)  # 19:00 abhi nahi aaya
    assert plans[0]["status"] == "scheduled" and "samay nahi aaya" in plans[0]["error"], plans
    now2 = datetime.datetime(2026, 12, 17, 19, 30, tzinfo=IST)
    plans = gj.posting_plans(_st(), today=now2)
    assert plans[0]["status"] != "scheduled", plans  # due — aage badha (dry-run/blocked media)
    for bad in ("", "  ", "25:99", "shaam"):
        plans = gj.posting_plans(_st(time=bad), today=now2)
        assert plans[0]["status"] == "blocked" and "scheduleTime" in plans[0]["error"] or "schedule galat" in plans[0]["error"], (bad, plans)

def test_novelty_candidate_poora():
    import novelty_registry as nr
    st = {"noveltyLedger": []}
    assert nr.record(st, "snap", job_id="j1", script="Ek Kahani!",
                     visual="baarish wali gali", audio="piano dheema",
                     hook="Tum aaye nahi")["ok"]
    e = st["noveltyLedger"][0]
    assert all(k in e for k in ("script_sig", "visual_sig", "audio_sig", "hook_sig")), e
    # case/punctuation badal kar bhi repeat pakda
    assert not nr.gate(st, "snap", script="ek kahani")["ok"]
    assert not nr.gate(st, "snap", visual="Baarish  wali gali.")["ok"]
    assert not nr.gate(st, "snap", audio="PIANO DHEEMA")["ok"]
    assert nr.gate(st, "snap", script="dusri kahani", visual="dhoop",
                   audio="guitar", hook="naya hook")["ok"]
    assert not nr.gate(st, "snap", script="!!!")["ok"]  # khaali jaanch blocked

if __name__ == "__main__":
    test_schedule_time_enforce(); test_novelty_candidate_poora()
    print("2/2 schedule+novelty pass")
