"""Cycle100 apply (16 Dec 2026): _cleanPost numeric + bache String()
laundering band. Pehle views=[5000], likes="999", flops=[3],
revenue=[12345] +x coercion se asal number ban kar verdict Winner,
3-flop format-band, nakli revenue dete the; subscribers=true->1,
media_bytes=["999999"], human_file_size=[777] bhi.
analysisNote/created/avg_view_duration/human_file_name/type String()
se ["..."] asal ban jate the.
Mercury audit (2963 completion token): high severity,
READY-WITH-CONDITIONS — asal writers hamesha number likhte hain,
numeric string bhi malformed -> 0; negative finite as-is,
NaN/Infinity -> 0. Muse sudhaar: created malformed par today() nahi,
sentinel (_ageDays surakshit null, kharab saboot bachta hai);
today() sirf absent par.
Normal post byte-identical.
Chalao: python3 pipeline/tests/test_cycle100_post_numeric_laundering_16dec.py"""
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
const uid=()=>"x1"; const today=()=>"2026-12-16";
let db={assetRegistry:[],generation_jobs:[]};
"""

CASES = r"""
const good=_cleanPost({id:'p1',channel:'snap',title:'t',views:5000,
 likes:999,flops:2,retention:80.5,revenue:-50,subscribers_lost:3,
 media_bytes:999999,human_file_size:777,human_file_last_modified:123,
 analysisNote:'asal note',created:'2026-12-01',avg_view_duration:'0:59',
 human_file_name:'asal.mp4',human_file_type:'video/mp4'});
const bad=_cleanPost({id:'p2',channel:'snap',title:'t',views:[5000],
 likes:'999',flops:[3],retention:[80],revenue:[12345],subscribers:true,
 ctr:[],media_bytes:['999999'],human_file_size:[777],
 human_file_last_modified:'123',watch_time_hours:NaN,impressions:Infinity,
 analysisNote:['nakli note'],created:['2020-01-01'],
 avg_view_duration:['9:59'],human_file_name:['asal.mp4'],
 human_file_type:{t:'video/mp4'}});
const absent=_cleanPost({id:'p3',channel:'snap',title:'t'});
const twice=_cleanPost(good);
console.log(JSON.stringify({good,bad,absent,twice}));
"""

NUM_FIELDS = ["views", "likes", "flops", "retention", "revenue",
              "subscribers", "ctr", "media_bytes", "human_file_size",
              "human_file_last_modified", "watch_time_hours",
              "impressions"]


def run_js(app_path):
    src = open(app_path, encoding="utf-8").read()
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
            "_cleanScheduleDate", "_cleanScheduleTime", "_cleanShaField",
            "_cleanDestinations", "_cleanCounter", "_cleanNum", "_cleanPost",
            "safeMediaUrl"]])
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
    g, b, a = o["good"], o["bad"], o["absent"]
    chk(f"{label} normal number/string barkarar (negative bhi)",
        g["views"] == 5000 and g["likes"] == 999 and g["flops"] == 2
        and g["retention"] == 80.5 and g["revenue"] == -50
        and g["media_bytes"] == 999999 and g["human_file_size"] == 777
        and g["analysisNote"] == "asal note"
        and g["created"] == "2026-12-01"
        and g["human_file_name"] == "asal.mp4")
    chk(f"{label} malformed numeric sab 0 (array/string/bool/NaN/Inf)",
        all(b[f] == 0 for f in NUM_FIELDS))
    chk(f"{label} malformed string field sentinel",
        b["analysisNote"] == SENT and b["created"] == SENT
        and b["avg_view_duration"] == SENT
        and b["human_file_name"] == SENT
        and b["human_file_type"] == SENT)
    chk(f"{label} absent par purane default (created=today)",
        a["views"] == 0 and a["analysisNote"] == ""
        and a["created"] == "2026-12-16" and a["human_file_name"] == "")
    chk(f"{label} dobara clean par bhi wahi (idempotent)",
        o["good"] == o["twice"])

chk("app.js == deploy/app.js",
    open(os.path.join(ROOT, "app.js"), "rb").read()
    == open(os.path.join(ROOT, "deploy", "app.js"), "rb").read())

print("ALL PASS" if not fails else f"FAILURES: {fails}")
raise SystemExit(1 if fails else 0)
