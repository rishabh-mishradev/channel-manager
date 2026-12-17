"""Cycle107 apply (16 Dec 2026): nightlyAnalytics/WinnerFlop/Posting
array-form laundering band. Pehle migrate mein typeof []==="object"
se array pass ho jata tha (sibling nightlyAnalyticsLearning/
ResearchBriefs par !Array.isArray pehle se tha, ye teen chhoote
the), named prop JSON sync mein ud jate the; pack import koi bhi
truthy (string/array/number) le leta tha. Mercury audit (2584
completion token) APPROVE-WITH-TWEAKS: asal lekhak plain dict
likhta hai, fallback null (seed null), import malformed par purana
data barkarar, reader card par bhi Array guard.
Chalao: python3 pipeline/tests/test_cycle107_nightly_array_laundering_16dec.py"""
import json
import os
import re
import subprocess
import tempfile

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
fails = []


def chk(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


FIELDS = ["nightlyAnalytics", "nightlyWinnerFlop", "nightlyPosting"]
PACK = [("analytics", "nightlyAnalytics"), ("winnerFlop", "nightlyWinnerFlop"),
        ("posting", "nightlyPosting")]

for label, rel in [("app.js", "app.js"), ("deploy/app.js", "deploy/app.js")]:
    src = open(os.path.join(ROOT, rel), encoding="utf-8").read()
    for f in FIELDS:
        chk(f"{label} migrate {f} !Array.isArray guard",
            f'!Array.isArray(d.{f})' in src
            and f'{f}:(d.{f}&&typeof d.{f}==="object")?d.{f}:null' not in src)
    for pk, f in PACK:
        chk(f"{label} pack import {pk} plain-object hi",
            f'pack.{pk}&&typeof pack.{pk}==="object"&&!Array.isArray(pack.{pk})'
            in src and f"if(pack.{pk}) db.{f}=pack.{pk};" not in src)
    chk(f"{label} reader card Array guard",
        'typeof a!=="object"||Array.isArray(a)' in src
        and '!Array.isArray(wf)' in src)

    # migrate guard expression asal source se nikaal kar node mein parkho
    exprs = {}
    for f in FIELDS:
        m = re.search(rf"{f}:\((.+?)\)\?d\.{f}:null", src)
        exprs[f] = m.group(1) if m else None
    chk(f"{label} guard expression mile", all(exprs.values()))
    if all(exprs.values()):
        js = "const d=JSON.parse(process.argv[2]);"
        for f in FIELDS:
            js += f"const g_{f}=({exprs[f]})?d.{f}:null;"
        js += ("console.log(JSON.stringify({"
               + ",".join(f"{f}:g_{f}" for f in FIELDS) + "}));")
        cases = [
            ("normal dict byte-identical",
             {f: {"range": ["a", "b"], "enough_data": True} for f in FIELDS},
             {f: {"range": ["a", "b"], "enough_data": True} for f in FIELDS}),
            ("array form -> null",
             {f: [{"enough_data": True}] for f in FIELDS},
             {f: None for f in FIELDS}),
            ("string/number/true -> null",
             {"nightlyAnalytics": "x", "nightlyWinnerFlop": 123,
              "nightlyPosting": True},
             {f: None for f in FIELDS}),
            ("null/absent -> null", {}, {f: None for f in FIELDS}),
        ]
        for name, inp, want in cases:
            with tempfile.NamedTemporaryFile(
                    "w", suffix=".js", encoding="utf-8", delete=False) as tf:
                tf.write(js)
                path = tf.name
            r = subprocess.run(["node", path, json.dumps(inp)],
                               capture_output=True, text=True, encoding="utf-8")
            os.unlink(path)
            got = json.loads(r.stdout) if r.returncode == 0 else None
            chk(f"{label} {name}", got == want)

chk("app.js == deploy/app.js",
    open(os.path.join(ROOT, "app.js"), "rb").read()
    == open(os.path.join(ROOT, "deploy", "app.js"), "rb").read())

print("ALL PASS" if not fails else f"FAILURES: {fails}")
raise SystemExit(1 if fails else 0)
