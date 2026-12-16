"""Cycle127: usage last str() laundering + bool calls band.

last=["2026-..."] literal "['2026-...']" bankar asal ISO date ko
max mein harata tha; last=999999999/"True" bhi store hota tha.
Dono jagah (_merge_usage + pack usage) sirf asal string last.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from supabase_sync import merge_pack_into_state, _merge_usage  # noqa: E402

PASS = []
NOW = "2026-12-16T04:50:00Z"
REAL = "2026-12-16T10:00:00Z"


def check(name, cond):
    PASS.append(cond)
    print(("PASS " if cond else "FAIL ") + name)


def pack_usage(cur, u):
    out, _ = merge_pack_into_state(
        {"usage": {"groq": cur}}, {"usage": {"groq": u}}, now=NOW)
    return out["usage"]["groq"]


# 1. malformed pack last asal date ko nahi harata
for bad in (["2026-12-17T10:00:00Z"], 999999999, True, {"x": 1}):
    r = pack_usage({"calls": 1, "last": REAL}, {"calls": 2, "last": bad})
    check(f"pack malformed last {bad!r} ignored",
          r["last"] == REAL and r["calls"] == 3)

# 2. malformed existing last bhi saaf; asal naya last jeet-ta hai
r = pack_usage({"calls": 1, "last": ["2026-12-17"]},
               {"calls": 1, "last": REAL})
check("pack malformed existing last cleaned", r["last"] == REAL)
r = pack_usage({"calls": 1, "last": REAL},
               {"calls": 1, "last": "2026-12-16T11:00:00Z"})
check("pack newer real last wins",
      r["last"] == "2026-12-16T11:00:00Z")
r = pack_usage({"calls": 1, "last": ["x"]}, {"calls": 1, "last": 5})
check("pack both malformed -> empty last", r["last"] == "")

# 3. bool calls 0, garbage calls crash nahi, negative clamp
r = pack_usage({"calls": 1, "last": REAL}, {"calls": True, "last": REAL})
check("pack bool calls counts 0", r["calls"] == 1)
r = pack_usage({"calls": "x", "last": REAL}, {"calls": 2, "last": REAL})
check("pack garbage existing calls no crash", r["calls"] == 2)
r = pack_usage({"calls": 1, "last": REAL}, {"calls": -5, "last": REAL})
check("pack negative total clamped", r["calls"] == 0)

# 4. _merge_usage wahi niyam
r = _merge_usage({}, {"groq": {"calls": 1, "last": ["2026-12-17"]}},
                 {"groq": {"calls": 5, "last": REAL}})
check("merge_usage list last ignored",
      r["groq"]["last"] == REAL and r["groq"]["calls"] == 6)
r = _merge_usage({}, {"groq": {"calls": 1, "last": True}},
                 {"groq": {"calls": 5, "last": REAL}})
check("merge_usage bool last ignored", r["groq"]["last"] == REAL)
r = _merge_usage({}, {"groq": {"calls": 1, "last": "2026-12-16T12:00:00Z"}},
                 {"groq": {"calls": 5, "last": REAL}})
check("merge_usage newer real last wins",
      r["groq"]["last"] == "2026-12-16T12:00:00Z")

print(f"{sum(PASS)}/{len(PASS)} PASS")
sys.exit(0 if all(PASS) else 1)
