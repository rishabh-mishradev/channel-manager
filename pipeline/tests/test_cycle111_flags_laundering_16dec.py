"""Cycle111 apply (16 Dec 2026): sanitizeFlags mein !! laundering tha —
kill="false" kill switch CHALU, flag "false" feature chalu, log
from="false" rollback ON par, when/by String-launder. Mercury audit
(2284 completion token) APPROVE-WITH-TWEAKS: sirf asal boolean,
numeric 0 OFF barkarar (drop par default-ON flip hota). Chalao:
python3 pipeline/tests/test_cycle111_flags_laundering_16dec.py"""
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


NORMAL = {"flags": {"animation": False, "trend_tab": True}, "kill": True,
          "log": [{"when": "16 Dec, 8:55 am", "feature": "__kill",
                   "from": False, "to": True, "by": "Rishabh ki haan se"}]}
CASES = [
    ("normal jaisa tha waisa", NORMAL, NORMAL),
    ("kill string 'false' chalu nahi",
     {"flags": {}, "kill": "false", "log": []},
     {"flags": {}, "kill": False, "log": []}),
    ("kill array ['false'] chalu nahi",
     {"flags": {}, "kill": ["false"], "log": []},
     {"flags": {}, "kill": False, "log": []}),
    ("flag 'false' explicit true nahi banta (drop=default)",
     {"flags": {"animation": "false"}, "kill": False, "log": []},
     {"flags": {}, "kill": False, "log": []}),
    ("flag numeric 0 OFF barkarar (Mercury tweak)",
     {"flags": {"animation": 0}, "kill": False, "log": []},
     {"flags": {"animation": False}, "kill": False, "log": []}),
    ("flags array-form gaya",
     {"flags": [], "kill": False, "log": []},
     {"flags": {}, "kill": False, "log": []}),
    ("log from/to 'false' rollback ON nahi, when/by launder nahi",
     {"flags": {}, "kill": False, "log": [
         {"when": ["16 Dec"], "feature": "animation",
          "from": "false", "to": "true", "by": {}}]},
     {"flags": {}, "kill": False, "log": [
         {"when": "", "feature": "animation",
          "from": False, "to": False, "by": ""}]}),
    ("log array-entry gaya, asal bacha",
     {"flags": {}, "kill": False, "log": [[], NORMAL["log"][0]]},
     {"flags": {}, "kill": False, "log": NORMAL["log"]}),
    ("ajnabi flag key giri",
     {"flags": {"animation": True, "evil": True}, "kill": False, "log": []},
     {"flags": {"animation": True}, "kill": False, "log": []}),
]

for label, rel in [("app.js", "app.js"), ("deploy/app.js", "deploy/app.js")]:
    src = open(os.path.join(ROOT, rel), encoding="utf-8").read()
    chk(f"{label} purana !! kill gaya", "kill:!!(d&&d.kill)" not in src)
    chk(f"{label} strict kill===true", "d.kill===true" in src)
    i = src.index("function sanitizeFlags(d)")
    fn = src[i:src.index("\n}\n", i) + 3]
    js = ("const FEATURES={animation:{},trend_tab:{}};\n" + fn +
          "\nconsole.log(JSON.stringify(sanitizeFlags(JSON.parse(process.argv[2]))));")
    with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as t:
        t.write(js)
        path = t.name
    try:
        for name, given, want in CASES:
            out = subprocess.run(["node", path, json.dumps(given)],
                                 capture_output=True, text=True, encoding="utf-8")
            got = json.loads(out.stdout) if out.returncode == 0 else None
            chk(f"{label} {name}", got == want)
    finally:
        os.unlink(path)

a = open(os.path.join(ROOT, "app.js"), "rb").read()
b = open(os.path.join(ROOT, "deploy/app.js"), "rb").read()
chk("app.js == deploy/app.js identical", a == b)

print("ALL PASS" if not fails else f"FAILURES: {fails}")
raise SystemExit(1 if fails else 0)
