"""Cycle119 apply (16 Dec 2026): mgmtLastBackup raw padha jata tha —
stored "2099-01-01..." par age negative hokar "Backup taza hai, fikar
nahi" jhooth bolta tha, aaj ki tareekh+junk fresh ginata tha, "x" par
"null din pehle" dikhta tha. Writer (export, ekmatra) hamesha
new Date().toISOString() likhta hai. Mercury audit (1857 completion
token) APPROVE-WITH-TWEAKS: 24 ghante clock-skew chhoot. Fix:
loadLastBackup sirf exact writer-shape + asal calendar date +
bhavishya-nahi dega, baaki null (record nahi, chetaavni dikhegi).
Chalao: python3 pipeline/tests/test_cycle119_lastbackup_laundering_16dec.py"""
import datetime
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


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")


NOW = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
TODAY = iso(NOW)
CASES = [
    ("aaj ka asal record jaisa tha waisa", TODAY, TODAY),
    ("10 din purana asal record bacha",
     iso(NOW - datetime.timedelta(days=10)),
     iso(NOW - datetime.timedelta(days=10))),
    ("1 ghanta aage (clock skew) bacha",
     iso(NOW + datetime.timedelta(hours=1)),
     iso(NOW + datetime.timedelta(hours=1))),
    ("2099 bhavishya jhoothi taazgi band",
     "2099-01-01T00:00:00.000Z", None),
    ("2 din aage bhi band", iso(NOW + datetime.timedelta(days=2)), None),
    ("aaj ki tareekh+junk band", TODAY[:10] + "junkjunk", None),
    ("junk suffix band", TODAY + "x", None),
    ("bina millis band", TODAY.replace(".000Z", "Z"), None),
    ("offset wala band", TODAY.replace("Z", "+05:30"), None),
    ("Feb-31 nakli tareekh band", "2026-02-31T10:00:00.000Z", None),
    ("mahina 99 band", "2026-99-01T00:00:00.000Z", None),
    ("ghanta 99 band", "2026-12-16T99:00:00.000Z", None),
    ("khaali string band", "", None),
    ("x band (null din pehle gaya)", "x", None),
    ("JSON object band", json.dumps({"evil": 1}), None),
    ("kuch stored nahi band", None, None),
]

for label, rel in [("app.js", "app.js"), ("deploy/app.js", "deploy/app.js")]:
    src = open(os.path.join(ROOT, rel), encoding="utf-8").read()
    chk(f"{label} purana raw lastBackup parse gaya",
        'last=localStorage.getItem("mgmtLastBackup")' not in src)
    chk(f"{label} backupState loadLastBackup use karta hai",
        "const last=loadLastBackup();" in src)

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

    part = extract("loadLastBackup")
    chk(f"{label} loadLastBackup mila", bool(part))
    if not part:
        continue
    js = ("let _stored=null;\n"
          "const localStorage={getItem:()=>_stored};\n"
          + part + "\n"
          "const CASES=" + json.dumps([c[1] for c in CASES]) + ";\n"
          "const loads=CASES.map(c=>{_stored=c;"
          "return loadLastBackup();});\n"
          "console.log(JSON.stringify({loads}));\n")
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

chk("app.js == deploy/app.js identical",
    open(os.path.join(ROOT, "app.js"), "rb").read()
    == open(os.path.join(ROOT, "deploy/app.js"), "rb").read())

print(f"\n{'ALL PASS' if not fails else 'FAILURES: ' + str(fails)}")
raise SystemExit(1 if fails else 0)
