"""Cycle110 apply (16 Dec 2026): sanitizeQueue mein plan spread tha —
import/sync ki ajnabi key hamesha localStorage mein zinda, array-form
plan pass, kaise="string" planFullText ka .map crash karta tha,
screen=["Pipeline"]/test=[123] String() se asal ban jate the.
Mercury audit (2567 completion token) APPROVE-WITH-TWEAKS: sirf
plain-object plan, writer wale 11 field allowlist, string field sirf
asal string, kaise/test sirf string tatva. Chalao:
python3 pipeline/tests/test_cycle110_plan_laundering_16dec.py"""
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


NORMAL_PLAN = {"name": "Reminder", "kyun": "bhool jata hai",
               "screen": "Pipeline screen", "channel": "SnapBakchod",
               "kaise": ["ek", "do"], "suraksha": "haan bina nahi",
               "test": ["flag on/off", "rollback"], "mehnat": "Chhota",
               "priority": 80, "priorityLabel": "Tez", "raw": "reminder jodo"}

CASES = [
    ("normal plan jaisa tha waisa",
     [{"text": "kaam", "plan": NORMAL_PLAN}], NORMAL_PLAN),
    ("ajnabi key giri",
     [{"text": "kaam", "plan": {**NORMAL_PLAN, "evil": "x", "__proto__": {}}}],
     NORMAL_PLAN),
    ("array plan gaya (item bina plan)",
     [{"text": "kaam", "plan": []}], None),
    ("kaise string -> [] crash band",
     [{"text": "kaam", "plan": {**NORMAL_PLAN, "kaise": "ek do"}}],
     {**NORMAL_PLAN, "kaise": []}),
    ("screen array String-launder nahi",
     [{"text": "kaam", "plan": {**NORMAL_PLAN, "screen": ["Pipeline"]}}],
     {**NORMAL_PLAN, "screen": ""}),
    ("test gair-string tatva gire, asal bache",
     [{"text": "kaam", "plan": {**NORMAL_PLAN, "test": ["flag", 123, None]}}],
     {**NORMAL_PLAN, "test": ["flag"]}),
    ("name object -> khaali, [object Object] nahi",
     [{"text": "kaam", "plan": {**NORMAL_PLAN, "name": {}}}],
     {**NORMAL_PLAN, "name": ""}),
    ("priority clamp barkarar",
     [{"text": "kaam", "plan": {**NORMAL_PLAN, "priority": 999}}],
     {**NORMAL_PLAN, "priority": 100}),
]

for label, rel in [("app.js", "app.js"), ("deploy/app.js", "deploy/app.js")]:
    src = open(os.path.join(ROOT, rel), encoding="utf-8").read()
    chk(f"{label} purana plan spread gaya", "item.plan={...x.plan" not in src)
    chk(f"{label} plan !Array guard",
        'typeof x.plan==="object"&&!Array.isArray(x.plan)' in src)
    i = src.index("function sanitizeQueue(q)")
    fn = src[i:src.index("\n}\n", i) + 3]
    js = ("const cleanId=v=>String(v||'');\n" + fn +
          "\nconsole.log(JSON.stringify(sanitizeQueue(JSON.parse(process.argv[2]))));")
    with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as t:
        t.write(js)
        path = t.name
    try:
        for name, queue, want_plan in CASES:
            out = subprocess.run(["node", path, json.dumps(queue)],
                                 capture_output=True, text=True, encoding="utf-8")
            got = json.loads(out.stdout) if out.returncode == 0 else []
            plan = got[0].get("plan") if got else "missing"
            chk(f"{label} {name}", plan == want_plan)
    finally:
        os.unlink(path)

a = open(os.path.join(ROOT, "app.js"), "rb").read()
b = open(os.path.join(ROOT, "deploy/app.js"), "rb").read()
chk("app.js == deploy/app.js identical", a == b)

print("ALL PASS" if not fails else f"FAILURES: {fails}")
raise SystemExit(1 if fails else 0)
