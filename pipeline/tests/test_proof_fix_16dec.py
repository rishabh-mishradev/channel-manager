# Proof-fix 16 Dec: reservation adoption/sweep, 1/1/1 seema,
# photo error detail, storage cleanup asal delete (dry-run default).
import datetime
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import novelty_lifecycle as L
import snap_engine as se
import storage_cleanup as sc

NOW = "2026-12-16T10:00:00+00:00"
FP = {"script_fingerprint": {"value": "abc123"},
      "title_fingerprint": {"value": "def456"}}

# 1. Wahi creative naya job id lekar aaye toh reservation saunp do,
#    takraav par run mat roko (nightly #15 -> #16 wali jad).
state = {}
r1 = L.reserve(state, "snap", "song-old", FP, NOW, ttl_seconds=21600)
assert r1["ok"], r1
r2 = L.reserve(state, "snap", "song-new", FP,
               "2026-12-16T10:30:00+00:00", ttl_seconds=21600)
# ChatGPT Generation Fix: alag job adoption unsafe, block pakka.
assert not r2["ok"], r2
assert state["noveltyReservations"][0]["job_id"] == "song-old"
# Same job retry idempotent hai.
r2b = L.reserve(state, "snap", "song-old", FP,
                "2026-12-16T10:30:00+00:00", ttl_seconds=21600)
assert r2b["ok"] and r2b.get("duplicate"), r2b
# Alag fingerprint ka hissa mile toh ab bhi takraav (duplicate band).
FP2 = {"script_fingerprint": {"value": "abc123"},
       "title_fingerprint": {"value": "zzz999"}}
r3 = L.reserve(state, "snap", "song-other", FP2,
               "2026-12-16T10:31:00+00:00", ttl_seconds=21600)
assert not r3["ok"], r3

# 2. Kul seema 3 par per-channel 1/1/1 hi rahe, 3/3/3 nahi.
lim = se.nightly_limits({"GENERATION_JOBS_LIMIT": "3"})
assert lim["total"] == 3, lim
assert lim["per_channel"] == {"snap": 1, "editing": 1,
                              "ramtech": 1}, lim

# 3. Storage cleanup: dry-run mein delete nahi, execute par asal
#    delete call, published + purana test hate, ready wala bache.
now = datetime.datetime(2026, 12, 16, tzinfo=datetime.timezone.utc)
old = (now - datetime.timedelta(days=20)).isoformat()
st = {"posts": [
    {"id": "p1", "status": "POSTED", "posted_url": "https://x/y",
     "media_bucket": "media-temp",
     "media_path": "generation/p1/reel.mp4",
     "media_expires_at": old, "media_url": "https://signed/p1"},
    {"id": "p2", "status": "READY",
     "media_bucket": "media-temp",
     "media_path": "generation/p2/reel.mp4",
     "media_expires_at": old, "media_url": "https://signed/p2"},
    {"id": "test-reel-1", "status": "done",
     "media_bucket": "media-temp",
     "media_path": "test/test-reel-1/reel.mp4",
     "media_expires_at": old, "media_url": "https://signed/t1"},
], "generation_jobs": []}
calls = []


def fake_delete(bucket, path):
    calls.append((bucket, path))
    return {"ok": True}


dry = sc.run_cleanup(st, fake_delete, execute=False, now=now)
assert dry["dry_run"] and dry["planned"] == 2 and not calls, dry
done = sc.run_cleanup(st, fake_delete, execute=True, now=now)
assert done["deleted"] == 2 and len(calls) == 2, done
assert st["posts"][0]["media_url"] == ""
assert st["posts"][0].get("media_deleted_at")
assert st["posts"][1]["media_url"] == "https://signed/p2"

print("test_proof_fix_16dec PASS")
