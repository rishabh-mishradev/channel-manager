"""Gaana band-soochi matrix test (23 Dec 2026).

Nayi niyam: purane hafte ki copy sirf tab roke jab asal suraksha
saboot ho — published, reviewable-in-approval, master
done/running/ready/approved, complete verified song package,
derivative published/reviewable. Baaki har roop stale.
Matrix: master ke saare adhure roop x derivative ke saare roop.
Chalao: PYTHONPATH=pipeline python pipeline/tests/test_gaana_band_soochi_23dec.py
"""
import itertools
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import novelty_registry as nreg  # noqa: E402

PASS = 0
FAIL = []


def check(name, cond):
    global PASS
    if cond:
        PASS += 1
    else:
        FAIL.append(name)
        print("FAIL", name)


ENTRY = {"job_id": "snap-song-2026-W51", "post_id": "post-w51",
         "kind": "reel"}
CAND = "snap-song-2026-W52"


def state(master=None, deriv=None):
    jobs = []
    if master is not None:
        m = {"id": "snap-song-2026-W51", "post_id": "post-w51",
             "kind": "reel"}
        m.update(master)
        jobs.append(m)
    if deriv is not None:
        d = {"id": "thumb-w51", "master_id": "snap-song-2026-W51",
             "kind": "thumbnail"}
        d.update(deriv)
        jobs.append(d)
    return {"generation_jobs": jobs, "posts": []}


def stale(master=None, deriv=None):
    return nreg._old_week_entry_stale_reason(
        state(master, deriv), dict(ENTRY), CAND)[0]


ADHURE_MASTER = [
    {}, {"status": "queued"}, {"status": "blocked"},
    {"status": "failed"}, {"status": "qa_failed"},
    {"status": "waiting"}, {"status": "making"},
    {"status": "idea"}, {"status": "script"},
    {"status": "cancelled"}, {"status": "rejected"},
    {"status": "anjaan-status"}, {"status": 123},
    {"approval_pending": {"status": "pending"}},
    {"approval_pending": True},
    {"media_url": "https://x/y.mp4"},
    {"media_url": "https://x/y.mp4", "package_ready": None},
    {"preview_error": "boom"},
    {"published": None}, {"published": 0}, {"published": ""},
    {"published": "false"},
    {"song_outputs": {"mp3": {"media_url": "https://x/a.mp3"}}},
]
DERIV_ROOP = [
    None, {}, {"status": "ready"}, {"status": "approved"},
    {"status": "done"}, {"status": "queued"},
    {"media_url": "https://x/t.jpg"},
]
for i, (m, d) in enumerate(itertools.product(ADHURE_MASTER, DERIV_ROOP)):
    check(f"matrix-adhura-{i}", stale(m, d) is True)
check("sirf-derivative-ready", stale(None, {"status": "ready"}) is True)
check("sirf-derivative-approved",
      stale(None, {"status": "approved"}) is True)
check("orphan", stale(None, None) is True)

# Sakhti: asal suraksha saboot hamesha rokega
ROK_MASTER = [
    {"published_url": "https://youtube.com/watch?v=x"},
    {"published": True}, {"status": "published"},
    {"status": "posted"}, {"status": "approved"},
    {"status": "ready"}, {"status": "done"},
    {"status": "rendered"}, {"status": "running"},
    {"status": "complete"}, {"status": "in_progress"},
    {"media_url": "https://x/y.mp4", "package_ready": True,
     "remote_verified": True, "approval_pending": True},
    {"song_outputs": {k: {"media_url": "https://x/" + k,
                          "upload_status": "uploaded",
                          "remote_verified": True}
                      for k in ("teaser", "long", "mp3")}},
]
for i, m in enumerate(ROK_MASTER):
    check(f"rok-master-{i}", stale(m) is False)
    check(f"rok-master-deriv-{i}",
          stale(m, {"status": "ready"}) is False)
check("rok-deriv-published",
      stale({"status": "queued"},
            {"published_url": "https://x/t"}) is False)
check("rok-deriv-reviewable",
      stale({"status": "queued"},
            {"media_url": "https://x/t.jpg", "package_ready": True,
             "remote_verified": True,
             "approval_pending": True}) is False)
# Same hafta kabhi stale nahi
check("same-hafta", nreg._old_week_entry_stale_reason(
    state({"status": "queued"}), dict(ENTRY),
    "snap-song-2026-W51")[0] is False)

print(f"{PASS} PASS / {len(FAIL)} FAIL")
sys.exit(1 if FAIL else 0)
