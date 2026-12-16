"""Cycle134: effectCooldownLedger seq/at malformed crash.

_rebase_state ka union-merge sirf dict-entry jaanchta tha; seq="a"/
{"x":1} ya at="b"/[1] wali entry sort mein raw TypeError deti thi —
designed fail-closed SupabaseConflictError ki jagah poora CAS
rebase crash. Fix: seq None ya int>=0 (bool nahi), at None ya
finite int/float (bool nahi); warna wahi fail-closed conflict.
Asal entry (seq int, at int epoch) byte-for-byte waisi hi.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from supabase_sync import _rebase_state, SupabaseConflictError  # noqa: E402

PASS = []


def check(name, cond):
    PASS.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name)


def rebase(base, local, fresh):
    return _rebase_state(
        {"effectCooldownLedger": base},
        {"effectCooldownLedger": local},
        {"effectCooldownLedger": fresh}, [])


def fails_closed(base, local, fresh):
    try:
        rebase(base, local, fresh)
        return False
    except SupabaseConflictError:
        return True
    except Exception:
        return False  # raw TypeError = purana bug


# asal bug wala case: teeno taraf malformed seq/at
check("seq str/dict + at str fail-closed, raw crash nahi",
      fails_closed([{"seq": "a", "at": 1}],
                   [{"seq": {"x": 1}, "at": 2}],
                   [{"seq": 1, "at": "b"}]))
for bad in ("a", {"x": 1}, [1], True, -5, 1.5):
    check(f"seq={bad!r} fail-closed",
          fails_closed([], [{"seq": bad, "at": 1}], []))
for bad in ("b", [1], {"x": 1}, True, float("nan"), float("inf")):
    check(f"at={bad!r} fail-closed",
          fails_closed([], [], [{"seq": 1, "at": bad}]))

# asal vyavhaar barkarar: union, dedupe, seq kram, cap
out = rebase([{"effect_id": "a", "seq": 1, "at": 100}],
             [{"effect_id": "b", "seq": 2, "at": 200}],
             [{"effect_id": "a", "seq": 1, "at": 100},
              {"effect_id": "c", "seq": 3, "at": 300}])
check("union+dedupe+seq kram barkarar",
      [e["effect_id"] for e in out["effectCooldownLedger"]]
      == ["a", "b", "c"])
check("seq/at missing (None) entry chalti hai",
      len(rebase([], [{"effect_id": "x"}], [])
          ["effectCooldownLedger"]) == 1)
check("seq=0 aur float at chalta hai",
      len(rebase([], [{"seq": 0, "at": 1.5}], [])
          ["effectCooldownLedger"]) == 1)
check("khaali ledger khaali hi",
      rebase([], [], [])["effectCooldownLedger"] == [])
check("non-dict entry pehle jaisa fail-closed",
      fails_closed([], ["x"], []))
check("ledger list nahi toh fail-closed",
      fails_closed([], "x", []))

print(f"\n{sum(PASS)}/{len(PASS)} PASS")
sys.exit(0 if all(PASS) else 1)
