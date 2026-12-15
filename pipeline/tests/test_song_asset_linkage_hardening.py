import os,socket,sys,tempfile,hashlib
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),".."))
_orig_connect=socket.socket.connect
socket.socket.connect=lambda s,*a,**k:(_ for _ in ()).throw(AssertionError("network"))
from song_asset_linkage import register_song_package
from asset_registry import register as R
d=tempfile.mkdtemp(); n=0
def ck(name,c):
 global n;n+=1;print("PASS" if c else "FAIL",name);assert c,name
def asset(name,data):
 p=os.path.join(d,name);open(p,'wb').write(data)
 return {"path":p,"sha256":"sha256-"+hashlib.sha256(data).hexdigest(),"source":"own","rights":"own"}
a=[asset(f"f{i}",bytes([i])*3000) for i in range(5)]
def call(s=None,**kw):
 s={"assetRegistry":[]} if s is None else s
 b=dict(song_master_id="m1",job_id="j1",master_audio=a[0],long_video=a[1],teaser_video=a[2],visual_assets=[a[3],a[4]]);b.update(kw)
 return s,register_song_package(s,**b)
s,r=call();ck("happy",r["ok"] and len(s["assetRegistry"])==5)
s,r=call(s);ck("idempotent",r["ok"] and len(s["assetRegistry"])==5)
s2={"assetRegistry":list(s["assetRegistry"])};s2,r=call(s2,job_id="j2");ck("dusra job blocked",not r["ok"] and len(s2["assetRegistry"])==5)
dup=asset("dup",bytes([0])*3000);s,r=call(visual_assets=[dup]);ck("dup sha any role",not r["ok"] and not s["assetRegistry"])
al=dict(a[3]);al["path"]=d+"/./f3";s,r=call(visual_assets=[al,a[3]]);ck("path alias",not r["ok"])
os.link(a[3]["path"],d+"/hard");h=dict(a[3]);h["path"]=d+"/hard";s,r=call(visual_assets=[a[3],h]);ck("hardlink",not r["ok"])
bad=dict(a[0]);bad["path"]=123;ck("path int no crash",not call(master_audio=bad)[1]["ok"])
calls=[];s,r=call(_registry_check=lambda st,sha,job_id=None,channel=None:(calls.append(sha),{"ok":False,"wajah":"x"})[1])
ck("injected check used",len(calls)==5 and not r["ok"] and not s["assetRegistry"])
s,r=call();cnt=[0]
def late(st,sha,channel=None,job_id=None,**m):
 cnt[0]+=1
 return {"ok":False,"wajah":"late"} if cnt[0]==3 else R(st,sha,channel=channel,job_id=job_id,**m)
s,r=call(s,_registry_register=late);ck("retry rollback keeps pre-existing",not r["ok"] and len(s["assetRegistry"])==5)
cnt=[0]
def boom(st,sha,channel=None,job_id=None,**m):
 cnt[0]+=1;res=R(st,sha,channel=channel,job_id=job_id,**m)
 if cnt[0]==2:raise RuntimeError("boom")
 return res
s,r=call(_registry_register=boom);ck("append-then-raise rollback",not r["ok"] and not s["assetRegistry"])
s,r=call(_registry_register=lambda *x,**k:{"ok":True});ck("missing entry",not r["ok"] and not s["assetRegistry"])
b=dict(a[0]);b["source"]=["x"];ck("meta type",not call(master_audio=b)[1]["ok"])
b=dict(a[1]);b["thumbnail_sha"]="x"*5000;s,r=call(long_video=b);ck("thumbnail garbage capped",not r["ok"] and max(len(p) for p in r["problems"])<300)
ck("state list",not register_song_package([],song_master_id="m",job_id="j",master_audio=a[0],long_video=a[1],teaser_video=a[2],visual_assets=[a[3]])["ok"])
s={"assetRegistry":"junk"};s,r=call(s);ck("registry non-list no mutation",not r["ok"] and s=={"assetRegistry":"junk"})
ck("empty visuals blocked",not call(visual_assets=[])[1]["ok"])
ck("visual str blocked",not call(visual_assets="abc")[1]["ok"])
ck("bool/list ids",not call(song_master_id=True)[1]["ok"] and not call(channel=["snap"])[1]["ok"])
socket.socket.connect=_orig_connect
print(f"ALL {n}/{n} PASS")
