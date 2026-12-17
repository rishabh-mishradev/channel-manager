"""Cycle123 apply (16 Dec 2026): casMergeIdList/_merge_id_list id
String()/str() laundering — fresh id=["p1"] asal local p1 mein merge
hokar nightly generation_status ghusa deta tha, id=123 "123" se aur
do object id "[object Object]" se takrate the; Python mein 123/"123"
aur True/"True" takra kar local item daba dete the.
Mercury audit APPROVE-WITH-TWEAKS (1783 completion token): malformed
delete no-op, no-id equality deep (casEq / == pehle se), JS/Python
non-empty-string check ek jaisa.
Fix: merge pehchan sirf non-empty string id; malformed id = no-id
item (bacha, na merge, na dabaye, na dabe); gate routing waisa hi;
jobSide dedupe sirf asal string id par.
Chalao: python3 pipeline/tests/test_cycle123_idlist_laundering_16dec.py"""
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
from supabase_sync import _merge_id_list, _is_id_list  # noqa: E402

fails = []


def chk(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


# (name, base, local, fresh, expected titles in order)
CASES = [
    ("asal merge waisa hi",
     [{"id": "p1", "title": "a", "generation_status": "queued"}],
     [{"id": "p1", "title": "b", "generation_status": "queued"}],
     [{"id": "p1", "title": "a", "generation_status": "done"}],
     [("p1", "b", "done")]),
    ("array id asal p1 mein merge nahi (asal bug)",
     [],
     [{"id": "p1", "title": "asal"}],
     [{"id": ["p1"], "title": "nakli", "generation_status": "done"}],
     [(["p1"], "nakli", "done"), ("p1", "asal", None)]),
    ("number id string id ko nahi dabata",
     [],
     [{"id": 123, "title": "local"}],
     [{"id": "123", "title": "fresh"}],
     [("123", "fresh", None), (123, "local", None)]),
    ("object id aapas mein nahi takrate",
     [],
     [{"id": {"a": 1}, "title": "local"}],
     [{"id": {"b": 2}, "title": "fresh"}],
     [({"b": 2}, "fresh", None), ({"a": 1}, "local", None)]),
    ("bool id string id se nahi takrata",
     [{"id": "true", "title": "base"}],
     [],
     [{"id": True, "title": "fresh"}],
     [(True, "fresh", None)]),
    ("khaali string id no-id jaisa",
     [],
     [{"id": "", "title": "local"}],
     [{"id": "", "title": "fresh"}],
     [("", "fresh", None), ("", "local", None)]),
    ("malformed local base mein ho toh dobara nahi (deep eq)",
     [{"id": ["x"], "title": "same"}],
     [{"id": ["x"], "title": "same"}],
     [],
     []),
    ("asal delete waisa hi",
     [{"id": "p1", "title": "a"}],
     [],
     [{"id": "p1", "title": "a"}],
     []),
    ("delete-vs-edit asal id par bacha",
     [{"id": "p1", "title": "a"}],
     [],
     [{"id": "p1", "title": "edited"}],
     [("p1", "edited", None)]),
    ("malformed fresh asal delete ko wapas nahi laata",
     [{"id": "p1", "title": "a"}],
     [],
     [{"id": ["p1"], "title": "nakli"}],
     [(["p1"], "nakli", None)]),
]


def norm(items):
    return [(i.get("id"), i.get("title"), i.get("generation_status"))
            for i in items]


for name, base, local, fresh, want in CASES:
    got = norm(_merge_id_list(base, local, fresh, [], "posts"))
    chk("py " + name, got == want)
chk("py gate malformed id par bhi id-list",
    _is_id_list([{"id": ["p1"]}]) and not _is_id_list([{"title": "x"}]))

srcs = {}
for rel in ("app.js", "deploy/app.js"):
    srcs[rel] = open(os.path.join(ROOT, rel), encoding="utf-8").read()
chk("dono copy identical", srcs["app.js"] == srcs["deploy/app.js"])

for rel, src in srcs.items():
    m = re.search(r"const casClone.*?return result; \}\nconst LEDGER_RANK",
                  src, re.S)
    chk(rel + " casMergeIdList mila", bool(m))
    if not m:
        continue
    body = m.group(0).rsplit("const LEDGER_RANK", 1)[0]
    js = body + "\nconst cases=" + json.dumps(
        [[c[1], c[2], c[3]] for c in CASES]) + \
        ";\nconsole.log(JSON.stringify(cases.map(cs=>" \
        "casMergeIdList(cs[0],cs[1],cs[2],[],'posts')" \
        ".map(i=>[i.id,i.title,i.generation_status??null]))));"
    with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as f:
        f.write(js)
        path = f.name
    out = subprocess.run(["node", path], capture_output=True, text=True, encoding="utf-8")
    os.unlink(path)
    got = json.loads(out.stdout) if out.returncode == 0 else None
    for (name, _b, _l, _f, want), g in zip(CASES, got or [None] * len(CASES)):
        chk(rel + " " + name, g == [list(w) for w in want])
    chk(rel + " jobSide dedupe sirf string id",
        "if(casValidIdItem(j)){ if(seen.has(j.id)) continue; seen.add(j.id); }"
        in src)

print("ALL PASS" if not fails else f"FAIL {len(fails)}")
raise SystemExit(1 if fails else 0)
