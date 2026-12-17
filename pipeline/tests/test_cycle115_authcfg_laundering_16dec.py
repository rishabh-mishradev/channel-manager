"""Cycle115 apply (16 Dec 2026): authCfg mein access_token=["token"]
"Bearer token" ban jata tha, expiresAt="9999999999999" string coercion
se refresh rukta tha, user_id=["evil"] cloud row, {} token par login
dikhta tha. Mercury audit (3592 completion token) APPROVE-WITH-TWEAKS:
expiresAt 2100 hadd, trim nahi; null-semantics barkarar (reader pehle
se null sambhalte hain, Mercury ka crash daava galat tha).
Chalao: python3 pipeline/tests/test_cycle115_authcfg_laundering_16dec.py"""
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


NORMAL = {"access_token": "tok123", "refresh_token": "ref456",
          "expiresAt": 1797393600000, "email": "a@b.c", "user_id": "u1"}
EMPTY = {"access_token": "", "refresh_token": "", "expiresAt": 0,
         "email": "", "user_id": ""}
CASES = [
    ("normal jaisa tha waisa", json.dumps(NORMAL), NORMAL),
    ("array token/refresh/email/user_id khaali, string expiresAt 0",
     json.dumps({"access_token": ["tok"], "refresh_token": ["r"],
                 "expiresAt": "9999999999999", "email": ["a@b.c"],
                 "user_id": ["evil-row"]}), EMPTY),
    ("object/number/bool token khaali",
     json.dumps({"access_token": {}, "refresh_token": 123,
                 "expiresAt": True, "email": 5, "user_id": None}), EMPTY),
    ("whitespace-only string khaali",
     json.dumps({"access_token": "   ", "refresh_token": "\t",
                 "email": " ", "user_id": " "}), EMPTY),
    ("expiresAt saal-2999 number 0 (refresh majboor)",
     json.dumps({**NORMAL, "expiresAt": 32503680000000}),
     {**NORMAL, "expiresAt": 0}),
    ("expiresAt negative/zero 0",
     json.dumps({**NORMAL, "expiresAt": -5}), {**NORMAL, "expiresAt": 0}),
    ("sirf refresh asal, access nakli — refresh bache (renew chalega)",
     json.dumps({"access_token": ["x"], "refresh_token": "ref",
                 "expiresAt": 1797393600000, "email": "a@b.c",
                 "user_id": "u1"}),
     {"access_token": "", "refresh_token": "ref",
      "expiresAt": 1797393600000, "email": "a@b.c", "user_id": "u1"}),
    ("ajnabi key bahar", json.dumps({**NORMAL, "evil": 1}), NORMAL),
    ("top-level array bahar", '["tok"]', None),
    ("top-level string/number/null bahar", '"tok"', None),
    ("kharab JSON bahar", "{nahi", None),
    ("kuch stored nahi bahar", None, None),
]

for label, rel in [("app.js", "app.js"), ("deploy/app.js", "deploy/app.js")]:
    src = open(os.path.join(ROOT, rel), encoding="utf-8").read()
    chk(f"{label} purana raw authCfg gaya",
        'return JSON.parse(localStorage.getItem("mgmtAuth"))||null' not in src)
    m = re.search(r"const authCfg=\(\)=>\{.*?\n \}catch\{return null\} \};",
                  src, re.S)
    chk(f"{label} authCfg mila", bool(m))
    if not m:
        continue
    js = ("let _stored=null;\n"
          "const localStorage={getItem:()=>_stored};\n"
          + m.group(0) + "\n"
          "const CASES=" + json.dumps([c[1] for c in CASES]) + ";\n"
          "console.log(JSON.stringify(CASES.map(c=>"
          "{_stored=c;return authCfg();})));\n")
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
