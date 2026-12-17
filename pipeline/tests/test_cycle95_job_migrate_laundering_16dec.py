"""Cycle95 apply (16 Dec 2026): generation_jobs migrate ka String()
laundering band. Pehle title=["Hello"], generation_kind=["photo_post"],
generation_status=["ready"], media_url=[url] clean hokar asal ban jate
the — postMedia job media ko approvalFingerprint mein bandhta hai aur
mediaShaHex job 'ready' ko lifecycleOk maanta hai, isliye malformed job
laundered media + nakli ready de sakta tha. channel="evil" chup-chaap
"snap", channel=["ramtech"] array hi reh jata tha.
Mercury audit (2756 completion token): verdict READY, shartein — lines
malformed par sentinel list, generation_kind/status fallback sirf
primary absent/null/"" par, sirf generation_jobs branch, regression
test. Normal all-string job byte-identical.
Chalao: python3 pipeline/tests/test_cycle95_job_migrate_laundering_16dec.py"""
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
const job=e=>migrate({posts:[],generation_jobs:[Object.assign(
 {id:'j1',post_id:'p1',channel:'ramtech',title:'Hello',script:'s',
  description:'d',caption:'c',generation_kind:'reel',
  generation_status:'ready',status:'ready',requested_at:'2026-12-16',
  source:'src',media_url:'https://x.example/v.mp4',media_bucket:'bkt',
  media_path:'a/v.mp4',video_url:'https://x.example/v.mp4',
  audio_url:'https://x.example/a.mp3',thumbnail_url:'https://x.example/t.jpg',
  lyrics:'la',lines:['line1','line2'],reel_kind:'song',
  thumbnail_title:'tt',image_prompt:'ip',topic:'tp',
  generation_lifecycle:'ready',route:'kaggle'},e)]}).generation_jobs[0];
const good=job({});
const sparse=[]; sparse[1]='line2';
const malformed={
 channelEvil:job({channel:'evil'}),channelArr:job({channel:['ramtech']}),
 titleArr:job({title:['Hello']}),kindArr:job({generation_kind:['photo_post']}),
 kindArrFallback:job({generation_kind:['photo_post'],kind:'reel'}),
 kindFallbackMalformed:job({generation_kind:'',kind:['photo_post']}),
 statusArr:job({generation_status:['ready']}),
 statusArrFallback:job({generation_status:['ready'],status:'queued'}),
 lifecycleArr:job({generation_lifecycle:['ready']}),
 mediaArr:job({media_url:['https://x.example/v.mp4']}),
 videoArr:job({video_url:['https://x.example/v.mp4']}),
 thumbArr:job({thumbnail_url:['https://x.example/t.jpg']}),
 linesMixed:job({lines:[['line1'],123,null]}),
 linesString:job({lines:'line1'}),linesSparse:job({lines:sparse}),
 routeArr:job({route:['kaggle']}),scriptNum:job({script:123}),
};
const absent=job({channel:'',title:null,generation_kind:'',kind:'song',
 generation_status:'',status:'queued',lines:undefined,media_url:''});
const once=job({channel:'evil',generation_status:['ready'],
 media_url:['https://x.example/v.mp4'],lines:[123]});
const twice=migrate({posts:[],generation_jobs:[once]}).generation_jobs[0];
console.log(JSON.stringify({good,malformed,absent,twice,
 sentinelMediaResolved:safeMediaUrl(once.media_url)}));
"""


def run_js(app_path):
    src = open(app_path, encoding="utf-8").read()
    mig = grab(src, "migrate")
    mig = mig[:mig.index("\nlet db;")]
    extract = HEAD + "\n".join(
        [grab_const(src, n) for n in
         ["isCleanId", "cleanId", "cleanBucket", "cleanObjectPath",
          "truthyUsed", "_objs"]] +
        [grab(src, n) for n in [
            "cleanApprovalRecords", "_cleanFpStr", "_cleanMediaUrlField",
            "_cleanChannelField", "_cleanRightsField", "_cleanFormatField",
            "_cleanStatusField", "_cleanPlatformField", "_cleanScheduleDate",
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
    g, m = o["good"], o["malformed"]
    chk(f"{label} normal job barkarar",
        g["channel"] == "ramtech" and g["title"] == "Hello"
        and g["generation_kind"] == "reel" and g["status"] == "ready"
        and g["media_url"] == "https://x.example/v.mp4"
        and g["lines"] == ["line1", "line2"] and g["route"] == "kaggle")
    chk(f"{label} channel evil snap nahi, sentinel",
        m["channelEvil"]["channel"] == "\ufeff\0malformed-channel")
    chk(f"{label} channel array sentinel (array nahi bacha)",
        m["channelArr"]["channel"] == "\ufeff\0malformed-channel")
    chk(f"{label} title array laundering band", m["titleArr"]["title"] == SENT)
    chk(f"{label} generation_kind array sentinel",
        m["kindArr"]["generation_kind"] == SENT)
    chk(f"{label} malformed kind par fallback nahi",
        m["kindArrFallback"]["generation_kind"] == SENT)
    chk(f"{label} khaali kind + malformed fallback sentinel",
        m["kindFallbackMalformed"]["generation_kind"] == SENT)
    chk(f"{label} generation_status array ready nahi",
        m["statusArr"]["generation_status"] == SENT
        and m["statusArr"]["status"] == SENT)
    chk(f"{label} malformed status par fallback nahi",
        m["statusArrFallback"]["generation_status"] == SENT)
    chk(f"{label} lifecycle array ready nahi",
        m["lifecycleArr"]["generation_lifecycle"] == SENT)
    chk(f"{label} media_url array sentinel",
        m["mediaArr"]["media_url"] == "\ufeff\0malformed-media-url")
    chk(f"{label} video_url array sentinel",
        m["videoArr"]["video_url"] == "\ufeff\0malformed-media-url")
    chk(f"{label} thumbnail_url array sentinel",
        m["thumbArr"]["thumbnail_url"] == "\ufeff\0malformed-media-url")
    chk(f"{label} sentinel media resolved nahi hota",
        o["sentinelMediaResolved"] == "")
    chk(f"{label} lines mixed sentinel list",
        m["linesMixed"]["lines"] == ["\ufeff\0malformed-lines"])
    chk(f"{label} lines string sentinel list",
        m["linesString"]["lines"] == ["\ufeff\0malformed-lines"])
    chk(f"{label} lines sparse sentinel list",
        m["linesSparse"]["lines"] == ["\ufeff\0malformed-lines"])
    chk(f"{label} route array sentinel", m["routeArr"]["route"] == SENT)
    chk(f"{label} script number sentinel", m["scriptNum"]["script"] == SENT)
    a = o["absent"]
    chk(f"{label} absent/null/khaali legacy fallback barkarar",
        a["channel"] == "snap" and a["title"] == ""
        and a["generation_kind"] == "song" and a["status"] == "queued"
        and a["generation_status"] == "queued" and a["lines"] == []
        and a["media_url"] == "")
    chk(f"{label} dobara migrate par bhi fail-closed",
        o["twice"]["channel"] == "\ufeff\0malformed-channel"
        and o["twice"]["generation_status"] == SENT
        and o["twice"]["lines"] == ["\ufeff\0malformed-lines"])

chk("app.js == deploy/app.js",
    open(os.path.join(ROOT, "app.js"), "rb").read()
    == open(os.path.join(ROOT, "deploy", "app.js"), "rb").read())

print("ALL PASS" if not fails else f"FAILURES: {fails}")
raise SystemExit(1 if fails else 0)
