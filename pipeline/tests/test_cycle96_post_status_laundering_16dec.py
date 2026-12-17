"""Cycle96 apply (16 Dec 2026): post-level status/timestamp String()
laundering band. Pehle generation_status=["ready"] /
generation_lifecycle=["ready"] _cleanPost mein asal "ready" ban jate
the — genLifecycle Ready + mediaShaHex lifecycleOk (assetRegistry SHA
fallback) nakli ready par mil sakta tha; approval_status=["approved"],
posting_status, approved_at=[timestamp] nakli approval/posting saboot
ban jate the; source_type=["human_upload"] isHumanPost launder karta
tha. Mercury audit (3915 completion token): high severity, verdict
READY-WITH-CONDITIONS — media_urls hai hi nahi, assetRegistry _objs se
aata hai String() nahi, sentinel pehle se backend sync mein ja raha
hai; source_type gate-relevant nikla isliye shaamil. Ab _cleanFpStr:
absent/null/"" par "", asal string as-is, malformed par sentinel.
Normal all-string post byte-identical.
Chalao: python3 pipeline/tests/test_cycle96_post_status_laundering_16dec.py"""
import json
import os
import subprocess
import tempfile

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
fails = []


def chk(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


def grab(src, name):
    i = src.index(f"function {name}(")
    j = src.index("\nfunction ", i + 1)
    return src[i:j]


def grab_const(src, name):
    i = src.index(f"const {name}")
    j = src.index("\n", i)
    return src[i:j]


HEAD = r"""
const CHANNELS={snap:{},ramtech:{},editing:{}};
const STAGES=["IDEA","SCRIPT","MAKING","READY","APPROVED","POSTED","ANALYSED","IMPROVE"];
const uid=()=>"x1"; const today=()=>"2026-12-16"; const seed=()=>({posts:[]});
let db={assetRegistry:[],generation_jobs:[]};
"""

CASES = r"""
const post=e=>migrate({posts:[Object.assign(
 {id:'p1',channel:'ramtech',title:'Hello',status:'READY',
  generation_status:'ready',generation_lifecycle:'ready',
  song_wait_status:'',approval_status:'approved',
  posting_status:'pending_backend',approved_at:'2026-12-16T07:00:00Z',
  requested_at:'2026-12-16T06:00:00Z',started_at:'2026-12-16T06:01:00Z',
  finished_at:'2026-12-16T06:02:00Z',generated_at:'2026-12-16T06:02:00Z',
  media_expires_at:'2026-12-20T00:00:00Z',generation_error:'',
  generation_artifact:'art1',source_type:'human_upload',
  media_url:'https://x.example/v.mp4'},e)]}).posts[0];
const good=post({});
const malformed={
 genStatusArr:post({generation_status:['ready']}),
 lifecycleArr:post({generation_lifecycle:['ready']}),
 songWaitArr:post({song_wait_status:['waiting_for_free_gpu']}),
 approvalArr:post({approval_status:['approved']}),
 postingArr:post({posting_status:['pending_backend']}),
 approvedAtArr:post({approved_at:['2026-12-16T07:00:00Z']}),
 requestedNum:post({requested_at:123}),
 sourceTypeArr:post({source_type:['human_upload']}),
 artifactArr:post({generation_artifact:['art1']}),
 expiresObj:post({media_expires_at:{x:1}}),
};
const absent=post({generation_status:'',generation_lifecycle:null,
 approval_status:undefined,approved_at:'',source_type:''});
const once=post({generation_status:['ready'],approval_status:['approved']});
const twice=migrate({posts:[once]}).posts[0];
console.log(JSON.stringify({good,malformed,absent,twice,
 goodLifecycle:genLifecycle(good,good),
 malformedLifecycle:(()=>{const q=post({generation_status:['ready'],
   generation_lifecycle:['ready']});return genLifecycle(q,q);})()}));
"""


def run_js(app_path):
    src = open(app_path, encoding="utf-8").read()
    mig = grab(src, "migrate")
    mig = mig[:mig.index("\nlet db;")]
    extract = HEAD + "\n".join(
        [grab_const(src, n) for n in
         ["isCleanId", "cleanId", "cleanBucket", "cleanObjectPath",
          "truthyUsed", "_objs"]] +
        [grab(src, n) for n in [
            "cleanApprovalRecords", "_cleanFpStr", "_cleanMediaUrlField",
            "_cleanChannelField", "_cleanRightsField", "_cleanFormatField",
            "_cleanStatusField", "_cleanPlatformField", "_cleanScheduleDate",
            "_cleanScheduleTime", "_cleanShaField", "_cleanDestinations",
            "_cleanJobLines", "_cleanAIQueue", "_cleanUsage", "_cleanUpdatedAt", "_cleanPaused", "_cleanCounter", "_cleanNum", "_cleanPost", "safeMediaUrl",
            "genLifecycle"]] + [mig])
    with tempfile.TemporaryDirectory() as td:
        ef = os.path.join(td, "extract.js")
        cf = os.path.join(td, "cases.js")
        open(ef, "w", encoding="utf-8").write(extract)
        open(cf, "w", encoding="utf-8").write(
            "const fs=require('fs');eval(fs.readFileSync(process.argv[2],'utf8'));\n"
            + CASES)
        r = subprocess.run(["node", cf, ef], capture_output=True,
                           text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


SENT = "\ufeff\0malformed-field"
for label, path in [("app.js", os.path.join(ROOT, "app.js")),
                    ("deploy/app.js", os.path.join(ROOT, "deploy", "app.js"))]:
    o = run_js(path)
    g, m = o["good"], o["malformed"]
    chk(f"{label} normal post barkarar",
        g["generation_status"] == "ready"
        and g["generation_lifecycle"] == "ready"
        and g["approval_status"] == "approved"
        and g["posting_status"] == "pending_backend"
        and g["approved_at"] == "2026-12-16T07:00:00Z"
        and g["source_type"] == "human_upload"
        and g["generation_artifact"] == "art1")
    chk(f"{label} generation_status array ready nahi",
        m["genStatusArr"]["generation_status"] == SENT)
    chk(f"{label} generation_lifecycle array ready nahi",
        m["lifecycleArr"]["generation_lifecycle"] == SENT)
    chk(f"{label} song_wait_status array sentinel",
        m["songWaitArr"]["song_wait_status"] == SENT)
    chk(f"{label} approval_status array approved nahi",
        m["approvalArr"]["approval_status"] == SENT)
    chk(f"{label} posting_status array sentinel",
        m["postingArr"]["posting_status"] == SENT)
    chk(f"{label} approved_at array timestamp nahi",
        m["approvedAtArr"]["approved_at"] == SENT)
    chk(f"{label} requested_at number sentinel",
        m["requestedNum"]["requested_at"] == SENT)
    chk(f"{label} source_type array human_upload nahi",
        m["sourceTypeArr"]["source_type"] == SENT)
    chk(f"{label} generation_artifact array sentinel",
        m["artifactArr"]["generation_artifact"] == SENT)
    chk(f"{label} media_expires_at object sentinel",
        m["expiresObj"]["media_expires_at"] == SENT)
    a = o["absent"]
    chk(f"{label} absent/null/khaali par khaali barkarar",
        a["generation_status"] == "" and a["generation_lifecycle"] == ""
        and a["approval_status"] == "" and a["approved_at"] == ""
        and a["source_type"] == "")
    chk(f"{label} dobara migrate par bhi fail-closed",
        o["twice"]["generation_status"] == SENT
        and o["twice"]["approval_status"] == SENT)
    chk(f"{label} asal ready par genLifecycle Ready",
        o["goodLifecycle"] == "Ready")
    chk(f"{label} malformed ready par genLifecycle Ready nahi",
        o["malformedLifecycle"] != "Ready")

chk("app.js == deploy/app.js",
    open(os.path.join(ROOT, "app.js"), "rb").read()
    == open(os.path.join(ROOT, "deploy", "app.js"), "rb").read())

print("ALL PASS" if not fails else f"FAILURES: {fails}")
raise SystemExit(1 if fails else 0)
