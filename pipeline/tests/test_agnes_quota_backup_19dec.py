#!/usr/bin/env python3
"""19 Dec raat audit fix: CF quota 0 par Agnes backup se run chale.

Jad: Agnes route lag gaya tha par teen purani quota rok use
rok rahi thi -- (1) provider_quota ledger mein Agnes route hi
nahi tha, (2) _apply_cloudflare_quota_stop backup nahi dekhta
tha, (3) WAITING job aaj resume nahi hoti thi. Saath mein
_flux_bg mein has_agnes undefined (thumbnail crash) aur Agnes
provenance model hamesha 2.5 (2.1 fallback par jhootha proof).
"""
import datetime
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import generation_jobs as gj
import nightly_run as nr
import provider_quota as pq
import supabase_sync as ss

fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


CF = {"CLOUDFLARE_ACCOUNT_ID": "a", "CLOUDFLARE_API_TOKEN": "t"}
AG = dict(CF, AGNES_API_KEY="test-key-12345678")

# 1. Ledger gate: CF cap khatm + Agnes key = Agnes par switch
d = pq.gate_with_ledger("image", AG, {"cloudflare_flux": 25})
check("image gate CF khatm -> agnes switch",
      d["status"] == "ready" and d["route"] == "agnes"
      and d.get("switched_from") == "cloudflare_flux")
d = pq.gate_with_ledger("photo_post", AG, {"cloudflare_flux": 25})
check("photo_post gate agnes switch",
      d["status"] == "ready" and d["route"] == "agnes")
d = pq.gate_with_ledger("image", CF, {"cloudflare_flux": 25})
check("agnes key bina purana WAITING barkarar",
      d["status"] == "WAITING_FOR_FREE_QUOTA")
check("agnes asal route pehchan",
      pq.canonical_actual_route("agnes") == "agnes"
      and pq.canonical_actual_route("agnes-ai") == "agnes")
led = {}
rec = pq.record_route_usage(led, "agnes", AG, amount=3)
check("agnes usage ledger record",
      rec["recorded"] is True and led.get("agnes") == 3)

# 2. Quota stop: Agnes key ho toh job ruke nahi
with tempfile.TemporaryDirectory() as td:
    p = os.path.join(td, "model-preflight.json")
    with open(p, "w", encoding="utf-8") as fh:
        json.dump({"results": [
            {"provider": "cloudflare", "model": "m",
             "status": "dead", "http": 429,
             "wajah": "neurons quota khatm"}]}, fh)
    state = {"posts": [
        {"id": "s1", "channel": "snap", "generation_kind": "reel",
         "reel_kind": "shayari", "generation_status": "queued"}]}
    out = nr._apply_cloudflare_quota_stop(
        state, {"MODEL_PREFLIGHT_PATH": p,
                "AGNES_API_KEY": "test-key-12345678"})
    check("quota stop agnes backup par nahi rukta",
          out["exhausted"] is True and out["waiting"] == []
          and out.get("backup_route") == "agnes"
          and state["posts"][0]["generation_status"] == "queued")
    out2 = nr._apply_cloudflare_quota_stop(
        {"posts": [dict(state["posts"][0])]},
        {"MODEL_PREFLIGHT_PATH": p})
    check("agnes bina quota stop barkarar",
          len(out2["waiting"]) == 1)

# 3. WAITING job Agnes backup par turant resume
now = datetime.datetime.now(datetime.timezone.utc)
state = {"generation_jobs": [{
    "id": "w1", "channel": "snap", "generation_kind": "reel",
    "generation_status": "WAITING_FOR_FREE_QUOTA",
    "waiting_since": (now - datetime.timedelta(hours=1)).isoformat(),
    "resume_count": 0}]}
out = ss.auto_resume_waiting(state, env=dict(AG), now=now)
check("waiting job agnes backup par resume",
      out["resumed"] == ["w1"]
      and state["generation_jobs"][0]["generation_status"] == "queued")
state2 = {"generation_jobs": [{
    "id": "w2", "channel": "snap", "generation_kind": "reel",
    "generation_status": "WAITING_FOR_FREE_QUOTA",
    "waiting_since": (now - datetime.timedelta(hours=1)).isoformat(),
    "resume_count": 0}]}
out2 = ss.auto_resume_waiting(state2, env=dict(CF), now=now)
check("agnes bina waiting resume nahi", out2["resumed"] == [])

# 4. _flux_bg has_agnes crash nahi (key hi na ho toh saaf wajah)
path, wajah = gj._flux_bg("ek photo", tempfile.mkdtemp(), {})
check("flux_bg bina key saaf wajah, crash nahi",
      path is None and "AGNES" in wajah)

if fails:
    print("FAIL kul:", len(fails), fails)
    sys.exit(1)
print("SAB PASS")
