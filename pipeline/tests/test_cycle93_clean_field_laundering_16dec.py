"""Cycle93 apply (16 Dec 2026): _cleanPost fingerprint-bound field
laundering band.
Pehle title=["Hello"], media_url=[url], channel=["snap"]/"SNAP"/"evil",
rights=["green"], format=["long"], scheduleDate=["2026-12-20"] clean
hokar asal approved value ban jate the — fingerprint genuine approval
se mil jata tha; status=["APPROVED"] stage bhi launder hota tha, aur
posted_url=[url] se nakli POSTED saboot ban sakta tha.
Mercury audit (5945 completion token): text/media/channel critical,
rights/format high, schedule medium, status low. Muse sudhaar:
CHANNELS mein __invalid__ nahi joda (UI mein chautha channel ghus
jata) — channel sentinel + unguarded CHANNELS[p.channel].name guard;
rights malformed par sentinel ki jagah "red"; status malformed par
"IDEA". Absent/null/"" legacy fallback barkarar, normal all-string
post byte-identical (fingerprint same).
Chalao: python3 pipeline/tests/test_cycle93_clean_field_laundering_16dec.py"""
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
const isCleanId=id=>/^[A-Za-z0-9_-]{1,64}$/.test(String(id||""));
const cleanId=id=>isCleanId(id)?String(id):uid();
const cleanBucket=b=>/^[A-Za-z0-9_-]{1,64}$/.test(String(b||""))?String(b):"";
const cleanObjectPath=s=>{const v=String(s||"");return (/^[A-Za-z0-9_\/-]{1,240}\.[A-Za-z0-9]{2,5}$/.test(v)&&!v.includes("..")&&!v.startsWith("/"))?v:"";};
let db={assetRegistry:[],generation_jobs:[]};
const postMedia=()=>({}); const genLifecycle=()=>"Ready";
"""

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
const malformed={
 titleArr:{title:['Hello']},titleNum:{title:123},titleZero:{title:0},
 titleFalse:{title:false},scriptArr:{script:['s']},captionArr:{caption:['c']},
 descArr:{description:['d']},sourceArr:{source:['src']},
 musicArr:{musicSource:['mus']},kindArr:{generation_kind:['reel']},
 mediaArr:{media_url:['https://x.example/v.mp4']},
 thumbArr:{thumbnail_url:['https://x.example/t.jpg']},
 channelArr:{channel:['snap']},channelCase:{channel:'SNAP'},
 channelUnknown:{channel:'evil'},channelSpace:{channel:' snap '},
 rightsArr:{rights:['green']},rightsCase:{rights:'GREEN'},
 rightsUnknown:{rights:'blue'},
 formatArr:{format:['long']},formatCase:{format:'LONG'},
 formatUnknown:{format:'wide'},
 schedArr:{scheduleDate:['2026-12-20']},schedBad:{scheduleDate:'2026-02-31'},
 schedSpace:{scheduleDate:' 2026-12-20 '},
 timeArr:{scheduleTime:['10:00']},timeBad:{scheduleTime:'25:00'},
};
const fps={}; for(const k in malformed) fps[k]=fp(malformed[k]);
const legacy=_cleanPost({id:'p2'});
const legacyFpPost=_cleanPost(base({title:'',channel:'',rights:'',
 status:'',format:'',scheduleDate:'',scheduleTime:''}));
const once=_cleanPost(base({media_url:['https://x.example/v.mp4'],
 channel:['snap'],title:['Hello']}));
const twice=_cleanPost(once);
const out={good,fps,
 statusArr:_cleanPost(base({status:['APPROVED']})).status,
 statusCase:_cleanPost(base({status:'approved'})).status,
 statusGood:_cleanPost(base({status:'APPROVED'})).status,
 postedArr:_cleanPost(base({posted_url:['https://x.example/p'],
   posted_at:['2026-12-16']})).posted_url,
 postedAtArr:_cleanPost(base({posted_at:['2026-12-16']})).posted_at,
 postedGood:_cleanPost(base({posted_url:'https://x.example/p',
   posted_at:'2026-12-16'})).posted_url,
 rightsMalformed:_cleanPost(base({rights:['green']})).rights,
 channelMalformed:_cleanPost(base({channel:'evil'})).channel,
 legacy:{title:legacy.title,channel:legacy.channel,rights:legacy.rights,
   status:legacy.status,format:legacy.format,scheduleDate:legacy.scheduleDate},
 legacyEmpty:{title:legacyFpPost.title,channel:legacyFpPost.channel,
   rights:legacyFpPost.rights,status:legacyFpPost.status,
   format:legacyFpPost.format},
 normal:_cleanPost(base({})),
 idempotentFp:approvalFingerprint(twice),
 sentinelJson:JSON.parse(JSON.stringify(once)).channel,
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
        "sha256Hex", "mediaShaHex", "_approvalCanon", "approvalFieldStr",
        "_fpUrl", "approvalFingerprint"])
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
    for k, v in o["fps"].items():
        chk(f"{label} {k} fail-closed (genuine fp nahi)",
            v != o["good"] and not v.startswith("sha256-")
            or k.startswith("rights"))
    # rights malformed -> "red": fingerprint banta hai par genuine se alag
    for k in ["rightsArr", "rightsCase", "rightsUnknown"]:
        chk(f"{label} {k} red-mismatch fp", o["fps"][k] != o["good"])
    chk(f"{label} status array laundering band", o["statusArr"] == "IDEA")
    chk(f"{label} status case laundering band", o["statusCase"] == "IDEA")
    chk(f"{label} asal APPROVED barkarar", o["statusGood"] == "APPROVED")
    chk(f"{label} posted_url array saboot nahi", o["postedArr"] == "")
    chk(f"{label} posted_at array saboot nahi", o["postedAtArr"] == "")
    chk(f"{label} asal posted_url barkarar",
        o["postedGood"] == "https://x.example/p")
    chk(f"{label} rights malformed red", o["rightsMalformed"] == "red")
    chk(f"{label} channel malformed sentinel",
        o["channelMalformed"] == "\ufeff\0malformed-channel")
    chk(f"{label} legacy absent fallback barkarar",
        o["legacy"] == {"title": "Bina title", "channel": "snap",
                        "rights": "yellow", "status": "IDEA",
                        "format": "short", "scheduleDate": ""})
    chk(f"{label} legacy khaali fallback barkarar",
        o["legacyEmpty"] == {"title": "Bina title", "channel": "snap",
                             "rights": "yellow", "status": "IDEA",
                             "format": "short"})
    n = o["normal"]
    chk(f"{label} normal post byte-identical field",
        n["title"] == "Hello" and n["channel"] == "snap"
        and n["rights"] == "green" and n["status"] == "READY"
        and n["format"] == "short" and n["scheduleDate"] == "2026-12-20"
        and n["scheduleTime"] == "10:00"
        and n["media_url"] == "https://x.example/v.mp4")
    chk(f"{label} dobara clean par bhi fail-closed",
        o["idempotentFp"] == "")
    chk(f"{label} sentinel JSON round-trip",
        o["sentinelJson"] == "\ufeff\0malformed-channel")

chk("app.js == deploy/app.js",
    open(os.path.join(ROOT, "app.js"), "rb").read()
    == open(os.path.join(ROOT, "deploy", "app.js"), "rb").read())

print("ALL PASS" if not fails else f"FAILURES: {fails}")
raise SystemExit(1 if fails else 0)
