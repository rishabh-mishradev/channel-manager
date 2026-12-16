"""Cycle59 apply (16 Dec 2026): Mercury draft + Muse sudhaar —
photo_post done par post READY (thumbnail/image ab bhi nahi),
posting_plans photo branch: YT blocked, IG ig_post_photo,
gate band dry-run network zero. Asal post kuch nahi.
Chalao: python3 pipeline/tests/test_cycle59_photo_ready_posting_16dec.py"""
import datetime
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import channel_manifest as cm
import generation_jobs as gj
import supabase_sync as ss

fails = []


def chk(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name
          + (f" {extra}" if extra and not cond else ""))
    if not cond:
        fails.append(name)


def ready_state(kind):
    return {"posts": [{"id": "p1", "channel": "snap", "status": "MAKING",
                       "generation_kind": kind, "title": "T"}],
            "generation_jobs": [{"id": "p1", "channel": "snap",
                                 "kind": kind, "post_id": "p1"}]}


# Photo READY requires the Cloudflare/Zhipu source -> final lyric-photo
# provenance chain; missing proof must fail closed.
st = ready_state("photo_post")
ss.apply_job_result(st, "p1", {"generation_status": "done",
                               "kind": "photo_post",
                               "media_url": "https://example.com/a.jpg",
                               "media_sha256": "sha256-" + "b" * 64,
                               "media_bytes": 54321,
                               "remote_verified": True,
                               "approval_pending": {"status": "pending",
                                                    "probe_ok": True}})
chk("photo_post without route proof blocked",
    st["posts"][0]["status"] != "READY"
    and st["posts"][0]["generation_status"] == "blocked", st)
st = ready_state("photo_post")
photo_proof = {
    "version": 1, "verified": True, "source": "generated",
    "route": "cloudflare", "model": "test-photo-model",
    "source_sha256": "a" * 64, "source_bytes": 12345,
    "source_width": 900, "source_height": 1200,
    "prompt_sha256": "c" * 64, "seed": 42,
    "final_sha256": "b" * 64, "final_bytes": 54321,
    "final_width": 1080, "final_height": 1350,
    "caption_line_count": 2,
    "caption_lines_sha256": ss.photo_caption_lines_sha256(
        ["पहली असली पंक्ति", "दूसरी असली पंक्ति"]),
    "created_at": "2026-12-16T00:00:00Z",
}
ss.apply_job_result(st, "p1", {
    "generation_status": "done", "kind": "photo_post",
    "media_url": "https://example.com/a.jpg",
    "media_sha256": "sha256-" + "b" * 64,
    "media_bytes": 54321, "remote_verified": True,
    "approval_pending": {"status": "pending", "probe_ok": True},
    "image_route": "cloudflare", "image_model": "test-photo-model",
    "image_route_proof": photo_proof,
    "caption_lines": ["पहली असली पंक्ति", "दूसरी असली पंक्ति"]})
chk("verified photo route proof -> READY",
    st["posts"][0]["status"] == "READY"
    and st["posts"][0].get("image_route") == "cloudflare"
    and st["posts"][0].get("image_route_proof", {}).get("final_sha256") == "b" * 64
    and st["posts"][0].get("photo_caption_lines")
    == ["पहली असली पंक्ति", "दूसरी असली पंक्ति"],
    st)

# Renderer proof says two overlay lines; one line must not silently reach Approval.
st = ready_state("photo_post")
ss.apply_job_result(st, "p1", {
    "generation_status": "done", "kind": "photo_post",
    "media_url": "https://example.com/a.jpg",
    "media_sha256": "sha256-" + "b" * 64,
    "media_bytes": 54321, "remote_verified": True,
    "approval_pending": {"status": "pending", "probe_ok": True},
    "image_route": "cloudflare", "image_model": "test-photo-model",
    "image_route_proof": photo_proof,
    "caption_lines": ["Sirf ek line"]})
chk("photo lyric count mismatch blocked",
    st["posts"][0]["generation_status"] == "blocked"
    and st["posts"][0].get("status") != "READY", st)

# Same count is not enough: persisted lyrics must match the renderer proof.
st = ready_state("photo_post")
ss.apply_job_result(st, "p1", {
    "generation_status": "done", "kind": "photo_post",
    "media_url": "https://example.com/a.jpg",
    "media_sha256": "sha256-" + "b" * 64,
    "media_bytes": 54321, "remote_verified": True,
    "approval_pending": {"status": "pending", "probe_ok": True},
    "image_route": "cloudflare", "image_model": "test-photo-model",
    "image_route_proof": photo_proof,
    "caption_lines": ["बदली हुई पहली पंक्ति", "दूसरी असली पंक्ति"]})
chk("photo lyric text mismatch blocked",
    st["posts"][0]["generation_status"] == "blocked"
    and st["posts"][0].get("status") != "READY", st)

# thumbnail done + media_url -> READY nahi
st = ready_state("thumbnail")
ss.apply_job_result(st, "p1", {"generation_status": "done",
                               "kind": "thumbnail",
                               "media_url": "https://example.com/a.jpg"})
chk("thumbnail READY nahi", st["posts"][0]["status"] != "READY", st)


def plan_state(sched="2026-12-17"):
    post = {"id": "p1", "channel": "snap", "platform": "",
            "destinations": ["youtube", "instagram"],
            "status": "APPROVED", "scheduleDate": sched,
            "scheduleTime": "19:00", "title": "Photo kahani",
            "caption": "cap #tag", "generation_kind": "photo_post",
            "media_url": "https://example.com/a.jpg",
            "asset_sha256": cm.asset_sha(b"photo-bytes")}
    post["approval_fingerprint"] = cm.approval_sha(post)
    post["approval_records"] = {
        "snap:youtube": {"approved": True,
                         "fingerprint": post["approval_fingerprint"]},
        "snap:instagram": {"approved": True,
                           "fingerprint": post["approval_fingerprint"]}}
    return {"posts": [post], "postingFinalOk": True}


for k in ("POSTING_ENABLED", "POSTING_NOT_BEFORE"):
    os.environ.pop(k, None)

# gate band: YT blocked wajah, IG dry-run, yt/ig-reel poster zero
calls = []
plans = gj.posting_plans(
    plan_state("2026-12-16"),
    today=datetime.datetime(2026, 12, 16, 19, 30),
    poster={"yt": lambda *a, **k: calls.append("yt") or {},
            "ig": lambda *a, **k: calls.append("ig_reel") or {}})
chk("gate band plan dry-run", plans[0]["status"] == "dry-run", plans)
chk("photo YT blocked wajah",
    plans[0]["youtube"]["status"] == "blocked"
    and "photo_post" in plans[0]["youtube"]["error"], plans)
chk("photo IG dry_run payload image_url",
    plans[0]["instagram"].get("dry_run") is True
    and plans[0]["instagram"]["container_payload"]["image_url"]
    == "https://example.com/a.jpg", plans)
chk("yt/ig-reel poster zero", calls == [], calls)

# gate khula + fake ig_photo: sahi args, YT ab bhi blocked
os.environ.update(POSTING_ENABLED="true", POSTING_NOT_BEFORE="2026-12-17")
seen = {}


def fake_photo(channel, image_url, caption, today=None, state=None):
    seen.update(channel=channel, image_url=image_url, caption=caption)
    return {"dry_run": False, "media_id": "media-photo-1"}


img = os.path.join(tempfile.gettempdir(), "cycle59_photo.jpg")
with open(img, "wb") as fh:
    fh.write(b"photo-bytes")
st = plan_state()
plans = gj.posting_plans(
    st, local_files={"p1": img},
    today=datetime.datetime(2026, 12, 17, 19, 30),
    poster={"ig_photo": fake_photo,
            "yt": lambda *a, **k: calls.append("yt") or {},
            "ig": lambda *a, **k: calls.append("ig_reel") or {}},
    persist=lambda s: None)
chk("fake ig_photo sahi args",
    seen == {"channel": "snap",
             "image_url": "https://example.com/a.jpg",
             "caption": "cap #tag"}, seen)
chk("IG media_id plan mein",
    plans[0]["instagram"].get("media_id") == "media-photo-1", plans)
chk("gate khula bhi YT blocked, yt poster zero",
    plans[0]["youtube"]["status"] == "blocked" and calls == [], plans)

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)
