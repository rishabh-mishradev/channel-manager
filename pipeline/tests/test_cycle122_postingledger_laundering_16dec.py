"""Cycle122 apply (16 Dec 2026): JS mergePostingLedger laundering —
post_id=["p1"]+status=["posted"] asal posted entry bankar asal
failed ko hara deta tha, post_id=123 chalta tha, status="toString"/
"constructor" prototype `in` se entry ban jata tha,
posted_url=["https://x"] tie-break jeet jata tha. Python backend
pehle se sakht tha. Mercury audit APPROVE-WITH-TWEAKS (692 token).
Fix: post_id non-empty string trim, status own-property, nakli
posted_url "" par entry bachi, missing/khaali url untouched.
Chalao: python3 pipeline/tests/test_cycle122_postingledger_laundering_16dec.py"""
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


# (name, lists, expected) — expected = [(post_id, platform, status, posted_url-or-"<missing>")]
CASES = [
    ("asal posted bacha",
     [[{"post_id": "p1", "platform": "youtube", "status": "posted",
        "posted_url": "https://youtu.be/x"}]],
     [("p1", "youtube", "posted", "https://youtu.be/x")]),
    ("array post_id+status band (asal bug)",
     [[{"post_id": ["p1"], "platform": "youtube", "status": ["posted"]}],
      [{"post_id": "p1", "platform": "youtube", "status": "failed"}]],
     [("p1", "youtube", "failed", "<missing>")]),
    ("number post_id band",
     [[{"post_id": 123, "platform": "youtube", "status": "posted"}]], []),
    ("object post_id band",
     [[{"post_id": {"a": 1}, "platform": "youtube", "status": "posted"}]], []),
    ("khaali/space post_id band",
     [[{"post_id": "  ", "platform": "youtube", "status": "posted"}]], []),
    ("post_id trim",
     [[{"post_id": "  p1 ", "platform": "youtube", "status": "attempting"}]],
     [("p1", "youtube", "attempting", "<missing>")]),
    ("status toString prototype band",
     [[{"post_id": "p3", "platform": "youtube", "status": "toString"}]], []),
    ("status constructor prototype band",
     [[{"post_id": "p4", "platform": "youtube", "status": "constructor"}]], []),
    ("status hasOwnProperty band",
     [[{"post_id": "p4", "platform": "youtube", "status": "hasOwnProperty"}]], []),
    ("status array band",
     [[{"post_id": "p4", "platform": "youtube", "status": ["posted"]}]], []),
    ("platform array band",
     [[{"post_id": "p4", "platform": ["youtube"], "status": "posted"}]], []),
    ("array entry band",
     [[[{"post_id": "p4", "platform": "youtube", "status": "posted"}]]], []),
    ("posted_url array saaf, entry bachi",
     [[{"post_id": "p5", "platform": "instagram", "status": "posted",
        "posted_url": ["https://x"]}]],
     [("p5", "instagram", "posted", "")]),
    ("posted_url javascript saaf, entry bachi",
     [[{"post_id": "p5", "platform": "youtube", "status": "posted",
        "posted_url": "javascript:alert(1)"}]],
     [("p5", "youtube", "posted", "")]),
    ("posted_url http saaf (backend niyam)",
     [[{"post_id": "p5", "platform": "youtube", "status": "posted",
        "posted_url": "http://x.example/v"}]],
     [("p5", "youtube", "posted", "")]),
    ("khaali posted_url untouched",
     [[{"post_id": "p6", "platform": "youtube", "status": "attempting",
        "posted_url": ""}]],
     [("p6", "youtube", "attempting", "")]),
    ("rank posted > failed (asal vyavhaar)",
     [[{"post_id": "p7", "platform": "youtube", "status": "failed"}],
      [{"post_id": "p7", "platform": "youtube", "status": "posted",
        "posted_url": "https://youtu.be/y"}]],
     [("p7", "youtube", "posted", "https://youtu.be/y")]),
    ("tie-break asal url jeete, nakli nahi",
     [[{"post_id": "p8", "platform": "youtube", "status": "posted",
        "posted_url": ["https://evil"]}],
      [{"post_id": "p8", "platform": "youtube", "status": "posted",
        "posted_url": "https://youtu.be/z"}]],
     [("p8", "youtube", "posted", "https://youtu.be/z")]),
]

srcs = {}
for rel in ("app.js", "deploy/app.js"):
    srcs[rel] = open(os.path.join(ROOT, rel), encoding="utf-8").read()
chk("dono copy identical", srcs["app.js"] == srcs["deploy/app.js"])

for rel, src in srcs.items():
    m = re.search(r"const LEDGER_RANK=\{.*?\n return \[\.\.\.m\.values\(\)\]; \}",
                  src, re.S)
    chk(rel + " mergePostingLedger mila", bool(m))
    if not m:
        continue
    js = m.group(0) + "\nconst cases=" + json.dumps([c[1] for c in CASES]) + \
        ";\nconsole.log(JSON.stringify(cases.map(cs=>mergePostingLedger(...cs)" \
        ".map(e=>[e.post_id,e.platform,e.status," \
        "('posted_url' in e)?e.posted_url:'<missing>']))));"
    with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as f:
        f.write(js)
        path = f.name
    out = subprocess.run(["node", path], capture_output=True, text=True, encoding="utf-8")
    os.unlink(path)
    got = json.loads(out.stdout) if out.returncode == 0 else None
    for (name, _lists, want), g in zip(CASES, got or [None] * len(CASES)):
        chk(rel + " " + name, g == [list(w) for w in want])

print("ALL PASS" if not fails else f"FAIL {len(fails)}")
raise SystemExit(1 if fails else 0)
