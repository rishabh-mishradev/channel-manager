"""Mock Run #5 (23 Dec 2026) — sab layers ek saath, stale haalat ke saath.

Scenario: purani adhuri W51 copies (media-bina-preview), snap missing +
duplicate photo, FrameWala final-render crash, missing agnes/zhipu model,
queued song + ready ramtech. Har layer production function se chalti hai
aur teeno channel (Snap, RamTech, FrameWala) + gaana apne-apne raaste
par aage badhte hain; ek ki rukawat doosre ko nahi rokti.

Chalao: PYTHONPATH=pipeline python pipeline/tests/test_mock_run5_23dec.py
"""
import datetime
import hashlib
import json
import os
import random
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import gen_images  # noqa: E402
import generation_jobs as gj  # noqa: E402
import kaggle_api  # noqa: E402
import nightly_run as nr  # noqa: E402
import novelty_registry as nreg  # noqa: E402
import reel_factory as rf  # noqa: E402
import song_audio_quality  # noqa: E402
import song_factory  # noqa: E402
import vision_models as vm  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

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


def _ready_state_item(cid, channel, song=False):
    p, m = sorted(gen_images.APPROVED_PROVIDER_MODELS)[0]
    item = {
        "id": cid, "channel": channel,
        "kind": "song" if song else "reel",
        "generation_kind": "song_reel" if song else "reel",
        "reel_kind": "song" if song else "",
        "generation_status": "done", "approval_pending": True,
        "package_ready": True, "remote_verified": True,
        "media_url": "https://cdn.example/" + cid + ".mp4",
        "artifact": cid + ".mp4", "preview_only": False,
        "photo_proof": [{
            "line_id": 0, "status": "ready", "provider": p, "model": m,
            "sha256": "a" * 64, "prompt_sha256": "b" * 64}],
        "visual_reviews": [{
            "line_id": 0, "image_sha256": "c" * 64,
            "subject_match": True, "photorealistic": True,
            "detail_ok": True, "natural_appearance": True,
            "anatomy_ok": True, "text_free": True,
            "face_status": "uncropped"}],
    }
    if song:
        item["song_outputs"] = {
            k: {"upload_status": "uploaded", "remote_verified": True,
                "media_url": "https://cdn.example/" + cid + "-" + k + ".mp4"}
            for k in ("teaser", "long", "mp3")}
    return item


# ---------- 1) stale old-week copies: charo route khulte hain ----------
ROUTES = [
    ("snap-song-2026-W51", "snap",
     "Abhi shok ke liye likhta hu kabhi jarurat ban jayegi aaj lafzon mein",
     "test-reel-20261223"),
    ("snap-reels-2026-W51-1", "snap",
     "Ruko zara yeh galti sab karte hain aaj", "test-reel-20261223"),
    ("editing-reels-2026-W51-1", "editing",
     "Purani photo ka naya edit dikhao aaj", "editing-reels-2026-W52-1"),
    ("ramtech-reels-2026-W51-1", "ramtech",
     "Software ka naya feature demo dikhao aaj",
     "ramtech-reels-2026-W52-1"),
]
_entries, _copies = [], []
for _old_id, _channel, _script, _cand_id in ROUTES:
    _c = nreg.candidate(script=_script, kind="reel")
    _e = dict(_c)
    _e.update({"job_id": _old_id, "post_id": _old_id,
               "channel": _channel, "kind": "reel"})
    _entries.append(_e)
    _copies.append({
        "id": _old_id, "post_id": _old_id, "channel": _channel,
        "kind": "song_master" if "song" in _old_id else "reel",
        "generation_kind": "song_reel" if "song" in _old_id else "reel",
        "reel_kind": "song" if "song" in _old_id else "",
        "generation_status": "queued", "status": "MAKING",
        "media_url": "https://cdn.example/" + _old_id + ".mp4",
        "preview_only": False,
        "preview_upload_error": "preview file missing/khaali hai: -",
        "approval_pending": True})
_state = {"generation_jobs": _copies, "posts": [],
          "noveltyLedger": _entries, "mediaFingerprints": []}
_adv = {}
for _old_id, _channel, _script, _cand_id in ROUTES:
    _adv[_cand_id] = nreg.gate(_state, _channel, script=_script,
                               kind="reel", self_job_id=_cand_id)
chk("H1 stale old-week copies charo route (3 channel + song) block nahi karte",
    all(v.get("ok") is True for v in _adv.values()),
    {k: v.get("wajah") for k, v in _adv.items()})

# ---------- 2) Snap photo: missing + duplicate -> per-line regen -> ready ----------
_orig_gen = gen_images.generate
_calls = {"n": 0}
_old_nonet = os.environ.pop("REEL_FACTORY_NO_NET", None)
def _shape_image(label):
    rnd = random.Random({"A": 7555, "B": 7556, "C": 7557}[label])
    im = Image.new("RGB", (720, 1280),
                   {"A": (40, 80, 120), "B": (120, 60, 30),
                    "C": (30, 120, 70)}[label])
    d = ImageDraw.Draw(im)
    for _ in range(300):
        x, y = rnd.randint(0, 720), rnd.randint(0, 1280)
        r = rnd.randint(15, 90)
        d.ellipse([x - r, y - r, x + r, y + r],
                  fill=(rnd.randint(30, 230), rnd.randint(30, 220),
                        rnd.randint(30, 230)))
    return im


def _mock_gen(prompt, out_path, seed=None, **kw):
    _calls["n"] += 1
    if _calls["n"] == 1:
        raise RuntimeError("transient quota fail line 1")
    if _calls["n"] in (2, 3):
        label = "A"
    elif _calls["n"] == 4:
        label = "B"
    else:
        label = "C"
    _shape_image(label).save(out_path, "JPEG", quality=92)
    with open(out_path + ".route", "w", encoding="utf-8") as fh:
        fh.write("cloudflare")
    with open(out_path, "rb") as fh:
        _sha = hashlib.sha256(fh.read()).hexdigest()
    _pp, _mm = sorted(gen_images.APPROVED_PROVIDER_MODELS)[0]
    with open(out_path + ".json", "w", encoding="utf-8") as fh:
        json.dump({"version": 2, "source": "generated",
                   "route": "cloudflare", "provider": _pp, "model": _mm,
                   "sha256": _sha, "bytes": os.path.getsize(out_path),
                   "width": 720, "height": 1280,
                   "prompt_sha256": rf._cached_prompt_sha(prompt)}, fh)
    return "cloudflare"


gen_images.generate = _mock_gen
try:
    with tempfile.TemporaryDirectory() as td:
        _sjob = {"id": "mock5-snap-reel", "channel": "snap",
                 "kind": "shayari"}
        _lines = ["Pehli line ka scene", "Doosri line ka scene",
                  "Teesri line ka scene"]
        try:
            rf.backgrounds(_sjob, 3, td, lines=_lines)
            _exc = None
        except rf.SnapPhotoUnavailable as exc:
            _exc = exc
        chk("H2 missing photo + duplicate photo dono pakde gaye",
            _exc is not None and 1 in _exc.missing and 3 in _exc.missing
            and any("intra-reel duplicate" in r for r in _exc.reasons),
            None if _exc is None else (_exc.missing, _exc.reasons))
        chk("H2 per-line regen ids mein missing (0) + dup (2) dono",
            _exc is not None
            and set(_sjob.get("_regen_line_ids") or []) == {0, 2},
            _sjob.get("_regen_line_ids"))
        # Production retry loop force + salt deta hai (generation_jobs).
        _sjob["_force_regen_photo"] = True
        _sjob["_photo_seed_salt"] = "mock5-regen"
        _imgs, _label = rf.backgrounds(_sjob, 3, td, lines=_lines)
        chk("H2 per-line regen ke baad snap photos ready (len 3)",
            len(_imgs) == 3 and all(im is not None for im in _imgs)
            and _calls["n"] == 5, _label)
finally:
    gen_images.generate = _orig_gen
    if _old_nonet is not None:
        os.environ["REEL_FACTORY_NO_NET"] = _old_nonet

# ---------- 3) FrameWala render crash -> simple fallback ----------
_orig_sub = rf.subprocess.run
_ff_calls = []


def _mock_ff(cmd, **kw):
    _ff_calls.append(list(cmd))
    if len(_ff_calls) == 1:
        raise rf.subprocess.CalledProcessError(
            1, cmd, stderr="[AVFilterGraph] No such filter: ''\n"
                            "Error : Filter not found")
    return object()


rf.subprocess.run = _mock_ff
try:
    _note = rf._run_final_render_ffmpeg(
        ["ffmpeg", "-y", "-filter_complex", "BROKEN", "fw.mp4"], 3, 10)
    chk("H3 FrameWala final render crash -> fallback ne preview banaya",
        len(_ff_calls) == 2 and "simple concat fallback" in _note
        and "No such filter" in _note, _note)
finally:
    rf.subprocess.run = _orig_sub

# ---------- 4) Song: stale skip ke baad Kaggle fail -> HF fallback ----------
_orig_kconf = kaggle_api.configured
_orig_krun = kaggle_api.run_song_job
_orig_fb = gj.ACE_SUBMITTERS["fallback"]
_orig_qa = song_audio_quality.inspect_song_audio
_seen = {}


def _fb(payload, out_dir, env):
    _seen["payload"] = payload
    path = os.path.join(out_dir, "mock5-song.mp3")
    with open(path, "wb") as fh:
        fh.write(b"ID3" + b"0" * 2048)
    return {"status": "audio-ready", "audio_file": path}


kaggle_api.configured = lambda env: True
kaggle_api.run_song_job = lambda *a, **k: {
    "status": "error", "error": "HTTP Error 500 — kernel failed"}
gj.ACE_SUBMITTERS["fallback"] = _fb
song_audio_quality.inspect_song_audio = lambda path: {
    "ok": True, "duration_seconds": 30.0, "codec": "mp3",
    "channels": 2, "audio_sha256": "e" * 64}
try:
    with tempfile.TemporaryDirectory() as td:
        _song_lines = ["Abhi shok ke liye likhta hu",
                       "Kabhi jarurat ban jayegi"]
        _song_res = gj._run_song(
            {"id": "snap-song-2026-W52", "title": "Gaana",
             "lyrics": "\n".join(_song_lines)}, td,
            {"ACE_ENABLED": "true", "ACE_ROUTE": "kaggle",
             "HF_TOKEN": "mock-token"})
    _srec = song_factory.canonical_lyrics_record(_song_lines, "Gaana")
    _sing = [x["singing_text"] for x in _srec.get("lines") or []]
    _disp = [x["display_text"] for x in _srec.get("lines") or []]
    _res_rec = _song_res.get("lyrics_record") or {}
    chk("H4 song Kaggle fail ke baad HF backup se done",
        _song_res.get("generation_status") == "done"
        and _song_res.get("route") == "ace-step-hf-spaces-fallback"
        and _disp == _song_lines
        and [x.get("display_text") for x in _res_rec.get("lines") or []]
        == _song_lines
        and all(s in str(_seen.get("payload", {}).get("lyrics", ""))
                for s in _sing), _song_res)
finally:
    kaggle_api.configured = _orig_kconf
    kaggle_api.run_song_job = _orig_krun
    gj.ACE_SUBMITTERS["fallback"] = _orig_fb
    song_audio_quality.inspect_song_audio = _orig_qa

# ---------- 5) Missing model preflight -> 2+ providers ----------
_gm = vm.gemini_review_models({})
_pf = [
    {"provider": "gemini", "model": _gm[0], "status": "alive"},
    {"provider": "zhipu", "model": vm.ZHIPU_VISION_MODEL,
     "status": "missing"},
    {"provider": "cloudflare", "model": vm.CLOUDFLARE_VISION_MODEL_DEFAULT,
     "status": "alive"},
    {"provider": "agnes", "model": "agnes-video-v2.0", "status": "missing"},
]
_routes = vm.active_vision_routes(preflight_results=_pf, env={})
chk("H5 missing agnes/zhipu ke saath bhi 2+ vision provider chalu",
    len(_routes) >= 2 and "gemini" in _routes
    and "cloudflare-vision" in _routes, _routes)
chk("H5 agnes missing preflight se pehle pakda gaya",
    vm.is_model_missing_in_preflight("agnes", "agnes-video-v2.0",
                                     preflight_results=_pf) is True)

# ---------- 6) Ready carry-forward + final four-item gate ----------
# Jad (30 Dec): ready item ki tareekh hard-coded thi — carry-
# forward taazgi seema 7 din hai, isliye test calendar ke saath
# khud stale ho gaya (production niyam sahi tha). Taaza ready
# item matlab aaj (IST) ka item; tareekh hamesha aaj se bane.
_RAMTECH_ID = "test-reel-ramtech-" + datetime.datetime.now(
    datetime.timezone(datetime.timedelta(hours=5, minutes=30))
).strftime("%Y%m%d")
_state_final = {"posts": [_ready_state_item(
    _RAMTECH_ID, "ramtech")],
    "generation_jobs": [], "noveltyLedger": []}
_before = json.dumps(_state_final, sort_keys=True)
_jobs_mid = [
    {"id": "snap-reels-2026-W52-1", "channel": "snap", "kind": "reel",
     "generation_status": "blocked",
     "error": "SnapPhotoUnavailable: missing+dup photo"},
    {"id": "editing-reels-2026-W52-1", "channel": "editing",
     "kind": "reel", "generation_status": "blocked",
     "error": "attempt 1 render crash: No such filter"},
    {"id": "snap-song-2026-W52", "channel": "snap", "kind": "reel",
     "generation_status": "queued",
     "error": "novelty block: old-week-skip: copy-media-bina-preview"},
]
_carried = nr._carry_forward_ready_items(_jobs_mid, _state_final)
_mid = nr.gate_verdict({"proof_bundle_required": True,
                        "generation_jobs": _carried})
chk("H6 mid-run: snap/editing/song ruke, ramtech ready nahi gira",
    _mid.get("approval_ready") == 1
    and _RAMTECH_ID in
    [j.get("id") for j in _carried]
    and json.dumps(_state_final, sort_keys=True) == _before, _mid)

_final_jobs = [
    nr._ready_row_from_state(
        _ready_state_item("mock5-snap-ready", "snap"),
        "snap photo regen ke baad"),
    nr._ready_row_from_state(
        _ready_state_item("mock5-editing-ready", "editing"),
        "framewala fallback render ke baad"),
    nr._ready_row_from_state(
        _ready_state_item(_RAMTECH_ID, "ramtech"),
        "ready state se carried"),
    nr._ready_row_from_state(
        _ready_state_item("snap-song-2026-W52", "snap", song=True),
        "HF fallback song ke baad"),
    # purani rukawatein summary mein padi rah sakti hain
    {"id": "snap-reels-2026-W52-1", "channel": "snap", "kind": "reel",
     "generation_status": "blocked", "error": "purana photo fail"},
    {"id": "editing-reels-2026-W52-1", "channel": "editing",
     "kind": "reel", "generation_status": "blocked",
     "error": "purana render fail"},
    {"id": "snap-song-2026-W52", "channel": "snap", "kind": "reel",
     "generation_status": "queued", "error": "purana novelty skip"},
]
_final = nr.gate_verdict({"proof_bundle_required": True,
                          "generation_jobs": _final_jobs})
chk("H6 final: 3 shorts + song sab ready, extra purani rukawat ke saath "
    "bhi gate pass",
    _final.get("exit_code") == 0 and _final.get("approval_ready") == 4,
    _final)

print(f"\n{PASS} PASS, {len(FAIL)} FAIL")
sys.exit(1 if FAIL else 0)
