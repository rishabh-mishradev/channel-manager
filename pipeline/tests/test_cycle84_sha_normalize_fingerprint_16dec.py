"""Cycle84 apply (16 Dec 2026): SHA normalization teeno twin ek jaisa.
Pehle "SHA256-"+UPPERHEX par approval_core/app.js fingerprint banate
the, channel_manifest (posting lane) "" deta tha; embedded newline
wala hex channel_manifest maan leta tha, baaki nahi; "sha256:"+hex
app.js maan leta tha, python twins nahi. Ab: strip -> lowercase ->
optional "sha256-" prefix -> strip -> exact 64 hex, warna fail-closed.
Normal bare/prefixed fingerprint value barkarar.
Chalao: python3 pipeline/tests/test_cycle84_sha_normalize_fingerprint_16dec.py"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import approval_core as ac
import channel_manifest as cm

fails = []

def chk(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)

SHA = "a" * 64
base = {"title": "t", "channel": "snap", "platform": "youtube",
        "destinations": ["youtube"]}

def both(v):
    p = dict(base, asset_sha256=v, media_sha256=v)
    return ac.approval_fingerprint(p), cm.approval_sha(p)

ref, _ = both(SHA)
for v in (SHA, "sha256-" + SHA, "SHA256-" + SHA.upper(),
          " sha256- " + SHA + " ", SHA.upper(), "sha256-" + SHA + "\t"):
    a, c = both(v)
    chk(f"valid {v[:18]!r} dono twin barabar, value barkarar",
        a == c == ref != "")

for v in ("sha256:" + SHA, SHA[:32] + "\n" + SHA[32:],
          SHA[:32] + "\r\n" + SHA[32:], "sha256-" + SHA + "junk",
          "sha 256-" + SHA, "", "sha256-", SHA[:63], SHA + "a"):
    a, c = both(v)
    chk(f"galat {v[:18]!r} dono twin fail-closed", a == "" == c)

root = os.path.join(os.path.dirname(__file__), "..", "..")
for f in ("app.js", os.path.join("deploy", "app.js")):
    src = open(os.path.join(root, f), encoding="utf-8").read()
    chk(f"{f} colon prefix band, Cycle84 guard maujood",
        "Cycle84" in src and "sha256[-:]" not in src)

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)
