"""Cycle86 apply (16 Dec 2026): fingerprint field-safe twin.
Pehle channel_manifest _approval_field_safe non-str dict key / nested
surrogate / circular / deep nesting par "" deta tha, approval_core
hash bana deta tha; set/frozenset/bytes/NaN/Inf/complex field dono
hash karte the (set repr order nondeterministic). Mercury NOT READY
shartein: set/frozenset outright reject, non-finite float reject,
non-JSON type allowlist se bahar reject, surrogate recursive.
Ab dono python twin ek jaisa strict guard; normal post hash barkarar;
set destinations (Cycle85) ab bhi chalte hain.
Chalao: python3 pipeline/tests/test_cycle86_field_safe_twin_16dec.py"""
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
base = {"title": "t", "asset_sha256": SHA, "media_sha256": SHA,
        "destinations": ["youtube"]}

def both(**kw):
    p = dict(base, **kw)
    return ac.approval_fingerprint(p), cm.approval_sha(p)

a, c = both()
chk("normal post dono twin barabar, value barkarar (Cycle85 wala)",
    a == c == "sha256-6cb3fe4b46324ee889a69485b6b430d297829453db7e181d66929238e248d9bb")
for ok in (None, 123, 1.5, True, ["a", 1], {"a": "b"}, ("a", 1)):
    a, c = both(title=ok)
    chk(f"JSON-allowlist field {type(ok).__name__} hash dono barabar",
        a == c != "")
circ = []
circ.append(circ)
deep = "x"
for _ in range(60):
    deep = [deep]
bad = [{1: "a"}, {True: "a"}, {None: "a"}, {(1, 2): "a"},
       {"a": {2: "b"}}, [{3: "c"}], {"a", "b"}, frozenset({"a", "b"}),
       {"\ud800"}, frozenset({"\ud800"}), {"a": "\ud800"}, circ, deep,
       float("nan"), float("inf"), float("-inf"), b"abc",
       bytearray(b"abc"), 1 + 2j]
for v in bad:
    a, c = both(title=v)
    chk(f"malformed field {type(v).__name__} dono twin fail-closed",
        a == c == "")
a, c = both(destinations={"youtube", "instagram"})
chk("set destinations (Cycle85) ab bhi hash, dono barabar", a == c != "")
a, c = both(destinations=["\ud800"])
chk("surrogate destination dono fail-closed", a == c == "")

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
