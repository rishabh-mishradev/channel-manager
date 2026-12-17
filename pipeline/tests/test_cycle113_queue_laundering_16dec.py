"""Cycle113 apply (16 Dec 2026): sanitizeQueue top-level String()/
Number() laundering tha — text=["kaam"]/123/{toString} asal kaam,
when/kind/doneWhen array/object se asal, ts=["123"]/true/-5/Infinity
launder (plan Cycle110 mein band, top-level bacha tha). Mercury audit
(2583 completion token) APPROVE-WITH-TWEAKS: sirf asal string,
ts integer 0..MAX_SAFE_INTEGER, array-form item bahar.
Chalao: python3 pipeline/tests/test_cycle113_queue_laundering_16dec.py"""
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


NORMAL = {"id": "abc123", "text": "RamTech ki reel ka title badlo",
          "status": "pending", "when": "16 Dec, 9:05 am",
          "ts": 1797391500000, "kind": "feature"}
# (naam, input list JS literal, expected list)
CASES = [
    ("normal jaisa tha waisa", f"[{json.dumps(NORMAL)}]", [NORMAL]),
    ("text array launder nahi", '[{id:"a1",text:["asal kaam"]}]', []),
    ("text number launder nahi", '[{id:"a1",text:123}]', []),
    ("text toString object launder nahi",
     '[{id:"a1",text:{toString:()=>"nakli"}}]', []),
    ("text khaali/whitespace bahar", '[{id:"a1",text:"  "}]', []),
    ("array-form item bahar",
     '[[Object.assign([],{text:"kaam"})]]', []),
    ("when array/object/number = khaali",
     '[{id:"a1",text:"kaam",when:["aaj"]},'
     '{id:"a2",text:"kaam2",when:{}},'
     '{id:"a3",text:"kaam3",when:456}]',
     [{"id": "a1", "text": "kaam", "status": "pending", "when": "", "ts": 0},
      {"id": "a2", "text": "kaam2", "status": "pending", "when": "", "ts": 0},
      {"id": "a3", "text": "kaam3", "status": "pending", "when": "", "ts": 0}]),
    ("kind/doneWhen array/object/true gayab, asal string rahe",
     '[{id:"a1",text:"kaam",kind:["feature"],doneWhen:{toString:()=>"ho gaya"}},'
     '{id:"a2",text:"kaam2",kind:true,doneWhen:"16 Dec, 9:06 am"}]',
     [{"id": "a1", "text": "kaam", "status": "pending", "when": "", "ts": 0},
      {"id": "a2", "text": "kaam2", "status": "pending", "when": "", "ts": 0,
       "doneWhen": "16 Dec, 9:06 am"}]),
    ("ts array/string/true/negative/Infinity/fraction = 0, asal rahe",
     '[{id:"a1",text:"k",ts:["123"]},{id:"a2",text:"k",ts:"123"},'
     '{id:"a3",text:"k",ts:true},{id:"a4",text:"k",ts:-5},'
     '{id:"a5",text:"k",ts:Infinity},{id:"a6",text:"k",ts:1.5},'
     '{id:"a7",text:"k",ts:1797391500000}]',
     [{"id": f"a{i}", "text": "k", "status": "pending", "when": "",
       "ts": 1797391500000 if i == 7 else 0} for i in range(1, 8)]),
    ("status done asal, ajnabi = pending",
     '[{id:"a1",text:"k",status:"done"},{id:"a2",text:"k",status:["done"]}]',
     [{"id": "a1", "text": "k", "status": "done", "when": "", "ts": 0},
      {"id": "a2", "text": "k", "status": "pending", "when": "", "ts": 0}]),
]

for label, rel in [("app.js", "app.js"), ("deploy/app.js", "deploy/app.js")]:
    src = open(os.path.join(ROOT, rel), encoding="utf-8").read()
    chk(f"{label} purana String-launder gaya",
        'String(x.text||"")' not in src and "ts:Number(x.ts)||0" not in src)
    m = re.search(r"function sanitizeQueue\(q\)\{.*?\n\}\n", src, re.S)
    chk(f"{label} sanitizeQueue mila", bool(m))
    if not m:
        continue
    js = ("const uid=()=>'fresh1';\n"
          "const isCleanId=id=>typeof id==='string'"
          "&&/^[A-Za-z0-9_-]{1,64}$/.test(id);\n"
          "const cleanId=id=>isCleanId(id)?id:uid();\n"
          + m.group(0) + "\n"
          "const CASES=[" + ",".join(c[1] for c in CASES) + "];\n"
          "console.log(JSON.stringify(CASES.map(c=>sanitizeQueue(c))));\n")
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
