"""Cycle121 apply (16 Dec 2026): jwtSub raw sub lautata tha —
sub=["evil-row"] cloud row "evil-row", sub={} "[object Object]",
sub="  " khaali row, payload JSON string ho toh .sub
String.prototype.sub function bankar row ban jata tha. Asal
Supabase sub saaf UUID string hai. Mercury audit
APPROVE-WITH-TWEAKS (1500 token): trim liya. Fix: plain-object
payload + string sub trim karke, baaki "" (legacy row safe raasta).
Chalao: python3 pipeline/tests/test_cycle121_jwtsub_laundering_16dec.py"""
import base64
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


def tok(payload):
    raw = payload if isinstance(payload, str) else json.dumps(payload)
    return "x." + base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=") + ".y"


CASES = [
    ("asal UUID sub bacha", tok({"sub": "u1-uuid"}), "u1-uuid"),
    ("sub array band (asal bug)", tok({"sub": ["evil-row"]}), ""),
    ("sub do-array band", tok({"sub": ["a", "b"]}), ""),
    ("sub object band", tok({"sub": {"a": 1}}), ""),
    ("sub number band", tok({"sub": 123}), ""),
    ("sub bool band", tok({"sub": True}), ""),
    ("sub khaali band", tok({"sub": ""}), ""),
    ("sub sirf-space band", tok({"sub": "  "}), ""),
    ("sub aas-paas space trim", tok({"sub": "  u1  "}), "u1"),
    ("sub gayab band", tok({"aud": "x"}), ""),
    ("payload JSON string band (prototype bug)", tok('"str"'), ""),
    ("payload number band", tok("123"), ""),
    ("payload null band", tok("null"), ""),
    ("payload array band", tok('[{"sub":"u1"}]'), ""),
    ("khaali token band", "", ""),
    ("junk token band", "abc", ""),
    ("junk b64 band", "x.!!!.y", ""),
]

srcs = {}
for rel in ("app.js", "deploy/app.js"):
    srcs[rel] = open(os.path.join(ROOT, rel), encoding="utf-8").read()
chk("dono copy identical", srcs["app.js"] == srcs["deploy/app.js"])

for rel, src in srcs.items():
    m = re.search(r'function jwtSub\(tok\)\{.*?catch\{ return ""; \} \}', src, re.S)
    chk(rel + " jwtSub mila", bool(m))
    if not m:
        continue
    js = m.group(0) + "\nconst cases=" + json.dumps([c[1] for c in CASES]) + \
        ";\nconsole.log(JSON.stringify(cases.map(t=>jwtSub(t))));"
    with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as f:
        f.write(js)
        path = f.name
    out = subprocess.run(["node", path], capture_output=True, text=True, encoding="utf-8")
    os.unlink(path)
    got = json.loads(out.stdout) if out.returncode == 0 else None
    for (name, _t, want), g in zip(CASES, got or [None] * len(CASES)):
        chk(rel + " " + name, g == want)

print("ALL PASS" if not fails else f"FAIL {len(fails)}")
raise SystemExit(1 if fails else 0)
