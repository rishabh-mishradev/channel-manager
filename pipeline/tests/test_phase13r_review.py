import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import channel_manifest as cm, novelty_registry as nr
ROOT=os.path.join(os.path.dirname(__file__),"..","..")
def read(p): return open(os.path.join(ROOT,p),encoding="utf-8").read()
def test_ci_font_js_always():
    y=read(".github/workflows/tests.yml")
    assert "fonts-noto-core" in y and "fonts-noto-devanagari" not in y
    assert "if: always()" in y
def test_no_both_19_defaults():
    for p in ("app.js","deploy/app.js","pipeline/supabase_sync.py","pipeline/nightly_run.py"):
        s=read(p); assert 'platform:"both"' not in s and '"platform": "both"' not in s, p
        assert "19:00" not in s, p
    assert not cm.destinations({"channel":"snap","platform":"both"})["ok"]
def test_novelty_registry_module():
    st={"noveltyLedger":[]}
    assert nr.record(st,"snap",script="a")["ok"]
    assert not nr.gate(st,"snap",script="a")["ok"]
    assert nr.gate(st,"editing",script="a")["ok"]
    assert not cm.novelty_gate(st,"snap",script="a")["ok"]
def test_approval_expand():
    post={"title":"t","channel":"snap","destinations":["youtube"],"rights":"green","asset_id":"a1"}
    post["approval_fingerprint"]=cm.approval_sha(post,b"media")
    assert cm.approval_valid(post,b"media")["ok"]
    for k,v in (("rights","red"),("asset_id","a2"),("destinations",["instagram"]),("thumbnail_url","x")):
        q=dict(post); q[k]=v
        assert not cm.approval_valid(q,b"media")["ok"], k
    assert "_recheck" in read("pipeline/generation_jobs.py")
def test_waiting_uppercase():
    assert cm.quota_route("song",{})["status"]=="WAITING_FOR_FREE_GPU"
    assert cm.quota_route("image",{})["status"]=="WAITING_FOR_FREE_QUOTA"
    assert "WAITING_FOR_FREE_GPU" in read("schema.sql")
    import supabase_sync
    assert supabase_sync.lifecycle_of("WAITING_FOR_FREE_GPU")=="WAITING_FOR_FREE_GPU"
if __name__=="__main__":
    for n,f in sorted(globals().items()):
        if n.startswith("test_"): f(); print("PASS",n)
