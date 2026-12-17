"""Cycle104 apply (16 Dec 2026): updatedAt laundering band.
Pehle migrate updatedAt raw pass-through tha — ["2999-..."] array
sync jeet jata tha, Date.parse(array) se CAS token saal 2999 ka
banta tha, status slice().replace() crash karta tha; number/bool
crash, "zzz" garbage string har ISO se badi. Mercury audit
(2478 completion token): High, APPROVE-WITH-TWEAKS — offset wala
samay normalize karo warna string-compare galat jeetega.
Fix: _cleanUpdatedAt sirf asal ISO string, toISOString normalize,
baaki ""; migrate + casRebase + syncOnce teeno jagah.
Chalao: python3 pipeline/tests/test_cycle104_updatedat_laundering_16dec.py"""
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
 appMillis:_cleanUpdatedAt("2026-12-16T08:20:25.123Z"),
 pySeconds:_cleanUpdatedAt("2026-12-16T08:20:25Z"),
 lowerZ:_cleanUpdatedAt("2026-12-16T08:20:25z"),
 offset:_cleanUpdatedAt("2026-12-16T13:50:25+05:30"),
 arrFuture:_cleanUpdatedAt(["2999-01-01T00:00:00.000Z"]),
 num:_cleanUpdatedAt(29990101),
 bool:_cleanUpdatedAt(true),
 obj:_cleanUpdatedAt({toString:()=>"2999-01-01T00:00:00Z"}),
 garbage:_cleanUpdatedAt("zzz"),
 dateOnly:_cleanUpdatedAt("2026-12-16"),
 badMonth:_cleanUpdatedAt("2026-13-01T00:00:00Z"),
 absent:_cleanUpdatedAt(undefined),
 nul:_cleanUpdatedAt(null),
 empty:_cleanUpdatedAt(""),
};
console.log(JSON.stringify(out));
"""


def run_js(app_path):
    src = open(app_path, encoding="utf-8").read()
    i = src.index("function _cleanUpdatedAt(")
    helper = src[i:src.index("\nfunction ", i + 1)]
    with tempfile.TemporaryDirectory() as td:
        ef = os.path.join(td, "extract.js")
        cf = os.path.join(td, "cases.js")
        open(ef, "w", encoding="utf-8").write(helper)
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
    chk(f"{label} app millis-Z byte-identical",
        o["appMillis"] == "2026-12-16T08:20:25.123Z")
    chk(f"{label} python seconds-Z wahi pal .000Z",
        o["pySeconds"] == "2026-12-16T08:20:25.000Z")
    chk(f"{label} lowercase z + offset normalize",
        o["lowerZ"] == "2026-12-16T08:20:25.000Z"
        and o["offset"] == "2026-12-16T08:20:25.000Z")
    chk(f"{label} array/number/bool/object -> khaali",
        o["arrFuture"] == "" and o["num"] == "" and o["bool"] == ""
        and o["obj"] == "")
    chk(f"{label} garbage/date-only/bad-month/absent/null/khaali -> khaali",
        o["garbage"] == "" and o["dateOnly"] == "" and o["badMonth"] == ""
        and o["absent"] == "" and o["nul"] == "" and o["empty"] == "")
    chk(f"{label} migrate _cleanUpdatedAt use karta hai",
        "updatedAt:_cleanUpdatedAt(d.updatedAt)" in src)
    chk(f"{label} casRebase raw String compare band",
        'result[key]=String(loc||"")>String(fre||"")?loc:fre' not in src
        and "const cl=_cleanUpdatedAt(loc),cf=_cleanUpdatedAt(fre)" in src)
    chk(f"{label} syncOnce cloud/local saaf karke padhta hai",
        "const cloudAt=_cleanUpdatedAt(cloudData&&cloudData.updatedAt)" in src
        and "let localAt=_cleanUpdatedAt(db.updatedAt)" in src)

chk("app.js == deploy/app.js",
    open(os.path.join(ROOT, "app.js"), "rb").read()
    == open(os.path.join(ROOT, "deploy", "app.js"), "rb").read())

print("ALL PASS" if not fails else f"FAILURES: {fails}")
raise SystemExit(1 if fails else 0)
