"""Cycle108 apply (16 Dec 2026): _cleanPost ke chhe song nested-object
field (song_outputs/song_package/lyrics_record/vocal_report/alignment/
audio_report) par !Array.isArray chhoota tha — typeof []==="object" se
array pass, named prop JSON sync mein ud jate the. Mercury audit
(1151 completion token) APPROVE: asal lekhak plain dict hi likhta hai,
fallback null, reader null pehle se jhelta hai.
Chalao: python3 pipeline/tests/test_cycle108_song_array_laundering_16dec.py"""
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


FIELDS = ["song_outputs", "song_package", "lyrics_record",
          "vocal_report", "alignment", "audio_report"]

for label, rel in [("app.js", "app.js"), ("deploy/app.js", "deploy/app.js")]:
    src = open(os.path.join(ROOT, rel), encoding="utf-8").read()
    for f in FIELDS:
        chk(f"{label} {f} !Array.isArray guard",
            f'!Array.isArray(x.{f})' in src
            and f'{f}:(x.{f}&&typeof x.{f}==="object")?x.{f}:null' not in src)
    exprs = {}
    for f in FIELDS:
        m = re.search(rf"{f}:\((.+?)\)\?x\.{f}:null", src)
        exprs[f] = m.group(1) if m else None
    chk(f"{label} guard expression mile", all(exprs.values()))
    if all(exprs.values()):
        js = "const x=JSON.parse(process.argv[2]);"
        for f in FIELDS:
            js += f"const g_{f}=({exprs[f]})?x.{f}:null;"
        js += ("console.log(JSON.stringify({"
               + ",".join(f"{f}:g_{f}" for f in FIELDS) + "}));")
        cases = [
            ("normal dict byte-identical",
             {f: {"long": "a.mp4", "ok": True} for f in FIELDS},
             {f: {"long": "a.mp4", "ok": True} for f in FIELDS}),
            ("array form -> null",
             {f: [{"ok": True}] for f in FIELDS},
             {f: None for f in FIELDS}),
            ("string/number/true -> null",
             {"song_outputs": "x", "song_package": 123,
              "lyrics_record": True, "vocal_report": "y",
              "alignment": 0, "audio_report": False},
             {f: None for f in FIELDS}),
            ("null/absent -> null", {}, {f: None for f in FIELDS}),
        ]
        for name, inp, want in cases:
            with tempfile.NamedTemporaryFile(
                    "w", suffix=".js", encoding="utf-8", delete=False) as tf:
                tf.write(js)
                path = tf.name
            r = subprocess.run(["node", path, json.dumps(inp)],
                               capture_output=True, text=True, encoding="utf-8")
            os.unlink(path)
            got = json.loads(r.stdout) if r.returncode == 0 else None
            chk(f"{label} {name}", got == want)

chk("app.js == deploy/app.js",
    open(os.path.join(ROOT, "app.js"), "rb").read()
    == open(os.path.join(ROOT, "deploy", "app.js"), "rb").read())

print("ALL PASS" if not fails else f"FAILURES: {fails}")
raise SystemExit(1 if fails else 0)
