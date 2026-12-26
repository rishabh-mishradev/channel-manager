"""Run #50 jad fix test (18 Dec 2026).

Jad: quality gate fail par loop break (regeneration kabhi nahi),
bana MP4 phenk diya (preview_ready=0), editing proof 1 vs
visual_reviews 4 ginati kabhi mel nahi, gate wajah mein asal
karan nahi, proof seed done-MP4 par ruk jata tha.
"""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import nightly_run as nr
import reel_factory as rf
import generation_jobs as gj

SHA = "a" * 64

def _proof(n, provider="cloudflare-workers-ai", model="flux-2-klein-4b"):
    return [{"line_id": i, "status": "ready", "provider": provider,
             "model": model, "sha256": SHA, "prompt_sha256": SHA}
            for i in range(n)]

def _reviews(n):
    return [{"line_id": i, "image_sha256": SHA,
             "subject_match": True, "photorealistic": True,
             "detail_ok": True, "natural_appearance": True,
             "anatomy_ok": True, "text_free": True,
             "face_status": "not_present"} for i in range(n)]

def _job(channel, kind="reel", n=1):
    return {"channel": channel, "kind": kind,
            "generation_status": "done", "package_ready": True,
            "remote_verified": True, "approval_pending": True,
            "media_url": "https://example.com/x.mp4",
            "artifact": "x.mp4", "photo_proof": _proof(n),
            "visual_reviews": _reviews(n)}

def _song():
    j = _job("snap", "song")
    j["song_outputs"] = {k: {"upload_status": "uploaded",
                             "remote_verified": True,
                             "media_url": "https://e.com/x"}
                         for k in ("teaser", "long", "mp3")}
    return j

def _summary(jobs):
    return {"proof_bundle_required": True, "generation_jobs": jobs,
            "supabase": {"synced": True}}

def test_editing_4line_proof_review_ginati_mel():
    # Asal editing shape: 4 line, 4 proof entry, 4 review.
    jobs = [_job("snap"), _job("editing", n=4),
            _job("ramtech"), _song()]
    v = nr.gate_verdict(_summary(jobs))
    assert v["verdict"] == "pass", v

def test_editing_asal_jodi_proof_gate_pass():
    ed = _job("editing", n=4)
    ed["photo_proof"] = _proof(4, "asal-before-after", "asal-photo")
    jobs = [_job("snap"), ed, _job("ramtech"), _song()]
    v = nr.gate_verdict(_summary(jobs))
    assert v["verdict"] == "pass", v

def test_gate_wajah_asal_karan_dikhe():
    snap = {"channel": "snap", "kind": "reel",
            "generation_status": "blocked",
            "error": "quality gate: line 0 subject_match fail",
            "package_ready": False, "remote_verified": False,
            "approval_pending": False, "media_url": ""}
    jobs = [snap, _job("editing", n=4), _job("ramtech"), _song()]
    v = nr.gate_verdict(_summary(jobs))
    # Partial-pass: snap STUCK asal wajah ke saath, baaki ready.
    assert v["verdict"] == "partial_pass", v
    assert v["packages"]["snap"]["status"] == "STUCK", v
    assert "subject_match fail" in v["wajah"], v

def test_editing_prompt_overlay_cta_sach():
    p = rf._vision_prompt("Apni photo bhejo, reel banao", "editing")
    assert "slider" in p and "call-to-action" in p, p

def _fake_meta(status, path):
    return {"status": status, "file": path,
            "quality": {"ok": status == "preview-ready",
                        "reasons": [] if status == "preview-ready"
                        else ["line 0: subject fail"]},
            "visual_reviews": [], "photo_manifest": [],
            "background_source": "test", "duration_sec": 5,
            "probe": {"ok": True}}

def test_quality_fail_regeneration_3_koshish():
    calls = []
    with tempfile.TemporaryDirectory() as td:
        mp4 = os.path.join(td, "x.mp4")
        with open(mp4, "wb") as fh:
            fh.write(b"\x00" * 100)
        orig = rf.render_with_meta
        orig_probe = gj.probe_media if hasattr(gj, "probe_media") else None
        def fake_render(job, lines, out_dir, audio_path=None):
            calls.append((job.get("_force_regen_photo"),
                          job.get("_photo_seed_salt")))
            if len(calls) < 3:
                return _fake_meta("preview-blocked-quality", mp4)
            return _fake_meta("preview-ready", mp4)
        rf.render_with_meta = fake_render
        try:
            item = {"id": "test-reel-x", "channel": "editing",
                    "kind": "reel", "reel_kind": "editing",
                    "lines": ["ek line"], "topic": "test"}
            out = gj._run_reel(item, td, {})
        finally:
            rf.render_with_meta = orig
    assert len(calls) == 3, calls
    assert calls[1][0] is True and calls[2][0] is True, calls
    assert out["generation_status"] in ("done", "blocked"), out

def test_quality_fail_blocked_preview_file_bache():
    with tempfile.TemporaryDirectory() as td:
        mp4 = os.path.join(td, "x.mp4")
        with open(mp4, "wb") as fh:
            fh.write(b"\x00" * 100)
        orig = rf.render_with_meta
        rf.render_with_meta = lambda job, lines, out_dir, audio_path=None: \
            _fake_meta("preview-blocked-quality", mp4)
        try:
            item = {"id": "test-reel-y", "channel": "editing",
                    "kind": "reel", "reel_kind": "editing",
                    "lines": ["ek line"], "topic": "test"}
            out = gj._run_reel(item, td, {})
        finally:
            rf.render_with_meta = orig
    assert out["generation_status"] == "blocked", out
    assert out.get("file") == mp4, out

def test_dono_zinda_vision_route_chain_mein():
    # Run #50: Gemini+Cloudflare dono zinda, par chain ek route par
    # sikud jati thi, dusri raay kabhi chalti hi nahi thi.
    import vision_models as vm
    pre = [
        {"provider": "gemini", "model": vm.gemini_review_models({})[0],
         "status": "alive"},
        {"provider": "cloudflare",
         "model": vm.CLOUDFLARE_VISION_MODEL_DEFAULT,
         "status": "alive"},
    ]
    routes = vm.active_vision_routes({}, preflight_results=pre)
    assert routes[:2] == ["gemini", "cloudflare-vision"], routes  # run68 rescue baad mein


if __name__ == "__main__":
    fns = [(n, f) for n, f in sorted(globals().items())
           if n.startswith("test_")]
    for n, f in fns:
        f(); print("PASS", n)
    print(f"{len(fns)}/{len(fns)} pass")
