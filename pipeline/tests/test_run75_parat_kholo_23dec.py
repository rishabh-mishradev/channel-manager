"""Run #75 parat-kholo fixes (23 Dec 2026) — offline regression tests.

A) W51 old-week incomplete copies (marker, media-bina-preview,
   package_ready None, media_url khaali, preview_error, kind=reel/song)
   naye hafte ka snap short + song dono ko nahi rokte; reviewable /
   published / done / running old copy ab bhi hard block.
B) FrameWala final render: khaali caption chain se khaali filter nahi
   banta; crash stderr capture + simple concat fallback.
C) Ready item carry-forward har channel + song; ek channel ki rukawat
   doosre ready item ko nahi girati; gate song row exact reason dikhata hai.
D) Photo regen prompt feedback wiring + different seed, style unchanged.
E) Song route: stale W51 skip ke baad ACE-Step tak; Kaggle fail par HF
   backup asal mein chalta hai; exact lyrics words bane rehte hain.
F) Caption timings sanitized line; _photo_caption_lines fail-closed.
G) Run #75 preflight missing agnes/zhipu + 2+ vision providers.

Chalao: PYTHONPATH=pipeline python pipeline/tests/test_run75_parat_kholo_23dec.py
"""
import copy
import hashlib
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import gen_images  # noqa: E402
import generation_jobs as gj  # noqa: E402
import kaggle_api  # noqa: E402
import nightly_run as nr  # noqa: E402
import novelty_registry as nreg  # noqa: E402
import real_photo_rules as rpr  # noqa: E402
import reel_factory as rf  # noqa: E402
import song_audio_quality  # noqa: E402
import song_factory  # noqa: E402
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


# ---------- A) old-week skip poori shart-soochi ----------
SCRIPT = "Abhi shok ke liye likhta hu kabhi jarurat ban jayegi aaj lafzon mein"
SHORT_SCRIPT = "Ruko zara yeh galti sab karte hain aaj"
OLD = "snap-song-2026-W51"
CAND_SONG = "snap-song-2026-W52"
CAND_SHORT = "test-reel-20261223"


def _master(**over):
    item = {"id": OLD, "post_id": OLD, "channel": "snap",
            "kind": "song_master", "generation_kind": "song_reel",
            "reel_kind": "song", "generation_status": "queued",
            "status": "MAKING"}
    item.update(over)
    return item


def _gate_old(copies, channel="snap", script=SCRIPT,
              candidate_id=CAND_SONG, old_id=OLD):
    cand = nreg.candidate(script=script, kind="reel")
    entry = dict(cand)
    entry.update({"job_id": old_id, "post_id": old_id,
                  "channel": channel, "kind": "reel"})
    state = {"generation_jobs": copies, "posts": [],
             "noveltyLedger": [entry], "mediaFingerprints": []}
    return nreg.gate(state, channel, script=script, kind="reel",
                     self_job_id=candidate_id)


_forms = [
    ("media-bina-preview", _master(
        media_url="https://cdn.example/w51.mp4", preview_only=False,
        preview_upload_error="preview file missing/khaali hai: -")),
    ("marker", _master(approval_pending=True, approval_ready=True)),
    ("package_ready-None", _master(
        package_ready=None, remote_verified=None, media_url="")),
    ("package_ready-True-adhura", _master(
        package_ready=True, remote_verified=None, approval_pending=False,
        media_url="https://cdn.example/w51.mp4")),
    ("preview_error", _master(
        preview_upload_error="preview upload failed: 500")),
    ("kind-reel", _master(kind="reel", generation_kind="reel",
                          reel_kind="")),
    ("kind-song", _master(kind="song_master",
                          generation_kind="song_reel", reel_kind="song")),
]
for _label, _copy in _forms:
    _r = _gate_old([_copy], script=SCRIPT, candidate_id=CAND_SONG)
    chk(f"A song route old-week {_label} -> skip/naya content aage",
        _r.get("ok") is True, _r)
    # Asal copy usi old job id ki ho (snap short route ledger entry).
    _copy_short = dict(_copy)
    _copy_short["id"] = "snap-reels-2026-W51-1"
    _copy_short["post_id"] = "snap-reels-2026-W51-1"
    _r2 = _gate_old([_copy_short], channel="snap", script=SHORT_SCRIPT,
                    candidate_id=CAND_SHORT, old_id="snap-reels-2026-W51-1")
    chk(f"A snap short route old-week {_label} -> skip/naya content aage",
        _r2.get("ok") is True, _r2)

# reviewable old-week copy: asal suraksha barkarar
_reviewable = _master(
    generation_status="blocked", status="blocked", approval_pending=True,
    approval_ready=True, package_ready=True, remote_verified=True,
    media_url="https://cdn.example/w51-ready.mp4")
for _label, _kw in (
        ("song", {"script": SCRIPT, "candidate_id": CAND_SONG}),
        ("snap short", {"script": SHORT_SCRIPT, "candidate_id": CAND_SHORT,
                        "old_id": "snap-reels-2026-W51-1"})):
    _rev_copy = dict(_reviewable)
    if _kw.get("old_id"):
        _rev_copy["id"] = _kw["old_id"]
        _rev_copy["post_id"] = _kw["old_id"]
    _r = _gate_old([_rev_copy], **_kw)
    chk(f"A reviewable old-week copy still blocks ({_label})",
        _r.get("ok") is False
        and "copy-reviewable-in-approval" in str(_r.get("wajah")), _r)

# published / done / running old copy ab bhi hard block
for _label, _copy, _code in (
        ("published", _master(published_url="https://youtube.example/x"),
         "copy-published"),
        ("done", _master(generation_status="done"), "copy-done-status"),
        ("running", _master(generation_status="running"), "copy-running")):
    _r = _gate_old([_copy])
    chk(f"A old-week {_label} hard block barkarar",
        _r.get("ok") is False and _code in str(_r.get("wajah")), _r)


# ---------- C) ready carry-forward + gate ----------
def _photo_proof():
    p, m = sorted(gen_images.APPROVED_PROVIDER_MODELS)[0]
    return ([{"line_id": 0, "status": "ready", "provider": p, "model": m,
              "sha256": "a" * 64, "prompt_sha256": "b" * 64}],
            [{"line_id": 0, "image_sha256": "c" * 64,
              "subject_match": True, "photorealistic": True,
              "detail_ok": True, "natural_appearance": True,
              "anatomy_ok": True, "text_free": True,
              "face_status": "uncropped"}])


def _ready_state_item(cid, channel, song=False):
    proof, reviews = _photo_proof()
    # Prompt4 freshness: ready fixture taaza hai (aaj bana) — stale
    # carried item ka case test_run75_prompt4_fixes_23dec.py parkhta hai.
    import datetime as _dt
    _today = _dt.datetime.now(_dt.timezone.utc).isoformat()
    item = {
        "id": cid, "channel": channel, "created_at": _today,
        "kind": "song" if song else "reel",
        "generation_kind": "song_reel" if song else "reel",
        "reel_kind": "song" if song else "",
        "generation_status": "done", "approval_pending": True,
        "package_ready": True, "remote_verified": True,
        "media_url": "https://cdn.example/" + cid + ".mp4",
        "artifact": cid + ".mp4", "photo_proof": proof,
        "visual_reviews": reviews, "preview_only": False,
    }
    if song:
        item["song_outputs"] = {
            k: {"upload_status": "uploaded", "remote_verified": True,
                "media_url": "https://cdn.example/" + cid + "-" + k + ".mp4"}
            for k in ("teaser", "long", "mp3")}
    return item


def _ready_row(cid, channel, song=False):
    item = _ready_state_item(cid, channel, song=song)
    return nr._ready_row_from_state(item, "test ready")


_ramtech_ready = _ready_state_item(
    "test-reel-ramtech-20261222", "ramtech")
_state = {"posts": [_ramtech_ready], "generation_jobs": [],
          "noveltyLedger": []}
_before = json.dumps(_state, sort_keys=True)
_queued_song = {
    "id": CAND_SONG, "channel": "snap", "kind": "reel",
    "generation_status": "queued", "error":
    "novelty block ke baad fresh content ka reserve bhi fail: "
    "legacy signature match: script purane job snap-song-2026-W51 "
    "(reel) se takraya [old-week-skip: copy-media-bina-preview]"}
_jobs = [
    {"id": "snap-reels-2026-W52-1", "channel": "snap", "kind": "reel",
     "generation_status": "blocked",
     "error": "SnapPhotoUnavailable: missing photo line 0"},
    {"id": "editing-reels-2026-W52-1", "channel": "editing",
     "kind": "reel", "generation_status": "blocked",
     "error": "render failed after 3 attempts"},
    _queued_song,
]
_carried = nr._carry_forward_ready_items(_jobs, _state)
chk("C ready ramtech item carry hua, blocked snap/editing/song nahi roke",
    any(j.get("id") == "test-reel-ramtech-20261222"
        and j.get("channel") == "ramtech" and j.get("approval_pending") is True
        for j in _carried), [j.get("id") for j in _carried])
chk("C ready state item bilkul mutate nahi hua",
    json.dumps(_state, sort_keys=True) == _before)
_v = nr.gate_verdict({"proof_bundle_required": True,
                      "generation_jobs": _carried})
chk("C gate akela ready channel nahi girata (approval_ready>=1)",
    _v.get("approval_ready", 0) >= 1
    and "ramtech short not reviewable" not in str(_v.get("wajah")),
    _v)
chk("C gate song row ka exact reason annotation mein",
    "song video package not reviewable in Approval [queued: "
    "novelty block ke baad fresh content ka reserve bhi fail" in
    str(_v.get("wajah")) and "old-week-skip: copy-media-bina-preview" in
    str(_v.get("wajah")), _v)

_song_state_item = _ready_state_item(
    "snap-song-2026-W51", "snap", song=True)
_song_state = {"posts": [_song_state_item], "generation_jobs": [],
               "noveltyLedger": []}
_song_jobs = [{"id": CAND_SONG, "channel": "snap", "kind": "reel",
               "generation_status": "queued"}]
_song_carried = nr._carry_forward_ready_song(_song_jobs, _song_state)
chk("C queued song row hone par bhi ready song carry hota hai",
    any(j.get("id") == "snap-song-2026-W51"
        and nr._ready_reviewable_item(j) and nr._item_is_song(j)
        for j in _song_carried), _song_carried)

_pass_jobs = [
    _ready_row("snap-ready", "snap"),
    _ready_row("editing-ready", "editing"),
    _ready_row("test-reel-ramtech-20261222", "ramtech"),
    _ready_row("snap-song-2026-W52", "snap", song=True),
    {"id": "snap-blocked-extra", "channel": "snap", "kind": "reel",
     "generation_status": "blocked", "error": "purani fail row"},
]
_vpass = nr.gate_verdict({"proof_bundle_required": True,
                          "generation_jobs": _pass_jobs})
chk("C extra blocked row ready channel ko nahi girata, four-item gate pass",
    _vpass.get("exit_code") == 0 and _vpass.get("approval_ready") == 4,
    _vpass)


# ---------- B) FrameWala final render filter + fallback ----------
_filt = rf._final_video_filter(
    3, ["[0:v][1:v]xfade=transition=fade:duration=0.3:offset=2[vx1]",
        "[vx1][2:v]xfade=transition=fade:duration=0.3:offset=4[vx2]"],
    "vx2", "")
chk("B khaali caption chain se khaali filter nahi banta",
    ",," not in _filt and not any(p.strip() == "" for p in _filt.split(";"))
    and _filt.endswith("[vx2]format=yuv420p[vout]"), _filt)
_filt2 = rf._final_video_filter(
    2, ["[0:v][1:v]xfade=transition=fade[vx1]"], "vx1",
    "drawtext=fontfile=x:enable='between(t,1,2)'")
chk("B caption filter ke andar ke expression commas intact",
    "enable='between(t,1,2)'" in _filt2
    and "drawtext=fontfile=x:enable='between(t,1,2)',format=yuv420p"
    in _filt2, _filt2)
_filt_simple = rf._final_video_filter(2, [], "vx1", "", simple=True)
chk("B simple fallback graph concat n=2",
    "[0:v][1:v]concat=n=2:v=1:a=0,format=yuv420p[vout]"
    == _filt_simple, _filt_simple)
_filt_one = rf._final_video_filter(1, [], "", "")
chk("B ek segment khaali caption = sirf format",
    _filt_one == "[0:v]format=yuv420p[vout]", _filt_one)

_orig_sub_run = rf.subprocess.run
_calls = []


def _mock_ff(cmd, **kw):
    _calls.append(list(cmd))
    if len(_calls) == 1:
        raise rf.subprocess.CalledProcessError(
            1, cmd, stderr="[AVFilterGraph] No such filter: ''\n"
                            "Error : Filter not found")
    return object()


rf.subprocess.run = _mock_ff
try:
    _note = rf._run_final_render_ffmpeg(
        ["ffmpeg", "-y", "-filter_complex", "BROKEN", "out.mp4"], 3, 10)
    chk("B pehla final render crash -> stderr note + simple fallback chala",
        len(_calls) == 2 and "simple concat fallback" in _note
        and "No such filter" in _note
        and "concat=n=3:v=1:a=0,format=yuv420p[vout]"
        in _calls[1][_calls[1].index("-filter_complex") + 1], _calls)
finally:
    rf.subprocess.run = _orig_sub_run

_calls_fail = []


def _mock_ff_fail(cmd, **kw):
    _calls_fail.append(list(cmd))
    raise rf.subprocess.CalledProcessError(
        1, cmd, stderr="first fail" if len(_calls_fail) == 1
        else "fallback fail")


rf.subprocess.run = _mock_ff_fail
try:
    try:
        rf._run_final_render_ffmpeg(
            ["ffmpeg", "-y", "-filter_complex", "BAD", "out.mp4"], 2, 10)
        _raised = ""
    except ValueError as exc:
        _raised = str(exc)
    chk("B dono fail par exact dono stderr wajah",
        "first fail" in _raised and "fallback fail" in _raised, _raised)
finally:
    rf.subprocess.run = _orig_sub_run


# ---------- F) caption timings + fail-closed ----------
_orig_layout = rf.layout_line
_orig_wt = rf.word_timings
_orig_cfont = rf._caption_font_path
_cap = {}


def _fake_layout(line, kind, size=None):
    _cap["line"] = line
    return [[{"word": w, "x": 12, "y": 24}
             for w in line.split()]], 42


def _fake_wt(line, duration, voice_start=None, voice_dur=None):
    _cap["wt_line"] = line
    return [{"word": w, "start": 0.10 + i * 0.20,
             "end": 0.25 + i * 0.20}
            for i, w in enumerate(line.split())]


rf.layout_line = _fake_layout
rf.word_timings = _fake_wt
rf._caption_font_path = lambda kind, text=None: "/fake/font.ttf"
try:
    with tempfile.TemporaryDirectory() as td:
        _ch = rf._drawtext_chain(
            {"kind": "bakchodi", "hook_text": "Hook line"},
            "[00:01] Asal line", 3.0, td,
            timings=[{"word": "Asal", "start": 1.0, "end": 1.4},
                     {"word": "line", "start": 1.4, "end": 1.8}])
        chk("F timings route bhi sanitized line use karta hai",
            _cap.get("line") == "Asal line" and "00:01" not in _ch
            and "drawtext=fontfile=" in _ch, (_cap, _ch[:120]))
        _cap["line"] = ""
        _ch2 = rf._drawtext_chain(
            {"kind": "bakchodi", "hook_text": "Hook line"},
            "Prompt: secret meta", 3.0, td,
            timings=[{"word": "Prompt:", "start": 0.1, "end": 0.4},
                     {"word": "secret", "start": 0.4, "end": 0.8}])
        chk("F timings route par meta/prompt line drop",
            _ch2 == "" and _cap.get("line") == "", (_cap, _ch2))
finally:
    rf.layout_line = _orig_layout
    rf.word_timings = _orig_wt
    rf._caption_font_path = _orig_cfont

_orig_san = rf.sanitize_caption_lines


def _broken_san(*a, **k):
    raise RuntimeError("sanitizer crash")


rf.sanitize_caption_lines = _broken_san
try:
    _pc = gj._photo_caption_lines({
        "kind": "song", "hook_text": "Hook",
        "lyrics": "Prompt: secret\nSituation: private meta\nAsal line"})
    chk("F sanitizer toote toh _photo_caption_lines [] (fail-closed)",
        _pc == [], _pc)
finally:
    rf.sanitize_caption_lines = _orig_san


# ---------- D) photo regen prompt + seed + style ----------
_orig_gen = gen_images.generate
_capture = []
_old_nonet = os.environ.pop("REEL_FACTORY_NO_NET", None)


def _mock_gen(prompt, out_path, seed=None, **kw):
    _capture.append({"prompt": prompt, "seed": seed})
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (720, 1280), (40, 80, 120))
    d = ImageDraw.Draw(img)
    for i in range(60):
        d.ellipse([i * 7, i * 9, i * 7 + 130, i * 9 + 140],
                  fill=((i * 31) % 255, (i * 57) % 255, (i * 91) % 255))
    img.save(out_path, "JPEG", quality=92)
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
        _job = {"id": "snap-regen-run75", "channel": "snap",
                "kind": "shayari", "_force_regen_photo": True,
                "_photo_seed_salt": "run75",
                "_regen_line_feedback": {
                    0: "photorealistic natural_appearance anatomy_ok "
                       "text_free image is clearly an AI-generated render"}}
        rf.backgrounds(_job, 1, td, lines=["Asal line yahan"])
        chk("D regen prompt mein defect focus fix aaya",
            _capture and "Focus fix:" in _capture[-1]["prompt"]
            and _capture[-1]["prompt"].count("Focus fix:") == 1
            and all(k in _capture[-1]["prompt"].lower()
                    for k in ("grain", "pores", "five-finger",
                              "zero posters")),
            _capture[-1]["prompt"] if _capture else "no call")
        _want_seed = int(hashlib.sha256(
            b"snap-regen-run75|line1|run75|nv0").hexdigest()[:8], 16) \
            % gen_images.MAX_SEED
        chk("D regen par seed feedback salt se alag",
            _capture and _capture[-1]["seed"] == _want_seed,
            (_capture[-1]["seed"], _want_seed) if _capture else "")
        chk("D regen prompt banned style words se saaf",
            rpr.banned_style_in(_capture[-1]["prompt"]) is None,
            rpr.banned_style_in(_capture[-1]["prompt"]))
finally:
    gen_images.generate = _orig_gen
    if _old_nonet is not None:
        os.environ["REEL_FACTORY_NO_NET"] = _old_nonet

chk("D REAL_LIFE_STYLE exact phrase/lambai unchanged",
    len(rpr.REAL_LIFE_STYLE) == 314  # 30dec compact guard, matlab wahi
    and rpr.REAL_LIFE_STYLE.startswith("real-life photograph")
    and rpr.banned_style_in(rpr.REAL_LIFE_STYLE) is None,
    len(rpr.REAL_LIFE_STYLE))
_fb_anat = rf._build_regen_feedback_suffix(
    "anatomy_ok hand fingers image is clearly an AI-generated render")
_fb_text = rf._build_regen_feedback_suffix(
    "text_free watermark logo image is clearly an AI-generated render")
chk("D alag defect par alag regen prompt banta hai",
    _fb_anat != _fb_text and "five-finger" in _fb_anat.lower()
    and "zero posters" in _fb_text.lower()
    and rpr.banned_style_in(_fb_anat) is None
    and rpr.banned_style_in(_fb_text) is None, (_fb_anat, _fb_text))


# ---------- E) song route: HF fallback + exact lyrics ----------
_orig_kconf = kaggle_api.configured
_orig_krun = kaggle_api.run_song_job
_orig_fb = gj.ACE_SUBMITTERS["fallback"]
_orig_qa = song_audio_quality.inspect_song_audio
_fb_seen = {}


def _mock_kconf(env):
    return True


def _mock_krun(kjob, out_dir, env=None, expected_version=None):
    return {"status": "error",
            "error": "HTTP Error 500 — Kaggle kernel failed"}


def _mock_fb(payload, out_dir, env):
    _fb_seen["payload"] = copy.deepcopy(payload)
    path = os.path.join(out_dir, "hf-backup.mp3")
    with open(path, "wb") as fh:
        fh.write(b"ID3" + b"0" * 4096)
    return {"status": "audio-ready", "audio_file": path}


def _mock_qa(path):
    return {"ok": True, "duration_seconds": 30.0, "codec": "mp3",
            "channels": 2, "audio_sha256": "d" * 64}


kaggle_api.configured = _mock_kconf
kaggle_api.run_song_job = _mock_krun
gj.ACE_SUBMITTERS["fallback"] = _mock_fb
song_audio_quality.inspect_song_audio = _mock_qa
try:
    _lines = ["Abhi shok ke liye likhta hu", "Kabhi jarurat ban jayegi"]
    _env = {"ACE_ENABLED": "true", "ACE_ROUTE": "kaggle",
            "HF_TOKEN": "test-token"}
    with tempfile.TemporaryDirectory() as td:
        _sres = gj._run_song(
            {"id": CAND_SONG, "title": "Gaana", "lyrics": "\n".join(_lines)},
            td, _env)
    _srec = song_factory.canonical_lyrics_record(_lines, "Gaana")
    _sing = [x["singing_text"] for x in _srec.get("lines") or []]
    _disp = [x["display_text"] for x in _srec.get("lines") or []]
    chk("E Kaggle fail par HF backup asal mein chala (route + done)",
        _sres.get("generation_status") == "done"
        and _sres.get("route") == "ace-step-hf-spaces-fallback"
        and bool(_fb_seen.get("payload")), _sres)
    chk("E exact dispatch lyrics words bane rehte hain",
        _disp == _lines and len(_sing) == len(_lines)
        and _fb_seen.get("payload", {}).get("lyrics", "")
        .count("\n") >= len(_sing)
        and all(s in _fb_seen["payload"]["lyrics"] for s in _sing),
        (_disp, _fb_seen.get("payload", {}).get("lyrics")))
    chk("E fallback payload style/model/lyrics poora gaya",
        _fb_seen.get("payload", {}).get("model") == "acestep-v15-turbo"
        and _fb_seen.get("payload", {}).get("vocal_language") == "hi",
        _fb_seen.get("payload"))
finally:
    kaggle_api.configured = _orig_kconf
    kaggle_api.run_song_job = _orig_krun
    gj.ACE_SUBMITTERS["fallback"] = _orig_fb
    song_audio_quality.inspect_song_audio = _orig_qa


# ---------- G) preflight run #75 missing models + vision providers ----------
_gm = vm.gemini_review_models({})
_pf_rows = [
    {"provider": "gemini", "model": _gm[0], "status": "alive"},
    {"provider": "gemini", "model": _gm[1], "status": "alive"},
    {"provider": "zhipu", "model": vm.ZHIPU_VISION_MODEL,
     "status": "missing"},
    {"provider": "openrouter", "model": vm.OPENROUTER_VISION_MODELS[1],
     "status": "alive"},
    {"provider": "cloudflare", "model": vm.CLOUDFLARE_VISION_MODEL_DEFAULT,
     "status": "alive"},
    {"provider": "agnes", "model": "agnes-video-v2.0", "status": "missing"},
]
_routes = vm.active_vision_routes(preflight_results=_pf_rows, env={})
_prov_map = {
    "gemini": "gemini", "gemini-lite": "gemini",
    "zhipu-vision": "zhipu", "nvidia": "nvidia",
    "nvidia-glm": "nvidia", "nvidia-nemotron": "nvidia",
    "openrouter-nemotron": "openrouter",
    "openrouter-gemma": "openrouter",
    "cloudflare-vision": "cloudflare",
}


def _provider_of(route):
    return _prov_map.get(route, route)


_provs = {_provider_of(r) for r in _routes}
chk("G run75 preflight: kam se kam 2 alag vision provider uplabdh",
    len(_provs) >= 2 and "gemini" in _provs
    and "cloudflare" in _provs and "openrouter" in _provs, _routes)
chk("G agnes-video-v2.0 missing preflight mein pakda jata hai",
    vm.is_model_missing_in_preflight("agnes", "agnes-video-v2.0",
                                     preflight_results=_pf_rows) is True)
chk("G zhipu glm-4.6v-flash missing preflight mein pakda jata hai",
    vm.is_model_missing_in_preflight("zhipu", vm.ZHIPU_VISION_MODEL,
                                     preflight_results=_pf_rows) is True)
_pf_hard = [
    {"provider": "gemini", "model": _gm[0], "status": "alive"},
    {"provider": "zhipu", "model": vm.ZHIPU_VISION_MODEL,
     "status": "missing"},
]
_rescue = vm.active_vision_routes(preflight_results=_pf_hard, env={})
chk("G ek alive provider + known-dead missing rescue nahi",
    len({_provider_of(r) for r in _rescue}) >= 2
    and "zhipu-vision" not in _rescue, _rescue)

print(f"\n{PASS} PASS, {len(FAIL)} FAIL")
sys.exit(1 if FAIL else 0)
