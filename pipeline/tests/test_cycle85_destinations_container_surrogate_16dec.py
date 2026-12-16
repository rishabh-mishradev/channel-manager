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
    a == c == "sha256-6cb3fe4b46324ee889a69485b6b430d297829453db7e181d66929238e248d9bb")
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
