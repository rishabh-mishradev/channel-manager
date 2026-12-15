import os, sys, socket, tempfile, json, hashlib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ["IG_TOKEN_RAMTECH"]="fake-test-token"
import posting, comment_dm_engine as dm, guardrails, ramtech_p0 as rp, generation_jobs as gj
# test-only gate open mock; asal locks untouched
posting._pending_block=lambda *a,**k: None
posting.posting_gate=lambda *a,**k: (True,"test")
ok=fail=0
def chk(name, cond):
    global ok,fail
    print(("PASS" if cond else "FAIL"),name); ok+=bool(cond); fail+=not cond
def reply(): return {"id":"r1","comment_id":"c1","channel":"ramtech","platform":"instagram","action":"public_reply","draft":"hi","status":"APPROVED","dedup_key":hashlib.sha256(b"ramtech:c1").hexdigest()[:16]}
# timeout -> outcome_unknown, retry blocked, persist attempting first
st={"replies":[],"replyLedger":[]}; seen=[]
r=dm.send_reply(reply(),state=st,opener=lambda *a,**k:(_ for _ in ()).throw(socket.timeout("t")),persist=lambda s:seen.append(s["replyLedger"][0]["status"]))
chk("timeout outcome_unknown",r["status"]=="outcome_unknown" and seen==["attempting","outcome_unknown"])
r2=dm.send_reply(reply(),state=st,opener=lambda *a,**k:{"id":"x"})
chk("retry blocked already-outcome_unknown",r2["status"]=="already-outcome_unknown")
# 4xx failed retryable, 5xx unknown
class E(Exception):
    def __init__(s,c): s.code=c
st={"replyLedger":[]}; r=dm.send_reply(reply(),state=st,opener=lambda *a,**k:(_ for _ in ()).throw(E(400)))
chk("4xx failed",r["status"]=="failed")
st={"replyLedger":[]}; r=dm.send_reply(reply(),state=st,opener=lambda *a,**k:(_ for _ in ()).throw(E(503)))
chk("5xx outcome_unknown",r["status"]=="outcome_unknown")
# persist fail -> no network
called=[]; st={"replyLedger":[]}
r=dm.send_reply(reply(),state=st,opener=lambda *a,**k:called.append(1) or {"id":"x"},persist=lambda s:(_ for _ in ()).throw(RuntimeError("db")))
chk("persist fail no send",r["status"]=="failed" and not called)
# sent persist order
seen=[]; st={"replyLedger":[]}
r=dm.send_reply(reply(),state=st,opener=lambda *a,**k:{"id":"ig1"},persist=lambda s:seen.append(s["replyLedger"][0]["status"]))
chk("sent persist attempting->sent",r["status"]=="sent" and seen==["attempting","sent"])
# guardrails corrupt fail-closed + quarantine
d=tempfile.mkdtemp(); p=os.path.join(d,"l.json"); open(p,"w").write("{bad")
led=guardrails.PublishLedger(p)
chk("corrupt flag+can_publish false",led.corrupt and not led.can_publish("ramtech","instagram",approved=True)["ok"])
try: led.record_publish("ramtech","instagram"); chk("corrupt record raises",False)
except RuntimeError: chk("corrupt record raises",True)
chk("quarantine bak",any(".corrupt." in x for x in os.listdir(d)))
# valid roundtrip + no tmp
p2=os.path.join(d,"l2.json"); led=guardrails.PublishLedger(p2)
chk("record 1",led.record_publish("snap","youtube")==1)
chk("reload count 1",guardrails.PublishLedger(p2).count_today("snap","youtube")==1)
chk("no tmp leftover",not [x for x in os.listdir(d) if x.endswith(".tmp")])
# rollback on save fail
led=guardrails.PublishLedger(p2); orig=led._save; led._save=lambda:(_ for _ in ()).throw(OSError("disk"))
try: led.record_publish("snap","youtube")
except OSError: pass
chk("rollback memory",led.count_today("snap","youtube")==1)
# ramtech privacy flag bypass band
chk("privacy_masked flag bypass band",not rp.gate({"channel":"ramtech","script":"call 9876543210","privacy_masked":True,"real_demo":True})["ok"])
_fd,_shot=__import__("tempfile").mkstemp(suffix=".png")
with os.fdopen(_fd,"wb") as _f: _f.write(b"\x89PNG\r\n\x1a\n"+b"\x00"*20)
chk("masked text pass",rp.gate({"channel":" RamTech ","script":"call •••masked•••","real_demo":True,"screenshot":_shot})["ok"])
chk("hook_line scanned",not rp.gate({"channel":"ramtech","hook_line":"mail a@b.com","real_demo":True})["ok"])
chk("lines list scanned",not rp.gate({"channel":"ramtech","lines":["ok","phone 9876543210"],"real_demo":True})["ok"])
# song lines no cap
lines=[f"line{i}" for i in range(50)]
chk("_lines limit None 50",gj._lines({"lines":lines},limit=None)==lines)
import inspect
src=inspect.getsource(gj._run_song)+inspect.getsource(gj._run_reel)
chk("no limit=6/40 in song paths","limit=6" not in src and "limit=40" not in src)
print(f"TOTAL {ok} pass {fail} fail"); sys.exit(1 if fail else 0)
