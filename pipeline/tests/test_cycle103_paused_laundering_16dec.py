"""Cycle103 apply (16 Dec 2026): paused laundering band.
Pehle migrate paused raw pass-through tha — {snap:"false"} ya
{snap:["false"],evil:true} ya paused=["snap"] zinda rehta tha aur
truthiness consumer string "false" par bhi channel ruka dikhate the;
health repair !! se "false" ko hamesha ke liye true bana deta tha.
Mercury audit (1892 completion token): Medium, APPROVE-WITH-TWEAKS.
Fix: _cleanPaused sirf asal channel + strict true rakhta hai,
false/absent ek barabar; health repair ===true, fixed[] mein report.
Chalao: python3 pipeline/tests/test_cycle103_paused_laundering_16dec.py"""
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
const out={
 good:_cleanPaused({snap:true,ramtech:false,editing:true}),
 strFalse:_cleanPaused({snap:"false"}),
 strTrue:_cleanPaused({snap:"true"}),
 arrVal:_cleanPaused({snap:["false"],evil:true,ramtech:true}),
 arrForm:_cleanPaused(["snap"]),
 num:_cleanPaused({snap:1,ramtech:0}),
 absent:_cleanPaused(undefined),
 nul:_cleanPaused(null),
 empty:_cleanPaused({}),
};
console.log(JSON.stringify(out));
"""


def run_js(app_path):
    src = open(app_path, encoding="utf-8").read()
    ch = src[src.index("const CHANNELS"):src.index("\n};", src.index("const CHANNELS")) + 3]
    i = src.index("function _cleanPaused(")
    helper = src[i:src.index("\nfunction ", i + 1)]
    extract = ch + "\n" + helper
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
    return json.loads(r.stdout), src


for label, path in [("app.js", os.path.join(ROOT, "app.js")),
                    ("deploy/app.js", os.path.join(ROOT, "deploy", "app.js"))]:
    o, src = run_js(path)
    chk(f"{label} asal true barkarar, false drop",
        o["good"] == {"snap": True, "editing": True})
    chk(f"{label} string false/true pause nahi banata",
        o["strFalse"] == {} and o["strTrue"] == {})
    chk(f"{label} array value + ajnabi key saaf, asal true bacha",
        o["arrVal"] == {"ramtech": True})
    chk(f"{label} array form/number/absent/null/khaali -> {{}}",
        o["arrForm"] == {} and o["num"] == {} and o["absent"] == {}
        and o["nul"] == {} and o["empty"] == {})
    chk(f"{label} migrate _cleanPaused use karta hai",
        "paused:_cleanPaused(d.paused)" in src)
    chk(f"{label} health repair !! laundering band",
        "db.paused[k]=!!db.paused[k]" not in src
        and "db.paused[k]=db.paused[k]===true" in src)

chk("app.js == deploy/app.js",
    open(os.path.join(ROOT, "app.js"), "rb").read()
    == open(os.path.join(ROOT, "deploy", "app.js"), "rb").read())

print("ALL PASS" if not fails else f"FAILURES: {fails}")
raise SystemExit(1 if fails else 0)
