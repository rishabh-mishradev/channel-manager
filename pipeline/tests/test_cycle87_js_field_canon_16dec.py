"""Cycle87 apply (16 Dec 2026): app.js approvalFingerprint field
canonicalization python twins jaisi. Pehle String(v||"") se
title=123/"123", ["a"]/"a", null/0/false/""/NaN/undefined sab ek
fingerprint dete the, {x:1} "[object Object]" hash hota tha aur
"null"/"123" ambiguous string hash ho jati thi (python fail-closed).
Mercury READY sharton ke saath (undefined->"" asymmetry document,
-0/0 aur duplicate-key edge test). Nested undefined bhi reject
({a:undefined}={} collision warna). Normal all-string post ka
fingerprint barkarar. deploy/app.js twin identical.
Chalao: python3 pipeline/tests/test_cycle87_js_field_canon_16dec.py"""
import os
import subprocess
import sys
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


JS_CASES = r"""
global.db={assetRegistry:[],generation_jobs:[]};
global.postMedia=()=>({});
global.safeMediaUrl=u=>String(u||"");
global.genLifecycle=()=>"";
const fs=require('fs');
eval(fs.readFileSync(process.argv[2],'utf8'));
const SHA='a'.repeat(64);
const F=["title","script","caption","description","media_url","video_url","audio_url","channel","platform","scheduleDate","scheduleTime","asset_id","metadata_sha256","rights","source","musicSource","thumbnail_url","thumbnail_sha256","audio_sha256","format","generation_kind","reel_kind","kind","youtube_privacy","privacy","visibility","thumbnail_path"];
function post(title){const p={asset_sha256:SHA,media_sha256:SHA,destinations:["youtube"]};for(const f of F)p[f]="";p.title=title;return p;}
const fp=t=>approvalFingerprint(post(t));
let deep="x"; for(let i=0;i<60;i++)deep=[deep];
const circ=[]; circ.push(circ);
const out={
 normal:fp("t"), n123:fp(123), s123:fp("123"), arr:fp(["a"]), sa:fp("a"),
 obj:fp({x:1}), sobj:fp('{"x":1}'), snull:fp("null"), nul:fp(null),
 zero:fp(0), negzero:fp(-0), fals:fp(false), empty:fp(""), nan:fp(NaN),
 inf:fp(Infinity), undef:fp(undefined), nulchar:fp("a\0b"),
 surrogate:fp("\ud800"), nestedSurr:fp({a:"\ud800"}), circ:fp(circ),
 deep:fp(deep), date:fp(new Date(0)), nestedUndef:fp({a:undefined}),
 emptyObj:fp({}), arrUndef:fp([undefined]), arrNull:fp([null]),
 sorted1:fp({x:1,y:2}), sorted2:fp({y:2,x:1}),
 dup:fp({a:1,a:2}), dupLast:fp({a:2}),
 proto:fp(JSON.parse('{"__proto__":1}')),
 big:fp(1e21), sbig:fp("1e+21"), nestedAmb:fp({a:"123"}),
 fn:fp(()=>1), bigint:fp(10n),
};
console.log(JSON.stringify(out));
"""


def run_js(app_path):
    src = open(app_path, encoding="utf-8").read()
    extract = "\n".join(grab(src, n) for n in
                        ["sha256Hex", "mediaShaHex", "_approvalCanon",
                         "approvalFieldStr", "_fpUrl", "approvalFingerprint"])
    with tempfile.TemporaryDirectory() as td:
        ef = os.path.join(td, "extract.js")
        cf = os.path.join(td, "cases.js")
        open(ef, "w", encoding="utf-8").write(extract)
        open(cf, "w", encoding="utf-8").write(JS_CASES)
        r = subprocess.run(["node", cf, ef], capture_output=True,
                           text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    import json
    return json.loads(r.stdout)


app = os.path.join(ROOT, "app.js")
deploy = os.path.join(ROOT, "deploy", "app.js")
chk("app.js == deploy/app.js twin",
    open(app, "rb").read() == open(deploy, "rb").read())
o = run_js(app)
chk("normal all-string fingerprint barkarar (pre-fix value)",
    o["normal"].startswith("sha256-15887759ae13"))
chk("title=123 hash, title='123' ambiguous fail-closed",
    o["n123"] != "" and o["s123"] == "")
chk("title=['a'] aur 'a' alag", o["arr"] != o["sa"] != "")
chk("title={x:1} canonical hash, string roop ambiguous fail-closed",
    o["obj"] != "" and o["sobj"] == "")
chk("'null' fail-closed, null hash", o["snull"] == "" and o["nul"] != "")
chk("null/0/false/'' chaaron alag",
    len({o["nul"], o["zero"], o["fals"], o["empty"]}) == 4)
chk("-0 == 0 (documented JS semantics)", o["negzero"] == o["zero"] != "")
chk("NaN/Inf fail-closed", o["nan"] == o["inf"] == "")
chk("undefined legacy '' jaisa (asymmetry documented)",
    o["undef"] == o["empty"] != "")
chk("NUL/surrogate/nested-surrogate fail-closed",
    o["nulchar"] == o["surrogate"] == o["nestedSurr"] == "")
chk("circular/deep/Date/function/bigint fail-closed",
    o["circ"] == o["deep"] == o["date"] == o["fn"] == o["bigint"] == "")
chk("nested undefined reject, {} se collision nahi",
    o["nestedUndef"] == "" and o["emptyObj"] != "")
chk("[undefined] reject, [null] hash",
    o["arrUndef"] == "" and o["arrNull"] != "")
chk("sorted keys: {x,y} == {y,x}", o["sorted1"] == o["sorted2"] != "")
chk("duplicate key last-wins (documented)", o["dup"] == o["dupLast"] != "")
chk("__proto__ key hash hota hai", o["proto"] != "")
chk("1e21 hash, '1e+21' string ambiguous fail-closed",
    o["big"] != "" and o["sbig"] == "")
chk("nested ambiguous string {a:'123'} hash (safe)",
    o["nestedAmb"] != "")
od = run_js(deploy)
chk("deploy twin same nateeje", od == o)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
