"""Frontend-backend milan jaanch (14 Dec 2026).

Gap band hue ya nahi, nakli opener/runner se, network bilkul nahi:
 1. Backend row: SUPABASE_STATE_ROW_ID env > data wali user-id (uuid)
    row (sabse nayi) > legacy 'rishabh' fallback. Galat/ajnabi row
    par kabhi nahi likha jata, upsert bina fetch ke bhi nahi.
 2. Generation job canonical naam generation_jobs (app ka
    db.generation_jobs wahi); purana generationQueue usi mein milta
    hai; post + uska job ek hi baar chalta hai aur nateeja dono
    jagah wapas likha jata hai.
 3. nightlyAnalytics merge se state mein jata hai (app migrate use
    preserve karke Analysis mein dikhata hai — frontend test dekho).
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import generation_jobs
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


ENV = {"SUPABASE_URL": "https://example.supabase.co",
       "SUPABASE_SERVICE_ROLE_KEY": "sb_secret_TEST_do_not_print"}
USER_ROW = "11111111-2222-3333-4444-555555555555"
NEWER_ROW = "22222222-2222-3333-4444-555555555555"
STATE = {"noveltyLedger": [], "posts": [{"id": "p1", "channel": "snap", "title": "Meri reel"}],
         "updatedAt": "2026-12-14T10:00:00Z"}


def rows_opener(rows):
    seen = []

    def opener(method, url, headers, body):
        seen.append((method, url, body))
        if method == "GET":
            # asal PostgREST: id=eq filter + select columns maane
            import urllib.parse as _up
            q = dict(_up.parse_qsl(_up.urlsplit(url).query))
            out = rows
            if q.get("id", "").startswith("eq."):
                out = [r for r in rows if r.get("id") == q["id"][3:]]
            if q.get("select") == "id,updated_at":
                out = [{"id": r["id"], "updated_at": r["updated_at"]}
                       for r in out]
            return 200, json.dumps(out)
        # CAS PATCH / insert POST: asal PostgREST representation jawab
        payload = json.loads(body.decode())
        return (200 if method == "PATCH" else 201), json.dumps(
            [{"id": payload["id"], "data": payload["data"],
              "updated_at": payload["updated_at"]}])

    return opener, seen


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
    return {"url": "https://x.test/reel.mp4",
            "remote_verified": True,
            "remote_size": os.path.getsize(path)}


def main():
    # ---- 1. row chunav ----
    # user row data wali + legacy nayi: user row hi, legacy nahi chhui
    op, seen = rows_opener([
        {"id": "rishabh", "data": {"noveltyLedger": [], "posts": [{"id": "purana"}]},
         "updated_at": "2026-12-14T23:00:00Z"},
        {"id": USER_ROW, "data": STATE,
         "updated_at": "2026-12-14T10:00:00Z"}])
    c = supabase_sync.SupabaseState(env=dict(ENV), opener=op)
    fetched = c.fetch()
    c.upsert({"noveltyLedger": [], "posts": [], "generation_jobs": [{"id": "j1"}]})
    check("data wali user-id row chuni, legacy nayi hone par bhi nahi",
          fetched["updatedAt"] == STATE["updatedAt"]
          and c.state_id == USER_ROW and c.row_source == "user-id")
    check("likha usi user-id row par, generation_jobs saath gaya",
          json.loads(seen[-1][2])["id"] == USER_ROW
          and json.loads(seen[-1][2])["data"]["generation_jobs"])

    # env pakki row: list nahi marega
    op, seen = rows_opener([{"id": "pakki-row", "data": STATE,
                             "updated_at": "2026-12-14"}])
    c = supabase_sync.SupabaseState(
        env=dict(ENV, SUPABASE_STATE_ROW_ID="pakki-row"), opener=op)
    c.fetch()
    c.upsert({"noveltyLedger": [], "posts": []})
    check("SUPABASE_STATE_ROW_ID env wali row hi padhi/likhi",
          "id=eq.pakki-row" in seen[0][1]
          and json.loads(seen[1][2])["id"] == "pakki-row"
          and c.row_source == "env")

    # sirf legacy / khaali user row + legacy data / koi row nahi
    op, _ = rows_opener([{"id": "rishabh", "data": STATE,
                          "updated_at": "2026-12-14"}])
    c = supabase_sync.SupabaseState(env=dict(ENV), opener=op)
    check("sirf legacy ho toh wahi (migration se pehle)",
          c.fetch()["updatedAt"] == STATE["updatedAt"]
          and c.state_id == "rishabh" and c.row_source == "legacy")
    op, _ = rows_opener([
        {"id": USER_ROW, "data": {},
         "updated_at": "2026-12-14T23:00:00Z"},
        {"id": "rishabh", "data": STATE,
         "updated_at": "2026-12-14T10:00:00Z"}])
    c = supabase_sync.SupabaseState(env=dict(ENV), opener=op)
    c.fetch()
    check("khaali user row par nightly nahi, legacy data surakshit",
          c.state_id == "rishabh")
    op, _ = rows_opener([])
    c = supabase_sync.SupabaseState(env=dict(ENV), opener=op)
    check("koi row nahi toh legacy fallback se shuruaat",
          c.fetch() == {} and c.state_id == "rishabh"
          and c.row_source == "legacy-fallback-new")

    # do data wali user row: sabse nayi; ajnabi row kabhi nahi
    op, _ = rows_opener([
        {"id": "ajnabi-row", "data": {"noveltyLedger": [], "posts": [1]},
         "updated_at": "2026-12-15T00:00:00Z"},
        {"id": USER_ROW, "data": {"noveltyLedger": [], "posts": [], "updatedAt": "purani"},
         "updated_at": "2026-12-13T00:00:00Z"},
        {"id": NEWER_ROW, "data": {"noveltyLedger": [], "posts": [], "updatedAt": "nayi"},
         "updated_at": "2026-12-14T00:00:00Z"}])
    c = supabase_sync.SupabaseState(env=dict(ENV), opener=op)
    check("data wali user rows mein sabse nayi, ajnabi nahi chuni",
          c.fetch()["updatedAt"] == "nayi" and c.state_id == NEWER_ROW)

    # upsert bina fetch ke bhi pehle row dhoondhe, galat row par nahi
    op, seen = rows_opener([
        {"id": USER_ROW, "data": STATE,
         "updated_at": "2026-12-14T10:00:00Z"},
        {"id": "rishabh", "data": {"noveltyLedger": [], "posts": []},
         "updated_at": "2026-12-14T23:00:00Z"}])
    c = supabase_sync.SupabaseState(env=dict(ENV), opener=op)
    c.upsert({"noveltyLedger": [], "posts": []})
    # Egress jad-fix (1 Jan): resolve pehle id+updated_at list, phir
    # chuni row ka data maangta hai — likhai wali PATCH/POST aakhri
    # call hai, usi par row pakki karo.
    _writes = [x for x in seen if x[0] in ("PATCH", "POST")]
    check("upsert bina fetch ke legacy (galat) row par nahi gaya",
          seen[0][0] == "GET" and bool(_writes)
          and json.loads(_writes[-1][2])["id"] == USER_ROW)

    # ---- 2. generation_jobs canonical naam ----
    merged, _ = supabase_sync.merge_pack_into_state(
        {"noveltyLedger": [], "posts": [], "generationQueue": [
            {"id": "g1", "channel": "snap", "generation_kind": "image",
             "status": "queued", "title": "hostel photo"}],
         "generation_jobs": [
            {"id": "g1", "channel": "snap", "generation_status": "done"}]},
        {"prompts": [], "analytics": {"range": ["2026-11-30", "2026-12-14"]}},
        now="2026-12-14T20:31:00Z")
    check("generationQueue generation_jobs mein mila, id dedupe",
          "generationQueue" not in merged
          and [j["id"] for j in merged["generation_jobs"]] == ["g1"]
          and merged["generation_jobs"][0]["generation_status"] == "done")
    check("nightlyAnalytics merge se state mein gaya",
          merged["nightlyAnalytics"]["range"][1] == "2026-12-14")

    linked = {"noveltyLedger": [], "posts": [{"id": "p7", "channel": "snap",
                         "title": "Judi reel", "status": "SCRIPT",
                         "script": "pehli\ndusri",
                         "generation_status": "queued",
                         "analysisNote": ""}],
              "generation_jobs": [{"id": "j7", "post_id": "p7",
                                   "channel": "snap",
                                   "title": "Judi reel",
                                   "status": "queued",
                                   "generation_status": "queued"}]}
    q = supabase_sync.find_queued_jobs(linked)
    check("post+job dono queued = ek hi kaam, script post se bhara",
          len(q) == 1 and q[0]["container"] == "generation_jobs"
          and q[0]["item"]["script"] == "pehli\ndusri")

    def fake_reel(item, out, env):
        os.makedirs(out, exist_ok=True)
        path = os.path.join(out, "reel.mp4")
        bg = _textured_bg(os.path.join(out, "bg.png"),
                          str(item.get("id")))
        import subprocess as _sp
        _sp.run(["ffmpeg", "-y", "-v", "error", "-loop", "1",
                 "-framerate", "30", "-i", bg,
                 "-f", "lavfi", "-i", "sine=frequency=440:duration=3.2",
                 "-t", "3.2",
                 "-c:v", "libx264", "-pix_fmt", "yuv420p",
                 "-c:a", "aac", "-shortest", path], check=True)
        return generation_jobs._done(path, "reel.mp4")

    with tempfile.TemporaryDirectory() as td:
        jobs = generation_jobs.run_queued_jobs(
            linked, td, env=dict(ENV), runners={"reel": fake_reel},
            uploader=_verified_uploader)
    check("linked job ek baar chala, done",
          len(jobs) == 1 and jobs[0]["generation_status"] == "done")
    check("nateeja job + post dono par, queued kahin nahi bacha",
          linked["generation_jobs"][0]["generation_status"] == "done"
          and linked["generation_jobs"][0]["status"] == "done"
          and linked["generation_jobs"][0]["media_url"].endswith("reel.mp4")
          and linked["generation_jobs"][0].get("remote_verified") is True
          and linked["posts"][0]["generation_status"] == "done"
          and linked["posts"][0].get("remote_verified") is True
          and linked["posts"][0]["media_url"].endswith("reel.mp4")
          and "Generation (nightly): done"
          in linked["posts"][0]["analysisNote"])
    check("dobara uthane par wahi kaam phir nahi chalega",
          supabase_sync.find_queued_jobs(linked) == [])

    # blocked nateeja bhi dono jagah wajah ke saath
    linked2 = {"noveltyLedger": [], "posts": [{"id": "p8", "channel": "snap", "title": "Ruki",
                          "generation_status": "queued",
                          "analysisNote": ""}],
               "generation_jobs": [{"id": "j8", "post_id": "p8",
                                    "channel": "snap", "title": "Ruki",
                                    "status": "queued",
                                    "generation_status": "queued"}]}
    supabase_sync.apply_job_result(
        linked2, "j8", {"generation_status": "blocked",
                        "generation_error": "photo key nahi hai"})
    check("blocked wajah job + post dono par",
          linked2["generation_jobs"][0]["generation_error"]
          == "photo key nahi hai"
          and linked2["posts"][0]["generation_status"] == "blocked"
          and linked2["posts"][0]["generation_error"]
          == "photo key nahi hai")

    print(f"\n{PASS} pass, {FAIL} fail")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
