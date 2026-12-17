"""Cycle117 apply (16 Dec 2026): loadScheduleUndo stored changes bina
jaanch lautata tha — prevDate object/array seedha post.scheduleDate/Time
mein ghus jata tha (save ke saath db mein), null entry par doScheduleUndo
crash hokar undo record hamesha atka rehta tha, junk entry confirm ginati
mein judti thi. Writer (applyFillDays, ekmatra) hamesha {when,changes:
[{id,date,prevDate,prevTime}]} string shape likhta hai. Mercury audit
(2938 completion token) APPROVE. Fix: sirf writer-shape entry chalegi,
malformed entry gir jayegi (blank nahi), kept khaali ho toh null.
Chalao: python3 pipeline/tests/test_cycle117_scheduleundo_laundering_16dec.py"""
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


VALID = {"id": "p1", "date": "2026-12-20", "prevDate": "", "prevTime": ""}
# (naam, stored, expected loadScheduleUndo())
CASES = [
    ("normal writer record jaisa tha waisa",
     json.dumps({"when": "2026-12-16T04:00:00.000Z", "changes": [
         dict(VALID, title="Reel", channel="snap", time="")]}),
     {"when": "2026-12-16T04:00:00.000Z", "changes": [VALID]}),
    ("prevDate/prevTime asal purani tareekh chalegi",
     json.dumps({"when": "x", "changes": [
         {"id": "p1", "date": "2026-12-20",
          "prevDate": "2026-12-18", "prevTime": "20:00"}]}),
     {"when": "x", "changes": [{"id": "p1", "date": "2026-12-20",
                                 "prevDate": "2026-12-18",
                                 "prevTime": "20:00"}]}),
    ("object prevDate laundering band (entry giri)",
     json.dumps({"changes": [dict(VALID, prevDate={"evil": 1})]}), None),
    ("array prevTime band (entry giri)",
     json.dumps({"changes": [dict(VALID, prevTime=["23:59"])]}), None),
    ("null entry crash band, valid saath wala bacha",
     json.dumps({"changes": [None, VALID]}),
     {"when": "", "changes": [VALID]}),
    ("junk-only changes null (ginati jhooth nahi)",
     json.dumps({"changes": [1, "x", None]}), None),
    ("array/number/khaali id band",
     json.dumps({"changes": [dict(VALID, id=["p1"]),
                             dict(VALID, id=7), dict(VALID, id="")]}), None),
    ("galat calendar date band (30 Feb)",
     json.dumps({"changes": [dict(VALID, date="2026-02-30")]}), None),
    ("array date band",
     json.dumps({"changes": [dict(VALID, date=["2026-12-20"])]}), None),
    ("galat prevTime band (24:00)",
     json.dumps({"changes": [dict(VALID, prevTime="24:00")]}), None),
    ("prevDate gayab ho toh khaali (writer hamesha likhta hai)",
     json.dumps({"changes": [{"id": "p1", "date": "2026-12-20"}]}),
     {"when": "", "changes": [VALID]}),
    ("ajnabi key bahar, when non-string khaali",
     json.dumps({"when": ["x"], "evil": 1,
                 "changes": [dict(VALID, evil=1)]}),
     {"when": "", "changes": [VALID]}),
    ("top-level array bahar", json.dumps([VALID]), None),
    ("changes array nahi bahar",
     json.dumps({"changes": VALID}), None),
    ("kharab JSON bahar", "{nahi", None),
    ("kuch stored nahi bahar", None, None),
]

for label, rel in [("app.js", "app.js"), ("deploy/app.js", "deploy/app.js")]:
    src = open(os.path.join(ROOT, rel), encoding="utf-8").read()
    chk(f"{label} purana raw loadScheduleUndo gaya",
        "if(u&&Array.isArray(u.changes)&&u.changes.length) return u;"
        not in src)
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

    parts = [extract(n) for n in ("_cleanScheduleDate",
                                  "_cleanScheduleTime",
                                  "loadScheduleUndo",
                                  "doScheduleUndo")]
    chk(f"{label} saare function mile", all(parts))
    if not all(parts):
        continue
    js = ("let _stored=null;\n"
          "const localStorage={getItem:()=>_stored,"
          "removeItem:()=>{_stored=null}};\n"
          "let db={posts:[{id:'p1',scheduleDate:'2026-12-20',"
          "scheduleTime:'10:00'}]};\n"
          "const save=()=>{},renderAll=()=>{};\n"
          + "\n".join(parts) + "\n"
          "const CASES=" + json.dumps([c[1] for c in CASES]) + ";\n"
          "const loads=CASES.map(c=>{_stored=c;"
          "return loadScheduleUndo();});\n"
          # asal undo: object prevDate db mein nahi ghusna chahiye,
          # null+valid crash nahi, normal undo tareekh wapas kare
          "_stored=JSON.stringify({changes:[{id:'p1',date:'2026-12-20',"
          "prevDate:{evil:1},prevTime:['23:59']}]});\n"
          "const r1=doScheduleUndo();\n"
          "const afterEvil=[db.posts[0].scheduleDate,"
          "db.posts[0].scheduleTime];\n"
          "_stored=JSON.stringify({changes:[null,{id:'p1',"
          "date:'2026-12-20',prevDate:'',prevTime:''}]});\n"
          "const r2=doScheduleUndo();\n"
          "const afterUndo=[db.posts[0].scheduleDate,"
          "db.posts[0].scheduleTime,_stored];\n"
          "console.log(JSON.stringify({loads,r1,afterEvil,r2,"
          "afterUndo}));\n")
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
    chk(f"{label} evil undo db chhua nahi",
        got["afterEvil"] == ["2026-12-20", "10:00"])
    chk(f"{label} normal undo tareekh wapas + record saaf",
        got["afterUndo"] == ["", "", None])

chk("app.js == deploy/app.js identical",
    open(os.path.join(ROOT, "app.js"), "rb").read()
    == open(os.path.join(ROOT, "deploy/app.js"), "rb").read())

print(f"\n{'ALL PASS' if not fails else 'FAILURES: ' + str(fails)}")
raise SystemExit(1 if fails else 0)
