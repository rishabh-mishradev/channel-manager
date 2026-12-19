#!/usr/bin/env python3
"""Final jaanch 19 Dec 2026 raat — paanchvi, sabse gehri.

Pakdi gayi kamiyaan:
1. Agnes backup photo ka proof supabase_sync mein reject hota tha
   (route sirf cloudflare) aur app mein bhi (cloudflare/zhipu) —
   CF quota 0 par Agnes photo Approval READY kabhi nahi hoti.
2. provider_quota mein zhipu/openrouter canonical nahi the —
   cap 0, usage hamesha exhausted, record ValueError.
3. App approve/Final OK/reject cloud sync nahi chalate the.
4. Metadata posting samay bharta tha, Approval par khaali dikhta.
"""
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import provider_quota as pq
import supabase_sync as ss

fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


def _proof(route, model):
    sha = "a" * 64
    lines = ["ek line"]
    return {
        "image_route": route, "image_model": model,
        "media_sha256": "sha256-" + sha, "media_bytes": 12345,
        "caption_lines": lines,
        "image_route_proof": {
            "version": 1, "verified": True, "source": "generated",
            "route": route, "model": model,
            "source_sha256": "b" * 64, "source_bytes": 999,
            "source_width": 768, "source_height": 1024,
            "prompt_sha256": "c" * 64, "seed": 7,
            "final_sha256": sha, "final_bytes": 12345,
            "final_width": 1080, "final_height": 1350,
            "caption_line_count": 1,
            "caption_lines_sha256":
                ss.photo_caption_lines_sha256(lines),
            "created_at": "2026-12-19T00:00:00Z",
        },
    }


# 1. Agnes proof pass, ajnabee route fail-closed
check("agnes photo proof ok",
      ss._photo_route_proof_ok(_proof("agnes", "agnes-image-2.5")))
check("cloudflare photo proof ok barkarar",
      ss._photo_route_proof_ok(
          _proof("cloudflare", "@cf/black-forest-labs/flux-2-klein-4b")))
check("pollinations proof reject barkarar",
      not ss._photo_route_proof_ok(_proof("pollinations", "flux")))

# 2. Vision route quota ginati sach
st = pq.usage_status({})
check("zhipu cap asal", st["zhipu"]["cap"] == 100
      and st["zhipu"]["level"] == "ok")
check("openrouter cap asal", st["openrouter"]["cap"] == 50
      and st["openrouter"]["level"] == "ok")
led = {}
rec = pq.record_route_usage(led, "zhipu", {}, amount=3)
check("zhipu usage record", rec.get("recorded") is True
      and led.get("zhipu") == 3)
av = pq.availability_from_env({"ZHIPU_API_KEY": "x",
                               "OPENROUTER_API_KEY": "y"})
check("vision availability env se", av.get("zhipu") is True
      and av.get("openrouter") is True)

# 3+4. App wiring (source saboot)
root = os.path.join(os.path.dirname(__file__), "..", "..")
app = open(os.path.join(root, "app.js"), encoding="utf-8").read()
check("app agnes route proof allow",
      '["cloudflare","agnes","zhipu"]' in app)
check("approve sync chalata hai",
      app.count("_syncAfterOwnerAction()") >= 3)
check("AI_ROUTING jhootha naam nahi",
      "Meta AI" not in app.split("AI_ROUTING")[1][:600]
      and "Kling" not in app.split("AI_ROUTING")[1][:600])
check("learningDirectives migrate barkarar",
      "learningDirectives:(d.learningDirectives" in app)
check("approval card tags dikhata hai", "Tags: ${esc(" in app)

if fails:
    print("FAIL kul:", len(fails), fails)
    sys.exit(1)
print("SAB PASS")

# --- doosra hissa: hisse A/B ki kamiyaan ---
import datetime as _dt
import reel_factory as _rf
import storage_cleanup as _sc

check("visual reviews cap 64",
      "reviews[:64]" in open(os.path.join(
          root, "pipeline", "generation_jobs.py"),
          encoding="utf-8").read())
_p = _rf.ace_payload(["line ek"] * 25, env={})
check("ace duration 25 line = 100s", _p["duration"] == 100)
_p8 = _rf.ace_payload(["line ek"] * 8, env={})
check("ace duration 8 line = 60s", _p8["duration"] == 60)
_now = _dt.datetime.now(_dt.timezone.utc)
_exp = (_now - _dt.timedelta(days=30)).isoformat()
_state = {"posts": [{"id": "p1", "status": "READY",
                     "media_path": "generation/p1.mp4",
                     "media_expires_at": _exp}],
          "generation_jobs": [{
              "id": "j1", "generation_status": "done",
              "media_path": "generation/j1.mp4",
              "media_expires_at": _exp,
              "song_outputs": {"long": {
                  "media_path": "generation/j1-long.mp4"},
                  "mp3": {"media_path": "generation/j1.mp3"}}}]}
_plan = {x["object_path"] for x in _sc.plan_cleanup(_state, now=_now)}
check("cleanup done+song path candidate, READY surakshit",
      "generation/j1.mp4" in _plan
      and "generation/j1-long.mp4" in _plan
      and "generation/j1.mp3" in _plan
      and "generation/p1.mp4" not in _plan)
_yml = open(os.path.join(root, ".github", "workflows",
                         "nightly.yml"), encoding="utf-8").read()
check("storage cleanup execute chalu",
      'STORAGE_CLEANUP_EXECUTE: "1"' in _yml)
_gj = open(os.path.join(root, "pipeline", "generation_jobs.py"),
           encoding="utf-8").read()
check("agnes gate 1080 + allow_silent",
      "allow_silent=(kind == \"agnes_video\")" in _gj)
check("deadline epoch dono pass",
      "GENERATION_DEADLINE_EPOCH" in _gj)
_nr = open(os.path.join(root, "pipeline", "nightly_run.py"),
           encoding="utf-8").read()
check("waiting_since stamp quota gate", "waiting_since" in _nr)

if fails:
    print("FAIL kul (2):", len(fails), fails)
    sys.exit(1)
print("SAB PASS (2)")
