"""Cycle116 apply (16 Dec 2026): aiBackendCfg stored JSON jaisa hai waisa
lautata tha — {"url":["https://evil.example/hook"]} par validBackendUrl ka
new URL(array) coercion se TRUE ho jata tha, UI "backend juda hai" dikhata
tha aur aiRouterAsk fetch(cfg.url) usi pate par sawal+evidence (login ho
toh Bearer header ke saath) bhej deta tha. Writer (form, ekmatra) hamesha
{url:trimmedString} likhta hai. Mercury audit (2072 completion token)
APPROVE. Fix: plain object + string url (trim) hi chalega, baaki url="";
validBackendUrl bhi non-string/whitespace par false.
Chalao: python3 pipeline/tests/test_cycle116_aibackend_laundering_16dec.py"""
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


# (naam, stored, expected aiBackendCfg(), expected validBackendUrl(cfg.url))
CASES = [
    ("normal https jaisa tha waisa",
     json.dumps({"url": "https://api.example.com/hook"}),
     {"url": "https://api.example.com/hook"}, True),
    ("normal localhost http chalega",
     json.dumps({"url": "http://localhost:8787/hook"}),
     {"url": "http://localhost:8787/hook"}, True),
    ("khaali url = apna Chotu default (optout alag)",
     json.dumps({"url": ""}), {"url": "https://channel-manager-chotu.rishabhmishwork.workers.dev"}, True),
    ("array url laundering band",
     json.dumps({"url": ["https://evil.example/hook"]}),
     {"url": "https://channel-manager-chotu.rishabhmishwork.workers.dev"}, True),
    ("nested array url band",
     json.dumps({"url": [["https://evil.example"]]}), {"url": "https://channel-manager-chotu.rishabhmishwork.workers.dev"}, True),
    ("object/number/bool/null url band",
     json.dumps({"url": {"href": "https://evil.example"}}),
     {"url": "https://channel-manager-chotu.rishabhmishwork.workers.dev"}, True),
    ("number url band", json.dumps({"url": 123}), {"url": "https://channel-manager-chotu.rishabhmishwork.workers.dev"}, True),
    ("bool url band", json.dumps({"url": True}), {"url": "https://channel-manager-chotu.rishabhmishwork.workers.dev"}, True),
    ("whitespace-only url khaali",
     json.dumps({"url": "   "}), {"url": "https://channel-manager-chotu.rishabhmishwork.workers.dev"}, True),
    ("aage-peeche space trim (writer bhi trim karta hai)",
     json.dumps({"url": "  https://api.example.com  "}),
     {"url": "https://api.example.com"}, True),
    ("http bahari pata valid nahi (purana niyam barkarar)",
     json.dumps({"url": "http://evil.example/hook"}),
     {"url": "http://evil.example/hook"}, False),
    ("ajnabi key bahar",
     json.dumps({"url": "https://api.example.com", "evil": 1}),
     {"url": "https://api.example.com"}, True),
    ("top-level array bahar", '["https://evil.example"]', {"url": ""}, False),
    ("top-level string bahar", '"https://evil.example"', {"url": ""}, False),
    ("top-level number/null bahar", "123", {"url": ""}, False),
    ("kharab JSON bahar", "{nahi", {"url": "https://channel-manager-chotu.rishabhmishwork.workers.dev"}, True),
    ("kuch stored nahi = apna Chotu worker default (16 Dec live-proof)",
     None, {"url": "https://channel-manager-chotu.rishabhmishwork.workers.dev"}, True),
]

for label, rel in [("app.js", "app.js"), ("deploy/app.js", "deploy/app.js")]:
    src = open(os.path.join(ROOT, rel), encoding="utf-8").read()
    chk(f"{label} purana raw aiBackendCfg gaya",
        'return JSON.parse(localStorage.getItem("mgmtAIBackend"))||{}'
        not in src)
    m = re.search(r"const CHOTU_BACKEND_DEFAULT=.*?const aiBackendCfg=\(\)=>\{.*?\}catch\{ return \{url:CHOTU_BACKEND_DEFAULT\}; \} \};",
                  src, re.S)
    v = re.search(r"function validBackendUrl\(u\)\{.*?\n\}", src, re.S)
    chk(f"{label} aiBackendCfg+validBackendUrl mile", bool(m and v))
    if not (m and v):
        continue
    js = ("let _stored=null;\n"
          "const localStorage={getItem:()=>_stored};\n"
          + m.group(0) + "\n" + v.group(0) + "\n"
          "const CASES=" + json.dumps([c[1] for c in CASES]) + ";\n"
          "console.log(JSON.stringify(CASES.map(c=>"
          "{_stored=c;const cfg=aiBackendCfg();"
          "return [cfg,validBackendUrl(cfg.url)];})));\n")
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
    for (name, _inp, exp_cfg, exp_valid), g in zip(CASES, got):
        chk(f"{label} {name}", g == [exp_cfg, exp_valid])
        if g != [exp_cfg, exp_valid]:
            print("  expected:", [exp_cfg, exp_valid], "\n  got:     ", g)

chk("app.js == deploy/app.js identical",
    open(os.path.join(ROOT, "app.js"), "rb").read()
    == open(os.path.join(ROOT, "deploy/app.js"), "rb").read())

print(f"\n{'ALL PASS' if not fails else 'FAILURES: ' + str(fails)}")
raise SystemExit(1 if fails else 0)
