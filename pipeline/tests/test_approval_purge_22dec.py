# 22 Dec 2026: Approval kharab media purge — bucket + card safai.
import copy
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import approval_purge as ap  # noqa: E402

SIGNED = ("https://x.supabase.co/storage/v1/object/sign/"
          "media-temp/generation/job1/reel.mp4?token=abc")


def _state():
    return {
        "posts": [
            {"id": "p1", "status": "READY", "title": "kharab reel",
             "script": "line", "media_url": SIGNED,
             "media_path": "generation/job1/reel.mp4",
             "thumbnail_path": "generation/job1/thumb.jpg",
             "generation_status": "blocked",
             "preview_only": True, "asset_sha256": "a" * 64},
            {"id": "p2", "status": "READY", "title": "gaana",
             "generation_status": "WAITING_FOR_VOCAL_REVIEW",
             "preview_only": True,
             "song_outputs": {
                 "long": {"media_path": "generation/s/long.mp4",
                          "media_url": SIGNED.replace(
                              "job1/reel", "s/long")},
                 "mp3": {"media_path": "generation/s/song.mp3"}}},
            {"id": "p3", "status": "APPROVED", "title": "approved",
             "media_path": "generation/keep/a.mp4"},
            {"id": "p4", "status": "IDEA", "title": "idea",
             "media_path": "generation/idea/b.mp4"},
            {"id": "p5", "status": "READY", "title": "bina media",
             "generation_status": "queued"},
        ],
        "generation_jobs": [
            {"id": "job1", "post_id": "p1",
             "generation_status": "blocked",
             "media_path": "generation/job1/reel.mp4",
             "audio_path": "generation/job1/voice.mp3"},
            {"id": "job9", "preview_only": True,
             "generation_status": "done",
             "media_url": SIGNED.replace("job1/reel", "job9/x")},
            {"id": "job10", "generation_status": "queued",
             "title": "queue wala, media nahi"},
        ],
        "noveltyLedger": [{"id": "n1"}],
    }


# Dry-run: ginati sahi, state achhua, delete zero.
st = _state()
before = copy.deepcopy(st)
calls = []
res = ap.run_purge(st, lambda b, p: calls.append((b, p)) or
                   {"ok": True}, execute=False)
assert st == before and calls == [], res
assert res["approval_visible_before"] == 4, res  # p1 p2 p5 job9
assert res["targets"] == 5, res                  # + job1 counterpart
assert res["objects"] == 6, res

# Execute: sab object delete, card saaf, approved/idea/queue bache.
st = _state()
deleted = []
res = ap.run_purge(
    st, lambda b, p: deleted.append((b, p)) or {"ok": True},
    execute=True)
assert res["deleted"] == 6 and res["failed"] == [], res
assert res["approval_visible_after"] == 0, res
p1, p2, p3, p4, p5 = st["posts"]
assert p1["status"] == "MAKING" and p1["preview_only"] is False
assert "media_url" not in p1 and "media_path" not in p1
assert p1["script"] == "line" and p1["title"] == "kharab reel"
assert p1["generation_status"] == "queued"
assert "song_outputs" not in p2
assert p2["generation_status"] == "queued"
assert p3["media_path"] == "generation/keep/a.mp4"   # APPROVED bacha
assert p4["media_path"] == "generation/idea/b.mp4"   # IDEA bacha
assert p5["status"] == "MAKING"
job1, job9, job10 = st["generation_jobs"]
assert "media_path" not in job1 and "audio_path" not in job1
assert job9["preview_only"] is False
assert job9["generation_status"] == "queued"
assert job10 == {"id": "job10", "generation_status": "queued",
                 "title": "queue wala, media nahi"}
assert st["noveltyLedger"] == [{"id": "n1"}]
assert ("media-temp", "generation/job1/voice.mp3") in deleted

# Delete fail: woh item waisa hi, baaki saaf, jhootha pass nahi.
st = _state()
res = ap.run_purge(
    st,
    lambda b, p: {"ok": False, "error": "HTTP 500"}
    if p.endswith("thumb.jpg") else {"ok": True},
    execute=True)
assert len(res["failed"]) == 1, res
assert st["posts"][0]["media_path"] == "generation/job1/reel.mp4"
assert res["approval_visible_after"] >= 1, res

# Ajnabi path kabhi delete nahi: generation/test ke bahar wala.
st = {"posts": [{"id": "x", "status": "READY",
                 "media_path": "private/secret.mp4",
                 "media_url": "https://example.com/a.mp4"}],
      "generation_jobs": []}
res = ap.run_purge(st, lambda b, p: {"ok": True}, execute=True)
assert res["objects"] == 0 and res["deleted"] == 0, res

print("approval-purge 22dec: sab pass")
