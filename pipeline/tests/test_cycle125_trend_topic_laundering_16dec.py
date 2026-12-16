"""Cycle125: trend topic str() laundering band (16 Dec 2026).

Pack topic ["viral"]/123/True literal "['viral']"/"123"/"True"
bankar store ho jata tha; malformed existing topic asal string
topic ko rok deta tha. Pehchan sirf asal string se.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from supabase_sync import merge_pack_into_state  # noqa: E402

PASS = []


def check(name, cond):
    PASS.append(cond)
    print(("PASS " if cond else "FAIL ") + name)


# 1. malformed pack topic store nahi hota
for bad in (["viral dance"], 123, True, {"x": 1}, None):
    out, _ = merge_pack_into_state({"trends": []},
                                   {"trends": [{"topic": bad}]})
    check(f"malformed pack topic {bad!r} skipped", out["trends"] == [])

# 2. malformed existing asal topic ko nahi rokta
out, _ = merge_pack_into_state({"trends": [{"topic": ["viral"]}]},
                              {"trends": [{"topic": "['viral']"}]})
check("list existing does not block", len(out["trends"]) == 2)
out, _ = merge_pack_into_state({"trends": [{"topic": 123}]},
                              {"trends": [{"topic": "123"}]})
check("int existing does not block", len(out["trends"]) == 2)
out, _ = merge_pack_into_state({"trends": [{"topic": True}]},
                              {"trends": [{"topic": "True"}]})
check("bool existing does not block", len(out["trends"]) == 2)

# 3. asal duplicate ab bhi rukta hai (case/space-insensitive)
out, _ = merge_pack_into_state({"trends": [{"topic": "Viral Dance"}]},
                              {"trends": [{"topic": " viral dance "}]})
check("real duplicate blocked", len(out["trends"]) == 1)
out, _ = merge_pack_into_state(
    {"trends": []},
    {"trends": [{"topic": "a"}, {"topic": "A"}]})
check("same-pack duplicate blocked", len(out["trends"]) == 1)

# 4. normal trend barkarar
out, s = merge_pack_into_state(
    {"trends": []},
    {"trends": [{"topic": "  monsoon reel ", "channel": "snap"}]})
t = out["trends"][0] if out["trends"] else {}
check("normal trend kept", t.get("topic") == "monsoon reel"
      and t.get("channel") == "snap" and s["trends_added"] == 1)

# 5. khaali/space topic skip, error wala skip
out, _ = merge_pack_into_state(
    {"trends": []},
    {"trends": [{"topic": "   "}, {"topic": "x", "error": "boom"}]})
check("blank/error skipped", out["trends"] == [])

print(f"\n{sum(PASS)}/{len(PASS)} PASS")
sys.exit(0 if all(PASS) else 1)
