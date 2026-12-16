"""Cycle132: pack channel dict/list (unhashable) crash.

Nightly pack prompt/trend ka channel={"x":1} ya ["snap"] ho toh
`ch in CHANNEL_NAMES` TypeError deta tha aur poora
merge_pack_into_state gir jata tha (na post, na history, na usage).
format_violation/_banned_terms bhi wahi crash karte the.
Fix: _known_channel — sirf asal string channel jaana-pehchana,
baaki unknown jaisa (post/hook nahi, crash nahi).
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from supabase_sync import (  # noqa: E402
    _banned_terms, _known_channel, format_violation,
    merge_pack_into_state)

PASS = []


def check(name, cond):
    PASS.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name)


# _known_channel
check("known snap", _known_channel("snap") is True)
check("known editing", _known_channel("editing") is True)
check("unknown str", _known_channel("nope") is False)
check("dict channel", _known_channel({"x": 1}) is False)
check("list channel", _known_channel(["snap"]) is False)
check("int/None/bool", not any(
    _known_channel(v) for v in (123, None, True)))

# format_violation / _banned_terms crash nahi
check("format_violation dict channel",
      format_violation({"x": 1}, {"prompt": "anime"}) == "")
check("format_violation list channel",
      format_violation(["snap"], {"prompt": "anime"}) == "")
check("banned_terms dict channel real-photo extra barkarar",
      "watercolor" in _banned_terms({"x": 1}))
check("banned_terms snap stock barkarar",
      "stock" in _banned_terms("snap"))

# merge_pack: malformed prompt channel — crash nahi, post nahi,
# prompt nightlyPrompts mein barkarar (unknown-string jaisa)
for bad in ({"x": 1}, ["snap"]):
    st, summ = merge_pack_into_state({}, {"prompts": [
        {"channel": bad, "title": "t", "hook_line": "hook",
         "hash": "h1", "hook_id": "hk1", "prompt": "anime style"}]})
    check(f"merge prompt channel={type(bad).__name__} no crash/post",
          summ["posts_added"] == 0 and len(st["nightlyPrompts"]) == 1)
    check(f"merge prompt channel={type(bad).__name__} hook history khaali",
          st["nightlyHookHistory"] == {})

# malformed trend channel — crash nahi, snap fallback (purana vyavhaar)
st, summ = merge_pack_into_state({}, {"trends": [
    {"channel": {"x": 1}, "topic": "naya trend"}]})
check("merge trend dict channel snap fallback",
      summ["trends_added"] == 1
      and st["trends"][-1]["channel"] == "snap")

# asal channel wala prompt pehle jaisa hi chale
st, summ = merge_pack_into_state({}, {"prompts": [
    {"channel": "snap", "title": "t", "hook_line": "asal hook",
     "hash": "h9", "hook_id": "hk9",
     "prompt": "real life photo, ladka gali mein"}]})
check("asal snap prompt post bana", summ["posts_added"] == 1)
check("asal snap hook history", st["nightlyHookHistory"].get("snap") == ["hk9"])

# banned format asal channel par ab bhi block
st, summ = merge_pack_into_state({}, {"prompts": [
    {"channel": "snap", "title": "t", "hook_line": "h",
     "hash": "h10", "prompt": "anime cartoon style reel banao"}]})
check("banned format ab bhi block",
      summ["format_blocked_count"] == 1 and summ["posts_added"] == 0)

print(f"\n{sum(PASS)}/{len(PASS)} PASS")
sys.exit(0 if all(PASS) else 1)
