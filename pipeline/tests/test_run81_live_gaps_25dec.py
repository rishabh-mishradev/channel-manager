"""Run #81 P0-2/P0-3 (25 Dec 2026): live-farq wale haal, asal vyavhaar.

1) song_photo_gate canonical prompt SHA lazmi (trailing '.' regen prompt
   bhi pass, tampered/missing hash HOLD).
2) Photo missing reason_code (prompt mismatch/sha/vision/quota/dup).
3) Snap wait response poori per-line wajah (400 char par nahi katti).
4) Dead model: agnes video lane band, quota nahi jala, MODEL_DEAD;
   vision model mara toh wajah saaf "vision model mara hai".
5) Live preflight report + early stop (vision_alive=false / koi photo
   route nahi = generation se pehle wajah ke saath ruko; CF quota wala
   purana waiting raasta bacha rahe).
6) Gate: per-package verdict (ready item ginte rahein, atka item ki
   per-line wajah + reason_code dikhe), annotation mein packages.
"""
import copy
import hashlib
import json
import os
import sys
import tempfile

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
sys.path.insert(0, os.path.join(ROOT, "pipeline"))

from PIL import Image  # noqa: E402

import gen_images as gi  # noqa: E402
import reel_factory as rf  # noqa: E402
import song_photo_gate as spg  # noqa: E402
import generation_jobs as gj  # noqa: E402
import nightly_run as nr  # noqa: E402
import agnes_video as av  # noqa: E402

PASS = []


def ok(name, cond, extra=""):
    if not cond:
        raise AssertionError(f"{name} — {extra}")
    PASS.append(name)
    print("PASS:", name)


def _img(path, kind):
    im = Image.new("RGB", (600, 800))
    px = im.load()
    for y in range(800):
        for x in range(600):
            if kind == 0:
                px[x, y] = (int(255 * y / 800), (x * 3) % 256, 40)
            elif kind == 1:
                px[x, y] = ((x * 5) % 256, int(255 * x / 600), 200)
            else:
                px[x, y] = (120, int(255 * (x + y) / 1400), (y * 7) % 256)
    im.save(path, "PNG")
    return path


def _pf_file(td, data):
    p = os.path.join(td, "model-preflight.json")
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    return p


def test_song_gate_canonical_prompt_sha():
    with tempfile.TemporaryDirectory() as td:
        p1 = _img(os.path.join(td, "a.png"), 0)
        p2 = _img(os.path.join(td, "b.png"), 1)
        line1, line2 = ("Aaj lafzon mein bayaan karta hoon,",
                        "Dil ki baat chhupati rahi,")
        pr1 = rf.line_prompt("song", 0, line1) + rf._REGEN_PHOTO_SUFFIX
        pr2 = rf.line_prompt("song", 1, line2)
        ok("regen prompt trailing '.' wala hai", pr1.endswith("."))
        c1 = gi.canonical_prompt(pr1)
        ok("canonical trailing '.' saaf karta hai",
           not c1.endswith(".") and gi.canonical_prompt(c1) == c1)
        man = [
            {"line_id": 0, "route": "cloudflare", "status": "ready",
             "prompt": pr1, "path": p1,
             "sha256": hashlib.sha256(open(p1, "rb").read()).hexdigest(),
             "prompt_sha256": hashlib.sha256(c1.encode()).hexdigest()},
            {"line_id": 1, "route": "cloudflare", "status": "ready",
             "prompt": pr2, "path": p2,
             "sha256": hashlib.sha256(open(p2, "rb").read()).hexdigest(),
             "prompt_sha256": hashlib.sha256(
                 gi.canonical_prompt(pr2).encode()).hexdigest()},
        ]
        r = spg.validate_song_photos(man, [line1, line2])
        ok("regen suffix wala prompt song gate PASS", r["status"] == "PASS",
           r.get("problems"))
        bad = copy.deepcopy(man)
        bad[0]["prompt_sha256"] = "0" * 64
        r2 = spg.validate_song_photos(bad, [line1, line2])
        ok("galat prompt_sha256 HOLD (gate dheela nahi)",
           r2["status"] == "HOLD"
           and "prompt SHA-256 mismatch" in r2["problems"], r2["problems"])
        miss = copy.deepcopy(man)
        miss[1].pop("prompt_sha256")
        r3 = spg.validate_song_photos(miss, [line1, line2])
        ok("prompt_sha256 missing HOLD",
           r3["status"] == "HOLD"
           and "prompt SHA-256 proof missing" in r3["problems"],
           r3["problems"])


def test_reason_codes_and_snap_wajah():
    ok("prompt mismatch -> PROMPT_MISMATCH",
       rf._photo_missing_reason_code(
           "cached photo verify fail via cloudflare: prompt mismatch")
       == "PROMPT_MISMATCH")
    ok("sha mismatch -> PHOTO_SHA_MISMATCH",
       rf._photo_missing_reason_code(
           "generated sidecar verify fail: sha256 mismatch")
       == "PHOTO_SHA_MISMATCH")
    ok("sidecar missing -> SIDECAR_MISSING",
       rf._photo_missing_reason_code("cached photo verify fail: sidecar missing")
       == "SIDECAR_MISSING")
    ok("all routes failed (non-quota) -> PHOTO_ROUTES_FAILED",
       rf._photo_missing_reason_code(
           "generation fail: RuntimeError: all routes failed: "
           "cloudflare: HTTP 500 | agnes: HTTP 503")
       == "PHOTO_ROUTES_FAILED")
    ok("quota -> QUOTA_WAIT",
       rf._photo_missing_reason_code(
           "generation fail: RuntimeError: all routes failed: "
           "cloudflare: HTTP 429 too many requests")
       == "QUOTA_WAIT")
    ok("intra-reel duplicate -> INTRA_REEL_DUPLICATE",
       rf._photo_missing_reason_code(
           "line2: intra-reel duplicate photo") == "INTRA_REEL_DUPLICATE")

    ok("classify INTRA_REEL_DUPLICATE",
       gj.classify_reason("line2: intra-reel duplicate photo")
       == ("INTRA_REEL_DUPLICATE", False))
    ok("classify VISION_DEAD",
       gj.classify_reason("line 0: vision model mara hai — koi vision "
                          "route verdict nahi de paya: x")
       == ("VISION_DEAD", False))
    ok("classify MODEL_DEAD",
       gj.classify_reason("agnes video lane band: model "
                          "agnes-video-v2.0 live models-list mein "
                          "missing hai") == ("MODEL_DEAD", False))
    ok("classify quota ab bhi QUOTA_WAIT",
       gj.classify_reason("cloudflare: HTTP 429 too many requests")
       == ("QUOTA_WAIT", True))

    class _E:
        missing = [1, 2, 3, 4]
        quota_like = False
        reasons = [f"line{i}: generation fail: RuntimeError: generated "
                   f"sidecar verify fail: prompt mismatch tail{i}"
                   for i in range(1, 5)]
    out = gj._snap_wait_response(_E(), {"kind": "song"})
    err = out.get("generation_error") or ""
    ok("4 line ki wajah poori (400 char par nahi kati)",
       out["generation_status"] == "blocked"
       and all(f"line{i}:" in err and f"tail{i}" in err
               for i in range(1, 5))
       and "prompt mismatch" in err, err[:300])
    class _EQ(_E):
        quota_like = True
        reasons = ["line1: generation fail: HTTP 429 too many requests"]
    outq = gj._snap_wait_response(_EQ(), {"kind": "song"})
    ok("quota_like true -> WAITING_FOR_FREE_QUOTA + QUOTA_WAIT",
       outq["generation_status"] == "WAITING_FOR_FREE_QUOTA"
       and outq.get("reason_code") == "QUOTA_WAIT", outq)


def test_dead_model_and_vision_wajah():
    old_env = os.environ.get("MODEL_PREFLIGHT_PATH")
    old_calls = av._VIDEO_CALLS[0]
    with tempfile.TemporaryDirectory() as td:
        p = _pf_file(td, {"results": [
            {"provider": "agnes", "model": av.AGNES_VIDEO_MODEL,
             "status": "missing", "wajah": "models-list mein nahi"}]})
        os.environ["MODEL_PREFLIGHT_PATH"] = p
        os.environ["AGNES_API_KEY"] = "test-key-12345678"

        def _must_not_call(*a, **k):
            raise AssertionError("dead model par post call hua")
        try:
            av._VIDEO_CALLS[0] = old_calls
            blocked = False
            try:
                av.generate_video("test scene", _post=_must_not_call)
            except RuntimeError as exc:
                msg = str(exc)
                blocked = ("lane band" in msg and "dead" in msg)
            ok("agnes video dead model: preflight par saaf lane band",
               blocked)
            ok("dead model par video quota nahi jala",
               av._VIDEO_CALLS[0] == old_calls, av._VIDEO_CALLS[0])
            res = gj._run_agnes_video(
                {"id": "av1", "prompt": "test scene"},
                os.path.join(td, "out"),
                {"MODEL_PREFLIGHT_PATH": p,
                 "AGNES_API_KEY": "test-key-12345678"})
            ok("_run_agnes_video MODEL_DEAD blocked (backup par chhode)",
               res.get("generation_status") == "blocked"
               and res.get("reason_code") == "MODEL_DEAD"
               and "lane band" in str(res.get("generation_error")), res)
        finally:
            av._VIDEO_CALLS[0] = old_calls
            if old_env is None:
                os.environ.pop("MODEL_PREFLIGHT_PATH", None)
            else:
                os.environ["MODEL_PREFLIGHT_PATH"] = old_env

    # Vision: koi route active nahi -> wajah mein "vision model mara hai".
    saved_routes = rf.active_vision_routes
    rf.active_vision_routes = lambda env=None, **k: []
    try:
        img = Image.new("RGB", (64, 64), (20, 30, 40))
        review, wajah = rf._vision_review_one_detailed(
            img, "ek line", "snap", {}, None, dead_routes=set())
        ok("vision dead: review None + saaf wajah",
           review is None and "vision model mara hai" in wajah, wajah)
        diag = gj.classify_reason("visual review producer fail: " + wajah)
        ok("vision dead wajah VISION_DEAD code deti hai",
           diag == ("VISION_DEAD", False), diag)
        reviews, pwhy = rf.produce_visual_reviews_detailed(
            [img], ["ek line"], "snap", env={}, opener=None)
        ok("producer all-or-nothing + vision mara wajah",
           reviews is None and "vision model mara hai" in pwhy, pwhy)
    finally:
        rf.active_vision_routes = saved_routes


def test_live_preflight_and_early_stop():
    ok("preflight file na ho toh unknown (block nahi)",
       nr._live_preflight_report(
           {"MODEL_PREFLIGHT_PATH": "/nonexistent/pf.json"})["blocked"]
       is False)
    with tempfile.TemporaryDirectory() as td:
        healthy_rows = [
            {"provider": "gemini", "model": "gemini-3.5-flash-lite",
             "status": "alive"},
            {"provider": "cloudflare",
             "model": "@cf/black-forest-labs/flux-2-klein-4b",
             "status": "ok"},
            {"provider": "agnes", "model": "agnes-image-2.5-flash",
             "status": "ok"},
            {"provider": "agnes", "model": "agnes-video-v2.0",
             "status": "missing"},
            {"provider": "zhipu", "model": "glm-4.6v-flash",
             "status": "missing"},
        ]
        p_ok = _pf_file(td, {"results": healthy_rows,
                             "vision_alive": True})
        rep = nr._live_preflight_report(
            {"MODEL_PREFLIGHT_PATH": p_ok})
        ok("healthy preflight: dono photo route planned",
           rep["blocked"] is False
           and rep["photo_routes"] == ["cloudflare FLUX", "agnes image"],
           rep)
        ok("healthy preflight: vision zinda, dead models listed",
           rep["vision_alive"] is True
           and "agnes:agnes-video-v2.0" in rep["dead_models"]
           and "zhipu:glm-4.6v-flash" in rep["dead_models"], rep)

        p_vision_dead = _pf_file(td, {"results": [
            {"provider": "cloudflare",
             "model": "@cf/black-forest-labs/flux-2-klein-4b",
             "status": "ok"},
            {"provider": "agnes", "model": "agnes-image-2.5-flash",
             "status": "ok"},
            {"provider": "gemini", "model": "gemini-3.5-flash-lite",
             "status": "dead", "http": 429,
             "wajah": "quota khatm"}],
            "vision_alive": False})
        rep2 = nr._live_preflight_report(
            {"MODEL_PREFLIGHT_PATH": p_vision_dead})
        ok("vision_alive=false -> blocked + saaf wajah",
           rep2["blocked"] is True
           and "vision model mara hai" in rep2["block_reason"],
           rep2)
        summary2 = {"live_preflight": rep2, "cloudflare_quota": {}}
        ok("preflight block reason milta hai",
           "vision model mara hai"
           in nr._preflight_block_reason(summary2, {}))
        ok("CF quota waiting wala purana raasta block nahi hota",
           nr._preflight_block_reason(
               {"live_preflight": rep2,
                "cloudflare_quota": {"waiting": [{"id": "x"}]}}, {}) == "")

        p_no_photo = _pf_file(td, {"results": [
            {"provider": "gemini", "model": "gemini-3.5-flash-lite",
             "status": "alive", "http": 200},
            {"provider": "cloudflare",
             "model": "@cf/black-forest-labs/flux-2-klein-4b",
             "status": "missing", "wajah": "models-list mein nahi"}],
            "vision_alive": True})
        rep3 = nr._live_preflight_report(
            {"MODEL_PREFLIGHT_PATH": p_no_photo})
        ok("koi photo route nahi -> blocked + model missing wajah",
           rep3["blocked"] is True
           and "koi photo route zinda nahi" in rep3["block_reason"]
           and "missing" in rep3["block_reason"], rep3)

        # Asal run(): vision dead par generation se pehle rukega.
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
        # Wahi path dobara likho (pichhla p_no_photo ne overwrite kiya tha).
        _pf_file(td, {"results": [
            {"provider": "cloudflare",
             "model": "@cf/black-forest-labs/flux-2-klein-4b",
             "status": "ok"},
            {"provider": "agnes", "model": "agnes-image-2.5-flash",
             "status": "ok"},
            {"provider": "gemini", "model": "gemini-3.5-flash-lite",
             "status": "dead", "http": 429,
             "wajah": "quota khatm"}],
            "vision_alive": False})
        ran = []
        out = nr.run(
            env={"MODEL_PREFLIGHT_PATH": p_vision_dead,
                 "GENERATION_PROOF_BUNDLE": "true"},
            pack={"posts": []}, client=Client(),
            runners={"reel": lambda *a, **k: ran.append("reel") or {}},
            out_dir=td,
            summary_path=os.path.join(td, "summary.json"))
        ok("run() preflight fail par generation se pehle ruka",
           not ran
           and out.get("gate", {}).get("exit_code") == 1
           and "vision model mara hai"
           in str(out.get("gate", {}).get("wajah")),
           out.get("gate"))


def _gate_job_ready():
    return {
        "id": "snap-ok-1", "channel": "snap", "kind": "reel",
        "generation_status": "done", "package_ready": True,
        "remote_verified": True, "approval_pending": True,
        "media_url": "https://cdn.example/ok.mp4",
        "photo_proof": [{
            "line_id": 0, "status": "ready",
            "provider": "cloudflare-workers-ai",
            "model": "flux-2-klein-4b",
            "sha256": "a" * 64, "prompt_sha256": "b" * 64,
            "route": "cloudflare", "reason_code": ""}],
        "visual_reviews": [{
            "line_id": 0, "image_sha256": "c" * 64,
            "subject_match": True, "photorealistic": True,
            "detail_ok": True, "natural_appearance": True,
            "anatomy_ok": True, "text_free": True,
            "face_status": "not_present"}],
    }


def _gate_job_song_stuck():
    return {
        "id": "snap-song-1", "channel": "snap", "kind": "song",
        "generation_status": "done", "package_ready": False,
        "remote_verified": False, "approval_pending": False,
        "media_url": "",
        "generation_error": (
            "snap per-line asal photo nahi mili (line 1, 2) — quota "
            "sabit nahi, blocked: line1: cached photo verify fail via "
            "cloudflare: prompt mismatch; line2: generation fail: "
            "RuntimeError: all routes failed: cloudflare: HTTP 429"),
        "photo_proof": [
            {"line_id": 0, "status": "missing",
             "provider": None, "model": None, "sha256": None,
             "prompt_sha256": None, "route": "cloudflare",
             "reason_code": "PROMPT_MISMATCH"},
            {"line_id": 1, "status": "missing",
             "provider": None, "model": None, "sha256": None,
             "prompt_sha256": None, "route": None,
             "reason_code": "PHOTO_ROUTES_FAILED"}],
    }


def test_gate_packages_and_annotation():
    summary = {
        "proof_bundle_required": True,
        "generation_jobs": [_gate_job_ready(), _gate_job_song_stuck()],
    }
    gate = nr.gate_verdict(summary, event="workflow_dispatch")
    ok("partial pass (song atki) par ready snap Approval tak",
       gate["exit_code"] == 0 and gate["verdict"] == "partial_pass"
       and gate["approval_ready"] == 1
       and "song" in gate["retry_packages"], gate)
    ok("per-package verdict: snap READY, song STUCK",
       gate["packages"]["snap"]["status"] == "READY"
       and gate["packages"]["song"]["status"] == "STUCK"
       and "snap" in gate["ready_packages"]
       and "song" in gate["stuck_packages"], gate.get("packages"))
    ok("stuck song ki asal line wajah gate mein",
       "prompt mismatch" in gate["wajah"]
       and "PROMPT_MISMATCH" in gate["wajah"]
       and "PHOTO_ROUTES_FAILED" in gate["wajah"],
       gate["wajah"][:600])
    anns = nr._gate_annotations(gate)
    joined = " ".join(anns)
    ok("annotation: packages + counts + koi hissa 1000 se bada nahi",
       all(len(a) <= 1000 for a in anns)
       and "snap=READY" in joined and "song=STUCK" in joined
       and "approval_ready=1" in anns[-1]
       and "preview_ready=0" in anns[-1], [len(a) for a in anns])

    # snap adhoora photo -> STUCK ki wajah line + reason_code ke saath.
    bad = _gate_job_ready()
    bad["photo_proof"][0]["status"] = "missing"
    bad["photo_proof"][0]["reason_code"] = "VISION_FAIL"
    bad["visual_reviews"][0]["text_free"] = False
    bad["visual_reviews"][0]["reason"] = "banner text in image"
    g2 = nr.gate_verdict({
        "proof_bundle_required": True, "generation_jobs": [bad]},
        event="workflow_dispatch")
    ok("photo proof gap line+code ke saath dikha",
       g2["exit_code"] == 1
       and "line 1" in g2["wajah"]
       and "VISION_FAIL" in g2["wajah"], g2["wajah"][:500])
    ok("visual review fail line+field+wajah dikha",
       "line 1" in g2["wajah"] and "text_free" in g2["wajah"]
       and "banner text in image" in g2["wajah"], g2["wajah"][:600])


def main():
    test_song_gate_canonical_prompt_sha()
    test_reason_codes_and_snap_wajah()
    test_dead_model_and_vision_wajah()
    test_live_preflight_and_early_stop()
    test_gate_packages_and_annotation()
    print(f"\nrun81 live gaps: {len(PASS)} PASS")


if __name__ == "__main__":
    main()
