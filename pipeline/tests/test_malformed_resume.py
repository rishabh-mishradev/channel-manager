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
    # A38: same id alag script blocked; wahi script duplicate.
    assert not nr.record(st,"ramtech",job_id="j1",script="demo y").get("ok")
    assert nr.record(st,"ramtech",job_id="j1",script="demo x").get("duplicate")
    assert len(st["noveltyLedger"])==1
def test_resume_free_check():
    st={"generation_jobs":[{"id":"j1","generation_kind":"song","generation_status":"WAITING_FOR_FREE_GPU"}]}
    r=ss.resume_waiting(st,"j1",env={})
    assert not r["resumed"] and st["generation_jobs"][0]["generation_status"]=="WAITING_FOR_FREE_GPU"
    # Song default + legacy auto route are Kaggle-only: HF_TOKEN alone
    # must not wake a job that cannot run on the selected provider.
    r=ss.resume_waiting(st,"j1",env={"HF_TOKEN":"hf-test-token"})
    assert not r["resumed"] and st["generation_jobs"][0]["generation_status"]=="WAITING_FOR_FREE_GPU"
    r=ss.resume_waiting(st,"j1",env={"ACE_ROUTE":"auto","HF_TOKEN":"hf-test-token"})
    assert not r["resumed"] and st["generation_jobs"][0]["generation_status"]=="WAITING_FOR_FREE_GPU"
    # Actual Kaggle credentials do wake the same waiting job.
    r=ss.resume_waiting(st,"j1",env={"KAGGLE_USERNAME":"testuser","KAGGLE_KEY":"testkey123"})
    assert r["resumed"] and st["generation_jobs"][0]["generation_status"]=="queued"
    assert not ss.resume_waiting(st,"j1",env={"KAGGLE_USERNAME":"testuser","KAGGLE_KEY":"testkey123"})["resumed"]
    # Explicit HF provider routes remain resumable when selected.
    hf={"generation_jobs":[{"id":"j2","generation_kind":"song_reel","generation_status":"WAITING_FOR_FREE_GPU"}]}
    r=ss.resume_waiting(hf,"j2",env={"ACE_ROUTE":"official","HF_TOKEN":"hf-test-token"})
    assert r["resumed"]
if __name__=="__main__":
    test_malformed_date_blocked();test_ramtech_double_ledger_band();test_resume_free_check();print("3/3 PASS")
