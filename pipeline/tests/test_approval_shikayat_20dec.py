"""20 Dec Approval 10-reel shikayat jad-fix test."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import reel_factory as rf  # noqa: E402
import weekly_queue as wq  # noqa: E402

# 3 RamTech/FrameWala awaaz: voice profile dono par
assert "ramtech" in rf.VOICE_PROFILES
assert "editing" in rf.VOICE_PROFILES

# 2/4 caption mein topic/prompt nahi
for ch, topic in (
        ("editing", "AI portrait photo par skin-tone aur colour grade edit"),
        ("ramtech", "cafe ke liye QR ordering — problem: bheed"),
        ("snap", "SnapBakchod deadpan comedy, visual hostel, hook xyz")):
    md = wq._auto_metadata(ch, "reels", topic)
    assert topic not in md["caption"], (ch, md["caption"])
    assert topic not in md["description"]
    assert "skin-tone" not in md["caption"]
    assert "problem:" not in md["caption"]

# 1 format rotation: alag slot = alag format
fmts = set()
for slot in range(6):
    job = wq._generate_job("editing", "reels", "2026-W51",
                           "2026-12-20", slot, used_keys=set())
    fmts.add(job["format"])
assert len(fmts) == 6, fmts

# 1b before original jaisi hai waisi, nakli feeka/blur band
src = open(os.path.join(os.path.dirname(__file__), "..",
                        "reel_factory.py"), encoding="utf-8").read()
assert "before = _orig" in src
assert "enhance(0.45)" not in src
assert "after = apply_edit_filter(_orig, fmt)" in src

# seed caption khaali (topic copy nahi)
nr = open(os.path.join(os.path.dirname(__file__), "..",
                       "nightly_run.py"), encoding="utf-8").read()
assert '"description": "", "caption": ""' in nr
print("SAB PASS")

# caption hashtag word-by-word nahi, video shabd nahi
import growth_pack as gp  # noqa: E402
_pack = gp.youtube_pack("ramtech", "clinic ke liye appointment — problem: rush mein bheed", "Hook line")
assert "#ke" not in _pack["description"]
assert "problem" not in " ".join(_pack["tags"]).lower()
assert "video" not in [t.lower() for t in _pack["tags"]]
# awaaz gate ramtech/editing par bhi
assert 'kind in ("shayari", "bakchodi", "ramtech", "editing")' in src
# glitch offset cap + pillarbox trim + before/after label
assert "offset = 1 + variant % 6" in src
assert "pillarbox/letterbox" in src
assert src.count('"BEFORE"') >= 2 and src.count('"AFTER"') >= 2
print("SAB PASS 2")

# purana khamosh/placeholder card requeue
import supabase_sync as ss  # noqa: E402
_st = {"posts": [
    {"id": "old1", "status": "READY", "caption": "video #clinic #ke",
     "script": "SEED PENDING — x", "audio": {"voice": False}},
    {"id": "good1", "status": "READY", "caption": "Achha caption #reels",
     "script": "asal", "audio": {"voice": True}}],
    "generation_jobs": []}
_rq = ss.cleanup_stale_approval(_st)
assert _rq == ["old1"], _rq
assert _st["posts"][0]["generation_status"] == "queued"
assert _st["posts"][0]["status"] == "MAKING"
assert _st["posts"][1]["status"] == "READY"
print("SAB PASS 3")

# voice_exempt khamosh card bhi requeue
_st2 = {"posts": [{"id": "old2", "status": "READY",
                    "caption": "Achha caption #reels", "script": "asal",
                    "audio": {"voice": False,
                              "voice_exempt": "line_seconds preview"}}],
        "generation_jobs": []}
assert ss.cleanup_stale_approval(_st2) == ["old2"]
print("SAB PASS 4")

# song card requeue loop nahi; legit READY khaali caption surakshit
_st3 = {"posts": [
    {"id": "song1", "status": "READY", "channel": "snap",
     "generation_kind": "song_reel", "caption": "",
     "audio": {"voice": False}, "media_url": "https://x/s.mp4"},
    {"id": "good2", "status": "READY", "channel": "ramtech",
     "generation_kind": "reel", "caption": "",
     "audio": {"voice": True}, "media_url": "https://x/v.mp4"},
    {"id": "old3", "status": "READY", "channel": "editing",
     "generation_kind": "reel", "caption": "problem: rush",
     "audio": {"voice": True}, "media_url": "https://x/v.mp4",
     "video_url": "https://x/v.mp4", "upload_status": "done"}],
    "generation_jobs": []}
assert ss.cleanup_stale_approval(_st3) == ["old3"]
assert "media_url" not in _st3["posts"][2]
assert "video_url" not in _st3["posts"][2]
assert "upload_status" not in _st3["posts"][2]
print("SAB PASS 5")

# asal chain: result.audio -> item.audio -> cleanup khamosh pakde
_st4 = {"posts": [{"id": "p4", "status": "MAKING", "channel": "ramtech",
                    "caption": "Achha caption", "script": "asal"}],
        "generation_jobs": []}
ss.apply_job_result(_st4, "p4", {
    "generation_status": "blocked", "preview_only": True,
    "media_url": "https://x/v.mp4",
    "audio": {"voice": False, "voice_exempt": "line_seconds preview",
              "mix_peak": 0.9}})
assert _st4["posts"][0]["audio"] == {
    "voice": False, "voice_exempt": "line_seconds preview"}, _st4
assert ss.cleanup_stale_approval(_st4) == ["p4"]
# item.voice fallback
_st5 = {"posts": [{"id": "p5", "status": "READY", "voice": False,
                    "caption": "Achha", "script": "asal"}],
        "generation_jobs": []}
assert ss.cleanup_stale_approval(_st5) == ["p5"]
print("SAB PASS 6")

# bina audio field wala purana video card + saaf caption bhi requeue;
# photo post aur gaana surakshit
_st6 = {"posts": [
    {"id": "old6", "status": "READY", "channel": "ramtech",
     "generation_kind": "reel", "caption": "Achha caption #reels",
     "script": "asal", "media_url": "https://x/v.mp4"},
    {"id": "photo6", "status": "READY", "channel": "editing",
     "generation_kind": "photo_post", "caption": "Achha caption",
     "script": "asal", "media_url": "https://x/p.jpg"},
    {"id": "song6", "status": "READY", "channel": "snap",
     "generation_kind": "song_long", "caption": "Achha caption",
     "script": "asal", "media_url": "https://x/s.mp4"}],
    "generation_jobs": []}
assert ss.cleanup_stale_approval(_st6) == ["old6"], _st6
print("SAB PASS 7")

# result mein audio gayab toh purana voice=True stale nahi rahega
_st7 = {"posts": [{"id": "p7", "status": "MAKING", "channel": "ramtech",
                    "caption": "Achha caption", "script": "asal",
                    "audio": {"voice": True}, "voice": True}],
        "generation_jobs": []}
ss.apply_job_result(_st7, "p7", {
    "generation_status": "blocked", "preview_only": True,
    "media_url": "https://x/v.mp4"})
assert "audio" not in _st7["posts"][0], _st7
assert "voice" not in _st7["posts"][0], _st7
assert ss.cleanup_stale_approval(_st7) == ["p7"]
print("SAB PASS 8")
