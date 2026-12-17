"""Cycle99 apply (16 Dec 2026): aiQueue String() laundering band.
Pehle question=["sawal"], answer=["nakli jawab"], provider=["Groq"]/{} 
migrate + sanitizeAIQueue dono jagah asal answered entry ban jate the;
nakli "answered" loadAIQueue merge mein asal pending sawal daba deta
tha, nightly jawab deta hi nahi. aiAnswersStatus=["ready"] aur
nightlyPackBuilt=[timestamp] bhi asal ban jate the.
Mercury audit (2969 completion token): high severity,
READY-WITH-CONDITIONS — malformed question drop (sentinel nightly ko
pending ban kar na jaye), answered sirf asal answer ke saath warna
pending, provider malformed omit, when malformed par "" (sentinel
upstream nahi), drop/demote par console.warn.
Normal entry byte-identical, absent par purane default.
Chalao: python3 pipeline/tests/test_cycle99_aiqueue_laundering_16dec.py"""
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
const good={id:'q1',question:'asal sawal',status:'answered',
 when:'2026-12-16',answer:'asal jawab',provider:'Groq'};
const m=migrate({posts:[],nightlyPackBuilt:['2026-12-16T01:00'],
 aiAnswersStatus:['ready'],aiQueue:[good,
  {id:'q2',question:['sawal'],status:'answered',answer:['nakli']},
  {id:'q3',question:'dusra',status:'answered',when:['2026-12-16'],
   answer:['nakli jawab'],provider:['Groq']},
  {id:'q4',question:'teesra',status:'answered',when:'2026-12-16',
   answer:123,provider:{}},
  {id:'q5',question:'chautha',status:'pending',answer:'bina status jawab'},
  {id:'q6',question:123,status:'pending'},
  {id:'q7',question:'  ',status:'pending'}]});
const absent=migrate({posts:[],aiQueue:[{id:'q8',question:'panchwa'}]});
const direct=_cleanAIQueue([good,{id:'q9',question:['x'],status:'pending'}]);
const once=m.aiQueue, twice=migrate({posts:[],aiQueue:once}).aiQueue;
console.log(JSON.stringify({q:m.aiQueue,absent:absent.aiQueue,direct,
 status:m.aiAnswersStatus,pack:m.nightlyPackBuilt,once,twice}));
"""


def run_js(app_path):
    src = open(app_path, encoding="utf-8").read()
    mig = grab(src, "migrate")
    mig = mig[:mig.index("\nlet db;")]
    used_block = src[src.index("const _cleanUsedField"):
                     src.index("/* B9:")]
    extract = HEAD + "\n".join(
        [grab_const(src, n) for n in
         ["isCleanId", "cleanId", "cleanBucket", "cleanObjectPath",
          "truthyUsed", "_objs"]] + [used_block] +
        [grab(src, n) for n in [
            "cleanApprovalRecords", "_cleanFpStr", "_cleanMediaUrlField",
            "_cleanChannelField", "_cleanRightsField", "_cleanFormatField",
            "_cleanStatusField", "_cleanPlatformField",
            "_cleanReplyPlatformField", "_cleanScheduleDate",
            "_cleanScheduleTime", "_cleanShaField", "_cleanDestinations",
            "_cleanJobLines", "_cleanAIQueue", "_cleanUsage", "_cleanUpdatedAt", "_cleanPaused", "_cleanCounter", "_cleanNum", "_cleanPost",
            "safeMediaUrl"]] + [mig])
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
    q = {e["id"]: e for e in o["q"]}
    chk(f"{label} normal answered entry byte-identical",
        q["q1"] == {"id": "q1", "question": "asal sawal",
                    "status": "answered", "when": "2026-12-16",
                    "answer": "asal jawab", "provider": "Groq"})
    chk(f"{label} malformed question drop (q2/q6/q7 nahi)",
        "q2" not in q and "q6" not in q and "q7" not in q)
    chk(f"{label} array answer/provider/when: pending, field omit, when khaali",
        q["q3"]["status"] == "pending" and "answer" not in q["q3"]
        and "provider" not in q["q3"] and q["q3"]["when"] == "")
    chk(f"{label} number answer/object provider: pending, omit",
        q["q4"]["status"] == "pending" and "answer" not in q["q4"]
        and "provider" not in q["q4"] and q["q4"]["when"] == "2026-12-16")
    chk(f"{label} pending asal answer barkarar",
        q["q5"]["status"] == "pending"
        and q["q5"]["answer"] == "bina status jawab")
    chk(f"{label} absent par purane default",
        o["absent"] == [{"id": "q8", "question": "panchwa",
                         "status": "pending", "when": ""}])
    chk(f"{label} _cleanAIQueue seedha bhi wahi niyam",
        len(o["direct"]) == 1 and o["direct"][0]["id"] == "q1")
    chk(f"{label} aiAnswersStatus/nightlyPackBuilt array sentinel",
        o["status"] == SENT and o["pack"] == SENT)
    chk(f"{label} dobara migrate par bhi wahi (idempotent)",
        o["once"] == o["twice"])

chk("app.js == deploy/app.js",
    open(os.path.join(ROOT, "app.js"), "rb").read()
    == open(os.path.join(ROOT, "deploy", "app.js"), "rb").read())
chk("sanitizeAIQueue shared cleaner ko delegate karta hai",
    "function sanitizeAIQueue(q){ return _cleanAIQueue(q); }"
    in open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())

print("ALL PASS" if not fails else f"FAILURES: {fails}")
raise SystemExit(1 if fails else 0)
