"""Cycle133: postingLedger status list/dict (unhashable) crash.

merge_posting_ledger mein `st not in _LEDGER_RANK` (dict) par
status=["posted"] ya {"x":1} TypeError deta tha aur poora CAS
rebase gir jata tha — state sync hi nahi hota tha.
Fix: isinstance(st, str) guard; malformed status entry skip,
bilkul malformed post_id jaisa. Asal status byte-for-byte waisa hi.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from supabase_sync import merge_posting_ledger  # noqa: E402

PASS = []


def check(name, cond):
    PASS.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name)


def entry(status, pid="p1", plat="youtube", **kw):
    return {"post_id": pid, "platform": plat, "status": status, **kw}


# malformed status — crash nahi, entry skip
for bad in (["posted"], {"x": 1}, ["attempting"], {"s": "posted"}):
    check(f"status={type(bad).__name__} skip, no crash",
          merge_posting_ledger([entry(bad)]) == [])
for bad in (123, None, True, 2.5):
    check(f"status={bad!r} skip",
          merge_posting_ledger([entry(bad)]) == [])
check("status missing skip",
      merge_posting_ledger([{"post_id": "p1", "platform": "youtube"}]) == [])
check("unknown status string skip",
      merge_posting_ledger([entry("done")]) == [])

# malformed entry ke saath asal entry bachi rahe (rebase na gire)
out = merge_posting_ledger(
    [entry(["posted"], pid="bad"), entry("posted", pid="good")])
check("malformed ke saath asal entry barkarar",
      len(out) == 1 and out[0]["post_id"] == "good")

# asal vyavhaar barkarar: rank posted > attempting > failed > blocked
out = merge_posting_ledger([entry("attempting")], [entry("posted")])
check("posted attempting ko haraaye", out[0]["status"] == "posted")
out = merge_posting_ledger([entry("posted")], [entry("failed")])
check("posted failed se na ghate", out[0]["status"] == "posted")
out = merge_posting_ledger([entry("blocked")], [entry("attempting")])
check("attempting blocked se upar", out[0]["status"] == "attempting")

# platform unhashable pehle se safe (tuple membership) — barkarar
check("platform list skip",
      merge_posting_ledger([entry("posted", plat=["youtube"])]) == [])

print(f"\n{sum(PASS)}/{len(PASS)} PASS")
sys.exit(0 if all(PASS) else 1)
