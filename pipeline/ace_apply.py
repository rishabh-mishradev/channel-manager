"""A53: ACE fallback nateeja state/Approval se bahar nahi.

Workflow ACE step fallback gaana banaye toh yahi module use state
mein apply karega: job row (ace-nightly ya maujood song job),
upload+verify ho toh approval_pending, warna preview/waiting
wajah ke saath. Artifact-only nateeja band."""
import hashlib
import os


def remote_song_proof_ok(job):
    """Carry-forward done song ka remote saboot.

    Teen song_outputs (teaser/long/mp3) uploaded + remote_verified +
    https aur approval_pending/remote_verified True ho toh local copy
    ki jagah yehi proof nightly ACE step ko pass karata hai. Run96:
    gate/Approval READY the par fresh runner par local file na hone se
    poora run laal ho gaya tha.
    """
    if not isinstance(job, dict):
        return False
    so = job.get("song_outputs")
    if not isinstance(so, dict):
        return False
    if not (job.get("approval_pending") is True
            or job.get("remote_verified") is True):
        return False
    for key in ("teaser", "long", "mp3"):
        o = so.get(key)
        if not (isinstance(o, dict)
                and o.get("upload_status") == "uploaded"
                and o.get("remote_verified") is True
                and str(o.get("media_url") or "").startswith("https://")):
            return False
    return True


def apply_ace_result(state, result, uploader=None):
    if not isinstance(state, dict) or not isinstance(result, dict):
        return {"ok": False, "approval_ready": 0,
                "wajah": "state/result malformed"}
    jobs = state.setdefault("generation_jobs", [])
    if not isinstance(jobs, list):
        return {"ok": False, "approval_ready": 0,
                "wajah": "generation_jobs list nahi"}
    _rid = str(result.get("id") or "")
    job = next((j for j in jobs if isinstance(j, dict)
                and _rid and str(j.get("id") or "") == _rid), None)
    if job is None and not _rid:
        # Bina-id fallback result: sirf ek hi snap-song candidate
        # ho toh wahi row hai (purana approval girna lazmi hai);
        # kai hon toh pehla overwrite kabhi nahi.
        _cand = [j for j in jobs if isinstance(j, dict)
                 and str(j.get("id") or "").startswith("snap-song-")]
        if len(_cand) == 1:
            job = _cand[0]
    if job is None:
        job = {"id": _rid or "ace-nightly", "channel": "snap",
               "kind": "song", "generation_kind": "song_reel",
               "reel_kind": "song", "generation_status": "queued"}
        jobs.append(job)
    status = str(result.get("generation_status") or "blocked")
    fpath = str(result.get("file") or "")
    media_url = str(result.get("media_url") or "")
    verified = result.get("remote_verified") is True
    if status == "done" and fpath and os.path.isfile(fpath) \
            and callable(uploader) and not media_url:
        up = uploader(fpath, f"generation/{job['id']}/"
                      + os.path.basename(fpath))
        if isinstance(up, dict) and str(
                up.get("url") or "").startswith("https://"):
            media_url = up["url"]
            verified = up.get("remote_verified") is True or (
                isinstance(up.get("remote_size"), int)
                and up["remote_size"] == os.path.getsize(fpath))
    sha = ""
    if fpath and os.path.isfile(fpath):
        h = hashlib.sha256()
        with open(fpath, "rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
        sha = "sha256-" + h.hexdigest()
    job["generation_status"] = status
    job["generation_error"] = str(
        result.get("generation_error") or "")[:600]
    job["reason_code"] = str(result.get("reason_code") or "")
    if media_url:
        job["media_url"] = media_url
    job["remote_verified"] = bool(verified and media_url)
    approval = bool(status == "done" and media_url and verified
                    and sha
                    and result.get("vocal_verified") is True
                    and result.get("lyric_alignment_verified") is True
                    and isinstance(result.get("song_outputs"), dict)
                    and result["song_outputs"])
    if approval:
        job["approval_pending"] = True
        job["package_ready"] = True
        job["media_sha256"] = sha
        job["media_bytes"] = os.path.getsize(fpath)
    else:
        job.pop("approval_pending", None)
        job["package_ready"] = False
        if status == "done":
            job["preview_only"] = bool(media_url)
            job["ready_blocked_wajah"] = (
                "ACE fallback: vocal/alignment/package saboot "
                "adhoora, Approval-ready nahi")
    return {"ok": True, "job_id": job["id"],
            "approval_ready": 1 if approval else 0,
            "status": status}
