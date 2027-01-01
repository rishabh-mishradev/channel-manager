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

_ROUTE_FNS = ("_gemini_review_one",
              "_nvidia_review_one", "_openrouter_review_one",
              "_cloudflare_vision_review_one")
_ALL_ROUTES = ["gemini", "gemini-lite", "nvidia", "nvidia-glm",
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
    # Run97: zhipu retired route hata — dusra alag provider nvidia
    # hai, isliye pehli + dusri raay = 3 route call.
    assert len(calls) == 3, calls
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
    assert review["route"] == "gemini-lite", review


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
            # Asal app state mein novelty keys hamesha hote hain
            # (app.js default state); bina inke novelty gate
            # fail-closed block karta hai aur runner chalta hi nahi.
            return {"posts": [], "generation_jobs": [],
                    "noveltyLedger": [], "noveltyEvents": [],
                    "noveltyReservations": []}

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
                 # Guarantee2-C quota gate photo/song key parkhta
                 # hai — asal run jaisi key yahan bhi.
                 "CLOUDFLARE_ACCOUNT_ID": "a",
                 "CLOUDFLARE_API_TOKEN": "t",
                 "KAGGLE_USERNAME": "u", "KAGGLE_KEY": "k",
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
        # Run #82: RamTech bhi asal per-line photo maangta hai,
        # isliye CF quota par woh bhi rukega; asal before/after
        # quota par bhi chalega.
        assert by_id["r1"]["generation_status"] == \
            "WAITING_FOR_FREE_QUOTA"
        assert by_id["e2"]["generation_status"] == "queued"
        assert {w["id"] for w in out["waiting"]} == {"s1", "e1", "r1"}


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
            return {"posts": [], "generation_jobs": [],
                    "noveltyLedger": [], "noveltyEvents": [],
                    "noveltyReservations": []}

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
                 # Guarantee2-C quota gate photo/song key parkhta
                 # hai — asal run jaisi key yahan bhi.
                 "CLOUDFLARE_ACCOUNT_ID": "a",
                 "CLOUDFLARE_API_TOKEN": "t",
                 "KAGGLE_USERNAME": "u", "KAGGLE_KEY": "k",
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



def test_seed_placeholder_legacy_takraav_nahi():
    # Run #51 snap jad: seed script/title har baar ek jaisa tha,
    # legacy sig purane job se takra kar blocked. Ab candidate
    # topic se banta hai -- naya topic chalega, wahi topic
    # repeat ab bhi block hoga.
    import novelty_integration as ni
    import novelty_registry as nreg
    purana = {"id": "test-reel-20261217", "channel": "snap",
              "seed_placeholder": True,
              "script": "SEED PENDING \u2014 asal script topic se "
                        "banegi; purani di hui shayari dobara nahi",
              "title": "Test reel \u2014 asal MP4 saboot",
              "topic": "purana topic dost ki shaadi",
              "reel_kind": "shayari", "generation_kind": "reel"}
    state = {"posts": [purana], "generation_jobs": [],
             "noveltyLedger": [], "noveltyReservations": []}
    # Purane job ka ledger record asal reserve raaste se.
    r0 = ni.reserve_before_generation(
        state, purana, "snap", purana["id"],
        "2026-12-17T00:00:00+00:00", ttl_seconds=21600)
    assert r0.get("ok") is True, r0
    _cf = ni._candidate_fields(purana, "snap")
    rec = nreg.record(
        state, "snap", job_id=purana["id"], post_id=purana["id"],
        candidate_bag=r0["candidate"], reserved=True,
        script=_cf["script"], visual=_cf["visual"],
        audio=_cf["audio"], hook=_cf["hook"], topic=_cf["topic"],
        title=_cf["title"], caption=_cf["caption"],
        cta=_cf["cta"], kind="reel")
    assert rec.get("ok") is True, rec
    # Naya din, naya topic, wahi placeholder script/title.
    naya = dict(purana, id="test-reel-20261219",
                topic="hostel ki raat wali chai aur dost")
    state["posts"].append(naya)
    r1 = ni.reserve_before_generation(
        state, naya, "snap", naya["id"],
        "2026-12-19T00:00:00+00:00", ttl_seconds=21600)
    assert r1.get("ok") is True, r1
    # Wahi topic dobara = asal duplicate, ab bhi block.
    dup = dict(purana, id="test-reel-20261220")
    state["posts"].append(dup)
    r2 = ni.reserve_before_generation(
        state, dup, "snap", dup["id"],
        "2026-12-20T00:00:00+00:00", ttl_seconds=21600)
    assert r2.get("ok") is not True, r2


def test_seed_asal_lyrics_override_nahi():
    # Asal lyrics hon toh candidate wahi rahega (Mercury audit).
    import novelty_integration as ni
    item = {"id": "s1", "channel": "snap",
            "seed_placeholder": True,
            "script": "SEED PENDING placeholder",
            "lyrics": "abhi shok ke liye likhta hu kabhi "
                      "jarurat ban jayegi",
            "title": "Test reel", "topic": "koi topic",
            "reel_kind": "song", "generation_kind": "song_reel"}
    f = ni._candidate_fields(item, "snap")
    assert "shok" in f["script"], f


def test_ramtech_history_bank_account_false_hit_nahi():
    # Run #51 ramtech jad: history/status field ke lambe ank
    # bank_account pakad kar job rok dete the.
    import ramtech_p0 as rp
    item = {"channel": "ramtech", "title": "Cafe billing demo",
            "topic": "cafe ke liye billing software",
            "occupation": "cafe malik", "service": "billing",
            "problem": "haath se bill banta hai",
            "concept_label": "concept demo",
            "visual_source": "concept_demo",
            "fix_resume_history": [
                {"run_id": "50366216956",
                 "at": "2026-12-18T18:58:00"}],
            "_prompt_history": ["a" * 64, "123456789012"],
            "variety_history": [{"ts": 1797618433000}],
            "generation_error": "run 50366216956 fail hua tha",
            "attempts": [{"route": "x", "id": "12345678901"}]}
    g = rp.gate(item)
    assert g["ok"] is True, g
    # Display text mein asal bank number ab bhi block.
    bura = dict(item, title="account 123456789012 par bhejo")
    g2 = rp.gate(bura)
    assert g2["ok"] is False and "bank_account" in g2["wajah"], g2
    # Ajnabee nested field mein PII ab bhi block.
    bura2 = dict(item, metadata={"note": "call 9876543210"})
    assert rp.gate(bura2)["ok"] is False


def test_song_quota_photo_dependent():
    # Run #51 song jad: gaana QA pass, package photo bina
    # reviewable nahi. Song bhi quota par WAITING hoga,
    # summary mein asal kind song dikhega.
    import json as _json
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "model-preflight.json")
        with open(p, "w", encoding="utf-8") as fh:
            _json.dump({"results": [
                {"provider": "cloudflare", "model": "m",
                 "status": "dead", "http": 429,
                 "wajah": "neurons quota khatm"}]}, fh)
        state = {"posts": [
            {"id": "song1", "channel": "snap",
             "generation_kind": "song_reel", "reel_kind": "song",
             "generation_status": "queued"}]}
        out = nr._apply_cloudflare_quota_stop(
            state, {"MODEL_PREFLIGHT_PATH": p})
        assert out["exhausted"] is True, out
        assert state["posts"][0]["generation_status"] == \
            "WAITING_FOR_FREE_QUOTA", state
        assert out["waiting"][0]["kind"] == "song", out
        # Taiyaar photo-manifest wala song quota par chalega.
        state2 = {"posts": [
            {"id": "song2", "channel": "snap",
             "generation_kind": "song_reel", "reel_kind": "song",
             "generation_status": "queued",
             "photo_manifest": [{"status": "ready"}]}]}
        nr._apply_cloudflare_quota_stop(
            state2, {"MODEL_PREFLIGHT_PATH": p})
        assert state2["posts"][0]["generation_status"] == "queued"


def test_gate_song_wajah_status_error_saath():
    summary = {"proof_bundle_required": True,
               "generation_jobs": [
                   {"id": "song1", "channel": "snap",
                    "kind": "song",
                    "generation_status": "WAITING_FOR_FREE_QUOTA",
                    "generation_error": "Cloudflare quota khatm "
                                        "neurons reset 5:30"}]}
    v = nr.gate_verdict(summary, event="workflow_dispatch")
    assert v["verdict"] == "fail", v
    assert "song video package" in v["wajah"], v
    assert "WAITING_FOR_FREE_QUOTA" in v["wajah"], v
    assert "neurons" in v["wajah"], v



def test_shayari_kind_photo_post_legacy_takraav_nahi():
    # Run #51 asal wajah: snap weekly kind "shayari" master list
    # mein nahi tha, purani photo_post entry (mxpra8vvilpmd3) ka
    # hook sig nayi reel ko legacy match bolkar rokta tha.
    import novelty_registry as nreg
    state = {"posts": [], "generation_jobs": [],
             "noveltyLedger": [], "noveltyReservations": []}
    rec = nreg.record(
        state, "snap", job_id="mxpra8vvilpmd3",
        post_id="mxpra8vvilpmd3", script="purani photo caption",
        visual="photo visual", audio="",
        hook="hostel ki raat wali chai", topic="chai",
        title="chai photo", caption="chai", cta="",
        kind="photo_post")
    assert rec.get("ok") is True, rec
    for kind in ("shayari", "bakchodi", "comedy", "reels"):
        g = nreg.gate(
            state, "snap", script="bilkul nayi line dost par",
            visual="naya visual prompt", audio="",
            hook="hostel ki raat wali chai",
            topic="hostel chai dost", title="naya title",
            caption="naya", cta="", kind=kind)
        assert g.get("ok") is True, (kind, g)
    # No-repeat kamzor nahi: master vs master wahi script block.
    state2 = {"posts": [], "generation_jobs": [],
              "noveltyLedger": [], "noveltyReservations": []}
    rec2 = nreg.record(
        state2, "snap", job_id="purani-reel", post_id="purani-reel",
        script="wahi shayari line dobara", visual="v1", audio="",
        hook="hook ek", topic="t1", title="t", caption="c",
        cta="", kind="comedy")
    assert rec2.get("ok") is True, rec2
    g2 = nreg.gate(
        state2, "snap", script="wahi shayari line dobara",
        visual="v2 alag", audio="", hook="hook do alag",
        topic="t2", title="t2", caption="c2", cta="",
        kind="shayari")
    assert g2.get("ok") is not True, g2


def test_ramtech_nested_history_false_hit_nahi():
    # metadata ke andar history/hash field ke lambe ank bhi
    # bank_account false-hit nahi denge; asal PII ab bhi block.
    import ramtech_p0 as rp
    item = {"channel": "ramtech", "title": "Cafe billing demo",
            "topic": "cafe billing", "occupation": "cafe malik",
            "service": "billing", "problem": "haath se bill",
            "concept_label": "concept demo",
            "visual_source": "concept_demo",
            "metadata": {"snap_history": ["123456789012"],
                         "_prompt_history": ["50366216956"],
                         "_photo_post_seen_hashes": ["12345678901"]}}
    assert rp.gate(item)["ok"] is True, rp.gate(item)
    bura = dict(item, metadata={"note": "account 123456789012"})
    g = rp.gate(bura)
    assert g["ok"] is False and "bank_account" in g["wajah"], g


def test_quota_waiting_reset_boundary_par_resume():
    # Raat 1 baje IST WAITING, 5:45 AM IST (reset 5:30 ke baad)
    # run: 12 ghante nahi hue phir bhi resume. Reset se pehle
    # nahi, GPU wait par bhi nahi.
    import supabase_sync as ss
    env = {"KAGGLE_USERNAME": "u", "KAGGLE_KEY": "k" * 10,
           "CLOUDFLARE_API_TOKEN": "x"}
    def _state(status):
        return {"generation_jobs": [
            {"id": "song1", "generation_status": status,
             "generation_kind": "song_reel",
             "waiting_since": "2026-12-18T19:30:00+00:00"}],
            "posts": []}
    after = datetime.datetime(2026, 12, 19, 0, 15,
                              tzinfo=datetime.timezone.utc)
    before = datetime.datetime(2026, 12, 18, 23, 0,
                               tzinfo=datetime.timezone.utc)
    st = _state("WAITING_FOR_FREE_QUOTA")
    out = ss.auto_resume_waiting(st, env=env, now=after)
    assert out["resumed"] == ["song1"], out
    assert st["generation_jobs"][0]["generation_status"] == "queued"
    st = _state("WAITING_FOR_FREE_QUOTA")
    out = ss.auto_resume_waiting(st, env=env, now=before)
    assert out["resumed"] == [], out
    st = _state("WAITING_FOR_FREE_GPU")
    out = ss.auto_resume_waiting(st, env=env, now=after)
    assert out["resumed"] == [], out


def test_song_buffer_quota_requeue_attempts_nahi_khata():
    # Quota wait par baar-baar requeue se gaana 3 attempts par
    # owner-review mein nahi atkega; attempts wahi rahenge.
    now = datetime.datetime(2026, 12, 19, 6, 0,
                            tzinfo=datetime.timezone.utc)
    week = f"{now.isocalendar()[0]}-W{now.isocalendar()[1]:02d}"
    state = {"posts": [
        {"id": "song-week", "channel": "snap", "kind": "song_master",
         "reel_kind": "song", "generation_kind": "song_reel",
         "week_key": week,
         "generation_status": "WAITING_FOR_FREE_QUOTA",
         "song_buffer_attempts": 3,
         "waiting_since": "2026-12-18T19:30:00+00:00"}],
        "generation_jobs": []}
    out = nr.ensure_weekly_song_buffer(
        state, {"WEEKLY_QUEUE_ENABLED": "true"}, moment=now)
    assert out.get("status") == "REQUEUED", out
    assert state["posts"][0]["generation_status"] == "queued"
    assert state["posts"][0]["song_buffer_attempts"] == 3


def test_quota_resume_ist_now_par_bhi():
    # Mercury audit: caller IST now de toh bhi reset 00:00 UTC
    # (5:30 AM IST) se hisaab hoga.
    import supabase_sync as ss
    env = {"CLOUDFLARE_API_TOKEN": "x"}
    st = {"generation_jobs": [
        {"id": "snap1", "generation_status": "WAITING_FOR_FREE_QUOTA",
         "generation_kind": "reel",
         "waiting_since": "2026-12-18T19:30:00+00:00"}],
        "posts": []}
    ist = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
    now_ist = datetime.datetime(2026, 12, 19, 5, 45, tzinfo=ist)
    out = ss.auto_resume_waiting(st, env=env, now=now_ist)
    assert out["resumed"] == ["snap1"], out


def test_song_buffer_infra_wait_7din_owner_review():
    # Guarantee2-C: 7 din se zyada infra wait par naya cycle
    # requeue (owner-review hamesha ki bandish nahi); quota gate
    # asal haal phir parkhega.
    now = datetime.datetime(2026, 12, 19, 6, 0,
                            tzinfo=datetime.timezone.utc)
    week = f"{now.isocalendar()[0]}-W{now.isocalendar()[1]:02d}"
    state = {"posts": [
        {"id": "song-week", "channel": "snap", "kind": "song_master",
         "reel_kind": "song", "generation_kind": "song_reel",
         "week_key": week,
         "generation_status": "WAITING_FOR_FREE_QUOTA",
         "song_buffer_attempts": 1,
         "waiting_since": "2026-12-10T19:30:00+00:00"}],
        "generation_jobs": []}
    out = nr.ensure_weekly_song_buffer(
        state, {"WEEKLY_QUEUE_ENABLED": "true"}, moment=now)
    assert out.get("status") == "REQUEUED", out
    assert state["posts"][0]["generation_status"] == "queued"

if __name__ == "__main__":
    fns = [(n, f) for n, f in sorted(globals().items())
           if n.startswith("test_")]
    for n, f in fns:
        f()
        print("PASS", n)
    print(f"{len(fns)}/{len(fns)} pass")
