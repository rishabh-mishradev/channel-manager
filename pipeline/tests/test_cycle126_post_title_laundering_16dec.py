"""Cycle126: post title/id + prompt text str() laundering band.

Existing title=["Hook | SnapBakchod"] literal bankar asal post ko
rokta tha; hook_line=["viral"] dikhne wala "['viral'] | ..." title
banta tha. Pehchan/dikhne wala text sirf asal string se.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from supabase_sync import merge_pack_into_state  # noqa: E402

PASS = []
NOW = "2026-12-16T04:45:00Z"


def check(name, cond):
    PASS.append(cond)
    print(("PASS " if cond else "FAIL ") + name)


def added_post(state, prompt):
    out, s = merge_pack_into_state(state, {"prompts": [prompt]}, now=NOW)
    new = [p for p in out["posts"] if p not in state.get("posts", [])]
    return out, s, (new[-1] if new else None)


# 1. malformed headline fallback: agla asal string, warna default
_, _, p = added_post({"posts": []},
                     {"channel": "snap", "hook_line": ["viral"],
                      "title": "Asal hook"})
check("list hook_line falls to title",
      p and p["title"] == "Asal hook | SnapBakchod")
for bad in (["viral"], 123, True, {"x": 1}):
    _, _, p = added_post({"posts": []},
                         {"channel": "snap", "hook_line": bad})
    check(f"malformed hook_line {bad!r} -> Nightly idea",
          p and p["title"] == "Nightly idea | SnapBakchod")

# 2. malformed existing title asal post ko nahi rokta/rename nahi karta
_, s, p = added_post(
    {"posts": [{"id": "x1", "title": ["Hook | SnapBakchod"]}]},
    {"channel": "snap", "hook_line": "['Hook | SnapBakchod']"})
check("list existing title does not block",
      s["posts_added"] == 1 and p
      and p["title"] == "['Hook | SnapBakchod'] | SnapBakchod")

# 3. malformed existing id asal dedupe mein nahi aata; asal duplicate rukta hai
out, s, p = added_post({"posts": [{"id": 123, "title": "purana"}]},
                       {"channel": "snap", "hook_line": "Hook"})
check("int existing id ignored, post added", s["posts_added"] == 1)
_, s2, _ = added_post({"posts": out["posts"]},
                      {"channel": "snap", "hook_line": "Hook"})
check("real duplicate title blocked", s2["posts_added"] == 0)

# 4. malformed text fields store nahi hote, asal barkarar
_, _, p = added_post(
    {"posts": []},
    {"channel": "snap", "hook_line": "Hook", "script": ["s"],
     "prompt": "asal prompt", "description": 5, "caption": True,
     "source": ["x"], "media_url": ["u"], "thumbnail_url": 9,
     "analytics_note": ["n"], "hook_id": ["h"]})
check("malformed fields skipped, prompt fallback kept",
      p and p["script"] == "asal prompt" and p["description"] == ""
      and p["caption"] == "" and p["source"] == "Nightly cron (local)"
      and p["media_url"] == "" and p["thumbnail_url"] == ""
      and p["analysisNote"] == "")

# 5. malformed hash title-based id par girta hai, asal hash barkarar
_, _, p1 = added_post({"posts": []},
                      {"channel": "snap", "hook_line": "Hook",
                       "hash": ["abc"]})
_, _, p2 = added_post({"posts": []},
                      {"channel": "snap", "hook_line": "Hook"})
check("list hash == no-hash id", p1 and p2 and p1["id"] == p2["id"])
_, _, p3 = added_post({"posts": []},
                      {"channel": "snap", "hook_line": "Hook",
                       "hash": "abc123"})
check("real hash id differs", p3 and p3["id"] != p2["id"])

# 6. normal pack barkarar
_, _, p = added_post(
    {"posts": []},
    {"channel": "ramtech", "hook_line": "Client hook",
     "script": "script text", "caption": "cap", "source": "nightly",
     "media_url": "https://example.com/a.mp4", "hook_id": "h1",
     "analytics_note": "note"})
check("normal post kept",
      p and p["title"] == "Client hook | RamTech Labs"
      and p["script"] == "script text" and p["caption"] == "cap"
      and p["source"] == "Nightly cron (nightly)"
      and p["media_url"] == "https://example.com/a.mp4"
      and p["analysisNote"] == "Hook: h1 — note"
      and p["status"] == "IDEA")

print(f"\n{sum(PASS)}/{len(PASS)} PASS")
sys.exit(0 if all(PASS) else 1)
