"""Cycle88 apply (16 Dec 2026): python twins ka canonical encoder
JS Number::toString jaisa. Pehle json.dumps 1.0->"1.0", 1e16->"1e+16",
1e-05 likhta tha, app.js JSON.stringify 1.0->"1", 1e16 fixed,
0.00001 — title=1.0 vs 1 python mein alag/JS mein ek fingerprint,
string "1.0"/"Infinity"/"NaN" python fail-closed/JS hash.
Mercury READY shart: unsafe int (|v|>2^53-1) fail-closed.
Normal all-string post fingerprint barkarar.
Chalao: python3 pipeline/tests/test_cycle88_js_number_canon_16dec.py"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import approval_core as ac  # noqa: E402
import channel_manifest as cm  # noqa: E402

fails = []


def chk(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


# JS JSON.stringify reference values (node se verify kiye hue)
CASES = [
    (1.0, "1"), (-0.0, "0"), (1e16, "10000000000000000"),
    (1e21, "1e+21"), (1e20, "100000000000000000000"),
    (1e-7, "1e-7"), (1e-6, "0.000001"), (0.00001, "0.00001"),
    (0.1 + 0.2, "0.30000000000000004"), (5e-324, "5e-324"),
    (1.7976931348623157e308, "1.7976931348623157e+308"),
    (123456789012345680000.0, "123456789012345680000"),
    (999999999999999900000.0, "999999999999999900000"),
    (123456789.123, "123456789.123"), (100.0, "100"), (0.5, "0.5"),
    (-1.5e-7, "-1.5e-7"), (2, "2"), (True, "true"), (None, "null"),
    ([1.0, {"b": 2, "a": 1e-7}], '[1,{"a":1e-7,"b":2}]'),
    ({"x": -0.0}, '{"x":0}'), ({"x": 1e-6}, '{"x":0.000001}'),
]
for v, want in CASES:
    chk(f"canon {v!r}={want}",
        ac._js_canonical(v) == want == cm._js_canonical(v))

for s, amb in [("1", True), ("1.0", False), ("Infinity", False),
               ("NaN", False), ("1e400", False), ("null", True),
               ("[9007199254740993]", False),
               ("[9007199254740992]", True)]:
    chk(f"ambiguous {s!r}={amb}",
        ac._ambiguous_field_str(s) is amb
        and cm._ambiguous_field_str(s) is amb)

BASE = {"title": "t", "media_sha256": "a" * 64,
        "asset_sha256": "a" * 64, "destinations": ["youtube"]}


def fp(v):
    p = dict(BASE)
    p["title"] = v
    return ac.approval_fingerprint(p), cm.approval_sha(p)


chk("1.0 aur 1 ek fingerprint (JS twin)", fp(1.0)[0] == fp(1)[0] != "")
chk("string 1.0 hash hoti hai", fp("1.0")[0] != "")
chk("string 1 fail-closed", fp("1") == ("", ""))
chk("unsafe int fail-closed dono twin",
    fp(9007199254740993) == ("", "") and fp(-9007199254740993) == ("", ""))
chk("max safe int hash hota hai", fp(9007199254740991)[0] != "")
chk("nested unsafe int fail-closed", fp([9007199254740993]) == ("", ""))
chk("dono python twin har case mein barabar",
    all(fp(v)[0] == fp(v)[1] for v, _ in CASES))
chk("normal all-string fingerprint maujood",
    fp("Asli title")[0].startswith("sha256-"))

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)
