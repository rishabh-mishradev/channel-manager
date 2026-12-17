"""Cycle101 apply (16 Dec 2026): runtime reader String() laundering
band. Pehle media_url=["https://.../x.mp4"] safeMediaUrl se asal URL,
generation_status=["done"]/lifecycle=["ready"] genLifecycle se nakli
"Ready", media_url=[url] truthy hasMedia, rawLc ["ready"]
lifecycleOk, asset_sha256=[sha] asal pehchan, reason_code=["EXACT"]
exact_blocked, effect_id=["beat_pop"] blocked ban jata tha.
Mercury audit (3431 completion token): HIGH, APPROVE ek tweak ke
saath — malformed status skip karke agla asal string, sab malformed
toh ""; 4 auxiliary reader bhi isi cycle mein. Muse sudhaar:
sha/rcOf/effect par sentinel fail-closed (cleared na gina jaye,
kharab SHA saboot mite nahi), mediaUrlExpired non-string par true
(play saboot nahi), hasMedia safeMediaUrl se.
Normal string vyavhaar barkarar.
Chalao: python3 pipeline/tests/test_cycle101_runtime_reader_laundering_16dec.py"""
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
const location={href:"https://example.com/"};
let db={assetRegistry:[],generation_jobs:[]};
"""

CASES = r"""
const U='https://cdn.example/x.mp4';
const out={
 goodUrl:safeMediaUrl(U), badUrlArr:safeMediaUrl([U]),
 badUrlObj:safeMediaUrl({toString:()=>U}), badUrlNum:safeMediaUrl(123),
 goodReady:genLifecycle({generation_status:'done',media_url:U},{status:'READY'}),
 badStatusArr:genLifecycle({generation_status:['done'],media_url:U},{status:'READY'}),
 badLcArr:genLifecycle({generation_status:'done',generation_lifecycle:['ready'],media_url:U},null),
 badMediaArr:genLifecycle({generation_status:'done',media_url:[U]},{status:'READY'}),
 skipMalformed:genLifecycle({song_wait_status:['waiting'],generation_status:'queued'},null),
 goodQueued:genLifecycle({generation_status:'queued'},null),
 expGood:mediaUrlExpired(U), expArr:mediaUrlExpired([U+'?exp=1']),
 expNull:mediaUrlExpired(null), expPast:mediaUrlExpired(U+'?exp=1'),
 effGood:effectCooldownStatus([{effect_id:'beat_pop'}]),
 effBad:effectCooldownStatus([{effect_id:['beat_pop']}]),
 novGood:noveltyStats({noveltyLedger:[],noveltyReservations:[],
   noveltyEvents:[{channel:'snap',event_type:'NOVELTY_CHECKED',reason_code:'EXACT'}]}).snap,
 novBad:noveltyStats({noveltyLedger:[],noveltyReservations:[],
   noveltyEvents:[{channel:'snap',event_type:'NOVELTY_CHECKED',reason_code:['EXACT']}]}).snap,
};
console.log(JSON.stringify(out));
"""


def run_js(app_path):
    src = open(app_path, encoding="utf-8").read()
    eff = src[src.index("const EFFECT_COOLDOWN_WINDOW"):
              src.index("const PLATFORM_HI")]
    extract = HEAD + eff + "\n".join(
        grab(src, n) for n in ["effectCooldownStatus", "safeMediaUrl",
                               "genLifecycle", "mediaUrlExpired",
                               "noveltyStats"])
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
    chk(f"{label} normal URL/Ready/Queued barkarar",
        o["goodUrl"] == "https://cdn.example/x.mp4"
        and o["goodReady"] == "Ready" and o["goodQueued"] == "Queued")
    chk(f"{label} malformed media_url asal nahi (array/object/number)",
        o["badUrlArr"] == "" and o["badUrlObj"] == "" and o["badUrlNum"] == "")
    chk(f"{label} malformed status/lifecycle/media se Ready nahi",
        o["badStatusArr"] != "Ready" and o["badLcArr"] != "Ready"
        and o["badMediaArr"] == "QAFailed")
    chk(f"{label} malformed skip, agla asal status (Mercury tweak)",
        o["skipMalformed"] == "Queued")
    chk(f"{label} mediaUrlExpired: asal fresh false, malformed/null/past true",
        o["expGood"] is False and o["expArr"] is True
        and o["expNull"] is True and o["expPast"] is True)
    chk(f"{label} effect cooldown: asal blocked, malformed asal id nahi",
        o["effGood"]["blocked_effect_ids"] == ["beat_pop"]
        and "beat_pop" not in o["effBad"]["blocked_effect_ids"])
    chk(f"{label} novelty rcOf: asal EXACT blocked, malformed na blocked na cleared",
        o["novGood"]["exact_blocked"] == 1
        and o["novBad"]["exact_blocked"] == 0 and o["novBad"]["cleared"] == 0)

chk("app.js == deploy/app.js",
    open(os.path.join(ROOT, "app.js"), "rb").read()
    == open(os.path.join(ROOT, "deploy", "app.js"), "rb").read())

print("ALL PASS" if not fails else f"FAILURES: {fails}")
raise SystemExit(1 if fails else 0)
