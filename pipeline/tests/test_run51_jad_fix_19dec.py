"""Run #51 jad fix test (19 Dec 2026).

Jad: run #50 fix ke baad (1) vision chain mein saare zinda route
(8 tak) aur negative par producer har route ghumta tha -- ek line
8 x 60s; (2) proof seed pehle pass se pehle hone ke baad bhi
blocked test-reel force re-seed hokar poora doosra pass chalta
tha. 3 attempt x 2 pass x 8 route = nightly step timeout, media
artifact 472 KB (run #50 mein 64.8 MB).
Fix: negative raay cap 2 (pehli + dusri raay), kul route-call
cap 4, aur jo test-reel is run mein chal chuki woh doosre pass
mein dobara nahi.
"""
import copy
import datetime
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import nightly_run as nr
import reel_factory as rf

PASS = {"subject_match": True, "photorealistic": True,
        "detail_ok": True, "natural_appearance": True,
        "anatomy_ok": True, "text_free": True,
        "face_status": "not_present", "reason": "ok"}
NEG = dict(PASS, subject_match=False, reason="subject nahi mila")

_ROUTE_FNS = ("_gemini_review_one", "_zhipu_review_one",
              "_nvidia_review_one", "_openrouter_review_one",
              "_cloudflare_vision_review_one")
_ALL_ROUTES = ["gemini", "zhipu-vision", "nvidia", "nvidia-glm",
               "nvidia-nemotron", "openrouter-nemotron",
               "openrouter-gemma", "cloudflare-vision"]


def _with_fake_routes(verdicts):
    """verdicts: list, har call par agla (review|None, wajah).
    Wapas (calls list, restore fn)."""
    calls = []
    saved = {n: getattr(rf, n) for n in _ROUTE_FNS}
    saved_routes = rf.active_vision_routes
    saved_thumb = rf._vision_thumb

    def fake(img_b64, line, kind, env, opener, model=None):
        calls.append(model)
        idx = min(len(calls) - 1, len(verdicts) - 1)
        return verdicts[idx]

    for n in _ROUTE_FNS:
        setattr(rf, n, fake)
    rf.active_vision_routes = lambda env=None, **k: list(_ALL_ROUTES)
    rf._vision_thumb = lambda img: ("a" * 64, "Zm9v")

    def restore():
        for n, fn in saved.items():
            setattr(rf, n, fn)
        rf.active_vision_routes = saved_routes
        rf._vision_thumb = saved_thumb
    return calls, restore


def test_negative_raay_cap_2_aath_route_nahi():
    # Saare route negative: pehli + dusri raay ke baad rukna hai,
    # aatho route nahi ghumne chahiye (run #51 samay-visphot).
    calls, restore = _with_fake_routes([(dict(NEG), "")])
    try:
        review, wajah = rf._vision_review_one_detailed(
            "x.jpg", "ek line", "snap", {}, None)
    finally:
        restore()
    assert len(calls) == 2, calls
    assert review is not None
    assert review["subject_match"] is False, review


def test_dusri_raay_rescue_barkarar():
    # Pehli raay negative, dusri pass: wahi review jeetega.
    calls, restore = _with_fake_routes([(dict(NEG), ""),
                                        (dict(PASS), "")])
    try:
        review, wajah = rf._vision_review_one_detailed(
            "x.jpg", "ek line", "snap", {}, None)
    finally:
        restore()
    assert len(calls) == 2, calls
    assert review["subject_match"] is True, review
    assert review["route"] == "zhipu-vision", review


def test_route_fail_call_cap_4():
    # Route fail (None) par rescue agla route mile, par kul call
    # cap 4 -- timeout wale route aatho nahi ghumenge.
    calls, restore = _with_fake_routes([(None, "HTTP 500 fail")])
    try:
        review, wajah = rf._vision_review_one_detailed(
            "x.jpg", "ek line", "snap", {}, None)
    finally:
        restore()
    assert len(calls) == 4, calls
    assert review is None
    assert "cap" in wajah, wajah


def _today_ids():
    ist = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
    d = datetime.datetime.now(ist).date().isoformat().replace("-", "")
    return {"snap": f"test-reel-{d}",
            "editing": f"test-reel-editing-{d}",
            "ramtech": f"test-reel-ramtech-{d}"}


def test_skip_ids_chal_chuki_test_reel_dobara_seed_nahi():
    ids = _today_ids()
    state = {"posts": [{"id": ids["snap"], "channel": "snap",
                        "generation_status": "blocked"}]}
    env = {"ENSURE_REEL_JOB": "true", "ENSURE_REEL_CHANNEL": "snap"}
    out = nr.ensure_reel_job(state, env, force=True,
                             skip_ids={ids["snap"]})
    assert out["seeded"] is False, out
    assert state["posts"][0]["generation_status"] == "blocked"
    # Skip bina purana force vyavhaar barkarar (fresh queued).
    out2 = nr.ensure_reel_job(state, env, force=True)
    assert out2["seeded"] is True, out2
    assert state["posts"][0]["generation_status"] == "queued"


def test_proof_bundle_skip_teeno():
    ids = _today_ids()
    state = {"posts": [
        {"id": ids[ch], "channel": ch, "generation_status": "blocked"}
        for ch in ("snap", "editing", "ramtech")]}
    env = {"ENSURE_REEL_JOB": "true",
           "GENERATION_PROOF_BUNDLE": "true"}
    out = nr.ensure_reel_job(state, env, force=True,
                             skip_ids=set(ids.values()))
    assert out["seeded"] is False, out
    assert set(out["ids"]) == set(ids.values()), out
    assert all(p["generation_status"] == "blocked"
               for p in state["posts"])


def test_nightly_proof_test_reel_ek_hi_baar_chale():
    # Poora chakkar fake runner se: teeno test-reel blocked hon
    # toh bhi har ek sirf EK baar chalegi, doosra pass dobara
    # nahi ghumega (run #51 jad).
    ran = []

    def fake_reel(item, out_dir, env):
        ran.append(str(item.get("id") or ""))
        return {"generation_status": "blocked",
                "generation_error": "test fake runner blocked"}

    class Client:
        ready = True

        def __init__(self):
            self.upserts = []

        def fetch(self):
            return {"posts": [], "generation_jobs": []}

        def upsert(self, state):
            self.upserts.append(copy.deepcopy(state))
            return {"ok": True}

        def upload_media(self, *a, **k):
            return None

        def upsert_generation_job(self, j):
            return {"ok": True}

    with tempfile.TemporaryDirectory() as d:
        out = nr.run(
            env={"ENSURE_REEL_JOB": "true",
                 "GENERATION_PROOF_BUNDLE": "true",
                 "MODEL_PREFLIGHT_PATH": os.path.join(
                     d, "preflight-nahi.json")},
            pack={"posts": []}, client=Client(),
            runners={"reel": fake_reel}, out_dir=d,
            summary_path=os.path.join(d, "s.json"))
    ids = _today_ids()
    for ch, jid in ids.items():
        assert ran.count(jid) == 1, (ch, jid, ran)
    assert out["generation_jobs"], out



def test_cf_quota_wajah_preflight_se():
    import json as _json
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "model-preflight.json")
        with open(p, "w", encoding="utf-8") as fh:
            _json.dump({"results": [
                {"provider": "gemini", "model": "g",
                 "status": "alive", "http": 200, "wajah": ""},
                {"provider": "cloudflare",
                 "model": "@cf/meta/llama-3.2-11b-vision-instruct",
                 "status": "dead", "http": 429,
                 "wajah": "daily 10000 neurons used up"}]}, fh)
        wajah = nr._cloudflare_quota_wajah(
            {"MODEL_PREFLIGHT_PATH": p})
        assert wajah and "neurons" in wajah, wajah
        # File nahi = quota daava nahi, generation chalegi.
        assert nr._cloudflare_quota_wajah(
            {"MODEL_PREFLIGHT_PATH": os.path.join(d, "nahi.json")}
        ) is None
    assert "5:30 AM IST" in nr._cf_quota_reset_text()


def test_cf_quota_photo_job_ruke_ramtech_chale():
    import json as _json
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "model-preflight.json")
        with open(p, "w", encoding="utf-8") as fh:
            _json.dump({"results": [
                {"provider": "cloudflare", "model": "m",
                 "status": "dead", "http": 429,
                 "wajah": "neurons quota khatm"}]}, fh)
        state = {"posts": [
            {"id": "s1", "channel": "snap", "generation_kind": "reel",
             "reel_kind": "shayari", "generation_status": "queued"},
            {"id": "e1", "channel": "editing",
             "generation_kind": "reel", "reel_kind": "editing",
             "generation_status": "queued"},
            {"id": "r1", "channel": "ramtech",
             "generation_kind": "reel", "reel_kind": "ramtech",
             "generation_status": "queued"},
            {"id": "e2", "channel": "editing",
             "generation_kind": "reel", "reel_kind": "editing",
             "visual_source": "asal-before-after",
             "generation_status": "queued"}]}
        out = nr._apply_cloudflare_quota_stop(
            state, {"MODEL_PREFLIGHT_PATH": p})
        assert out["exhausted"] is True, out
        by_id = {x["id"]: x for x in state["posts"]}
        assert by_id["s1"]["generation_status"] == \
            "WAITING_FOR_FREE_QUOTA"
        assert by_id["e1"]["generation_status"] == \
            "WAITING_FOR_FREE_QUOTA"
        assert "5:30 AM IST" in by_id["s1"]["generation_error"]
        assert "draft" in by_id["s1"]["generation_error"]
        # RamTech local + asal before/after quota par bhi chalenge.
        assert by_id["r1"]["generation_status"] == "queued"
        assert by_id["e2"]["generation_status"] == "queued"
        assert {w["id"] for w in out["waiting"]} == {"s1", "e1"}


def test_nightly_quota_par_test_reel_na_chale_wajah_saaf():
    # Poora chakkar: CF quota khatm preflight ke saath snap/
    # editing test-reel runner tak jayengi hi nahi, summary +
    # gate wajah mein quota + reset saaf dikhega, doosra pass
    # faltu nahi ghumega.
    import json as _json
    ran = []

    def fake_reel(item, out_dir, env):
        ran.append(str(item.get("id") or ""))
        return {"generation_status": "blocked",
                "generation_error": "test fake runner blocked"}

    class Client:
        ready = True

        def __init__(self):
            self.upserts = []

        def fetch(self):
            return {"posts": [], "generation_jobs": []}

        def upsert(self, state):
            self.upserts.append(copy.deepcopy(state))
            return {"ok": True}

        def upload_media(self, *a, **k):
            return None

        def upsert_generation_job(self, j):
            return {"ok": True}

    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "model-preflight.json")
        with open(p, "w", encoding="utf-8") as fh:
            _json.dump({"results": [
                {"provider": "gemini", "model": "g",
                 "status": "alive", "http": 200, "wajah": ""},
                {"provider": "cloudflare", "model": "m",
                 "status": "dead", "http": 429,
                 "wajah": "daily 10000 neurons used up"}]}, fh)
        out = nr.run(
            env={"ENSURE_REEL_JOB": "true",
                 "GENERATION_PROOF_BUNDLE": "true",
                 "MODEL_PREFLIGHT_PATH": p},
            pack={"posts": []}, client=Client(),
            runners={"reel": fake_reel}, out_dir=d,
            summary_path=os.path.join(d, "s.json"))
    ids = _today_ids()
    assert ids["snap"] not in ran, ran
    assert ids["editing"] not in ran, ran
    assert out["cloudflare_quota"]["exhausted"] is True, out
    waiting = {j["id"]: j for j in out["generation_jobs"]
               if j.get("generation_status")
               == "WAITING_FOR_FREE_QUOTA"}
    assert ids["snap"] in waiting, waiting
    assert ids["editing"] in waiting, waiting
    assert "neurons" in waiting[ids["snap"]]["generation_error"]
    assert "5:30 AM IST" in out["gate"]["wajah"], out["gate"]


def test_flux_quota_par_schnell_fallback_nahi():
    # Klein quota 429: Schnell bhi wahi CF pool, doosri call
    # bilkul nahi honi chahiye.
    import io as _io
    import urllib.error
    import gen_images as gi
    calls = []
    saved = gi._urlopen
    saved_env = {k: os.environ.get(k) for k in
                 ("CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN")}

    def fake_urlopen(url, data=None, headers=None, **k):
        calls.append(url)
        raise urllib.error.HTTPError(
            url, 429, "Too Many Requests", {},
            _io.BytesIO(b'{"errors":[{"code":4006,"message":'
                        b'"daily neurons quota used up"}]}'))

    gi._urlopen = fake_urlopen
    os.environ["CLOUDFLARE_ACCOUNT_ID"] = "testacc123"
    os.environ["CLOUDFLARE_API_TOKEN"] = "test-token"
    try:
        try:
            gi.cloudflare("real photo of a student")
            raise AssertionError("quota par safalta ka jhooth")
        except RuntimeError as e:
            assert "quota" in str(e).lower(), e
    finally:
        gi._urlopen = saved
        for k, v in saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    assert len(calls) == 1, calls



def test_cf_quota_waiting_since_stamp():
    import json as _json
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "model-preflight.json")
        with open(p, "w", encoding="utf-8") as fh:
            _json.dump({"results": [
                {"provider": "cloudflare", "model": "m",
                 "status": "dead", "http": 429,
                 "wajah": "neurons quota khatm"}]}, fh)
        state = {"posts": [
            {"id": "s1", "channel": "snap", "generation_kind": "reel",
             "reel_kind": "shayari", "generation_status": "queued"}]}
        nr._apply_cloudflare_quota_stop(
            state, {"MODEL_PREFLIGHT_PATH": p})
        assert state["posts"][0].get("waiting_since"), state


def test_snap_thumbnail_quota_par_runner_nahi():
    import json as _json
    calls = []

    def fake_runner(pr, thumb_dir, env=None, uploader=None):
        calls.append(pr.get("channel"))
        return {"generation_status": "done", "route": "local",
                "artifact": "t.jpg",
                "thumbnail_url": "https://example.com/t.jpg"}

    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "model-preflight.json")
        with open(p, "w", encoding="utf-8") as fh:
            _json.dump({"results": [
                {"provider": "cloudflare", "model": "m",
                 "status": "dead", "http": 429,
                 "wajah": "neurons quota khatm"}]}, fh)
        pack = {"prompts": [
            {"channel": "snap", "prompt": "shayari hook"},
            {"channel": "ramtech", "prompt": "software demo"}]}
        out = nr._nightly_thumbnails(
            pack, {"THUMBNAIL_NIGHTLY": "true",
                   "MODEL_PREFLIGHT_PATH": p},
            None, d, runner=fake_runner)
    assert calls == ["ramtech"], calls
    snap = [r for r in out if r["channel"] == "snap"][0]
    assert snap["generation_status"] == "WAITING_FOR_FREE_QUOTA", snap
    assert "5:30 AM IST" in snap["note"], snap


if __name__ == "__main__":
    fns = [(n, f) for n, f in sorted(globals().items())
           if n.startswith("test_")]
    for n, f in fns:
        f()
        print("PASS", n)
    print(f"{len(fns)}/{len(fns)} pass")
