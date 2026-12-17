"""Cycle102 apply (16 Dec 2026): backup-import proof laundering band.
Pehle sanitizeImport ka proof posted_at=["2026-12-15T10:00:00Z"] ya
posted_at=2026 par bhi true tha (Date.parse coercion) — purani
approval_fingerprint/records/status APPROVED import mein zinda reh
jate the, phir migrate posted_at="" karke timestamp saboot mita deta
tha ("purani approval nahi chalegi" wala niyam tootta tha).
Mercury audit (2827 completion token): HIGH, APPROVE-WITH-TWEAKS.
Muse sudhaar: https shart barkarar (safeMediaUrl akela blob/relative
bhi deta hai), status exact STAGES string (ANALYSED asal posted
history na ude; ["APPROVED"]/"approved" band), fingerprint/records
proof ki shart nahi (bina-fingerprint asal POSTED barkarar; malformed
ko migrate sentinel/{} fail-closed karta hai).
Normal genuine posted post byte-identical.
Chalao: python3 pipeline/tests/test_cycle102_import_proof_laundering_16dec.py"""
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


def grab(src, name):
    i = src.index(f"function {name}(")
    j = src.index("\nfunction ", i + 1)
    return src[i:j]


CASES = r"""
const FP='sha256-'+'a'.repeat(64);
const base=o=>({id:'p1',status:'APPROVED',
 posted_url:'https://youtube.com/watch?v=x',
 posted_at:'2026-12-15T10:00:00Z',approval_fingerprint:FP,
 approval_status:'approved',approved_at:'2026-12-15',
 player_checked:true,
 approval_records:{'snap:youtube':{approved:true,fingerprint:FP}},...o});
const one=o=>sanitizeImport({posts:[base(o)]}).posts[0];
const out={
 good:one({}),
 analysed:one({status:'ANALYSED'}),
 noFp:one({status:'POSTED',approval_fingerprint:'',approval_records:{}}),
 arrAt:one({posted_at:['2026-12-15T10:00:00Z']}),
 numAt:one({posted_at:2026}),
 blankAt:one({posted_at:'   '}),
 badAt:one({posted_at:'kal-parso'}),
 arrStatus:one({status:['APPROVED']}),
 lowerStatus:one({status:'approved'}),
 blobUrl:one({posted_url:'blob:https://example.com/x'}),
 spaceUrl:one({posted_url:'https://youtube.com/watch?v=x y'}),
 finalOk:sanitizeImport({posts:[base({})],postingFinalOk:true}).postingFinalOk,
};
console.log(JSON.stringify(out));
"""


def run_js(app_path):
    src = open(app_path, encoding="utf-8").read()
    stages = src[src.index("const STAGES"):src.index("\n", src.index("const STAGES"))]
    si = src.index("function sanitizeImport(")
    sanitize = src[si:src.index('\ndocument.getElementById("importFile")', si)]
    extract = stages + "\n" + "\n".join(
        grab(src, n) for n in ["safeMediaUrl", "_isArrOfObjs", "_dropProto"]
    ) + "\n" + sanitize
    with tempfile.TemporaryDirectory() as td:
        ef = os.path.join(td, "extract.js")
        cf = os.path.join(td, "cases.js")
        open(ef, "w", encoding="utf-8").write(extract)
        open(cf, "w", encoding="utf-8").write(
            "const fs=require('fs');eval(fs.readFileSync(process.argv[2],'utf8'));\n"
            + CASES)
        r = subprocess.run(["node", cf, ef], capture_output=True,
                           text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def cleared(p):
    return (p["approval_fingerprint"] == "" and p["approval_records"] == {}
            and p["approval_status"] == "" and p["approved_at"] == ""
            and p["player_checked"] is False)


for label, path in [("app.js", os.path.join(ROOT, "app.js")),
                    ("deploy/app.js", os.path.join(ROOT, "deploy", "app.js"))]:
    o = run_js(path)
    chk(f"{label} asal posted proof: approval barkarar",
        o["good"]["status"] == "APPROVED"
        and o["good"]["approval_fingerprint"].startswith("sha256-")
        and o["good"]["player_checked"] is True)
    chk(f"{label} ANALYSED asal posted history barkarar",
        o["analysed"]["status"] == "ANALYSED"
        and o["analysed"]["approval_fingerprint"].startswith("sha256-"))
    chk(f"{label} bina-fingerprint asal POSTED barkarar",
        o["noFp"]["status"] == "POSTED")
    chk(f"{label} posted_at array/number/blank/galat: READY + approval saaf",
        all(o[k]["status"] == "READY" and cleared(o[k])
            for k in ["arrAt", "numAt", "blankAt", "badAt"]))
    chk(f"{label} status array/lowercase laundering band",
        all(o[k]["status"] == "READY" and cleared(o[k])
            for k in ["arrStatus", "lowerStatus"]))
    chk(f"{label} blob/space posted_url proof nahi",
        all(o[k]["status"] == "READY" and cleared(o[k])
            for k in ["blobUrl", "spaceUrl"]))
    chk(f"{label} import par postingFinalOk band", o["finalOk"] is False)

chk("app.js == deploy/app.js",
    open(os.path.join(ROOT, "app.js"), "rb").read()
    == open(os.path.join(ROOT, "deploy", "app.js"), "rb").read())

print("ALL PASS" if not fails else f"FAILURES: {fails}")
raise SystemExit(1 if fails else 0)
