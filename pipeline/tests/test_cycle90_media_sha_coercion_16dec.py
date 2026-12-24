"""Cycle90 apply (16 Dec 2026): app.js mediaShaHex String() coercion
band, python twins jaisa. Pehle asset_sha256=[],0,false,"   ",
"sha256-  ",[SHA] absent/valid maan kar hash ban jata tha jabki
approval_core/channel_manifest fail-closed "" dete the. Mercury
READY shart ke saath (BOM reject; python-strip wale \\x1c-\\x1f/\\x85
JS trim mein bhi). Normal fingerprint barkarar, deploy twin identical.
Chalao: python3 pipeline/tests/test_cycle90_media_sha_coercion_16dec.py"""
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
const SHA='a'.repeat(64);
global.db={assetRegistry:[{post_id:'p1',sha:SHA}],generation_jobs:[]};
global.postMedia=()=>({});
global.safeMediaUrl=u=>String(u||"");
global.genLifecycle=()=>"Ready";
const fs=require('fs');
eval(fs.readFileSync(process.argv[2],'utf8'));
function post(a,m){return {id:'p1',title:"t",destinations:["youtube"],
 asset_sha256:a,media_sha256:m};}
const fp=(a,m)=>approvalFingerprint(post(a,m));
const out={
 normal:fp(SHA,SHA),
 assetArr:fp([],SHA), asset0:fp(0,SHA), assetFalse:fp(false,SHA),
 assetSpaces:fp("   ",SHA), assetPrefixOnly:fp("sha256-  ",SHA),
 assetArrSha:fp([SHA],SHA), mediaArr:fp(SHA,[]),
 assetNull:fp(null,SHA), assetEmpty:fp("",SHA), assetUndef:fp(undefined,SHA),
 asset123:fp(123,SHA), assetObj:fp({},SHA),
 assetToString:fp({toString:()=>SHA},SHA), assetNaN:fp(NaN,SHA),
 assetPrefixUpper:fp(" SHA256-"+SHA+" ",SHA),
 assetPrefixSpace:fp("sha256 -"+SHA,SHA),
 assetExtra:fp(SHA+" extra",SHA), assetShaOnly:fp("sha256-",SHA),
 assetNbsp:fp("\u00a0"+SHA+"\u00a0",SHA),
 assetEmSpace:fp("\u2003"+SHA+"\u2003",SHA),
 assetBom:fp("\ufeff"+SHA+"\ufeff",SHA),
 assetUpper:fp(SHA.toUpperCase(),SHA),
 assetFs:fp("\x1c"+SHA+"\x1c",SHA), assetNel:fp("\x85"+SHA+"\x85",SHA),
 mediaEmpty:fp(SHA,""), bothAbsentRegistry:fp(undefined,undefined),
 bothMalformed:fp(0,[]), malformedNoRegistry:fp([],undefined),
 spacesNoRegistry:fp("  ",undefined),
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
H = "sha256-15887759ae13733d84782eaeaf37c2f7dc4e82164dc25b183eb4d50debb867b8"
chk("normal fingerprint barkarar (pre-fix value)", o["normal"] == H)
for k in ["assetArr", "asset0", "assetFalse", "assetSpaces",
          "assetPrefixOnly", "assetArrSha", "mediaArr", "asset123",
          "assetObj", "assetToString", "assetNaN", "assetPrefixSpace",
          "assetExtra", "assetShaOnly", "assetBom", "bothMalformed",
          "malformedNoRegistry", "spacesNoRegistry"]:
    chk(f"JS {k} fail-closed", o[k] == "")
for k in ["assetNull", "assetEmpty", "assetUndef", "assetPrefixUpper",
          "assetNbsp", "assetEmSpace", "assetUpper", "assetFs",
          "assetNel", "mediaEmpty", "bothAbsentRegistry"]:
    chk(f"JS {k} hash barkarar", o[k] == H)

# Python twins parity (unchanged, verify only)
import approval_core as ac
import channel_manifest as cm
SHA = "a" * 64
base = dict(title="t", destinations=["youtube"])
py_cases = [
    ("normal", SHA, SHA, True), ("assetArr", [], SHA, False),
    ("asset0", 0, SHA, False), ("assetFalse", False, SHA, False),
    ("assetSpaces", "   ", SHA, False),
    ("assetPrefixOnly", "sha256-  ", SHA, False),
    ("assetArrSha", [SHA], SHA, False), ("mediaArr", SHA, [], False),
    ("assetNull", None, SHA, True), ("assetEmpty", "", SHA, True),
    ("asset123", 123, SHA, False), ("assetObj", {}, SHA, False),
    ("assetNaN", float("nan"), SHA, False),
    ("assetPrefixUpper", " SHA256-" + SHA + " ", SHA, True),
    ("assetPrefixSpace", "sha256 -" + SHA, SHA, False),
    ("assetExtra", SHA + " extra", SHA, False),
    ("assetShaOnly", "sha256-", SHA, False),
    ("assetNbsp", "\u00a0" + SHA + "\u00a0", SHA, True),
    ("assetEmSpace", "\u2003" + SHA + "\u2003", SHA, True),
    ("assetBom", "\ufeff" + SHA + "\ufeff", SHA, False),
    ("assetUpper", SHA.upper(), SHA, True),
    ("assetFs", "\x1c" + SHA + "\x1c", SHA, True),
    ("assetNel", "\x85" + SHA + "\x85", SHA, True),
    ("mediaEmpty", SHA, "", True),
]
for name, a, m, ok in py_cases:
    p = dict(base, asset_sha256=a, media_sha256=m)
    chk(f"py {name} ac/cm parity",
        bool(ac.approval_fingerprint(p)) == ok
        and bool(cm.approval_sha(p)) == ok)

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
