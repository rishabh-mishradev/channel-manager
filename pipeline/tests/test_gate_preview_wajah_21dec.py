"""21 Dec gate/preview/wajah fix:
1) ramtech_p0 secret regex placeholder (<redacted>/•••masked•••)
   ko asal secret na mane, asal value ab bhi pakde.
2) supabase_sync analysisNote redact karke likhe.
3) gate-block par purana verified preview carry ho, stale READY
   media na bache.
4) _maybe_requeue_blocked aaj blocked gaana usi din requeue na
   kare, agle din kare; reel par ye rok nahi.
5) pass-2 merge blocked wajah na mitaye, done par na chipkaye.
Network bilkul nahi.
Chalao: python pipeline/tests/test_gate_preview_wajah_21dec.py"""
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import nightly_run as nr  # noqa: E402
import ramtech_p0 as rp  # noqa: E402
import supabase_sync as ss  # noqa: E402

NOW = dt.datetime(2026, 12, 21, 2, 30, tzinfo=dt.timezone.utc)

# --- 1) placeholder exclude, asal secret ab bhi hit ---
for text in ("password: <redacted>", "api_key=<redacted>",
             "token = •••masked•••", "password is <redacted>",
             "otp is •••masked•••.", 'password: "<redacted>"',
             "url?token=<redacted>&x=1"):
    scan = rp.privacy_scan(text)
    assert "secret" not in scan["hits"], (text, scan)
    assert "secret_phrase" not in scan["hits"], (text, scan)
for text in ("password: hunter2secret", "api_key=abc123xyz",
             "password is hunter2secret",
             "password: <redacted>hunter2",
             "token = •••masked•••hunter2"):
    scan = rp.privacy_scan(text)
    assert not scan["ok"], (text, scan)
# mask_text ka output dobara scan par saaf
assert rp.privacy_scan(rp.mask_text("password: hunter2secret"))["ok"]

# --- 2) note redact karke ---
state = {"posts": [{"id": "p1", "channel": "snap",
                    "generation_kind": "reel", "status": "MAKING"}],
         "generation_jobs": []}
ss.apply_job_result(state, "p1", {
    "generation_status": "blocked", "kind": "reel",
    "route": "api_key: routeSecret123",
    "media_url": "https://x.example/v.mp4?token=signedSecret9&y=1",
    "generation_error": "upload fail password=hunter2secret "
                        "Bearer bearerSecret7"}, now=NOW)
note = state["posts"][0]["analysisNote"]
for leaked in ("routeSecret123", "signedSecret9", "hunter2secret",
               "bearerSecret7"):
    assert leaked not in note, (leaked, note)
assert "<redacted>" in note, note
assert "blocked" in note, note

# --- 3) gate-block par verified preview carry ---
def _preview_state(**over):
    post = {"id": "p2", "channel": "snap", "generation_kind": "reel",
            "status": "MAKING", "preview_only": True,
            "remote_verified": True,
            "media_url": "https://x.example/preview.mp4",
            "video_url": "https://x.example/preview.mp4",
            "audio_url": "https://x.example/preview.mp3",
            "thumbnail_url": "https://x.example/thumb.jpg",
            "media_sha256": "sha256-" + "a" * 64,
            "audio": {"voice": True}, "package_ready": True,
            "approval_pending": {"job_id": "p2"}}
    post.update(over)
    return {"posts": [post], "generation_jobs": []}

st = _preview_state()
ss.apply_job_result(st, "p2", {
    "generation_status": "blocked", "kind": "reel",
    "generation_error": "quality gate fail"}, now=NOW)
post = st["posts"][0]
assert post["generation_status"] == "blocked", post
assert post["media_url"] == "https://x.example/preview.mp4", post
assert post["audio_url"] == "https://x.example/preview.mp3", post
assert post["preview_only"] is True, post
assert post["remote_verified"] is True, post
assert post["audio"] == {"voice": True}, post
# READY ka jhootha daava nahi
assert post["package_ready"] is False, post
assert "approval_pending" not in post, post
assert post["status"] != "READY", post

# unverified / non-preview purana media carry NAHI hoga
for over in ({"remote_verified": False}, {"preview_only": False}):
    st = _preview_state(**over)
    ss.apply_job_result(st, "p2", {
        "generation_status": "blocked", "kind": "reel",
        "generation_error": "quality gate fail"}, now=NOW)
    assert st["posts"][0]["media_url"] == "", (over, st["posts"][0])
    assert st["posts"][0]["remote_verified"] is False

# taaza preview aaye toh wahi jeete, purana nahi
st = _preview_state()
ss.apply_job_result(st, "p2", {
    "generation_status": "blocked", "kind": "reel",
    "preview_only": True,
    "media_url": "https://x.example/naya-preview.mp4",
    "generation_error": "quality gate fail"}, now=NOW)
assert st["posts"][0]["media_url"].endswith("naya-preview.mp4")

# --- 4) aaj blocked gaana usi din requeue nahi ---
def _song(finished, kind="song_reel"):
    return {"generation_status": "blocked", "generation_kind": kind,
            "generation_error": "vocal quality gate fail",
            "finished_at": finished, "fix_resume_count": 0}

item = _song("2026-12-21T01:00:00Z")
assert ss._maybe_requeue_blocked(item, now=NOW) is False, item
assert item["generation_status"] == "blocked"
assert not item.get("fix_resume_count")
# generated_at fallback bhi wahi niyam
item = _song("")
item.pop("finished_at")
item["generated_at"] = "2026-12-21T00:30:00Z"
assert ss._maybe_requeue_blocked(item, now=NOW) is False, item
# kal blocked gaana aaj requeue ho sakta hai
item = _song("2026-12-20T23:00:00Z")
assert ss._maybe_requeue_blocked(item, now=NOW) is True, item
assert item["generation_status"] == "queued"
# reel par same-day rok nahi (sirf gaana)
item = _song("2026-12-21T01:00:00Z", kind="reel")
assert ss._maybe_requeue_blocked(item, now=NOW) is True, item

# --- 5) pass-2 merge blocked wajah na mitaye ---
jobs = [{"id": "a", "generation_status": "blocked",
         "generation_error": "cloudflare quota khatm, reset kal",
         "ready_blocked_wajah": "remote_verified nahi"},
        {"id": "b", "generation_status": "done",
         "generation_error": ""}]
extra = [{"id": "a", "generation_status": "queued",
          "generation_error": ""},
         {"id": "c", "generation_status": "blocked",
          "generation_error": "nayi wajah"}]
merged = nr._merge_pass2_rows(jobs, extra)
by_id = {j["id"]: j for j in merged}
assert by_id["a"]["generation_status"] == "queued"
assert "quota khatm" in by_id["a"]["generation_error"], by_id["a"]
assert by_id["a"]["ready_blocked_wajah"] == "remote_verified nahi"
assert by_id["b"]["generation_status"] == "done"
assert by_id["c"]["generation_error"] == "nayi wajah"
# nayi row ki apni wajah purani se nahi badlegi
merged = nr._merge_pass2_rows(
    [{"id": "a", "generation_status": "blocked",
      "generation_error": "purani wajah"}],
    [{"id": "a", "generation_status": "blocked",
      "generation_error": "taaza wajah"}])
assert merged[0]["generation_error"] == "taaza wajah", merged
# done nayi row par purani blocked wajah nahi chipkegi
merged = nr._merge_pass2_rows(
    [{"id": "a", "generation_status": "blocked",
      "generation_error": "purani wajah"}],
    [{"id": "a", "generation_status": "done",
      "generation_error": ""}])
assert merged[0]["generation_error"] == "", merged

print("SAB PASS")
