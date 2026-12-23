"""Run #74 jad fixes (23 Dec 2026) — offline regression tests.

Covers:
1) W51 old-week stale copy-approval-pending-marker skip (incomplete dict
   and terminal-failed empty copy) while keeping all hard blocks intact.
2) REAL_LIFE_STYLE strength + zero banned style words.
3) _build_regen_feedback_suffix targeted defect fixes without banned tokens.
4) _intra_reel_photo_dup_lines catches duplicate/similar photos in one reel.
5) sanitize_caption_lines keeps only spoken lines (no hook, prompt, meta).
6) vision_models.is_model_missing_in_preflight + agnes_video fail-fast.
7) DEVANAGARI font priority puts real Devanagari fonts before DejaVu.
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import agnes_video as av  # noqa: E402
import novelty_registry as nreg  # noqa: E402
import real_photo_rules as rpr  # noqa: E402
import reel_factory as rf  # noqa: E402
import vision_models as vm  # noqa: E402

PASS = 0
FAIL = []


def chk(name, cond, extra=""):
    global PASS
    if cond:
        PASS += 1
        print("PASS", name)
    else:
        FAIL.append(name)
        print("FAIL", name, extra)


# ---------- 1) W51 stale approval_pending marker ----------
SCRIPT = "Abhi shok ke liye likhta hu kabhi jarurat ban jayegi aaj lafzon mein"
OLD = "snap-song-2026-W51"
CAND = "snap-song-2026-W52"


def _master(**over):
    item = {"id": OLD, "post_id": OLD, "channel": "snap",
            "kind": "song_master", "generation_kind": "song_reel",
            "reel_kind": "song", "generation_status": "queued",
            "status": "MAKING"}
    item.update(over)
    return item


def _gate(copies):
    cand = nreg.candidate(script=SCRIPT, kind="reel")
    entry = dict(cand)
    entry.update({"job_id": OLD, "post_id": OLD,
                  "channel": "snap", "kind": "reel"})
    state = {"generation_jobs": copies, "posts": [],
             "noveltyLedger": [entry], "mediaFingerprints": []}
    return nreg.gate(state, "snap", script=SCRIPT, kind="reel",
                     self_job_id=CAND)


# 1a incomplete approval_pending dict (package_ready=False) -> skip
res = _gate([_master(approval_pending={
    "status": "pending", "probe_ok": True,
    "remote_verified": True, "package_ready": False})])
chk("1a old-week incomplete approval_pending dict skip",
    res.get("ok") is True, res)

# 1b incomplete approval_pending dict (probe_ok=False) -> skip
res = _gate([_master(approval_pending={
    "status": "pending", "probe_ok": False,
    "remote_verified": True, "package_ready": True})])
chk("1b old-week probe_ok=False dict skip",
    res.get("ok") is True, res)

# 1c terminal-failed empty copy with approval_pending=True -> skip
res = _gate([_master(generation_status="blocked", status="blocked",
                     approval_pending=True)])
chk("1c old-week blocked empty approval_pending=True skip",
    res.get("ok") is True, res)

# 1d live bare queued pending dict STILL blocks with diagnostic
res = _gate([_master(approval_pending={"status": "pending"})])
chk("1d live queued pending dict still blocks + diag",
    res.get("ok") is False
    and "copy-approval-pending-marker" in str(res.get("wajah")), res)

# 1e blocked copy WITH media_url STILL blocks
res = _gate([_master(generation_status="blocked", status="blocked",
                     approval_pending=True,
                     media_url="https://example.com/song.mp4")])
chk("1e blocked copy with media_url still blocks",
    res.get("ok") is False, res)

# 1f published copy with incomplete dict STILL blocks
res = _gate([_master(published_url="https://youtube.example/x",
                     approval_pending={"status": "pending",
                                       "package_ready": False})])
chk("1f published copy still blocks",
    res.get("ok") is False
    and "copy-published" in str(res.get("wajah")), res)

# 1g DONE copy with incomplete dict STILL blocks
res = _gate([_master(generation_status="done",
                     approval_pending={"status": "pending",
                                       "package_ready": False})])
chk("1g done copy still blocks",
    res.get("ok") is False
    and "copy-done-status" in str(res.get("wajah")), res)

# ---------- 2) REAL_LIFE_STYLE strength + no banned tokens ----------
chk("2a REAL_LIFE_STYLE has no banned style words",
    rpr.banned_style_in(rpr.REAL_LIFE_STYLE) is None,
    rpr.banned_style_in(rpr.REAL_LIFE_STYLE))
chk("2b REAL_LIFE_STYLE contains raw/natural cues",
    all(k in rpr.REAL_LIFE_STYLE.lower()
        for k in ("unedited", "grain", "pores", "five-finger", "no plastic")))
_once = rpr.ensure_real_photo_prompt("Indian man drinking chai at stall")
_twice = rpr.ensure_real_photo_prompt(_once)
chk("2c ensure_real_photo_prompt idempotent", _once == _twice)

# ---------- 3) _build_regen_feedback_suffix ----------
_fb = rf._build_regen_feedback_suffix(
    "photorealistic natural_appearance anatomy_ok text_free face_status "
    "image is clearly an AI-generated render")
chk("3a feedback suffix addresses all defects",
    all(k in _fb.lower() for k in ("grain", "pores", "five-finger",
                                   "zero posters", "headroom")), _fb)
chk("3b feedback suffix has ZERO banned style words",
    rpr.banned_style_in(_fb) is None, rpr.banned_style_in(_fb))

# ---------- 4) _intra_reel_photo_dup_lines ----------
from PIL import Image, ImageDraw  # noqa: E402

with tempfile.TemporaryDirectory() as td:
    p1 = os.path.join(td, "a.jpg")
    p2 = os.path.join(td, "b.jpg")
    p3 = os.path.join(td, "c.jpg")
    im1 = Image.new("RGB", (270, 480), (40, 80, 120))
    d1 = ImageDraw.Draw(im1)
    d1.rectangle([20, 40, 220, 260], fill=(220, 180, 140))
    im1.save(p1, "JPEG", quality=92)
    # Same visual content -> duplicate
    im1.save(p2, "JPEG", quality=85)
    # Very different visual content -> unique
    im3 = Image.new("RGB", (270, 480), (240, 230, 200))
    d3 = ImageDraw.Draw(im3)
    d3.ellipse([10, 240, 260, 470], fill=(10, 20, 30))
    d3.rectangle([0, 0, 120, 200], fill=(20, 160, 60))
    im3.save(p3, "JPEG", quality=92)
    dups = rf._intra_reel_photo_dup_lines([p1, p2, p3])
    chk("4a intra-reel duplicate detected for line 1", 1 in dups, dups)
    chk("4b distinct line 2 not flagged", 2 not in dups, dups)

# ---------- 5) sanitize_caption_lines ----------
_raw = [
    "Ruko! Yeh galti sab karte hain",
    "**Visual:** young man holding phone",
    "Prompt: candid daylight photo of tea stall",
    "Scene: small room near window",
    "Situation: late night exam stress",
    "Hook: dekho kya hua",
    "[00:02] Format: before after",
    "Tone: calm and warm",
    "- **Abhi shok ke liye likhta hu**",
    "Kabhi jarurat ban jayegi",
    "मोहब्बत का क्या कसूर था जालिम",
]
_clean = rf.sanitize_caption_lines(_raw, hook_text="Ruko! Yeh galti sab karte hain")
chk("5a hook removed from caption",
    "Ruko! Yeh galti sab karte hain" not in _clean, _clean)
chk("5b meta/prompt/situation/label removed",
    all(not any(w in ln.lower() for w in ("visual", "prompt", "scene",
                                          "situation", "format", "tone"))
        for ln in _clean), _clean)
chk("5c spoken Hinglish + Devanagari kept cleanly",
    _clean == ["Abhi shok ke liye likhta hu",
               "Kabhi jarurat ban jayegi",
               "मोहब्बत का क्या कसूर था जालिम"], _clean)

# ---------- 6) preflight missing model skip + agnes fail-fast ----------
_pf_rows = [
    {"provider": "agnes", "model": "agnes-video-v2.0", "status": "missing"},
    {"provider": "zhipu", "model": vm.ZHIPU_VISION_MODEL, "status": "missing"},
]
chk("6a is_model_missing_in_preflight True for agnes-video-v2.0",
    vm.is_model_missing_in_preflight("agnes", "agnes-video-v2.0",
                                     preflight_results=_pf_rows) is True)
chk("6b active_vision_routes excludes explicitly missing zhipu",
    "zhipu-vision" not in vm.active_vision_routes(preflight_results=_pf_rows))
with tempfile.TemporaryDirectory() as td:
    _pf_path = os.path.join(td, "model-preflight.json")
    with open(_pf_path, "w", encoding="utf-8") as fh:
        json.dump({"results": _pf_rows}, fh)
    _old_env = os.environ.get("MODEL_PREFLIGHT_PATH")
    os.environ["MODEL_PREFLIGHT_PATH"] = _pf_path
    try:
        try:
            av.generate_video("test scene", _post=lambda *a, **k: None)
            chk("6c agnes_video fails fast when missing", False, "did not raise")
        except RuntimeError as exc:
            chk("6c agnes_video fails fast when missing",
                "missing" in str(exc).lower(), str(exc))
    finally:
        if _old_env is None:
            os.environ.pop("MODEL_PREFLIGHT_PATH", None)
        else:
            os.environ["MODEL_PREFLIGHT_PATH"] = _old_env

# ---------- 7) DEVANAGARI font priority ----------
chk("7 DEVANAGARI does not prefer DejaVu when system font exists",
    (os.name != "nt") or ("dejavu" not in rf.DEVANAGARI.lower()),
    rf.DEVANAGARI)

print(f"\n{PASS} PASS, {len(FAIL)} FAIL")
sys.exit(1 if FAIL else 0)
