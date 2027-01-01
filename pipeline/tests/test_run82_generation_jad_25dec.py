"""Run #81 FAIL / #82 jad fix (25 Dec 2026): asal vyavhaar test.

1) Snap shayari: engine ko kind jata hai, Devanagari prompt +
   correction retry; phir bhi Roman toh crash nahi, varied
   Devanagari fallback, Roman line aage kabhi nahi.
2) RamTech: per-line asal photo proof + visual review producer;
   drawn concept-demo band.
3) Song: vocal fail par usi run mein 3 koshish escalation ke
   saath; duration shabd-ginati se (42 shabd != 60s).
4) Teesra photo route Pixabay asal photo, provenance gate suchi
   mein, key na ho toh saaf config wajah.
5) Dead model lane bina live-alive saboot band, quota nahi jalta.
Posting band, gate kahin dheela nahi.
"""
import io
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

_fails = []


def chk(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name
          + ("" if cond else f" :: {extra!r}"))
    if not cond:
        _fails.append(name)


# ---------- 1) Shayari Roman jad ----------
import dynamic_prompt_engine as dpe  # noqa: E402
import reel_factory as rf  # noqa: E402

chk("1a shayari validate Roman reject",
    dpe._validate_llm_script(
        "dil ki baat hai\nraat bhar jaaga\nkhamoshi hai",
        "snap", kind="shayari")[0] is False)
chk("1b shayari validate Devanagari pass",
    dpe._validate_llm_script(
        "दिल की बात है\nरात भर जागा\nख़ामोशी है",
        "snap", kind="shayari")[0] is True)

_prompts = []
_orig_llm = dpe._llm
try:
    def _fake_llm(prompt):
        _prompts.append(prompt)
        if len(_prompts) == 1:
            return "test", "dil ki baat\nraat hai\nkhamoshi hai"
        return "test", "दिल की बात\nरात है\nख़ामोशी है"
    dpe._llm = _fake_llm
    _g = dpe.generate("snap", "mohabbat", history=[],
                      kind="shayari")
    chk("1c shayari prompt Devanagari maangta hai",
        "Devanagari" in _prompts[0], _prompts[0][-200:])
    chk("1d Roman par correction retry, Devanagari script mili",
        len(_prompts) == 2 and "दिल" in (_g.get("script") or ""),
        _g)
finally:
    dpe._llm = _orig_llm

_orig_gen = dpe.generate
try:
    dpe.generate = lambda *a, **k: {
        "script": "dil ki baat hai\nraat bhar jaaga\nkhamoshi hai\n",
        "source": "test"}
    _job = {"id": "s82", "channel": "snap", "kind": "shayari",
            "topic": "mohabbat"}
    _lines, _src = rf.script_lines(_job, history=[])
    chk("1e Roman shayari crash nahi, Devanagari fallback",
        len(_lines) >= 3 and all(
            any("\u0900" <= c <= "\u097f" for c in x)
            for x in _lines), _lines)
    chk("1f fallback wajah record hai",
        "roman-shayari" in str(
            _job.get("script_fallback_reason") or ""), _job)
finally:
    dpe.generate = _orig_gen

# ---------- 2) RamTech asal photo ----------
chk("2a ramtech LINE_SCENES + lock hai",
    "ramtech" in rf.LINE_SCENES
    and "same adult Indian" in rf.line_prompt(
        "ramtech", 0, "Customer ja raha hai"))
chk("2b ramtech visual review kind hai",
    "ramtech" in rf._VISUAL_REVIEW_KINDS)
with tempfile.TemporaryDirectory() as _td:
    _job = {"id": "rt82", "kind": "ramtech", "channel": "ramtech",
            "occupation": "cafe", "service": "QR ordering",
            "problem": "order deri"}
    _old = os.environ.get("REEL_FACTORY_NO_NET")
    os.environ["REEL_FACTORY_NO_NET"] = "1"
    try:
        rf.backgrounds(_job, 3, _td,
                       lines=["ek", "do", "teen"])
        chk("2c drawn scene band, missing saaf", False)
    except rf.SnapPhotoUnavailable as _e:
        chk("2c drawn scene band, missing saaf",
            _e.missing == [1, 2, 3], _e.missing)
    finally:
        if _old is None:
            os.environ.pop("REEL_FACTORY_NO_NET", None)
        else:
            os.environ["REEL_FACTORY_NO_NET"] = _old
    chk("2d photo_manifest per-line wajah ke saath",
        len(_job.get("photo_manifest") or []) == 3
        and all(m.get("reason_code")
                for m in _job["photo_manifest"]),
        _job.get("photo_manifest"))

# ---------- 3) Song duration + usi run retry ----------
_p = rf.ace_payload(["आज दिल में दर्द है पुराना",
                     "रात भर जागा मैं तन्हा",
                     "सुबह फिर नई आस होगी",
                     "वक़्त ने सब सिखा दिया",
                     "दिल अब भी वही खड़ा है",
                     "मंज़िल दूर है पर हौसला है"], env={})
chk("3a 42 shabd duration 60s nahi, shabd se bandhi",
    30 <= _p["duration"] < 60, _p["duration"])

import generation_jobs as gj  # noqa: E402

_calls = []
_orig_run_song = gj._run_song
_orig_verify = gj._verify_song_vocals
with tempfile.TemporaryDirectory() as _td:
    _audio = os.path.join(_td, "gaana.wav")
    with open(_audio, "wb") as _fh:
        _fh.write(b"RIFF" + b"\x00" * 100)
    try:
        def _fake_song(item, out_dir, env):
            _calls.append(dict(item))
            return {"generation_status": "done", "file": _audio,
                    "chorus_repeat": bool(
                        (item.get("song_improvement") or {})
                        .get("escalation", {})
                        .get("chorus_repeat"))}
        _voc_n = [0]

        def _fake_verify(path, lines, env, audio_report=None):
            _voc_n[0] += 1
            if _voc_n[0] < 3:
                return {"voice": True, "vocal_verified": False,
                        "lyric_alignment_verified": False,
                        "status": "WAITING_FOR_VOCAL_REVIEW",
                        "reason": "lyric match too low (0.50)",
                        "vocal_report": {"status": "WAITING",
                                         "lyric_match": {
                                             "line_matches": []}},
                        "alignment": {}}
            return {"voice": True, "vocal_verified": True,
                    "lyric_alignment_verified": True,
                    "status": "VOCAL_OK", "reason": "",
                    "vocal_report": {"status": "VOCAL_OK"},
                    "alignment": {"status": "ALIGNED"}}
        gj._run_song = _fake_song
        gj._verify_song_vocals = _fake_verify
        # Render hissa is test ka vishay nahi — MP3/render rok kar
        # sirf retry ginati parkho: teesri koshish pass ke baad
        # code render par jayega, wahan crash bhi chalega agar
        # 3 call ho chuki hon.
        _item = {"id": "song82", "channel": "snap",
                 "kind": "song", "reel_kind": "song",
                 "lines": ["aaj dil mein dard hai",
                           "raat bhar jaaga main",
                           "subah nayi aas hogi",
                           "waqt ne sikha diya"]}
        try:
            gj._run_reel(_item, _td, {})
        except Exception as _render_e:
            print("render hissa (test vishay nahi):", _render_e)
        chk("3b vocal fail par usi run mein 3 koshish",
            len(_calls) == 3, len(_calls))
        chk("3c doosri koshish mein escalation recipe gayi",
            bool((_calls[1].get("song_improvement") or {})
                 .get("escalation")), _calls[1].keys())
    finally:
        gj._run_song = _orig_run_song
        gj._verify_song_vocals = _orig_verify

# ---------- 4) Pixabay teesra route ----------
import gen_images as gi  # noqa: E402

chk("4a routes kram cloudflare, agnes, pixabay",
    [n for n, _f in gi.ROUTES]
    == ["cloudflare", "agnes", "pixabay"])
chk("4b pixabay proof gate suchi mein",
    ("pixabay", "pixabay", "pixabay-photo")
    in gi.APPROVED_PHOTO_PROOFS)
chk("4c pixabay query boilerplate bina",
    "shop" in gi._pixabay_query(
        "ordinary Indian shop owner behind counter, "
        + gi.REAL_LIFE_STYLE if hasattr(gi, "REAL_LIFE_STYLE")
        else "ordinary Indian shop owner behind counter"),
    gi._pixabay_query("ordinary Indian shop owner counter"))
_old_key = os.environ.pop("PIXABAY_API_KEY", None)
try:
    try:
        gi.pixabay("a real shop scene photograph")
        chk("4d key na ho toh saaf config wajah", False)
    except Exception as _e:
        chk("4d key na ho toh saaf config wajah",
            "PIXABAY_API_KEY" in str(_e), str(_e))
finally:
    if _old_key is not None:
        os.environ["PIXABAY_API_KEY"] = _old_key

# Pixabay asal jawab mock: search + download, provenance sidecar
from PIL import Image  # noqa: E402

_buf = io.BytesIO()
import random as _rnd
_r = _rnd.Random(42)
_img = Image.new("RGB", (720, 1280))
_px = _img.load()
for _y in range(1280):
    for _x in range(720):
        _px[_x, _y] = ((_x * 255 // 720 + _r.randint(0, 40)) % 256,
                       (_y * 255 // 1280 + _r.randint(0, 40)) % 256,
                       (128 + _r.randint(0, 60)) % 256)
_img.save(_buf, format="JPEG", quality=92)
_jpg = _buf.getvalue()
_orig_urlopen = gi._urlopen
os.environ["PIXABAY_API_KEY"] = "test-key"
try:
    def _fake_urlopen(url, data=None, headers=None, timeout=180,
                      max_bytes=0):
        if "pixabay.com/api" in url:
            return (b'{"hits":[{"largeImageURL":'
                    b'"https://cdn.pixabay.com/photo/x.jpg",'
                    b'"imageWidth":720,"imageHeight":1280}]}')
        return _jpg
    gi._urlopen = _fake_urlopen
    with tempfile.TemporaryDirectory() as _td:
        _out = os.path.join(_td, "photo.jpg")
        _route = gi.generate(
            "ordinary Indian shop owner behind his counter in "
            "daytime, real-life photograph of the exact subject",
            _out, seed=7, prefer_route="pixabay")
        chk("4e pixabay route se photo + sidecar provenance",
            _route == "pixabay" and os.path.isfile(_out)
            and os.path.isfile(_out + ".j" + "son"), _route)
finally:
    gi._urlopen = _orig_urlopen
    os.environ.pop("PIXABAY_API_KEY", None)
    if _old_key is not None:
        os.environ["PIXABAY_API_KEY"] = _old_key

# ---------- 5) Dead model lane ----------
import vision_models as vm  # noqa: E402
os.environ.setdefault("AGNES_VIDEO_MODEL",
                      "agnes-video-retired")
import agnes_video as av  # noqa: E402

chk("5a known-dead bina alive saboot lane band",
    vm.lane_band("agnes", "agnes-video-retired", []) is True)
chk("5b live alive saboot lane kholega",
    vm.lane_band("agnes", "agnes-video-retired",
                 [{"provider": "agnes",
                   "model": "agnes-video-retired",
                   "status": "alive"}]) is False)
chk("5c naya model naam band nahi",
    vm.lane_band("agnes", "agnes-video-v9", []) is False)
_before = av._VIDEO_CALLS[0]
try:
    av.generate_video("ek scene", _post=lambda *a, **k: None)
    chk("5d dead lane quota bina fail", False)
except RuntimeError as _e:
    chk("5d dead lane quota bina fail",
        "lane band" in str(_e)
        and av._VIDEO_CALLS[0] == _before, str(_e))

print(f"\n{20 - len(_fails)}/20 pass" if not _fails
      else f"\nFAIL: {_fails}")
raise SystemExit(1 if _fails else 0)
