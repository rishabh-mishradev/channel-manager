"""Cycle98 apply (16 Dec 2026): trends+shayari migrate String() laundering band.
Pehle trend channel=["ramtech"] array hi reh jata tha, channel="evil"
chup-chaap "snap" (galat channel par rights-green pipeline idea),
topic/source/created array asal ban jate the, score=["9"]/true +v se
9/1; shayari dev/hing/mood/date array asal text, used=["true"]/{}/"used"
unused ban kar anti-repeat tootta tha (istemaal-shuda shayari dobara).
Mercury audit (3223 completion token): high severity,
READY-WITH-CONDITIONS — malformed text par bhi used=true, score strict
number/numeric-string, health-check loop _cleanUsedField se, sentinel
channel trend render/stats filter se bahar + health mein dikhe.
Normal trend/shayari byte-identical, absent par purane default.
Chalao: python3 pipeline/tests/test_cycle98_trend_shayari_laundering_16dec.py"""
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
const trend=e=>migrate({posts:[],trends:[Object.assign(
 {id:'t1',channel:'ramtech',topic:'Viral hook',source:'YT',score:8,
  created:'2026-12-15'},e)]}).trends[0];
const shay=e=>migrate({posts:[],shayari:[Object.assign(
 {id:'s1',dev:'asal shayari',hing:'hing',mood:'sad',used:false,
  date:'2026-12-15'},e)]}).shayari[0];
const goodT=trend({}), goodS=shay({});
const malformed={
 chanArr:trend({channel:['ramtech']}), chanEvil:trend({channel:'evil'}),
 topicArr:trend({topic:['Viral hook']}), sourceArr:trend({source:['YT']}),
 createdArr:trend({created:['2026-12-15']}),
 scoreArr:trend({score:['9']}), scoreBool:trend({score:true}),
 scoreStr:trend({score:'9'}), scoreClamp:trend({score:99}),
 devArr:shay({dev:['asal shayari']}), moodNum:shay({mood:123}),
 dateArr:shay({date:['2026-12-15']}),
 usedArr:shay({used:['true']}), usedObj:shay({used:{used:true}}),
 usedWord:shay({used:'used'}),
};
const absentT=trend({channel:'',topic:null,source:'',score:null,created:''});
const absentS=shay({dev:'',hing:null,mood:'',used:null,date:''});
const legacyUsed=[true,1,'true',' YES ',false,0,'false','0','no','']
 .map(v=>shay({used:v}).used);
const onceT=trend({channel:['ramtech'],topic:['Viral hook']});
const twiceT=migrate({posts:[],trends:[onceT]}).trends[0];
const onceS=shay({dev:['asal shayari'],used:['true']});
const twiceS=migrate({posts:[],shayari:[onceS]}).shayari[0];
console.log(JSON.stringify({goodT,goodS,malformed,absentT,absentS,
 legacyUsed,twiceT,twiceS}));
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
    g, gs, m = o["goodT"], o["goodS"], o["malformed"]
    chk(f"{label} normal trend barkarar",
        g["channel"] == "ramtech" and g["topic"] == "Viral hook"
        and g["score"] == 8 and g["created"] == "2026-12-15")
    chk(f"{label} normal shayari barkarar",
        gs["dev"] == "asal shayari" and gs["used"] is False
        and gs["date"] == "2026-12-15")
    chk(f"{label} trend channel array sentinel",
        m["chanArr"]["channel"] == "\ufeff\0malformed-channel")
    chk(f"{label} trend channel evil snap nahi",
        m["chanEvil"]["channel"] == "\ufeff\0malformed-channel")
    chk(f"{label} topic/source/created array sentinel",
        m["topicArr"]["topic"] == SENT and m["sourceArr"]["source"] == SENT
        and m["createdArr"]["created"] == SENT)
    chk(f"{label} score array/bool default 5, numeric string 9, clamp 10",
        m["scoreArr"]["score"] == 5 and m["scoreBool"]["score"] == 5
        and m["scoreStr"]["score"] == 9 and m["scoreClamp"]["score"] == 10)
    chk(f"{label} shayari dev/mood/date malformed sentinel + used true",
        m["devArr"]["dev"] == SENT and m["devArr"]["used"] is True
        and m["moodNum"]["mood"] == SENT and m["moodNum"]["used"] is True
        and m["dateArr"]["date"] == SENT)
    chk(f"{label} used array/object/unknown shabd par used=true (anti-repeat)",
        m["usedArr"]["used"] is True and m["usedObj"]["used"] is True
        and m["usedWord"]["used"] is True)
    chk(f"{label} legacy used pehchan barkarar",
        o["legacyUsed"] == [True, True, True, True,
                            False, False, False, False, False, False])
    a, as_ = o["absentT"], o["absentS"]
    chk(f"{label} absent par purane default",
        a["channel"] == "snap" and a["topic"] == "" and a["score"] == 5
        and a["created"] == "2026-12-16" and as_["dev"] == ""
        and as_["used"] is False and as_["date"] == "2026-12-16")
    chk(f"{label} dobara migrate par bhi fail-closed",
        o["twiceT"]["channel"] == "\ufeff\0malformed-channel"
        and o["twiceT"]["topic"] == SENT
        and o["twiceS"]["dev"] == SENT and o["twiceS"]["used"] is True)

chk("app.js == deploy/app.js",
    open(os.path.join(ROOT, "app.js"), "rb").read()
    == open(os.path.join(ROOT, "deploy", "app.js"), "rb").read())

print("ALL PASS" if not fails else f"FAILURES: {fails}")
raise SystemExit(1 if fails else 0)
