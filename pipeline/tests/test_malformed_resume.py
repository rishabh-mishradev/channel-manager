import os,sys
sys.path.insert(0,os.path.join(os.path.dirname(__file__),".."))
import generation_jobs as gj, novelty_registry as nr, supabase_sync as ss
def test_malformed_date_blocked():
    st={"posts":[{"id":"p1","channel":"snap","status":"APPROVED","scheduleDate":"2026-99-99","scheduleTime":"10:00","platform":"youtube"}],"noveltyLedger":[]}
    plans=gj.posting_plans(st)
    assert plans and plans[0]["status"]=="blocked",plans
def test_ramtech_double_ledger_band():
    st={"noveltyLedger":[]}
    assert nr.record(st,"ramtech",job_id="j1",script="demo x")["ok"]
    assert nr.record(st,"ramtech",job_id="j1",script="demo y").get("duplicate")
    assert len(st["noveltyLedger"])==1
def test_resume_free_check():
    st={"generation_jobs":[{"id":"j1","generation_kind":"song","generation_status":"WAITING_FOR_FREE_GPU"}]}
    r=ss.resume_waiting(st,"j1",env={})
    assert not r["resumed"] and st["generation_jobs"][0]["generation_status"]=="WAITING_FOR_FREE_GPU"
    r=ss.resume_waiting(st,"j1",env={"KAGGLE_KEY":"x"})
    assert r["resumed"]
if __name__=="__main__":
    test_malformed_date_blocked();test_ramtech_double_ledger_band();test_resume_free_check();print("3/3 PASS")
