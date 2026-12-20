"""Cycle116 apply (16 Dec 2026): aiBackendCfg stored JSON jaisa hai waisa
lautata tha — {"url":["https://evil.example/hook"]} par validBackendUrl ka
new URL(array) coercion se TRUE ho jata tha, UI "backend juda hai" dikhata
tha aur aiRouterAsk fetch(cfg.url) usi pate par sawal+evidence (login ho
toh Bearer header ke saath) bhej deta tha. Writer (form, ekmatra) hamesha
{url:trimmedString} likhta hai. Mercury audit (2072 completion token)
APPROVE. Fix: plain object + string url (trim) hi chalega, baaki url="";
validBackendUrl bhi non-string/whitespace par false.
19 Dec 2026 final jaanch sudhaar: validBackendUrl ab allowlist hai —
sirf https *.workers.dev ya http localhost/127.0.0.1. Ye CSP
connect-src ('self' *.supabase.co *.workers.dev, _headers/index.html)
se bilkul milta hai; ajnabi https host (api.example.com) par fetch
CSP se waise bhi rukta, ab validBackendUrl pehle hi false deta hai —
sawal+evidence+Bearer ajnabi pate par ja hi nahi sakta. Isliye neeche
api.example.com wale 3 case ka expected valid True se False hua (test
purane sach par tha, code zyada sakht hai, kamzor nahi). cfg wala
hissa (trim, ajnabi key bahar) jaisa tha waisa hi jaancha jata hai.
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
    ("ajnabi https host band (19 Dec allowlist, cfg jaisa tha waisa)",
     json.dumps({"url": "https://api.example.com/hook"}),
     {"url": "https://api.example.com/hook"}, False),
    ("apna https workers.dev backend chalega",
     json.dumps({"url": "https://mera-backend.workers.dev/hook"}),
     {"url": "https://mera-backend.workers.dev/hook"}, True),
    ("normal localhost http chalega",
     json.dumps({"url": "http://localhost:8787/hook"}),
     {"url": "http://localhost:8787/hook"}, True),
    ("127.0.0.1 http chalega",
     json.dumps({"url": "http://127.0.0.1:8787/hook"}),
     {"url": "http://127.0.0.1:8787/hook"}, True),
    ("http workers.dev band (https lazmi)",
     json.dumps({"url": "http://channel-manager-chotu.rishabhmishwork.workers.dev"}),
     {"url": "http://channel-manager-chotu.rishabhmishwork.workers.dev"}, False),
    ("lookalike workers.dev.evil host band",
     json.dumps({"url": "https://channel-manager-chotu.rishabhmishwork.workers.dev.evil.example/hook"}),
     {"url": "https://channel-manager-chotu.rishabhmishwork.workers.dev.evil.example/hook"}, False),
    ("userinfo wala dhokha band (asli host evil)",
     json.dumps({"url": "https://channel-manager-chotu.rishabhmishwork.workers.dev@evil.example/hook"}),
     {"url": "https://channel-manager-chotu.rishabhmishwork.workers.dev@evil.example/hook"}, False),
    ("beech mein space wala url band",
     json.dumps({"url": "https://api .example.com"}),
     {"url": "https://api .example.com"}, False),
    ("tab laundering band (URL parser tab hatata hai, host evil banta hai)",
     json.dumps({"url": "https://x.workers.dev\t.evil.example/hook"}),
     {"url": "https://x.workers.dev\t.evil.example/hook"}, False),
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
    ("aage-peeche space trim (writer bhi trim karta hai; ajnabi host phir bhi band)",
     json.dumps({"url": "  https://api.example.com  "}),
     {"url": "https://api.example.com"}, False),
    ("aage-peeche space trim, apna workers.dev chalega",
     json.dumps({"url": "  https://mera-backend.workers.dev  "}),
     {"url": "https://mera-backend.workers.dev"}, True),
    ("http bahari pata valid nahi (purana niyam barkarar)",
     json.dumps({"url": "http://evil.example/hook"}),
     {"url": "http://evil.example/hook"}, False),
    ("ajnabi key bahar (cfg mein sirf url; ajnabi host band)",
     json.dumps({"url": "https://api.example.com", "evil": 1}),
     {"url": "https://api.example.com"}, False),
    ("ajnabi key bahar, apna workers.dev chalega",
     json.dumps({"url": "https://mera-backend.workers.dev", "evil": 1}),
     {"url": "https://mera-backend.workers.dev"}, True),
    # 20 Dec: corrupt config self-heal — apna default, evil kabhi nahi
    ("top-level array bahar", '["https://evil.example"]', {"url": "https://channel-manager-chotu.rishabhmishwork.workers.dev"}, True),
    ("top-level string bahar", '"https://evil.example"', {"url": "https://channel-manager-chotu.rishabhmishwork.workers.dev"}, True),
    ("top-level number/null bahar", "123", {"url": "https://channel-manager-chotu.rishabhmishwork.workers.dev"}, True),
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
