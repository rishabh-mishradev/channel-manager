#!/usr/bin/env python3
"""19 Dec doosri mock-run jaanch ke fix.

1. agnes-flux route Agnes mein gina jaye, Cloudflare mein nahi.
2. agnes_video ledger kind hai (cap/gate se bahar nahi).
3. Sirf AGNES key par WAITING resume-ready.
4. Agnes 429 par 2.1 fallback call nahi.
5. Song-reel gate Kaggle cap 4 par rukta hai.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import gen_images
import nightly_run as nr
import provider_quota as pq
import supabase_sync as ss

fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


check("agnes-flux route agnes",
      pq.canonical_actual_route("agnes-flux+thumbnail-engine") == "agnes")
check("flux route cloudflare barkarar",
      pq.canonical_actual_route("cloudflare-flux") == "cloudflare_flux")
check("agnes_video ledger kind",
      pq.canonical_ledger_kind("agnes_video") == "agnes_video"
      and pq.canonical_ledger_kind("direct_video") == "agnes_video")
d = pq.gate_with_ledger("agnes_video", {"AGNES_API_KEY": "x"},
                        {"agnes": 120})
check("agnes_video cap par WAITING",
      d["status"] != "ready")
check("sirf agnes key resume ready",
      ss._free_provider_ready(
          {"generation_kind": "reel"}, {"AGNES_API_KEY": "x"}) is True)

# Agnes 429: fallback call nahi honi chahiye
calls = []
_orig_post = gen_images._post
_orig_throttle = gen_images._agnes_throttle
os.environ["AGNES_API_KEY"] = "test-key"
gen_images._agnes_throttle = lambda: None


def fake_post(url, payload, headers=None, timeout=180, **kw):
    calls.append(payload.get("model"))
    raise RuntimeError("HTTP Error 429: Too Many Requests")


gen_images._post = fake_post
try:
    gen_images.agnes("ek photo", w=736, h=1312)
    check("agnes 429 raise", False)
except RuntimeError:
    check("agnes 429 raise, fallback nahi", len(calls) == 1)
finally:
    gen_images._post = _orig_post
    gen_images._agnes_throttle = _orig_throttle

# Song cap: kaggle+hf dono 4/4, song_reel queued -> WAITING
# 24 Dec: asal ledger shape {date, usage, recorded_ids} hai
# (daily_ledger); purana fixture "routes" deta tha, jo corrupt
# ledger banta hai — aur gate corrupt flag gira kar fail-open
# ready de raha tha (code jad, nightly_run mein fix). Ab cap
# asal shape par parkha jata hai, corrupt alag se bhi.
state = {"generation_jobs": [{
    "id": "sg1", "channel": "snap", "generation_kind": "song_reel",
    "reel_kind": "song", "generation_status": "queued"}],
    "posts": [],
    "provider_usage_ledger": {"date": nr._ist_today(),
                              "usage": {"kaggle": 4, "hf_zerogpu": 4},
                              "recorded_ids": []}}
env = {"KAGGLE_USERNAME": "u", "KAGGLE_KEY": "k", "HF_TOKEN": "h",
       "AGNES_API_KEY": "x"}
try:
    nr._provider_quota_gate(state, env)
    st = state["generation_jobs"][0]["generation_status"]
except Exception as e:
    st = "error:" + str(e)
check("song cap 4 par gate rukta hai", st != "queued")

# Corrupt ledger (usage hi nahi) fail-closed WAITING, ready nahi
state2 = {"generation_jobs": [{
    "id": "sg2", "channel": "snap", "generation_kind": "song_reel",
    "reel_kind": "song", "generation_status": "queued"}],
    "posts": [],
    "provider_usage_ledger": {"date": nr._ist_today(),
                              "routes": {"kaggle": 4, "hf_zerogpu": 4}}}
try:
    nr._provider_quota_gate(state2, env)
    st2 = state2["generation_jobs"][0]["generation_status"]
except Exception as e:
    st2 = "error:" + str(e)
check("corrupt ledger fail-closed rukta hai",
      st2.startswith("WAITING"))

if fails:
    print("FAIL kul:", len(fails), fails)
    sys.exit(1)
print("SAB PASS")
