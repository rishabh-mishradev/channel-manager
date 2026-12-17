"""Cycle114 apply (16 Dec 2026): loadHealthSnapshot mein db=[]/"nakli"
truthy hokar pass, fixes=[123,{}] ginati badhate, when={} "[object
Object]", fixes=[] par bhi rollback data badal deta tha. Mercury audit
(1400 completion token) APPROVE-WITH-TWEAKS: plain-object s/db, fixes
sirf non-empty asal string >=1, when sirf string; Muse sudhaar db mein
posts/reels array zaroori.
Chalao: python3 pipeline/tests/test_cycle114_health_snapshot_laundering_16dec.py"""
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


DB = {"posts": [{"id": "p1"}], "replies": []}
NORMAL = {"when": "16 Dec, 9:10 am", "fixes": ["asal fix"], "db": DB,
          "queue": [], "aiQueue": []}
# (naam, stored JSON string, expected)
CASES = [
    ("normal jaisa tha waisa", json.dumps(NORMAL), NORMAL),
    ("db array bahar", json.dumps({"db": [], "fixes": ["a"]}), None),
    ("db string bahar", json.dumps({"db": "nakli", "fixes": ["a"]}), None),
    ("db khaali object bahar", json.dumps({"db": {}, "fixes": ["a"]}), None),
    ("db posts string bahar",
     json.dumps({"db": {"posts": "x"}, "fixes": ["a"]}), None),
    ("db reels array chalega",
     json.dumps({"when": "aaj", "db": {"reels": []}, "fixes": ["a"]}),
     {"when": "aaj", "fixes": ["a"], "db": {"reels": []}}),
    ("fixes khaali bahar", json.dumps({"db": DB, "fixes": []}), None),
    ("fixes number/object/whitespace bahar, asal rahe",
     json.dumps({"when": "aaj", "db": DB,
                 "fixes": [123, {}, "  ", "asal"]}),
     {"when": "aaj", "fixes": ["asal"], "db": DB}),
    ("fixes sirf nakli bahar",
     json.dumps({"db": DB, "fixes": [123, {}]}), None),
    ("when object/number/khaali = pata nahi",
     json.dumps({"when": {}, "db": DB, "fixes": ["a"]}),
     {"when": "pata nahi", "fixes": ["a"], "db": DB}),
    ("queue/aiQueue nakli gayab, ajnabi key bahar",
     json.dumps({"when": "aaj", "db": DB, "fixes": ["a"],
                 "queue": "x", "aiQueue": 5, "evil": 1}),
     {"when": "aaj", "fixes": ["a"], "db": DB}),
    ("top-level array/string/null bahar", "[]", None),
    ("kharab JSON bahar", "{nahi", None),
    ("kuch stored nahi bahar", None, None),
]

for label, rel in [("app.js", "app.js"), ("deploy/app.js", "deploy/app.js")]:
    src = open(os.path.join(ROOT, rel), encoding="utf-8").read()
    chk(f"{label} purana truthy-db gaya",
        "if(s&&s.db&&Array.isArray(s.fixes)) return s;" not in src)
    m = re.search(r"function loadHealthSnapshot\(\)\{.*?\n\}\n", src, re.S)
    chk(f"{label} loadHealthSnapshot mila", bool(m))
    if not m:
        continue
    js = ("const HEALTH_SNAP_KEY='k';\nlet _stored=null;\n"
          "const localStorage={getItem:()=>_stored};\n"
          + m.group(0) + "\n"
          "const CASES=" + json.dumps([c[1] for c in CASES]) + ";\n"
          "console.log(JSON.stringify(CASES.map(c=>"
          "{_stored=c;return loadHealthSnapshot();})));\n")
    with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as f:
        f.write(js)
        path = f.name
    out = subprocess.run(["node", path], capture_output=True, text=True, encoding="utf-8")
    os.unlink(path)
    chk(f"{label} node chala", out.returncode == 0)
    if out.returncode != 0:
        print(out.stderr[:500])
        continue
    got = json.loads(out.stdout)
    for (name, _inp, exp), g in zip(CASES, got):
        chk(f"{label} {name}", g == exp)
        if g != exp:
            print("  expected:", exp, "\n  got:     ", g)

chk("app.js == deploy/app.js identical",
    open(os.path.join(ROOT, "app.js"), "rb").read()
    == open(os.path.join(ROOT, "deploy/app.js"), "rb").read())

print(f"\n{'ALL PASS' if not fails else 'FAILURES: ' + str(fails)}")
raise SystemExit(1 if fails else 0)
