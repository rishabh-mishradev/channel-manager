"""Cycle58: ig_post_photo + post_approved_item — gate band dry-run,
network zero; fake opener par gate-open raasta. Asal post kuch nahi."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import posting as P
fails=[]
def chk(n,c,x=""):
    print(("PASS " if c else "FAIL ")+n+(f" {x}" if x and not c else ""))
    if not c: fails.append(n)
calls=[]
def fake(url, data=None):
    calls.append((url, dict(data or {})))
    if url.endswith("/media"): return {"id":"cont1"}
    if "status_code" in url or data is None: return {"status_code":"FINISHED"}
    if url.endswith("/media_publish"): return {"id":"media1"}
    return {"status_code":"FINISHED"}
# gate band (default env): dry_run, opener zero
r=P.ig_post_photo("ramtech","https://example.com/a.jpg","College kahani",opener=fake)
chk("gate band dry_run", r.get("dry_run") is True, r)
chk("container image_url+caption, REELS nahi", r.get("container_payload")=={"image_url":"https://example.com/a.jpg","caption":"College kahani"}, r)
chk("opener zero call", calls==[], calls)
# dispatcher photo_post gate band (Run #79: per-post approval bhi lazmi)
unapproved=P.post_approved_item({"kind":"photo_post","channel":"snap","media_url":"https://example.com/b.jpg","title":"Sirf title"},opener=fake)
chk("dispatcher bina approval reject", "not_approved" in unapproved.get("error",""), unapproved)
r=P.post_approved_item({"kind":"photo_post","channel":"snap","media_url":"https://example.com/b.jpg","title":"Sirf title","approved":True},opener=fake)
chk("dispatcher photo dry_run caption=title fallback", r.get("dry_run") is True and r["container_payload"]["caption"]=="Sirf title", r)
chk("dispatcher opener zero", calls==[], calls)
# malformed / not routed / unknown
chk("malformed None", "error" in P.post_approved_item(None))
# C32: reel ab dispatcher se routed hai; bina approval/channel blocked
chk("reel routed approval jaanch", "not_approved" in P.post_approved_item({"kind":"reel"}).get("error",""))
chk("unknown kind", "unknown_kind" in P.post_approved_item({"kind":"xyz"}).get("error",""))
chk("http media_url roka", "error" in P.post_approved_item({"kind":"photo_post","channel":"snap","media_url":"http://x/a.jpg"}))
chk("bad url type", "error" in P.ig_post_photo("snap","","cap",opener=fake))
# gate open fake: monkeypatch gate+url+token
orig_gate, orig_url = P.posting_gate, P._ig_validate_url
P.posting_gate=lambda today=None,state=None,env=None:(True,"ok")
P._ig_validate_url=lambda u:{"ok":True,"problems":[]}
os.environ["IG_TOKEN_RAMTECH"]="fake-token-test"
try:
    # C31: gate khula + APPROVED item tabhi asal publish
    r=P.ig_post_photo("ramtech","https://example.com/a.jpg","cap",opener=fake,sleep=lambda s:None,poll_interval=1,item={"approved":True})
    chk("gate open fake publish", r.get("dry_run") is False and r.get("media_id")=="media1", r)
    chk("token output mein nahi", "fake-token-test" not in str(r), r)
finally:
    P.posting_gate, P._ig_validate_url = orig_gate, orig_url
    del os.environ["IG_TOKEN_RAMTECH"]
print("FAILURES", fails) if fails else print("ALL PASS")
sys.exit(1 if fails else 0)
