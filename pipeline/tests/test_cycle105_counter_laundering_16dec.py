"""Cycle105 apply (16 Dec 2026): crash/retry counter laundering band.
Pehle migrate/_cleanPost crash_requeue_count/retry_count raw pass
karte the — "0"/["0"]/true/-5/1.5/null zinda sync ho jate the.
Backend supabase_sync _safe_counter fail-closed hai (None=0, asal
int>=0 wahi, corrupt=cap 3 blocked). JS mein corrupt ko 0 karna
blocked job ko fresh retry deta (laundering), isliye _cleanCounter
python parity rakhta hai: null/undefined 0, valid int wahi, baaki 3.
Mercury audit (2130 completion token): Approve, medium-high.
Chalao: python3 pipeline/tests/test_cycle105_counter_laundering_16dec.py"""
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
 zero:_cleanCounter(0), one:_cleanCounter(1), cap:_cleanCounter(3),
 big:_cleanCounter(99), floatInt:_cleanCounter(2.0),
 absent:_cleanCounter(undefined), nul:_cleanCounter(null),
 strZero:_cleanCounter("0"), arrZero:_cleanCounter(["0"]),
 boolT:_cleanCounter(true), boolF:_cleanCounter(false),
 neg:_cleanCounter(-5), frac:_cleanCounter(1.5),
 nan:_cleanCounter(NaN), inf:_cleanCounter(Infinity),
 obj:_cleanCounter({valueOf:()=>0}),
};
console.log(JSON.stringify(out));
"""


def run_js(app_path):
    src = open(app_path, encoding="utf-8").read()
    i = src.index("function _cleanCounter(")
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
    chk(f"{label} valid int byte-identical (0/1/3/99/2.0)",
        o["zero"] == 0 and o["one"] == 1 and o["cap"] == 3
        and o["big"] == 99 and o["floatInt"] == 2)
    chk(f"{label} absent/null -> 0 (python None parity)",
        o["absent"] == 0 and o["nul"] == 0)
    chk(f"{label} corrupt str/array/bool -> cap 3, fresh 0 nahi",
        o["strZero"] == 3 and o["arrZero"] == 3
        and o["boolT"] == 3 and o["boolF"] == 3)
    chk(f"{label} negative/frac/NaN/Infinity/object -> cap 3",
        o["neg"] == 3 and o["frac"] == 3 and o["nan"] == 3
        and o["inf"] == 3 and o["obj"] == 3)
    chk(f"{label} chaaro jagah _cleanCounter, raw pass-through band",
        src.count("_cleanCounter(x.crash_requeue_count)") == 1
        and src.count("_cleanCounter(x.retry_count)") == 1
        and src.count("_cleanCounter(j.crash_requeue_count)") == 1
        and src.count("_cleanCounter(j.retry_count)") == 1
        and "===undefined?0:" not in src.split("crash_requeue_count")[1][:60])

chk("app.js == deploy/app.js",
    open(os.path.join(ROOT, "app.js"), "rb").read()
    == open(os.path.join(ROOT, "deploy", "app.js"), "rb").read())

print("ALL PASS" if not fails else f"FAILURES: {fails}")
raise SystemExit(1 if fails else 0)
