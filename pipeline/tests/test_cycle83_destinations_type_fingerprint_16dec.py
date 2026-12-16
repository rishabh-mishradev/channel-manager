"""Cycle83 apply (16 Dec 2026): destinations type fingerprint mein.
destinations list-of-str (NUL bina) ya None na ho toh teeno twin
(channel_manifest, approval_core, app.js+deploy) fail-closed "".
Pehle approval_core ["youtube",123] par aur app.js string/dict/number
destinations par fingerprint bana deta tha, channel_manifest ""
deta tha (twin inconsistency — approval ek lane mein, posting band).
Normal list/None fingerprint barkarar.
Chalao: python3 pipeline/tests/test_cycle83_destinations_type_fingerprint_16dec.py"""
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
        "asset_sha256": SHA, "media_sha256": SHA}

for dest in (["youtube"], ["youtube", "instagram"], [], None):
    p = dict(base, destinations=dest)
    chk(f"valid {dest!r} dono twin barabar fingerprint",
        ac.approval_fingerprint(p) == cm.approval_sha(p) != "")

for dest in (["youtube", 123], ["youtube", None], ["youtube", True],
             ["youtube\x00x"], "youtube", {"0": "youtube"}, 123, True):
    p = dict(base, destinations=dest)
    chk(f"galat {dest!r} dono twin fail-closed",
        ac.approval_fingerprint(p) == "" == cm.approval_sha(p))

root = os.path.join(os.path.dirname(__file__), "..", "..")
for f in ("app.js", os.path.join("deploy", "app.js")):
    src = open(os.path.join(root, f), encoding="utf-8").read()
    chk(f"{f} destinations guard maujood",
        "Cycle83" in src and "Array.isArray(p.destinations)" in src)

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)
