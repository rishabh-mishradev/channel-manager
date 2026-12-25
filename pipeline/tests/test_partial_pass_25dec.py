"""Partial pass (25 Dec): ready Approval tak, atka retry wajah ke saath."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import nightly_run as nr  # noqa: E402

passed = failed = 0


def check(name, cond, extra=""):
    global passed, failed
    if cond:
        passed += 1
        print("PASS", name)
    else:
        failed += 1
        print("FAIL", name, extra)


SHA = "a" * 64
PROOF = [{"line_id": 0, "status": "ready",
          "provider": "asal-before-after", "model": "asal-photo",
          "sha256": SHA, "prompt_sha256": SHA}]
REVIEWS = [{"line_id": 0, "image_sha256": SHA,
            "subject_match": True, "photorealistic": True,
            "detail_ok": True, "natural_appearance": True,
            "anatomy_ok": True, "text_free": True,
            "face_status": "not_present"}]


def ready(channel):
    return {"id": channel + "-1", "kind": "reel", "channel": channel,
            "generation_status": "done", "artifact": "a.mp4",
            "approval_pending": True, "package_ready": True,
            "remote_verified": True,
            "media_url": "https://example.com/a.mp4",
            "photo_proof": PROOF, "visual_reviews": REVIEWS}


def summary(jobs):
    return {"generation_jobs": jobs,
            "supabase": {"synced": True, "final_upsert_ok": True},
            "proof_bundle_required": True}


# Snap+Editing ready, RamTech proof missing, song blocked -> partial
ram = ready("ramtech")
ram["photo_proof"] = []
v = nr.gate_verdict(summary([
    ready("snap"), ready("editing"), ram,
    {"id": "snap-song-2026-W52", "kind": "song", "channel": "snap",
     "generation_status": "blocked", "error": "vocal fail"}]),
    event="workflow_dispatch")
check("partial pass exit 0", v["exit_code"] == 0
      and v["verdict"] == "partial_pass", v)
check("ready packages snap+editing",
      set(v["ready_packages"]) == {"snap", "editing"}, v)
check("retry mein ramtech+song wajah ke saath",
      set(v["retry_packages"]) == {"ramtech", "song"}
      and "photo_proof" in v["retry_packages"]["ramtech"], v)

# Kuch bhi ready nahi -> fail barkarar
v = nr.gate_verdict(summary([ram]), event="workflow_dispatch")
check("kuch ready nahi toh fail", v["exit_code"] == 1
      and v["verdict"] == "fail", v)

# Carried row: photo_proof khaali, photo_manifest hai -> proof bane
row = nr._ready_row_from_state(
    {"id": "ramtech-1", "channel": "ramtech", "kind": "reel",
     "generation_status": "done", "media_url": "https://x/a.mp4",
     "photo_proof": [], "photo_manifest": PROOF,
     "visual_reviews": REVIEWS}, "test")
check("carried proof manifest se", row["photo_proof"] == [
    {**PROOF[0], "reason_code": None}], row)

print(f"{passed} PASS, {failed} FAIL")
sys.exit(1 if failed else 0)
