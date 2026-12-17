"""Cycle92 apply (16 Dec 2026): approval_records fingerprint +
destinations filter-laundering band.
Pehle cleanApprovalRecords ka String(r.fingerprint||"") stored
fingerprint=[fp] ko asal approved record bana deta tha (Cycle91 wala
laundering records mein bacha tha) — refreshApprovalStatus bina human
re-approval APPROVED kar sakta tha. _cleanPost destinations filter
["youtube",123]/"youtube" ko ["youtube"] bana kar Cycle83/89
fail-closed fingerprint normal kar deta tha. Mercury audit: record-fp
laundering high severity confirm, sentinel destinations salah; Muse
ne absent/null/khaali destinations par platform fallback barkarar
rakha (Mercury ka sentinel wahan legacy todta) aur timestamp
non-string par null ki jagah "" rakha (shape barkarar). Khali-fp
rejected record ab bachta hai ("roka gaya" dikhega).
Chalao: python3 pipeline/tests/test_cycle92_approval_record_laundering_16dec.py"""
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
let db={assetRegistry:[],generation_jobs:[]};
const postMedia=()=>({}); const genLifecycle=()=>"Ready";
const isHumanPost=()=>false;
"""

CASES = r"""
const SHA='a'.repeat(64), FP='sha256-'+SHA;
const rec=v=>cleanApprovalRecords({'snap:youtube':v});
const base=extra=>Object.assign({id:'p1',channel:'snap',title:'t',
 media_sha256:SHA,asset_sha256:SHA},extra);
const cleanFp=extra=>approvalFingerprint(_cleanPost(base(extra)));
const sparse=['youtube']; sparse.length=2;
const out={
 genuine:rec({approved:true,fingerprint:FP,player_checked:true,approved_at:'2026-12-16'}),
 arrFp:rec({approved:true,fingerprint:[FP],player_checked:true}),
 numFp:rec({approved:true,fingerprint:123}),
 nullFp:rec({approved:true,fingerprint:null}),
 objFp:rec({approved:true,fingerprint:{}}),
 rejectedEmpty:rec({approved:false,fingerprint:'',rejected_at:'2026-12-16'}),
 approvedEmpty:rec({approved:true,fingerprint:''}),
 rejectedValid:rec({approved:false,fingerprint:FP}),
 arrTs:rec({approved:true,fingerprint:FP,approved_at:['2026-12-16'],rejected_at:5}),
 normalFp:cleanFp({destinations:['youtube']}),
 destMalformed:cleanFp({destinations:['youtube',123,null]}),
 destTiktok:cleanFp({destinations:['youtube','tiktok']}),
 destSparse:cleanFp({destinations:sparse}),
 destString:cleanFp({destinations:'youtube',platform:'youtube'}),
 destAbsent:cleanFp({platform:'youtube'}),
 destNull:cleanFp({destinations:null,platform:'youtube'}),
 destEmpty:cleanFp({destinations:[],platform:'youtube'}),
 destBoth:cleanFp({destinations:['youtube','instagram']}),
 destCleaned:_cleanPost(base({destinations:['youtube',123]})).destinations,
 destAbsentCleaned:_cleanPost(base({platform:'youtube'})).destinations,
 destValidCleaned:_cleanPost(base({destinations:['instagram','youtube']})).destinations,
 sentinelJson:JSON.parse(JSON.stringify(_cleanPost(
   base({destinations:'youtube'})))).destinations,
};
console.log(JSON.stringify(out));
"""


def run_js(app_path):
    src = open(app_path, encoding="utf-8").read()
    extract = HEAD + "\n".join(grab(src, n) for n in [
        "cleanApprovalRecords", "_cleanFpStr", "_cleanMediaUrlField",
        "_cleanChannelField", "_cleanRightsField", "_cleanFormatField",
        "_cleanStatusField", "_cleanPlatformField", "_cleanScheduleDate", "_cleanScheduleTime",
        "_cleanShaField", "_cleanDestinations", "_cleanCounter", "_cleanNum", "_cleanPost", "safeMediaUrl",
        "postDestinations", "sha256Hex", "mediaShaHex", "_approvalCanon",
        "approvalFieldStr", "_fpUrl", "approvalFingerprint"])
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
    g = o["genuine"].get("snap:youtube", {})
    chk(f"{label} genuine record barkarar",
        g.get("approved") is True and g.get("fingerprint") == "sha256-" + "a" * 64
        and g.get("player_checked") is True
        and g.get("approved_at") == "2026-12-16")
    for k in ["arrFp", "numFp", "nullFp", "objFp", "approvedEmpty"]:
        chk(f"{label} {k} record dropped", o[k] == {})
    chk(f"{label} rejected khali-fp bachta hai",
        o["rejectedEmpty"].get("snap:youtube", {}).get("approved") is False)
    chk(f"{label} rejected valid-fp bachta hai",
        o["rejectedValid"].get("snap:youtube", {}).get("approved") is False)
    chk(f"{label} timestamp laundering band",
        o["arrTs"]["snap:youtube"]["approved_at"] == ""
        and o["arrTs"]["snap:youtube"]["rejected_at"] == "")
    chk(f"{label} normal fingerprint banta hai",
        o["normalFp"].startswith("sha256-"))
    for k in ["destMalformed", "destTiktok", "destSparse", "destString"]:
        chk(f"{label} {k} fail-closed", o[k] == "")
    for k in ["destAbsent", "destNull", "destEmpty"]:
        chk(f"{label} {k} platform fallback barkarar",
            o[k].startswith("sha256-"))
    chk(f"{label} dono destinations fingerprint",
        o["destBoth"].startswith("sha256-") and o["destBoth"] != o["normalFp"])
    chk(f"{label} malformed destinations sentinel",
        o["destCleaned"] == ["\ufeff\0malformed-destination"])
    chk(f"{label} absent destinations [] barkarar",
        o["destAbsentCleaned"] == [])
    chk(f"{label} valid destinations byte-identical",
        o["destValidCleaned"] == ["instagram", "youtube"])
    chk(f"{label} sentinel JSON round-trip",
        o["sentinelJson"] == ["\ufeff\0malformed-destination"])

chk("app.js == deploy/app.js",
    open(os.path.join(ROOT, "app.js"), "rb").read()
    == open(os.path.join(ROOT, "deploy", "app.js"), "rb").read())

print("ALL PASS" if not fails else f"FAILURES: {fails}")
raise SystemExit(1 if fails else 0)
