"""Cycle89 apply (16 Dec 2026): app.js destinations lone-surrogate /
sparse-hole fail-closed, python twins jaisa. Pehle .some hole skip
karta tha aur ["\ud800"] JSON.stringify escape se hash ban jata tha,
jabki approval_core/channel_manifest "" dete the. Mercury READY
shart ke saath (paired surrogate, lone low, mixed, sparse-beech,
extra-prop, NUL, quote/backslash test). Normal fingerprint barkarar.
deploy/app.js twin identical.
Chalao: python3 pipeline/tests/test_cycle89_destinations_surrogate_sparse_16dec.py"""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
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
function post(dest){return {title:"t",asset_sha256:SHA,media_sha256:SHA,destinations:dest};}
const fp=d=>approvalFingerprint(post(d));
const extra=["youtube"]; extra.foo="bar";
const out={
 normal:fp(["youtube"]), empty:fp([]), missing:fp(undefined),
 nullDest:fp(null), strDest:fp("youtube"), numDest:fp(123),
 loneHigh:fp(["\ud800"]), loneLow:fp(["\udc00"]),
 mixed:fp(["youtube","\ud800"]), emoji:fp(["\ud83d\ude00"]),
 sparseMid:fp(["youtube",,"facebook"]), sparseOnly:fp([,]),
 explicitNull:fp(["youtube",null,"facebook"]),
 nul:fp(["a\0b"]), quote:fp(['a"b\\c']), ctrl:fp(["ab"]),
 extraProp:fp(extra), dup:fp(["youtube","youtube"]),
 order1:fp(["youtube","facebook"]), order2:fp(["facebook","youtube"]),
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
    return json.loads(r.stdout)


app = os.path.join(ROOT, "app.js")
deploy = os.path.join(ROOT, "deploy", "app.js")
chk("app.js == deploy/app.js twin",
    open(app, "rb").read() == open(deploy, "rb").read())
o = run_js(app)
chk("normal fingerprint barkarar (pre-fix value)",
    o["normal"] == "sha256-36c4add795292b19fb795b2f91510b9c192a75900827320faf8e576e805befa8")
chk("emoji paired-surrogate barkarar (pre-fix value)",
    o["emoji"] == "sha256-186ee6581e277406b739a308fe00d5cf567187e7afc2438fdf7e5c0970acdfb1")
chk("lone high/low/mixed surrogate fail-closed",
    o["loneHigh"] == o["loneLow"] == o["mixed"] == "")
chk("sparse hole fail-closed, explicit null jaisa",
    o["sparseMid"] == o["sparseOnly"] == o["explicitNull"] == "")
chk("NUL/non-array fail-closed",
    o["nul"] == o["strDest"] == o["numDest"] == "")
chk("empty/missing/null destinations hash, ek jaisi",
    o["empty"] == o["missing"] == o["nullDest"] != "")
chk("quote/backslash/control hash", o["quote"] != "" and o["ctrl"] != "")
chk("extra prop ignore, normal jaisa", o["extraProp"] == o["normal"])
chk("duplicate/order barkarar",
    o["dup"] != "" and o["order1"] != o["order2"] != "")
od = run_js(deploy)
chk("deploy twin same nateeje", od == o)

# Python twins pehle se fail-closed — ab teeno ek
from approval_core import approval_fingerprint as ac_fp
import channel_manifest as cm
SHA = "a" * 64
for dest in (["\ud800"], ["\udc00"], ["youtube", "\ud800"], ["a\x00b"]):
    p = {"title": "t", "media_sha256": SHA, "asset_sha256": SHA,
         "destinations": dest}
    chk(f"python twins fail-closed {dest!r}",
        ac_fp(p) == "" and cm.approval_sha(p) == "")

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
