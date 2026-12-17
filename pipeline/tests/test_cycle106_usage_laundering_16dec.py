"""Cycle106 apply (16 Dec 2026): usage ginati laundering band.
Pehle migrate usage raw pass karta tha — array form countUse ke named
prop JSON mein uda deta tha, calls=["999"]/"999"/true countUse ++ se
asal ginati bante the, last=["..."]/123 quota screen crash karta tha,
last="zzz" har max-merge jeet jata tha; casMergeUsage Number() se
wahi laundering karta tha. Mercury audit (3290 completion token)
APPROVE-WITH-TWEAKS: malformed entry drop, calls sirf asal int>=0
(string "999" bhi 0 — python se jaan-boojh kar sakht divergence,
asal lekhak hamesha number likhte hain), last sirf asal ISO.
Chalao: python3 pipeline/tests/test_cycle106_usage_laundering_16dec.py"""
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


CASES = r"""
const casClone=v=>JSON.parse(JSON.stringify(v));
const out={
 normal:_cleanUsage({Groq:{calls:5,last:"2026-12-16T01:02:03.000Z"}}),
 arrayForm:_cleanUsage([{calls:5}]),
 str:_cleanUsage("x"), nul:_cleanUsage(null),
 badCalls:_cleanUsage({A:{calls:["999"],last:""},B:{calls:"999",last:""},
  C:{calls:true,last:""},D:{calls:-5,last:""},E:{calls:1.5,last:""},
  F:{calls:0,last:""}}),
 badLast:_cleanUsage({A:{calls:1,last:["2026-12-16T01:02:03.000Z"]},
  B:{calls:1,last:123},C:{calls:1,last:"zzz"},
  D:{calls:1,last:"2026-12-16T06:32:03+05:30"}}),
 badEntry:_cleanUsage({A:"x",B:[1],C:null,D:{calls:2,last:""}}),
 proto:_cleanUsage(JSON.parse('{"__proto__":{"calls":9},"Groq":{"calls":1,"last":""}}')),
 extra:_cleanUsage({Groq:{calls:3,last:"",note:"rakho"}}),
 mergeNormal:casMergeUsage({Groq:{calls:5,last:"2026-12-16T01:00:00.000Z"}},
  {Groq:{calls:7,last:"2026-12-16T02:00:00.000Z"}},
  {Groq:{calls:6,last:"2026-12-16T01:30:00.000Z"}}),
 mergeLaunder:casMergeUsage({Groq:{calls:0,last:""}},
  {Groq:{calls:["999"],last:["2999-01-01T00:00:00.000Z"]}},
  {Groq:{calls:6,last:"2026-12-16T01:30:00.000Z"}}),
 mergeNeg:casMergeUsage({Groq:{calls:10,last:""}},
  {Groq:{calls:0,last:""}},{Groq:{calls:3,last:""}}),
 mergeFreshBad:casMergeUsage({},{},
  {Groq:{calls:"999",last:"zzz"},Bad:"x"}),
};
console.log(JSON.stringify(out));
"""


def extract(src, marker):
    i = src.index(marker)
    return src[i:src.index("\nfunction ", i + 1)]


def run_js(app_path):
    src = open(app_path, encoding="utf-8").read()
    helpers = "\n".join([
        extract(src, "function _cleanUpdatedAt("),
        extract(src, "function _cleanUsageCalls("),
        extract(src, "function _cleanUsage("),
        extract(src, "function casMergeUsage("),
    ])
    with tempfile.TemporaryDirectory() as td:
        ef = os.path.join(td, "extract.js")
        cf = os.path.join(td, "cases.js")
        open(ef, "w", encoding="utf-8").write(helpers)
        open(cf, "w", encoding="utf-8").write(
            "const fs=require('fs');eval(fs.readFileSync(process.argv[2],'utf8'));\n"
            + CASES)
        r = subprocess.run(["node", cf, ef], capture_output=True,
                           text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout), src


for label, path in [("app.js", os.path.join(ROOT, "app.js")),
                    ("deploy/app.js", os.path.join(ROOT, "deploy", "app.js"))]:
    o, src = run_js(path)
    chk(f"{label} normal entry byte-identical",
        o["normal"] == {"Groq": {"calls": 5,
                                 "last": "2026-12-16T01:02:03.000Z"}})
    chk(f"{label} array/string/null usage -> {{}}",
        o["arrayForm"] == {} and o["str"] == {} and o["nul"] == {})
    chk(f"{label} corrupt calls -> 0, asal 0 barkarar",
        all(o["badCalls"][k]["calls"] == 0 for k in "ABCDEF"))
    chk(f"{label} corrupt last -> \"\", offset ISO normalize",
        o["badLast"]["A"]["last"] == "" and o["badLast"]["B"]["last"] == ""
        and o["badLast"]["C"]["last"] == ""
        and o["badLast"]["D"]["last"] == "2026-12-16T01:02:03.000Z")
    chk(f"{label} malformed entry drop, asal entry barkarar",
        o["badEntry"] == {"D": {"calls": 2, "last": ""}})
    chk(f"{label} __proto__ key drop, prototype saaf",
        o["proto"] == {"Groq": {"calls": 1, "last": ""}})
    chk(f"{label} extra field barkarar",
        o["extra"] == {"Groq": {"calls": 3, "last": "", "note": "rakho"}})
    chk(f"{label} CAS merge normal delta+last max",
        o["mergeNormal"] == {"Groq": {"calls": 8,
                                      "last": "2026-12-16T02:00:00.000Z"}})
    chk(f"{label} CAS merge laundering band (calls/last)",
        o["mergeLaunder"] == {"Groq": {"calls": 6,
                                       "last": "2026-12-16T01:30:00.000Z"}})
    chk(f"{label} CAS merge negative clamp 0",
        o["mergeNeg"]["Groq"]["calls"] == 0)
    chk(f"{label} CAS fresh corrupt saaf, malformed drop",
        o["mergeFreshBad"] == {"Groq": {"calls": 0, "last": ""}})
    chk(f"{label} migrate _cleanUsage, raw pass-through band",
        "usage:_cleanUsage(d.usage)" in src
        and 'usage:(d.usage&&typeof d.usage==="object")' not in src
        and "Number(info.calls)" not in src)

chk("app.js == deploy/app.js",
    open(os.path.join(ROOT, "app.js"), "rb").read()
    == open(os.path.join(ROOT, "deploy", "app.js"), "rb").read())

print("ALL PASS" if not fails else f"FAILURES: {fails}")
raise SystemExit(1 if fails else 0)
