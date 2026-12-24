"""Cycle85 apply (16 Dec 2026): destinations container + surrogate twin.
Pehle tuple destinations par approval_core order rakhta tha,
channel_manifest sort karta tha (alag fingerprint); set par ek "" dusra
hash; non-ASCII destination par ensure_ascii farq se alag hash; lone
surrogate title par approval_core UnicodeEncodeError crash, app.js
URIError, channel_manifest fail-closed "". Ab: list order barkarar
(app.js twin), tuple/set/frozenset canonical sort dono python twin,
destinations JSON ensure_ascii=False, surrogate har jagah fail-closed.
Normal post fingerprint value barkarar.
Chalao: python3 pipeline/tests/test_cycle85_destinations_container_surrogate_16dec.py"""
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
base = {"title": "t", "asset_sha256": SHA, "media_sha256": SHA}

def both(**kw):
    p = dict(base, **kw)
    return ac.approval_fingerprint(p), cm.approval_sha(p)

a, c = both(destinations=["youtube"])
chk("normal list dono twin barabar, value barkarar",
    a == c == "sha256-2b660888cd9745b5ab9f1f78e602d1003ebceb6781ec64a0f72005c962f8a90e")
# 24 Dec: pinned value naya sach — 19 Dec SEV-2 resolved-media
# chaar segment + reel_kind/thumbnail_path field judne se purani
# pre-fix value stale thi; ab JS aur dono python twin ek hi
# fingerprint dete hain (cycle85 cross-twin assert).
# All-string post: JS approvalFingerprint (cycle87/89/90 pinned)
# aur dono python twin bilkul ek value — resolved-media segment
# judne ke baad bhi takkar nahi.
_allstr = {f: "" for f in ac.FIELDS_FOR_FINGERPRINT}
_allstr.update(title="t", asset_sha256=SHA, media_sha256=SHA,
               destinations=["youtube"])
chk("all-string post JS/python twin ek fingerprint",
    ac.approval_fingerprint(_allstr)
    == cm.approval_sha(_allstr)
    == "sha256-15887759ae13733d84782eaeaf37c2f7dc4e82164dc25b183eb4d50debb867b8")
a1, c1 = both(destinations=["youtube", "instagram"])
a2, c2 = both(destinations=["instagram", "youtube"])
chk("list order fingerprint mein (dono twin)", a1 == c1 != a2 == c2 != "")
for d in (("youtube", "instagram"), {"youtube", "instagram"},
          frozenset({"youtube", "instagram"})):
    a, c = both(destinations=d)
    chk(f"{type(d).__name__} canonical sort = sorted list",
        a == c == a2 != "")
a, c = both(destinations=["youtubé"])
chk("non-ASCII destination dono twin barabar", a == c != "")
for kw in ({"title": "bad\ud800x", "destinations": ["youtube"]},
           {"title": ["ok\ud800"], "destinations": ["youtube"]},
           {"destinations": ["youtub\ud800"]}):
    a, c = both(**kw)
    chk(f"surrogate {list(kw)} fail-closed, crash nahi", a == "" == c)
for d in ("youtube", 123, {"a": 1}, ["youtube", 123]):
    a, c = both(destinations=d)
    chk(f"galat destinations {d!r} fail-closed", a == "" == c)

root = os.path.join(os.path.dirname(__file__), "..", "..")
for f in ("app.js", os.path.join("deploy", "app.js")):
    src = open(os.path.join(root, f), encoding="utf-8").read()
    chk(f"{f} Cycle85 surrogate guard maujood",
        "Cycle85" in src and "catch(e){ return \"\"; }" in src)

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)
