"""Cycle120 apply (16 Dec 2026): mgmtSyncBaseline/mgmtSyncBase raw
parse hote the — data=[] (array bhi object) baseValid=true de deta
tha, cloud adopt ruk kar khaali base se rebase hota aur cloud edits
dab jate; token=123 bhi chal jata tha. Writer hamesha {local,cloud}
ISO/"" aur {rowId,token string,data plain object} likhta hai.
Mercury audit (1205 completion token) APPROVE. Fix:
loadSyncBaseline/loadSyncBase, kharaab record null = maujooda safe
raasta (baseline null -> dono badle; base null -> latest-wins +
backup).
Chalao: python3 pipeline/tests/test_cycle120_syncbaseline_base_laundering_16dec.py"""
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


ISO = "2026-12-16T04:00:00.000Z"
ISO2 = "2026-12-16T03:00:00.000Z"
BASELINE_CASES = [
    ("asal record jaisa tha waisa",
     json.dumps({"local": ISO, "cloud": ISO2}),
     {"local": ISO, "cloud": ISO2}),
    ("khaali local/cloud writer-shape bacha",
     json.dumps({"local": "", "cloud": ""}), {"local": "", "cloud": ""}),
    ("offset ISO Z mein normalize",
     json.dumps({"local": "2026-12-16T09:30:00+05:30", "cloud": ISO2}),
     {"local": ISO, "cloud": ISO2}),
    ("junk tareekh band",
     json.dumps({"local": "zzz", "cloud": ISO2}), None),
    ("number local band",
     json.dumps({"local": 123, "cloud": ISO2}), None),
    ("null cloud band",
     json.dumps({"local": ISO, "cloud": None}), None),
    ("array band", "[]", None),
    ("string band", '"x"', None),
    ("number band", "123", None),
    ("kuch stored nahi band", None, None),
]
BASE_CASES = [
    ("asal record jaisa tha waisa",
     json.dumps({"rowId": "u1", "token": "t1", "data": {"a": 1}}),
     {"rowId": "u1", "token": "t1", "data": {"a": 1}}),
    ("khaali token writer-shape bacha",
     json.dumps({"rowId": "u1", "token": "", "data": {}}),
     {"rowId": "u1", "token": "", "data": {}}),
    ("data array band (asal bug)",
     json.dumps({"rowId": "u1", "token": "t1", "data": []}), None),
    ("data bhara array band",
     json.dumps({"rowId": "u1", "token": "t1", "data": [1, 2]}), None),
    ("token number band",
     json.dumps({"rowId": "u1", "token": 123, "data": {"a": 1}}), None),
    ("rowId khaali band",
     json.dumps({"rowId": "", "token": "t1", "data": {}}), None),
    ("rowId number band",
     json.dumps({"rowId": 7, "token": "t1", "data": {}}), None),
    ("data string band",
     json.dumps({"rowId": "u1", "token": "t1", "data": "x"}), None),
    ("data gayab band",
     json.dumps({"rowId": "u1", "token": "t1"}), None),
    ("array band", "[]", None),
    ("kuch stored nahi band", None, None),
]

for label, rel in [("app.js", "app.js"), ("deploy/app.js", "deploy/app.js")]:
    src = open(os.path.join(ROOT, rel), encoding="utf-8").read()
    chk(f"{label} purana raw baseline parse gaya",
        'JSON.parse(localStorage.getItem("mgmtSyncBaseline"))||null'
        not in src)
    chk(f"{label} purana raw baseSnap parse gaya",
        'JSON.parse(localStorage.getItem("mgmtSyncBase"))||null'
        not in src)
    chk(f"{label} syncOnce loaders use karta hai",
        "const baseline=loadSyncBaseline();" in src
        and "const baseSnap=loadSyncBase();" in src)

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

    parts = [extract(n) for n in
             ("_cleanUpdatedAt", "loadSyncBaseline", "loadSyncBase")]
    chk(f"{label} teeno function mile", all(parts))
    if not all(parts):
        continue
    js = ("let _stored={};\n"
          "const localStorage={getItem:k=>"
          "(k in _stored?_stored[k]:null)};\n"
          + "\n".join(parts) + "\n"
          "const BC=" + json.dumps([c[1] for c in BASELINE_CASES]) + ";\n"
          "const SC=" + json.dumps([c[1] for c in BASE_CASES]) + ";\n"
          "const bl=BC.map(c=>{_stored={mgmtSyncBaseline:c};"
          "return loadSyncBaseline();});\n"
          "const bs=SC.map(c=>{_stored={mgmtSyncBase:c};"
          "return loadSyncBase();});\n"
          "console.log(JSON.stringify({bl,bs}));\n")
    with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8",
                                     delete=False) as f:
        f.write(js)
        path = f.name
    out = subprocess.run(["node", path], capture_output=True, text=True, encoding="utf-8")
    os.unlink(path)
    chk(f"{label} node chala (crash nahi)", out.returncode == 0)
    if out.returncode != 0:
        print(out.stderr[:500])
        continue
    got = json.loads(out.stdout)
    for (name, _inp, exp), g in zip(BASELINE_CASES, got["bl"]):
        chk(f"{label} baseline {name}", g == exp)
        if g != exp:
            print("  expected:", exp, "\n  got:     ", g)
    for (name, _inp, exp), g in zip(BASE_CASES, got["bs"]):
        chk(f"{label} base {name}", g == exp)
        if g != exp:
            print("  expected:", exp, "\n  got:     ", g)

chk("app.js == deploy/app.js identical",
    open(os.path.join(ROOT, "app.js"), "rb").read()
    == open(os.path.join(ROOT, "deploy/app.js"), "rb").read())

print(f"\n{'ALL PASS' if not fails else 'FAILURES: ' + str(fails)}")
raise SystemExit(1 if fails else 0)
