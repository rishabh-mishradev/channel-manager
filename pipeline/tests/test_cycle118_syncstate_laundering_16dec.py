"""Cycle118 apply (16 Dec 2026): mgmtSyncState raw parse hota tha —
ok="false"/["false"] truthy hokar health mein sync-fail chhupa deta
tha, stored "x"/[]/123 par jhoothi sync-fail dikkat aati thi,
msg/when object "[object Object]" dikhata tha. Writer (setSyncState,
ekmatra) hamesha boolean ok + string msg + ISO when likhta hai.
Mercury audit (2913 completion token) APPROVE. Fix: loadSyncState
sirf writer-shape dega, non-boolean ok = null (haal pata nahi).
Chalao: python3 pipeline/tests/test_cycle118_syncstate_laundering_16dec.py"""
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


# (naam, stored, expected loadSyncState())
CASES = [
    ("normal fail record jaisa tha waisa",
     json.dumps({"ok": False, "msg": "sync fail 403",
                 "when": "2026-12-16T04:00:00.000Z"}),
     {"ok": False, "msg": "sync fail 403",
      "when": "2026-12-16T04:00:00.000Z"}),
    ("normal ok record jaisa tha waisa",
     json.dumps({"ok": True, "msg": "sync ho gaya",
                 "when": "2026-12-16T04:00:00.000Z"}),
     {"ok": True, "msg": "sync ho gaya",
      "when": "2026-12-16T04:00:00.000Z"}),
    ('ok="false" string chhupana band (null)',
     json.dumps({"ok": "false", "msg": "sync fail 403"}), None),
    ('ok="true" string bhi band (null)',
     json.dumps({"ok": "true", "msg": "x"}), None),
    ("ok array band (null)",
     json.dumps({"ok": ["false"], "msg": "x"}), None),
    ("ok number band (null)", json.dumps({"ok": 0, "msg": "x"}), None),
    ("ok gayab band (null)", json.dumps({"msg": "x"}), None),
    ("stored string jhoothi dikkat band", json.dumps("x"), None),
    ("stored array jhoothi dikkat band", json.dumps([]), None),
    ("stored number jhoothi dikkat band", json.dumps(123), None),
    ("msg/when object khaali, ok bacha",
     json.dumps({"ok": False, "msg": {"evil": 1},
                 "when": {"evil": 1}}),
     {"ok": False, "msg": "", "when": ""}),
    ("msg/when array khaali, ok bacha",
     json.dumps({"ok": False, "msg": ["a", "b"], "when": ["2026"]}),
     {"ok": False, "msg": "", "when": ""}),
    ("ajnabi key bahar",
     json.dumps({"ok": False, "msg": "m", "when": "w", "evil": 1}),
     {"ok": False, "msg": "m", "when": "w"}),
    ("kharab JSON bahar", "{nahi", None),
    ("kuch stored nahi bahar", None, None),
]

for label, rel in [("app.js", "app.js"), ("deploy/app.js", "deploy/app.js")]:
    src = open(os.path.join(ROOT, rel), encoding="utf-8").read()
    chk(f"{label} purana raw syncState parse gaya",
        'syncState=JSON.parse(localStorage.getItem("mgmtSyncState"))'
        not in src)
    chk(f"{label} health reader loadSyncState use karta hai",
        "const syncState=loadSyncState();" in src)

    def extract(name):
        i = src.find(f"function {name}(")
        if i < 0:
            return ""
        depth = 0
        for j in range(src.index("{", i), len(src)):
            if src[j] == "{":
                depth += 1
            elif src[j] == "}":
                depth -= 1
                if depth == 0:
                    return src[i:j + 1]
        return ""

    part = extract("loadSyncState")
    chk(f"{label} loadSyncState mila", bool(part))
    if not part:
        continue
    js = ("let _stored=null;\n"
          "const localStorage={getItem:()=>_stored};\n"
          + part + "\n"
          "const CASES=" + json.dumps([c[1] for c in CASES]) + ";\n"
          "const loads=CASES.map(c=>{_stored=c;"
          "return loadSyncState();});\n"
          # health reader wali shart asal function par
          "const shows=CASES.map(c=>{_stored=c;"
          "const s=loadSyncState();return !!(s&&!s.ok);});\n"
          "console.log(JSON.stringify({loads,shows}));\n")
    with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as f:
        f.write(js)
        path = f.name
    out = subprocess.run(["node", path], capture_output=True, text=True, encoding="utf-8")
    os.unlink(path)
    chk(f"{label} node chala (crash nahi)", out.returncode == 0)
    if out.returncode != 0:
        print(out.stderr[:500])
        continue
    got = json.loads(out.stdout)
    for (name, _inp, exp), g in zip(CASES, got["loads"]):
        chk(f"{label} {name}", g == exp)
        if g != exp:
            print("  expected:", exp, "\n  got:     ", g)
    # dikkat sirf asal ok=false wale record par (case 0,10,11,12)
    chk(f"{label} dikkat sirf asal fail par",
        got["shows"] == [i in (0, 10, 11, 12)
                         for i in range(len(CASES))])

chk("app.js == deploy/app.js identical",
    open(os.path.join(ROOT, "app.js"), "rb").read()
    == open(os.path.join(ROOT, "deploy/app.js"), "rb").read())

print(f"\n{'ALL PASS' if not fails else 'FAILURES: ' + str(fails)}")
raise SystemExit(1 if fails else 0)
