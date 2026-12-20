"""Run #57 chaar block jad-fix test."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import novelty_registry as nr  # noqa: E402
import media_novelty as mn  # noqa: E402

# 1 stale legacy: waiting + preview media, approval nahi -> stale
st = {"generation_jobs": [{"id": "old1", "generation_status": "blocked"}]}
assert nr._legacy_entry_stale(st, {"job_id": "old1"}) is True
st_wait = {"generation_jobs": [{"id": "old1",
                                "generation_status": "waiting"}]}
assert nr._legacy_entry_stale(st_wait, {"job_id": "old1"}) is False
st_media = {"generation_jobs": [{"id": "old1",
                                 "generation_status": "blocked",
                                 "media_url": "https://x/v.mp4"}]}
assert nr._legacy_entry_stale(st_media, {"job_id": "old1"}) is False
st2 = {"generation_jobs": [{"id": "old1", "generation_status": "done",
                            "media_url": "https://x/v.mp4"}]}
assert nr._legacy_entry_stale(st2, {"job_id": "old1"}) is False

st_art = {"generation_jobs": [{"id": "old1",
                               "generation_status": "blocked",
                               "artifact": "reel.mp4"}]}
assert nr._legacy_entry_stale(st_art, {"job_id": "old1"}) is False

# 2 test-reel entry asal job ko nahi rokegi (source jaanch)
src = open(os.path.join(os.path.dirname(__file__), "..",
                        "media_novelty.py"), encoding="utf-8").read()
assert 'startswith("test-reel-")' in src and "_old_done" in src

# 2b dono status field: generation_status=waiting par status=published
# ho toh test-reel copy skip nahi hogi (exact sha block)
_fp = {"ok": True, "kind": "image", "version": mn.FP_VERSION,
       "sha256": "a" * 64, "hashes": ["0" * 16]}
_entry = {"job_id": "test-reel-snap-1", "channel": "snap",
          "role": "final", "fp": dict(_fp)}
_st_pub = {"mediaFingerprints": [dict(_entry)],
           "generation_jobs": [{"id": "test-reel-snap-1",
                                "generation_status": "waiting",
                                "status": "published"}]}
assert mn.check_media(_st_pub, dict(_fp), "job2", "snap",
                      "final")["ok"] is False
_st_wait = {"mediaFingerprints": [dict(_entry)],
            "generation_jobs": [{"id": "test-reel-snap-1",
                                 "generation_status": "waiting",
                                 "status": "waiting"}]}
assert mn.check_media(_st_wait, dict(_fp), "job2", "snap",
                      "final")["ok"] is True

# 3 BGM seed variation + novelty requeue source jaanch
rf = open(os.path.join(os.path.dirname(__file__), "..",
                       "reel_factory.py"), encoding="utf-8").read()
assert "novelty_variation" in rf
gj = open(os.path.join(os.path.dirname(__file__), "..",
                       "generation_jobs.py"), encoding="utf-8").read()
assert '_fresh_regen_item' in gj
assert 'novelty_regen_retry' in gj
print("SAB PASS")
