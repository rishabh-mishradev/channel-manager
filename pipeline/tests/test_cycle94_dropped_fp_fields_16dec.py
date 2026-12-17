"""Cycle94 apply (16 Dec 2026): fingerprint-bound field migrate mein
udte the + platform/id/bucket/path laundering band.
Pehle asset_id/metadata_sha256/thumbnail_sha256/kind/youtube_privacy/
privacy/visibility/thumbnail_path _cleanPost copy hi nahi karta tha —
private wala post bina-privacy wale approval se fingerprint mil jata
tha (python twins inhe bandhte hain). platform=["youtube"]/"evil" ""
ban jata tha; id=["p1"], media_bucket=["bkt"], media_path=["a/v.mp4"]
String() se asal ban jate the.
Mercury audit (3786 completion token): finding high, thumbnail_path
raw _cleanFpStr (cleanObjectPath python parity todta), platform
sentinel consumer-safe (postDestinations includes-check), strict-string
cleanId/bucket/path low-risk. Absent/null/"" par purana fingerprint
byte-identical; field wale post ka fp badlega (python parity, stale
approval dobara approve hoga — jaan-boojh kar).
Chalao: python3 pipeline/tests/test_cycle94_dropped_fp_fields_16dec.py"""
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
const CHANNELS={snap:{},ramtech:{},editing:{}};
const STAGES=["IDEA","SCRIPT","MAKING","READY","APPROVED","POSTED","ANALYSED","IMPROVE"];
const uid=()=>"x1"; const today=()=>"2026-12-16";
let db={assetRegistry:[],generation_jobs:[]};
const postMedia=()=>({}); const genLifecycle=()=>"Ready";
"""

# cleanId/cleanBucket/cleanObjectPath app.js se asal lo (const arrow)
def grab_const(src, name):
    i = src.index(f"const {name} =")
    j = src.index("\n", i)
    return src[i:j]


CASES = r"""
const SHA='a'.repeat(64);
const base=e=>Object.assign({id:'p1',channel:'snap',platform:'youtube',
 title:'Hello',script:'s',caption:'c',description:'d',source:'src',
 musicSource:'mus',rights:'green',status:'READY',scheduleDate:'2026-12-20',
 scheduleTime:'10:00',format:'short',generation_kind:'reel',
 media_url:'https://x.example/v.mp4',thumbnail_url:'https://x.example/t.jpg',
 media_sha256:SHA,asset_sha256:SHA,destinations:['youtube']},e);
const fp=e=>approvalFingerprint(_cleanPost(base(e)));
const good=fp({});
const kept={asset_id:'asset-123',metadata_sha256:SHA,thumbnail_sha256:SHA,
 kind:'song',youtube_privacy:'private',privacy:'private',
 visibility:'unlisted',thumbnail_path:'thumbs\\t 1.jpg'};
const malformed={
 assetArr:{asset_id:['asset-123']},metaArr:{metadata_sha256:[SHA]},
 thumbShaArr:{thumbnail_sha256:[SHA]},kindArr:{kind:['song']},
 ytPrivArr:{youtube_privacy:['private']},privArr:{privacy:['private']},
 visArr:{visibility:['unlisted']},thumbPathArr:{thumbnail_path:['thumbs/t.jpg']},
 platformArr:{platform:['youtube']},platformEvil:{platform:'evil'},
 platformCase:{platform:'YouTube'},
};
const fps={}; for(const k in malformed) fps[k]=fp(malformed[k]);
const keptPost=_cleanPost(base(kept));
const absentPost=_cleanPost(base({asset_id:null,youtube_privacy:'',
 thumbnail_path:undefined,platform:''}));
const once=_cleanPost(base({youtube_privacy:['private'],platform:'evil'}));
const out={good,fps,keptFp:fp(kept),
 kept:{asset_id:keptPost.asset_id,kind:keptPost.kind,
  youtube_privacy:keptPost.youtube_privacy,visibility:keptPost.visibility,
  thumbnail_path:keptPost.thumbnail_path,
  metadata_sha256:keptPost.metadata_sha256},
 absent:{asset_id:absentPost.asset_id,platform:absentPost.platform,
  youtube_privacy:absentPost.youtube_privacy},
 absentFp:fp({asset_id:null,youtube_privacy:'',platform:'youtube'}),
 platformAbsentFp:fp({platform:''}),
 idArr:_cleanPost(base({id:['p1']})).id,
 idNum:cleanId(123),idGood:cleanId('abc-1'),
 bucketArr:_cleanPost(base({media_bucket:['bkt']})).media_bucket,
 bucketGood:_cleanPost(base({media_bucket:'bkt'})).media_bucket,
 pathArr:_cleanPost(base({media_path:['a/v.mp4']})).media_path,
 pathGood:_cleanPost(base({media_path:'a/v.mp4'})).media_path,
 idempotentFp:approvalFingerprint(_cleanPost(once)),
 sentinelJson:JSON.parse(JSON.stringify(once)).platform,
};
console.log(JSON.stringify(out));
"""


def run_js(app_path):
    src = open(app_path, encoding="utf-8").read()
    extract = HEAD + "\n".join(
        [grab_const(src, n) for n in
         ["isCleanId", "cleanId", "cleanBucket", "cleanObjectPath"]] +
        [grab(src, n) for n in [
            "cleanApprovalRecords", "_cleanFpStr", "_cleanMediaUrlField",
            "_cleanChannelField", "_cleanRightsField", "_cleanFormatField",
            "_cleanStatusField", "_cleanPlatformField", "_cleanScheduleDate",
            "_cleanScheduleTime", "_cleanShaField", "_cleanDestinations",
            "_cleanCounter", "_cleanNum", "_cleanPost", "safeMediaUrl", "sha256Hex", "mediaShaHex",
            "_approvalCanon", "approvalFieldStr", "_fpUrl", "approvalFingerprint"]]) + "\nglobalThis.cleanId=cleanId;"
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
    chk(f"{label} normal fingerprint banta hai",
        o["good"].startswith("sha256-"))
    chk(f"{label} field wale post ka fp absent se alag (udta nahi)",
        o["keptFp"].startswith("sha256-") and o["keptFp"] != o["good"])
    chk(f"{label} field asal roop mein barkarar",
        o["kept"] == {"asset_id": "asset-123", "kind": "song",
                      "youtube_privacy": "private",
                      "visibility": "unlisted",
                      "thumbnail_path": "thumbs\\t 1.jpg",
                      "metadata_sha256": "a" * 64})
    for k, v in o["fps"].items():
        chk(f"{label} {k} fail-closed (genuine fp nahi)",
            v == "" and v != o["good"])
    chk(f"{label} absent/null/khaali legacy barkarar",
        o["absent"] == {"asset_id": "", "platform": "",
                        "youtube_privacy": ""})
    chk(f"{label} absent field par purana fp byte-identical",
        o["absentFp"] == o["good"])
    chk(f"{label} platform absent fp genuine se alag par banta hai",
        o["platformAbsentFp"].startswith("sha256-")
        and o["platformAbsentFp"] != o["good"])
    chk(f"{label} id array laundering band (fresh uid)", o["idArr"] == "x1")
    chk(f"{label} cleanId number fresh uid", o["idNum"] == "x1")
    chk(f"{label} cleanId asal string barkarar", o["idGood"] == "abc-1")
    chk(f"{label} bucket array laundering band", o["bucketArr"] == "")
    chk(f"{label} bucket asal barkarar", o["bucketGood"] == "bkt")
    chk(f"{label} path array laundering band", o["pathArr"] == "")
    chk(f"{label} path asal barkarar", o["pathGood"] == "a/v.mp4")
    chk(f"{label} dobara clean par bhi fail-closed",
        o["idempotentFp"] == "")
    chk(f"{label} sentinel JSON round-trip",
        o["sentinelJson"] == "\ufeff\0malformed-platform")

chk("app.js == deploy/app.js",
    open(os.path.join(ROOT, "app.js"), "rb").read()
    == open(os.path.join(ROOT, "deploy", "app.js"), "rb").read())

print("ALL PASS" if not fails else f"FAILURES: {fails}")
raise SystemExit(1 if fails else 0)
