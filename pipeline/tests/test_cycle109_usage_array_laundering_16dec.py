"""Cycle109 apply (16 Dec 2026): health-check mein db.usage par
!Array.isArray chhoota tha (paused sibling par tha) — usage=[] pass,
countUse named prop array par likhta tha, JSON.stringify mein ud
jate the, ginati har save/sync par gayab. Mercury audit (1851
completion token) APPROVE-WITH-TWEAKS: health guard + countUse
self-heal dono. Chalao:
python3 pipeline/tests/test_cycle109_usage_array_laundering_16dec.py"""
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


for label, rel in [("app.js", "app.js"), ("deploy/app.js", "deploy/app.js")]:
    src = open(os.path.join(ROOT, rel), encoding="utf-8").read()
    chk(f"{label} health usage !Array guard",
        'if(!db.usage||typeof db.usage!=="object"||Array.isArray(db.usage))' in src)
    chk(f"{label} purana bina-guard health check gaya",
        'if(!db.usage||typeof db.usage!=="object"){' not in src)
    chk(f"{label} countUse self-heal guard",
        'function countUse(name){ if(!db.usage||typeof db.usage!=="object"'
        '||Array.isArray(db.usage))db.usage={};' in src)
    # asal countUse nikaal kar node mein parkho (save stub)
    i = src.index("function countUse(name)")
    fn = src[i:src.index("\n", src.index("save(); }", i)) + 1]
    js = ("let db=JSON.parse(process.argv[2]); const save=()=>{};\n" + fn +
          "\ncountUse('Groq');countUse('Groq');"
          "console.log(JSON.stringify(db.usage));")
    with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as t:
        t.write(js)
        path = t.name
    try:
        for name, usage, want_calls in [
                ("normal dict ginati barkarar+badhi",
                 {"usage": {"Groq": {"calls": 5, "last": "x"}}}, 7),
                ("array usage -> {} se ginati surakshit",
                 {"usage": []}, 2),
                ("usage gayab -> {} se ginati",
                 {}, 2),
                ("usage string -> {} se ginati",
                 {"usage": "kharab"}, 2)]:
            out = subprocess.run(["node", path, json.dumps(usage)],
                                 capture_output=True, text=True, encoding="utf-8")
            got = json.loads(out.stdout) if out.returncode == 0 else {}
            chk(f"{label} {name}",
                isinstance(got, dict)
                and got.get("Groq", {}).get("calls") == want_calls)
    finally:
        os.unlink(path)

a = open(os.path.join(ROOT, "app.js"), "rb").read()
b = open(os.path.join(ROOT, "deploy/app.js"), "rb").read()
chk("app.js == deploy/app.js identical", a == b)

print("ALL PASS" if not fails else f"FAILURES: {fails}")
raise SystemExit(1 if fails else 0)
