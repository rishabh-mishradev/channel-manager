"""Cycle112 apply (16 Dec 2026): cloudCfg mein String-laundering tha —
url=["https://evil"] / {} / 123 default bypass, http url writer ki
https shart todta tha (login POST wahan ja sakta tha), anon array/
object launder. Mercury audit (3503 completion token)
APPROVE-WITH-TWEAKS: sirf asal string + https, regex case-insensitive.
Chalao: python3 pipeline/tests/test_cycle112_cloudcfg_laundering_16dec.py"""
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


DEF = {"url": "https://liwfvgotjqzpjeuttdhg.supabase.co"}
CUSTOM = {"url": "https://custom.example.co", "anon": "custom-anon-key"}
# (naam, stored mgmtCloud value ya None, expected url, expected anon ya "DEFAULT")
CASES = [
    ("normal custom jaisa tha waisa", CUSTOM, CUSTOM["url"], CUSTOM["anon"]),
    ("khaali url/anon = default", {"url": "", "anon": ""}, DEF["url"], "DEFAULT"),
    ("storage khaali = default", None, DEF["url"], "DEFAULT"),
    ("url array evil launder nahi",
     {"url": ["https://evil.example"], "anon": "k"}, DEF["url"], "k"),
    ("url object [object Object] nahi",
     {"url": {}, "anon": "k"}, DEF["url"], "k"),
    ("url number 123 nahi", {"url": 123, "anon": "k"}, DEF["url"], "k"),
    ("http url https shart nahi todta",
     {"url": "http://evil.example", "anon": "k"}, DEF["url"], "k"),
    ("anon array launder nahi",
     {"url": CUSTOM["url"], "anon": ["key"]}, CUSTOM["url"], "DEFAULT"),
    ("anon object launder nahi",
     {"url": CUSTOM["url"], "anon": {}}, CUSTOM["url"], "DEFAULT"),
    ("s array-form = default", [], DEF["url"], "DEFAULT"),
    ("s string-form = default", "https://evil.example", DEF["url"], "DEFAULT"),
    ("url whitespace trim + uppercase HTTPS chalega (Mercury tweak)",
     {"url": "  HTTPS://custom.example.co ", "anon": " k "},
     "HTTPS://custom.example.co", "k"),
]

for label, rel in [("app.js", "app.js"), ("deploy/app.js", "deploy/app.js")]:
    src = open(os.path.join(ROOT, rel), encoding="utf-8").read()
    chk(f"{label} purana String-launder gaya",
        'String(s.url||"")' not in src and 'String(s.anon||"")' not in src)
    m = re.search(r"const DEFAULT_CLOUD=\{.*?\};\n.*?const cloudCfg=\(\)=>\{.*?\n return \{.*?\}; \};",
                  src, re.S)
    chk(f"{label} cloudCfg mila", bool(m))
    if not m:
        continue
    default_anon = re.search(r'anon:"([^"]+)"', m.group(0)).group(1)
    js = ("let store={};\n"
          "const localStorage={getItem:k=>k in store?store[k]:null};\n"
          + m.group(0) + "\n"
          "const cases=" + json.dumps([c[1] for c in CASES]) + ";\n"
          "for(const c of cases){ store=c===null?{}:{mgmtCloud:JSON.stringify(c)};"
          " console.log(JSON.stringify(cloudCfg())); }\n")
    with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as f:
        f.write(js)
        path = f.name
    out = subprocess.run(["node", path], capture_output=True, text=True, encoding="utf-8")
    os.unlink(path)
    chk(f"{label} node chala", out.returncode == 0)
    lines = out.stdout.strip().splitlines()
    chk(f"{label} saare case jawab", len(lines) == len(CASES))
    for (name, _stored, exp_url, exp_anon), line in zip(CASES, lines):
        got = json.loads(line)
        want_anon = default_anon if exp_anon == "DEFAULT" else exp_anon
        chk(f"{label}: {name}", got == {"url": exp_url, "anon": want_anon})

chk("dono copy identical",
    open(os.path.join(ROOT, "app.js"), "rb").read()
    == open(os.path.join(ROOT, "deploy/app.js"), "rb").read())

print(f"\n{'ALL PASS' if not fails else 'FAILURES: ' + str(fails)}")
raise SystemExit(1 if fails else 0)
