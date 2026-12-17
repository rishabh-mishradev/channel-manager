"""Cycle91 apply (16 Dec 2026): _cleanPost SHA laundering band.
Pehle migrate/_cleanPost ka String(x.asset_sha256||"") malformed
[],0,[SHA] ko absent/valid bana deta tha — Cycle90 fail-closed bypass,
normal fingerprint ban jata tha. approval_fingerprint=[fp] aur
audio_sha256=[SHA] bhi string ban jate the; approvalStale ka String()
[fp] ko fp barabar maanta tha. Mercury verdict READY; Muse ne sentinel
mein BOM joda warna sirf-NUL sentinel media absent par registry
fallback se hash bana sakta tha. Normal all-string post barkarar.
Chalao: python3 pipeline/tests/test_cycle91_clean_sha_laundering_16dec.py"""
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


HEAD = r"""
const CHANNELS={snap:{},ramtech:{},framewala:{}};
const STAGES=["IDEA","SCRIPT","MAKING","READY","APPROVED","POSTED","ANALYSED","IMPROVE"];
const uid=()=>"x1"; const today=()=>"2026-12-16";
const isCleanId=id=>/^[A-Za-z0-9_-]{1,64}$/.test(String(id||""));
const cleanId=id=>isCleanId(id)?String(id):uid();
const cleanBucket=b=>/^[A-Za-z0-9_-]{1,64}$/.test(String(b||""))?String(b):"";
const cleanObjectPath=s=>{const v=String(s||"");return (/^[A-Za-z0-9_\/-]{1,240}\.[A-Za-z0-9]{2,5}$/.test(v)&&!v.includes("..")&&!v.startsWith("/"))?v:"";};
let db={assetRegistry:[{post_id:'p1',sha:'a'.repeat(64)}],generation_jobs:[]};
const postMedia=()=>({}); const genLifecycle=()=>"Ready";
const isHumanPost=()=>false;
"""

CASES = r"""
const SHA='a'.repeat(64);
function base(extra){return Object.assign({id:'p1',channel:'snap',title:'t',
 destinations:['youtube'],media_sha256:SHA},extra);}
const cleanFp=extra=>approvalFingerprint(_cleanPost(base(extra)));
const normal=cleanFp({asset_sha256:SHA});
const out={
 normal,
 cleanArr:cleanFp({asset_sha256:[]}),
 cleanArrSha:cleanFp({asset_sha256:[SHA]}),
 cleanZero:cleanFp({asset_sha256:0}),
 cleanFalse:cleanFp({asset_sha256:false}),
 cleanObj:cleanFp({asset_sha256:{}}),
 cleanSpaces:cleanFp({asset_sha256:"   "}),
 cleanNull:cleanFp({asset_sha256:null}),
 cleanEmpty:cleanFp({asset_sha256:""}),
 cleanUndef:cleanFp({}),
 cleanMediaArr:approvalFingerprint(_cleanPost(base({asset_sha256:SHA,media_sha256:[]}))),
 cleanBothAbsentRegistry:approvalFingerprint(_cleanPost(
   {id:'p1',channel:'snap',title:'t',destinations:['youtube']})),
 cleanMalformedNoRegistry:approvalFingerprint(_cleanPost(
   {id:'p1',channel:'snap',title:'t',destinations:['youtube'],asset_sha256:[]})),
 cleanAudioArr:cleanFp({asset_sha256:SHA,audio_sha256:[SHA]}),
 cleanAudioStr:cleanFp({asset_sha256:SHA,audio_sha256:SHA}),
 fpField:_cleanPost(base({approval_fingerprint:["sha256-"+SHA]})).approval_fingerprint,
 staleArrFp:approvalStale(base({asset_sha256:SHA,approval_fingerprint:[normal]})),
 staleZero:approvalStale(base({asset_sha256:SHA,approval_fingerprint:0})),
 staleNull:approvalStale(base({asset_sha256:SHA,approval_fingerprint:null})),
 staleEmpty:approvalStale(base({asset_sha256:SHA,approval_fingerprint:""})),
 staleMatch:approvalStale(_cleanPost(base({asset_sha256:SHA,approval_fingerprint:normal}))),
 staleSentinel:approvalStale(_cleanPost(base({asset_sha256:SHA,approval_fingerprint:[normal]}))),
 sentinelJson:JSON.parse(JSON.stringify(_cleanPost(base({asset_sha256:[]}))))
   .asset_sha256,
};
console.log(JSON.stringify(out));
"""


def run_js(app_path):
    src = open(app_path, encoding="utf-8").read()
    extract = HEAD + "\n".join(grab(src, n) for n in [
        "cleanApprovalRecords", "_cleanFpStr", "_cleanMediaUrlField",
        "_cleanChannelField", "_cleanRightsField", "_cleanFormatField",
        "_cleanStatusField", "_cleanPlatformField", "_cleanScheduleDate", "_cleanScheduleTime",
        "_cleanShaField", "_cleanDestinations", "_cleanCounter", "_cleanNum", "_cleanPost", "safeMediaUrl", "sha256Hex",
        "mediaShaHex", "_approvalCanon", "approvalFieldStr",
        "_fpUrl", "approvalFingerprint", "approvalStale"])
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


for label, path in [("app.js", os.path.join(ROOT, "app.js")),
                    ("deploy/app.js", os.path.join(ROOT, "deploy", "app.js"))]:
    o = run_js(path)
    chk(f"{label} normal fingerprint banta hai", o["normal"].startswith("sha256-"))
    for k in ["cleanArr", "cleanArrSha", "cleanZero", "cleanFalse",
              "cleanObj", "cleanSpaces", "cleanMediaArr",
              "cleanMalformedNoRegistry", "cleanAudioArr"]:
        chk(f"{label} {k} fail-closed", o[k] == "")
    for k in ["cleanNull", "cleanEmpty", "cleanUndef"]:
        chk(f"{label} {k} absent = normal", o[k] == o["normal"])
    chk(f"{label} both absent registry fallback barkarar",
        o["cleanBothAbsentRegistry"].startswith("sha256-"))
    chk(f"{label} audio string fingerprint banta hai",
        o["cleanAudioStr"].startswith("sha256-")
        and o["cleanAudioStr"] != o["normal"])
    chk(f"{label} approval_fingerprint [fp] sentinel",
        o["fpField"] == "\ufeff\0malformed-sha")
    chk(f"{label} sentinel JSON round-trip",
        o["sentinelJson"] == "\ufeff\0malformed-sha")
    chk(f"{label} stale [fp] true", o["staleArrFp"] is True)
    chk(f"{label} stale 0 true", o["staleZero"] is True)
    chk(f"{label} stale null false", o["staleNull"] is False)
    chk(f"{label} stale empty false", o["staleEmpty"] is False)
    chk(f"{label} stale match false", o["staleMatch"] is False)
    chk(f"{label} stale sentinel true", o["staleSentinel"] is True)

chk("app.js == deploy/app.js",
    open(os.path.join(ROOT, "app.js"), "rb").read()
    == open(os.path.join(ROOT, "deploy", "app.js"), "rb").read())

print("ALL PASS" if not fails else f"FAILURES: {fails}")
raise SystemExit(1 if fails else 0)
