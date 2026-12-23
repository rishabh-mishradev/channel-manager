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

# 1d old-week incomplete queued pending dict skip (run #75 niyam:
# purane hafte ka adhura marker naye content ko nahi rokta)
res = _gate([_master(approval_pending={"status": "pending"})])
chk("1d old-week incomplete pending dict skip",
    res.get("ok") is True, res)

# 1e old-week blocked copy with media bina preview skip (adhura roop)
res = _gate([_master(generation_status="blocked", status="blocked",
                     approval_pending=True,
                     media_url="https://example.com/song.mp4")])
chk("1e old-week blocked media-bina-preview skip",
    res.get("ok") is True, res)

# 1e2 reviewable old-week copy ab bhi hard block
res = _gate([_master(
    generation_status="blocked", status="blocked",
    approval_pending={"status": "pending", "probe_ok": True,
                      "remote_verified": True, "package_ready": True},
    package_ready=True, remote_verified=True,
    media_url="https://example.com/song.mp4")])
chk("1e2 reviewable old-week copy still blocks",
    res.get("ok") is False
    and "copy-reviewable-in-approval" in str(res.get("wajah")), res)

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

# ---------- 5b) Production caption wiring integration ----------
import generation_jobs as gj  # noqa: E402

_pipe_clean = rf.clean_script_lines(
    "Hook: Ruko zara\n"
    "Ruko! Yeh galti sab karte hain\n"
    "Prompt: candid daylight photo\n"
    "Situation: hostel exam stress\n"
    "Visual: student at desk\n"
    "Asal line boli hui\n"
    "Doosri saaf line",
    hook_text="Ruko! Yeh galti sab karte hain")
chk("5d clean_script_lines wired to sanitize_caption_lines",
    _pipe_clean == ["Asal line boli hui", "Doosri saaf line"], _pipe_clean)

_photo_item = {
    "kind": "song",
    "hook_text": "Suno ye dil ki baat",
    "lyrics": "Suno ye dil ki baat\nPrompt: tea stall\nSituation: evening\nDil abhi bhi zinda hai",
}
_photo_clean = gj._photo_caption_lines(_photo_item)
chk("5e _photo_caption_lines strips hook/prompt/situation",
    _photo_clean == ["Dil abhi bhi zinda hai"], _photo_clean)

with tempfile.TemporaryDirectory() as td:
    _dt_hook = rf._drawtext_chain(
        {"kind": "bakchodi", "hook_text": "Ruko zara bhai"},
        "Ruko zara bhai", 3.0, td)
    chk("5f _drawtext_chain omits hook line from caption",
        _dt_hook == "", _dt_hook)

# ---------- 4c) Intra-reel dup scan runs EVEN WHEN a line is missing ----------
import gen_images as _gi  # noqa: E402

_real_gen = _gi.generate
_call_n = [0]


def _mock_gen_miss_and_dup(prompt, out_path, seed=None, **kw):
    _call_n[0] += 1
    if _call_n[0] == 1:
        raise RuntimeError("transient quota fail line 1")
    im = Image.new("RGB", (720, 1280), (40, 80, 120))
    d = ImageDraw.Draw(im)
    d.rectangle([20, 40, 420, 660], fill=(220, 180, 140))
    im.save(out_path, "JPEG", quality=92)
    with open(out_path + ".route", "w", encoding="utf-8") as fh:
        fh.write("cloudflare")
    import hashlib as _hl
    with open(out_path, "rb") as fh:
        _sha = _hl.sha256(fh.read()).hexdigest()
    with open(out_path + ".json", "w", encoding="utf-8") as fh:
        _prov_p, _prov_m = sorted(_gi.APPROVED_PROVIDER_MODELS)[0]
        json.dump({
            "version": 2,
            "source": "generated",
            "route": "cloudflare",
            "provider": _prov_p,
            "model": _prov_m,
            "sha256": _sha,
            "bytes": os.path.getsize(out_path),
            "width": 720,
            "height": 1280,
            "prompt_sha256": rf._cached_prompt_sha(prompt),
        }, fh)
    return "cloudflare"


_gi.generate = _mock_gen_miss_and_dup
_old_nonet = os.environ.pop("REEL_FACTORY_NO_NET", None)
try:
    with tempfile.TemporaryDirectory() as td:
        _job = {"id": "snap-dup-miss-test", "channel": "snap", "kind": "shayari"}
        try:
            rf.backgrounds(_job, 3, td, lines=["line one", "line two", "line three"])
            chk("4c missing+dup raises SnapPhotoUnavailable", False, "did not raise")
        except rf.SnapPhotoUnavailable as exc:
            chk("4c missing line 1 AND dup line 3 both caught",
                1 in exc.missing and 3 in exc.missing
                and any("intra-reel duplicate" in r for r in exc.reasons),
                (exc.missing, exc.reasons))
            chk("4d _regen_line_ids includes dup line index 2",
                2 in (_job.get("_regen_line_ids") or []),
                _job.get("_regen_line_ids"))
finally:
    _gi.generate = _real_gen
    if _old_nonet is not None:
        os.environ["REEL_FACTORY_NO_NET"] = _old_nonet

# ---------- 6) preflight missing model skip + vision exemption ----------
_pf_rows = [
    {"provider": "agnes", "model": "agnes-video-v2.0", "status": "missing"},
    {"provider": "zhipu", "model": vm.ZHIPU_VISION_MODEL, "status": "missing"},
]
chk("6a is_model_missing_in_preflight True for agnes-video-v2.0",
    vm.is_model_missing_in_preflight("agnes", "agnes-video-v2.0",
                                     preflight_results=_pf_rows) is True)
chk("6b active_vision_routes drops missing zhipu when no provider alive",
    "zhipu-vision" not in vm.active_vision_routes(preflight_results=_pf_rows))
_pf_hard = [
    {"provider": "gemini", "model": vm.gemini_review_models()[0], "status": "alive"},
    {"provider": "zhipu", "model": vm.ZHIPU_VISION_MODEL, "status": "missing"},
]
_routes_rescue = vm.active_vision_routes(preflight_results=_pf_hard)
chk("6b2 gemini alive + zhipu models-list missing keeps 2+ providers",
    "gemini" in _routes_rescue and "zhipu-vision" in _routes_rescue,
    _routes_rescue)
_pf_dead = [
    {"provider": "gemini", "model": vm.gemini_review_models()[0], "status": "alive"},
    {"provider": "zhipu", "model": vm.ZHIPU_VISION_MODEL, "status": "dead", "http": 404},
]
chk("6b3 zhipu live HTTP 404 IS excluded from rescue",
    "zhipu-vision" not in vm.active_vision_routes(preflight_results=_pf_dead))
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
