"""Cycle124: reply dedupe str() laundering band (16 Dec 2026).

Malformed existing reply/ledger key (["k1"], 123, True) asal string
draft ko rok deta tha; malformed draft id/dedup_key/channel raw store
ho jata tha. Pehchan sirf non-empty string.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from supabase_sync import merge_pack_into_state  # noqa: E402

PASS = []


def check(name, cond):
    PASS.append(cond)
    print(("PASS " if cond else "FAIL ") + name)


def draft(**kw):
    d = {"id": "c1", "dedup_key": "k1", "channel": "snap",
         "text": "hi", "draft": "hello"}
    d.update(kw)
    return d


# 1. malformed existing key asal draft ko nahi rokta
out, _ = merge_pack_into_state(
    {"replies": [{"id": "r0", "dedup_key": ["k1"]}]},
    {"replyDrafts": [draft(dedup_key="['k1']")]})
check("list-key existing does not block", len(out["replies"]) == 2)

# 2. malformed ledger key asal draft ko nahi rokta
out, _ = merge_pack_into_state(
    {"replies": [], "replyLedger": [{"dedup_key": 123, "status": "sent"}]},
    {"replyDrafts": [draft(dedup_key="123")]})
check("int ledger does not block", len(out["replies"]) == 1)

# 3. True vs "True" takraav nahi
out, _ = merge_pack_into_state(
    {"replies": [{"dedup_key": True}]},
    {"replyDrafts": [draft(dedup_key="True")]})
check("bool existing does not block", len(out["replies"]) == 2)

# 4. malformed draft (koi string pehchan nahi) skip
out, _ = merge_pack_into_state(
    {"replies": []},
    {"replyDrafts": [draft(id=["c2"], dedup_key=["k2"], channel=["snap"])]})
check("malformed draft skipped", len(out["replies"]) == 0)

# 5. dedup_key malformed par string id fallback, stored saaf
out, _ = merge_pack_into_state(
    {"replies": []},
    {"replyDrafts": [draft(id="c5", dedup_key=["k5"], channel=["snap"])]})
r = out["replies"][0] if out["replies"] else {}
check("id fallback accepted", len(out["replies"]) == 1)
check("stored dedup_key is id", r.get("dedup_key") == "c5")
check("stored channel cleaned", r.get("channel") == "")
check("stored id/comment_id strings",
      r.get("id") == "c5" and r.get("comment_id") == "c5")

# 6. asal duplicate ab bhi rukta hai (existing + ledger + same pack)
out, _ = merge_pack_into_state(
    {"replies": [{"dedup_key": "k1"}]}, {"replyDrafts": [draft()]})
check("real duplicate blocked", len(out["replies"]) == 1)
out, _ = merge_pack_into_state(
    {"replies": [], "replyLedger": [{"dedup_key": "k1", "status": "sent"}]},
    {"replyDrafts": [draft()]})
check("sent ledger blocks", len(out["replies"]) == 0)
out, _ = merge_pack_into_state(
    {"replies": []}, {"replyDrafts": [draft(), draft(id="c9")]})
check("same-pack duplicate blocked", len(out["replies"]) == 1)

# 7. normal draft barkarar
out, _ = merge_pack_into_state({"replies": []}, {"replyDrafts": [draft()]})
r = out["replies"][0] if out["replies"] else {}
check("normal draft kept", r.get("dedup_key") == "k1"
      and r.get("channel") == "snap" and r.get("status") == "PENDING"
      and r.get("needs_approval") is True)

print(f"\n{sum(PASS)}/{len(PASS)} PASS")
sys.exit(0 if all(PASS) else 1)
