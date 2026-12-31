"""Tab QA backend jaanch — Bug 2 (Supabase seedha sync) + generation jobs.

Network bilkul nahi: Supabase opener aur generation runner nakli
(inject) hain, posting dry-run par boom opener lagta hai.
"""
import contextlib
import io
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import dynamic_prompt_engine
import generation_jobs
import nightly_run
import posting
import supabase_sync

PASS = FAIL = 0


def check(name, cond):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ok {name}")
    else:
        FAIL += 1
        print(f"  FAIL {name}")


SECRET = "sb_secret_TESTVALUE_do_not_print_123"  # secret-scan:ignore-line
ENV = {"SUPABASE_URL": "https://example.supabase.co",
       "SUPABASE_SERVICE_ROLE_KEY": SECRET,
       "POSTING_ENABLED": "false", "POSTING_NOT_BEFORE": "2026-12-16"}

PACK = {
    "built": "2026-12-14T20:30:00",
    "prompts": [
        {"channel": "snap", "topic": "shayari intezaar",
         "script": "line1\nline2", "source": "groq"},
        {"channel": "ramtech", "topic": "cafe QR demo",
         "script": "demo script", "source": "local"},
        {"channel": "galat", "topic": "x", "script": "y"}],
    "replyDrafts": [{"id": "c1", "text": "nice", "channel": "snap",
                     "draft": "shukriya"}],
    "usage": {"Groq": {"calls": 2, "last": "2026-12-14T20:00:00"}},
    "trends": [{"source": "google-trends-rss", "topic": "Cricket final"},
               {"source": "youtube-data-api", "error": "key nahi"}],
    "analytics": {"range": ["2026-11-30", "2026-12-14"]},
    "posting": {"posting_allowed": False},
}

STATE = {
    "noveltyLedger": [],
    "posts": [
        {"id": "p1", "channel": "snap", "title": "Meri reel",
         "status": "IDEA", "analysisNote": "purana note",
         "generation_status": "queued", "generation_kind": "reel",
         "script": "pehli line\ndusri line"},
        {"id": "p2", "channel": "snap",
         "title": "shayari intezaar | SnapBakchod", "status": "IDEA"},
        {"id": "p3", "channel": "editing", "title": "Ready wali",
         "status": "APPROVED", "scheduleDate": "2026-12-14",
         "caption": "#editing reel"}],
    "replies": [], "shayari": [], "paused": {"snap": False},
    "updatedAt": "2026-12-14T10:00:00Z",
    "usage": {"Groq": {"calls": 5, "last": "2026-12-13T20:00:00"}},
    "trends": [{"id": "t0", "channel": "snap", "topic": "cricket final",
                "source": "haath", "score": 7, "created": "2026-12-13"}],
    "generationQueue": [
        {"id": "g1", "channel": "snap", "generation_kind": "song",
         "generation_status": "queued", "lyrics": ["मोहब्बत"]},
        {"id": "g2", "channel": "snap", "generation_kind": "image",
         "generation_status": "queued", "title": "hostel photo"},
        {"id": "g3", "channel": "snap", "generation_kind": "hologram",
         "generation_status": "queued"},
        {"id": "g4", "channel": "snap", "generation_status": "done"}],
    "updatedAt": "2026-12-14T10:00:00Z",
}


def _textured_bg(path, seed, size=(1080, 1920)):
    # Batch19: solid-color fixture media_novelty gate par sahi
    # WAITING_FOR_MEDIA_REVIEW deta tha — gate dheela nahi, fixture
    # asal photo jaisi textured (seed se har job ki alag).
    import random
    from PIL import Image, ImageDraw
    rnd = random.Random(seed)
    img = Image.new("RGB", size, (24, 32, 54))
    d = ImageDraw.Draw(img)
    for _ in range(900):
        x, y = rnd.randint(0, size[0]), rnd.randint(0, size[1])
        r = rnd.randint(10, 110)
        d.ellipse([x - r, y - r, x + r, y + r],
                  fill=(rnd.randint(35, 225), rnd.randint(30, 200),
                        rnd.randint(40, 230)))
    img.save(path)
    return path


def _verified_uploader(path, obj):
    # Asal Supabase upload remote read-back verify karke deta hai;
    # bina uske READY proof gate sahi rokta hai.
    return {"url": "https://example.supabase.co/signed/reel.mp4",
            "remote_verified": True,
            "remote_size": os.path.getsize(path),
            "note": "signed URL 7 din chalega"}


def main():
    # ---- merge logic (app import ka mirror) ----
    merged, summ = supabase_sync.merge_pack_into_state(
        STATE, PACK, now="2026-12-14T20:31:00Z")
    check("nightlyPrompts pack se", len(merged["nightlyPrompts"]) == 3)
    check("nightlyReplyDrafts pack se",
          merged["nightlyReplyDrafts"][0]["draft"] == "shukriya")
    check("usage jod hua (5+2)", merged["usage"]["Groq"]["calls"] == 7)
    check("usage last naya wala",
          merged["usage"]["Groq"]["last"] == "2026-12-14T20:00:00")
    titles = [p["title"] for p in merged["posts"]]
    check("duplicate title wala post nahi juda",
          titles.count("shayari intezaar | SnapBakchod") == 1)
    check("naya IDEA post juda (ramtech)",
          "cafe QR demo | RamTech Labs" in titles
          and summ["posts_added"] == 1)
    new_post = [p for p in merged["posts"]
                if p["title"] == "cafe QR demo | RamTech Labs"][0]
    check("naya post app shape mein",
          new_post["status"] == "IDEA" and new_post["format"] == "short"
          and new_post["id"].startswith("nightly-"))
    check("purane post/paused surakshit",
          merged["posts"][0]["title"] == "Meri reel"
          and merged["paused"] == {"snap": False})
    check("trend dedupe (cricket pehle se tha)",
          summ["trends_added"] == 0 and len(merged["trends"]) == 1)
    check("updatedAt aage badha",
          merged["updatedAt"] == "2026-12-14T20:31:00Z")
    check("purana state nahi badla",
          STATE["usage"]["Groq"]["calls"] == 5
          and len(STATE["posts"]) == 3)
    check("saaf pack mein format guard ne kuch nahi roka",
          summ["format_blocked_count"] == 0
          and summ["format_blocked"] == [])

    # ---- format guard: banned nightly post state mein nahi ----
    guard_pack = {"built": "2026-12-14T20:30:00", "prompts": [
        {"channel": "snap", "topic": "Anime shayari",
         "script": "anime ladka station par", "source": "groq"},
        {"channel": "snap", "topic": "Stock reel",
         "script": "stock photo par shayari", "source": "groq"},
        {"channel": "snap", "topic": "CGI car",
         "script": "cgi car chalegi", "source": "groq"},
        {"channel": "snap", "topic": "Asal photo shayari",
         "script": "real-life photo, painting BAN hai, "
                   "cartoon nahi chalega", "source": "groq"},
        {"channel": "ramtech", "topic": "Motion-graphics explainer",
         "script": "motion graphics explainer + Pexels stock B-roll "
                   "+ live demo + mockup clip", "source": "local"},
        {"channel": "ramtech", "topic": "AI visual demo",
         "script": "ai-visual se website samjhao", "source": "groq"},
        {"channel": "ramtech", "topic": "Painting demo",
         "script": "painting se website samjhao", "source": "groq"},
        {"channel": "ramtech", "topic": "Format field demo",
         "format": "ai_visual", "script": "asal demo",
         "source": "groq"},
        {"channel": "editing", "topic": "Fake demo wedding",
         "script": "fake ai demo banao", "source": "groq"},
        {"channel": "editing", "topic": "Before after wedding",
         "script": "asal before/after split-screen, "
                   "fake AI demo BAN hai", "source": "local"},
        # asal nightly prompt jaisa: BAN-suchi khud prompt mein hai,
        # manahi wali baat violation nahi honi chahiye
        {"channel": "snap", "topic": "Intezaar dynamic",
         "prompt": "[snap] Topic: intezaar. Visual niyam: har line "
                   "ki ekdum real-life photo, painting/anime/cartoon "
                   "BAN. BAN: painting style, "
                   "anime/cartoon/illustration/CGI, wahi photo "
                   "baar-baar.", "source": "local-dynamic-engine"},
    ]}
    g_state, g_summ = supabase_sync.merge_pack_into_state(
        {"noveltyLedger": [], "posts": []}, guard_pack, now="2026-12-14T20:31:00Z")
    g_titles = [p["title"] for p in g_state["posts"]]
    check("format guard: banned post state mein nahi gaye",
          not any(t in g_titles for t in (
              "Anime shayari | SnapBakchod", "Stock reel | SnapBakchod",
              "CGI car | SnapBakchod",
              "AI visual demo | RamTech Labs",
              "Painting demo | RamTech Labs",
              "Format field demo | RamTech Labs",
              "Fake demo wedding | FrameWala")))
    check("format guard: allowed post gaye (manahi + RamTech format)",
          all(t in g_titles for t in (
              "Asal photo shayari | SnapBakchod",
              "Motion-graphics explainer | RamTech Labs",
              "Before after wedding | FrameWala",
              "Intezaar dynamic | SnapBakchod"))
          and g_summ["posts_added"] == 4)
    check("format guard: ginti + wajah summary mein",
          g_summ["format_blocked_count"] == 7
          and len(g_summ["format_blocked"]) == 7
          and all("BAN hai" in b["reason"]
                  for b in g_summ["format_blocked"])
          and {b["title"] for b in g_summ["format_blocked"]} == {
              "Anime shayari", "Stock reel", "CGI car",
              "AI visual demo", "Painting demo", "Format field demo",
              "Fake demo wedding"})
    check("format guard: banned prompt nightlyPrompts mein bhi nahi",
          {p["topic"] for p in g_state["nightlyPrompts"]} == {
              "Asal photo shayari", "Motion-graphics explainer",
              "Before after wedding", "Intezaar dynamic"}
          and g_summ["prompts"] == 4
          and g_summ["prompts_received"] == 11)
    check("format guard: wajah mein channel + banned shabd saaf",
          any("'anime'" in b["reason"] and "SnapBakchod" in b["reason"]
              for b in g_summ["format_blocked"])
          and any("'ai visual'" in b["reason"]
                  and "RamTech Labs" in b["reason"]
                  for b in g_summ["format_blocked"]))
    # asal dynamic engine ka prompt teeno channel par atakna nahi chahiye
    asal_prompts = [dynamic_prompt_engine.local_generate(ch, topic)
                    for ch, topic in (("snap", "shayari intezaar"),
                                      ("ramtech", "cafe QR demo"),
                                      ("editing", "wedding before after"))]
    _, asal_summ = supabase_sync.merge_pack_into_state(
        {"noveltyLedger": [], "posts": []}, {"prompts": asal_prompts},
        now="2026-12-14T20:31:00Z")
    check("format guard: asal nightly prompt teeno channel pass",
          asal_summ["posts_added"] == 3
          and asal_summ["format_blocked_count"] == 0)
    check("format guard: manahi cartoon ko nahi bachati",
          "cartoon" in supabase_sync.format_violation(
              "snap", {"script": "painting BAN hai, "
                                 "cartoon style reel banao"}))
    check("format guard: RamTech stock B-roll allowed, Snap stock BAN",
          supabase_sync.format_violation(
              "ramtech", {"script": "stock B-roll + mockup"}) == ""
          and "stock" in supabase_sync.format_violation(
              "snap", {"script": "stock B-roll use karo"}))

    # ---- queued job uthana ----
    queued = supabase_sync.find_queued_jobs(merged)
    check("queued job mile (p1+g1+g2+g3, done wala nahi)",
          sorted(q["item"]["id"] for q in queued) == ["g1", "g2", "g3", "p1"])

    # ---- blocked wajah (key/kind nahi = jhootha done nahi) ----
    with tempfile.TemporaryDirectory() as td:
        env_no_key = dict(ENV, GENERATION_JOBS_LIMIT="10")  # HF/CF/Zhipu nahi, ACE band
        jobs = generation_jobs.run_queued_jobs(
            merged, td, env=env_no_key,
            runners={"reel": lambda item, out, env: {
                "generation_status": "blocked",
                "generation_error": "quality gate: photo draft route",
                "media_url": "", "artifact": "p1.mp4"}})
        by_id = {j["id"]: j for j in jobs}
        check("missing Kaggle credentials blocked with exact reason",
              by_id["g1"]["generation_status"] == "blocked"
              and "KAGGLE_USERNAME/KAGGLE_KEY" in by_id["g1"]["error"]
              and "HF Spaces backup not configured" in by_id["g1"]["error"])  # 17 Dec: HF backup credential-gated, bina token saaf wajah
        check("image blocked: photo key wajah, painting route nahi",
              by_id["g2"]["generation_status"] == "blocked"
              and "painting" in by_id["g2"]["error"])
        check("ajnabee kind blocked",
              by_id["g3"]["generation_status"] == "blocked"
              and "kind" in by_id["g3"]["error"])
        check("reel quality blocked wajah state mein",
              by_id["p1"]["generation_status"] == "blocked")
        p1 = [p for p in merged["posts"] if p["id"] == "p1"][0]
        check("post par status+analysisNote line",
              p1["generation_status"] == "blocked"
              and "Generation (nightly): blocked" in p1["analysisNote"]
              and "purana note" in p1["analysisNote"])

        # done raasta: nakli runner asal file banata hai + uploader URL
        def fake_reel(item, out, env):
            os.makedirs(out, exist_ok=True)
            path = os.path.join(out, "reel.mp4")
            bg = _textured_bg(os.path.join(out, "bg.png"),
                              str(item.get("id")))
            import subprocess as _sp
            _sp.run(["ffmpeg", "-y", "-v", "error", "-loop", "1",
                     "-framerate", "30", "-i", bg,
                     "-f", "lavfi",
                     "-i", "sine=frequency=440:duration=3.2",
                     "-t", "3.2",
                     "-c:v", "libx264", "-pix_fmt", "yuv420p",
                     "-c:a", "aac", "-shortest", path], check=True)
            return generation_jobs._done(path, "reel.mp4")

        state2 = {"noveltyLedger": [], "posts": [{"id": "p9", "channel": "snap",
                             "title": "Done wali", "status": "IDEA",
                             "generation_status": "queued",
                             "generation_kind": "reel"}],
                  "updatedAt": "2026-12-14T10:00:00Z"}
        jobs2 = generation_jobs.run_queued_jobs(
            state2, td, env=dict(ENV), runners={"reel": fake_reel},
            uploader=_verified_uploader)
        check("done job media_url ke saath",
              jobs2[0]["generation_status"] == "done"
              and jobs2[0]["media_url"].endswith("reel.mp4"))
        check("state mein done+media_url",
              state2["posts"][0]["generation_status"] == "done"
              and state2["posts"][0].get("remote_verified") is True
              and state2["posts"][0]["media_url"].endswith("reel.mp4"))

        # uploader fail = done par URL khaali, wajah saaf
        state3 = {"noveltyLedger": [], "posts": [{"id": "p10", "channel": "snap",
                             "title": "Artifact wali", "status": "IDEA",
                             "generation_status": "queued",
                             "generation_kind": "reel"}]}
        jobs3 = generation_jobs.run_queued_jobs(
            state3, td, env=dict(ENV), runners={"reel": fake_reel},
            uploader=lambda path, obj: {"error": "bucket nahi hai"})
        check("upload fail par jhootha URL nahi",
              jobs3[0]["media_url"] == ""
              and "bucket nahi hai" in jobs3[0]["media_note"])

    # seema se zyada job queued hi rehte hain, wajah ke saath
    # channel + noveltyLedger lazmi hain — khaali channel par snap
    # fallback band hai aur ledger bina novelty gate fail-closed hai,
    # job seema tak pahunchta hi nahi tha (test setup purana tha)
    state4 = {"noveltyLedger": [], "generationQueue": [
        {"id": f"q{i}", "generation_kind": "image", "channel": "snap",
         "generation_status": "queued", "title": f"alag topic {i}",
         "topic": f"alag topic {i}"} for i in range(3)]}
    with tempfile.TemporaryDirectory() as td:
        jobs4 = generation_jobs.run_queued_jobs(
            state4, td, env=dict(ENV, GENERATION_JOBS_LIMIT="1"))
    check("limit ke baad wale queued + wajah",
          [j["generation_status"] for j in jobs4]
          == ["blocked", "queued", "queued"]
          and "seema" in jobs4[1]["error"])

    # ---- dry-run posting: network bilkul nahi ----
    for k in ("POSTING_ENABLED", "POSTING_NOT_BEFORE"):
        os.environ[k] = ENV[k]

    def boom(*a, **k):
        raise AssertionError("dry-run mein network call hua!")

    old_request = posting._request
    posting._request = boom
    try:
        import datetime
        plans = generation_jobs.posting_plans(
            merged, today=datetime.date(2026, 12, 14))
    finally:
        posting._request = old_request
    # Faisla 15 Dec: quota block hata, par p3 mein platform/destinations
    # saaf nahi aur posting taala band hai — plan blocked, network zero.
    check("APPROVED editing post platform/taala par blocked (quota block nahi)",
          len(plans) == 1 and plans[0]["status"] == "blocked"
          and "PENDING_OWNER_DECISION" not in plans[0]["error"])

    # ---- Supabase client: nakli opener, secret print nahi ----
    calls = []

    def fake_opener(method, url, headers, body):
        calls.append((method, url, headers, body))
        if method == "GET":
            return 200, json.dumps([{"id": "rishabh", "data": STATE,
                                     "updated_at": "2026-12-14"}])
        if "app_state" in url:
            # CAS PATCH: asal PostgREST representation jawab
            payload = json.loads(body.decode())
            return 200, json.dumps(
                [{"id": payload["id"], "data": payload["data"],
                  "updated_at": payload["updated_at"]}])
        return 201, ""

    client = supabase_sync.SupabaseState(env=dict(ENV), opener=fake_opener)
    check("client ready (service role env se)", client.ready)
    fetched = client.fetch()
    check("state padha id=rishabh se",
          fetched["updatedAt"] == STATE["updatedAt"]
          and client.state_id == "rishabh")
    client.upsert(merged)
    _patch = next(c for c in calls if c[0] == "PATCH")
    upsert_body = json.loads(_patch[3])
    check("upsert payload sahi (id+data)",
          upsert_body["id"] == "rishabh"
          and upsert_body["data"]["nightlyPrompts"])
    check("CAS PATCH updated_at filter + representation (blind upsert nahi)",
          _patch[0] == "PATCH"
          and "updated_at=eq.2026-12-14" in _patch[1]
          and "return=representation" in _patch[2]["Prefer"])
    ledger = client.upsert_generation_job(
        {"id": "g1", "channel": "snap", "kind": "song",
         "generation_status": "blocked", "error": "HF nahi"})
    check("generation_jobs ledger likha",
          ledger["ok"] and "generation_jobs" in calls[-1][1])

    # purana secret naam bhi chale
    old_name = supabase_sync.SupabaseState(
        env={"SUPABASE_URL": "https://x.supabase.co",
             "SUPABASE_SERVICE_KEY": SECRET}, opener=fake_opener)
    check("SUPABASE_SERVICE_KEY purana naam bhi chalta hai", old_name.ready)

    # secret na ho toh saaf skip, opener ko haath nahi
    calls.clear()
    no_secret = supabase_sync.SupabaseState(env={}, opener=fake_opener)
    with tempfile.TemporaryDirectory() as td:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            summ = nightly_run.run(
                env={}, pack=PACK, client=no_secret,
                pack_path=os.path.join(td, "pack.json"),
                summary_path=os.path.join(td, "summary.json"))
        check("secret nahi = skip + wajah, network nahi",
              summ["supabase"]["skipped"] is True
              and "SUPABASE_SERVICE_ROLE_KEY" in summ["supabase"]["wajah"]
              and not calls
              and os.path.isfile(os.path.join(td, "pack.json")))

    # poora chakkar nakli client se; summary/print mein secret nahi
    calls.clear()
    client2 = supabase_sync.SupabaseState(env=dict(ENV), opener=fake_opener)
    with tempfile.TemporaryDirectory() as td:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            summ = nightly_run.run(
                env=dict(ENV, GENERATION_JOBS_LIMIT="10"), pack=PACK, client=client2,
                runners={"reel": lambda item, out_dir, env: {
                    "generation_status": "blocked",
                    "generation_error": "test wajah", "media_url": ""}},
                out_dir=os.path.join(td, "gen"),
                pack_path=os.path.join(td, "pack.json"),
                summary_path=os.path.join(td, "summary.json"))
        printed = out.getvalue() + json.dumps(summ)
        check("poora chakkar: sync ho gaya",
              summ["supabase"]["synced"] is True)
        # Batch26 quota gate: image job free key bina
        # WAITING_FOR_FREE_QUOTA mein rukta hai, run nahi hota —
        # baaki 3 chale, kul hisaab 4 ka 4.
        # guarantee2-C: gaana keyless = WAITING_FOR_FREE_GPU,
        # photo keyless reel = WAITING_FOR_FREE_QUOTA — dono
        # intezaar hain, attempt nahi jalta, kul hisaab 4 ka 4.
        _waiting = [d for d in summ.get("provider_quota_gate", [])
                    if d.get("status") in (
                        "WAITING_FOR_FREE_QUOTA",
                        "WAITING_FOR_FREE_GPU")]
        check("chakkar mein queued job chale",
              len(summ["generation_jobs"]) == 1
              and len(_waiting) == 3
              and len(summ["generation_jobs"]) + len(_waiting) == 4)
        check("secret kahin print nahi hua", SECRET not in printed)
        check("redact secret hata deta hai",
              SECRET not in supabase_sync.redact(f"err {SECRET} x", ENV))

    # ---- workflow/schema static jaanch ----
    root = os.path.join(os.path.dirname(__file__), "..", "..")
    nightly_yml = open(os.path.join(
        root, ".github/workflows/nightly.yml"), encoding="utf-8").read()
    check("nightly mein dono taale band",
          'POSTING_ENABLED: "false"' in nightly_yml
          and 'POSTING_NOT_BEFORE: "2026-12-17"' in nightly_yml)
    check("nightly supabase secret env se (value code mein nahi)",
          "secrets.SUPABASE_SERVICE_ROLE_KEY" in nightly_yml
          and "secrets.SUPABASE_URL" in nightly_yml
          and "nightly_run.py" in nightly_yml)
    schema = open(os.path.join(root, "schema.sql"), encoding="utf-8").read()
    check("schema: generation_jobs + RLS owner-only + idempotent",
          "create table if not exists public.generation_jobs" in schema
          and schema.count("enable row level security") >= 2
          and "drop policy if exists" in schema
          and "media-temp" in schema)
    check("schema RLS: C40 owner-only, legacy select bhi nahi, jobs owner-only",
          "or id = 'rishabh'" not in schema
          and "C40 legacy migration guard" in schema
          and schema.count("id = auth.uid()::text") >= 4
          and "add column if not exists owner_id" in schema
          and schema.count("owner_id = auth.uid()") >= 4
          and "auth.uid() is not null" not in schema
          and "CHALANA RISHABH KA" in schema
          and "signup BAND karo" in schema)  # C40 kadam sach
    check("nightly mein SUPABASE_STATE_ROW_ID optional secret raasta",
          "secrets.SUPABASE_STATE_ROW_ID" in nightly_yml)

    print(f"\n{PASS} pass, {FAIL} fail")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
