"""Cycle97 apply (16 Dec 2026): replies migrate String() laundering band.
Pehle channel=["ramtech"] array hi reh jata tha (CHANNELS[["ramtech"]]
truthy), channel="evil" chup-chaap "snap", platform="evil"/
["instagram"] chup-chaap "youtube", comment_id=["c1"] aur
dedup_key=["abc123"] asal ban kar replyLedger dedupe/approveReply
match launder karte the, status APPROVED/SENT ke saath
approved_at/sent_at=[timestamp] nakli approval/sent saboot bante the,
draft/text/author/kind/action/reply_error/created bhi String() se asal.
Mercury audit (6533 completion token): high severity,
READY-WITH-CONDITIONS — sentinel dedup_key ledger se match nahi karega
(fail-closed), SENT/APPROVED ko PENDING reset nahi (dobara bhejna zyada
khatarnak), sentinel channel par renderReplies/ansPending guard,
platform "both" reply ke liye invalid. Ab _cleanChannelField /
_cleanReplyPlatformField / _cleanFpStr (+ comment_id fallback sirf
primary absent par). Normal all-string reply byte-identical.
Chalao: python3 pipeline/tests/test_cycle97_reply_laundering_16dec.py"""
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
const reply=e=>migrate({posts:[],replies:[Object.assign(
 {id:'r1',comment_id:'c1',channel:'ramtech',platform:'instagram',
  author:'A',text:'hi',draft:'jawab',kind:'comment',action:'reply',
  needs_approval:true,dedup_key:'abc123',status:'PENDING',
  created:'2026-12-15'},e)]}).replies[0];
const good=reply({});
const malformed={
 chanArr:reply({channel:['ramtech']}), chanEvil:reply({channel:'evil'}),
 platEvil:reply({platform:'evil'}), platArr:reply({platform:['instagram']}),
 platBoth:reply({platform:'both'}),
 commentArr:reply({comment_id:['c1']}), dedupArr:reply({dedup_key:['abc123']}),
 approvedArr:reply({status:'APPROVED',approved_at:['2026-12-16T07:00:00Z']}),
 sentArr:reply({status:'SENT',sent_at:['2026-12-16T07:05:00Z']}),
 draftArr:reply({draft:['jawab']}), textNum:reply({text:123}),
 createdArr:reply({created:['2026-12-15']}),
};
const absent=reply({comment_id:'',channel:'',platform:'',dedup_key:null,
 approved_at:'',created:''});
const once=reply({channel:['ramtech'],dedup_key:['abc123'],
 status:'APPROVED',approved_at:['2026-12-16T07:00:00Z']});
const twice=migrate({posts:[],replies:[once]}).replies[0];
console.log(JSON.stringify({good,malformed,absent,twice}));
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
            "_cleanStatusField", "_cleanPlatformField",
            "_cleanReplyPlatformField", "_cleanScheduleDate",
            "_cleanScheduleTime", "_cleanShaField", "_cleanDestinations",
            "_cleanJobLines", "_cleanAIQueue", "_cleanUsage", "_cleanUpdatedAt", "_cleanPaused", "_cleanCounter", "_cleanNum", "_cleanPost", "safeMediaUrl"]] + [mig])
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
    chk(f"{label} normal reply barkarar",
        g["channel"] == "ramtech" and g["platform"] == "instagram"
        and g["comment_id"] == "c1" and g["dedup_key"] == "abc123"
        and g["draft"] == "jawab" and g["status"] == "PENDING"
        and g["created"] == "2026-12-15")
    chk(f"{label} channel array sentinel",
        m["chanArr"]["channel"] == "\ufeff\0malformed-channel")
    chk(f"{label} channel evil snap nahi",
        m["chanEvil"]["channel"] == "\ufeff\0malformed-channel")
    chk(f"{label} platform evil youtube nahi",
        m["platEvil"]["platform"] == "\ufeff\0malformed-platform")
    chk(f"{label} platform array sentinel",
        m["platArr"]["platform"] == "\ufeff\0malformed-platform")
    chk(f"{label} platform both reply ke liye invalid",
        m["platBoth"]["platform"] == "\ufeff\0malformed-platform")
    chk(f"{label} comment_id array sentinel (id fallback nahi)",
        m["commentArr"]["comment_id"] == SENT)
    chk(f"{label} dedup_key array sentinel (ledger match nahi)",
        m["dedupArr"]["dedup_key"] == SENT)
    chk(f"{label} approved_at array timestamp nahi",
        m["approvedArr"]["approved_at"] == SENT
        and m["approvedArr"]["status"] == "APPROVED")
    chk(f"{label} sent_at array timestamp nahi",
        m["sentArr"]["sent_at"] == SENT
        and m["sentArr"]["status"] == "SENT")
    chk(f"{label} draft array sentinel", m["draftArr"]["draft"] == SENT)
    chk(f"{label} text number sentinel", m["textNum"]["text"] == SENT)
    chk(f"{label} created array sentinel",
        m["createdArr"]["created"] == SENT)
    a = o["absent"]
    chk(f"{label} absent par purane default",
        a["comment_id"] == "r1" and a["channel"] == "snap"
        and a["platform"] == "youtube" and a["dedup_key"] == ""
        and a["approved_at"] == "" and a["created"] == "2026-12-16")
    chk(f"{label} dobara migrate par bhi fail-closed",
        o["twice"]["channel"] == "\ufeff\0malformed-channel"
        and o["twice"]["dedup_key"] == SENT
        and o["twice"]["approved_at"] == SENT)

chk("app.js == deploy/app.js",
    open(os.path.join(ROOT, "app.js"), "rb").read()
    == open(os.path.join(ROOT, "deploy", "app.js"), "rb").read())

print("ALL PASS" if not fails else f"FAILURES: {fails}")
raise SystemExit(1 if fails else 0)
