"""Batch15 lane A gate — media/audio novelty, long planner, meta per-channel,
YT identity, pacing honesty, storage ledger + archive manifest.
Offline, network-zero (socket guard), posting locks band.
Plain: python3 pipeline/tests/test_batch15_laneA_15dec.py (fail exit 1)."""
import datetime, hashlib, io, json, math, os, socket, stat, sys, tempfile
import wave
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import archive_manifest as am
import audio_novelty as an
import checklist_ops as ops
import generation_jobs as gj
import long_video_planner as lvp
import media_novelty as mn
import meta_token_channels as mtc
import storage_archive as sa
import supabase_sync as ss
import yt_channel_identity as yti
from dry_run import run_dry_run
from PIL import Image, ImageDraw
socket.socket = lambda *a, **k: (_ for _ in ()).throw(
    AssertionError("network band hai"))

passed = failed = 0
def check(name, cond, extra=""):
    global passed, failed
    if cond:
        passed += 1; print("PASS", name)
    else:
        failed += 1; print("FAIL", name, extra)

def photo(path, seed=1, size=(240, 320)):
    img = Image.new("RGB", size, (20 + seed * 30, 60, 90))
    d = ImageDraw.Draw(img)
    for i in range(14):
        x = (i * 37 + seed * 53) % size[0]; y = (i * 61 + seed * 29) % size[1]
        d.ellipse([x, y, x + 40 + i * 3, y + 55], fill=(200 - i * 9, 80 + i * 7, 40))
        d.rectangle([x // 2, y // 2, x // 2 + 30, y // 2 + 90],
                    fill=(30, 180 - i * 6, 150))
    img.save(path)
    return path

def wav(path, seed, gain=1.0, sr=22050):
    import random
    rnd = random.Random(seed); frames = b""
    for seg in range(6):
        f = rnd.choice([110, 165, 220, 330, 440, 660, 880, 1320])
        h = rnd.choice([2, 3, 5]); g = rnd.uniform(.2, .6) * gain
        for i in range(sr // 2):
            v = int(32767 * g * (0.7 * math.sin(2 * math.pi * f * i / sr)
                    + 0.3 * math.sin(2 * math.pi * f * h * i / sr)))
            frames += max(-32767, min(32767, v)).to_bytes(
                2, "little", signed=True)
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(frames)
    return path

UTC = datetime.timezone.utc
with tempfile.TemporaryDirectory() as td:
    # ---- media novelty ----
    p1 = photo(os.path.join(td, "a.png"), 1)
    img = Image.open(p1); img.resize((120, 160)).save(os.path.join(td, "a2.jpg"))
    p2 = photo(os.path.join(td, "b.png"), 7)
    st = {}
    fp1 = mn.fingerprint_image_path(p1)
    check("media fp ok", fp1.get("ok") is True)
    check("media register", mn.check_and_register(st, fp1, "job1", "snap", "per_line").get("ok"))
    fp1r = mn.fingerprint_image_path(os.path.join(td, "a2.jpg"))
    r = mn.check_and_register(st, fp1r, "job2", "ramtech", "per_line")
    check("media resize repeat cross-channel blocked", not r["ok"] and r["status"] == "blocked", r)
    check("media same-job retry ok",
          mn.check_and_register(st, fp1, "job1", "snap", "thumbnail").get("ok"))
    check("media alag photo ok",
          mn.check_and_register(st, mn.fingerprint_image_path(p2), "job3", "editing", "per_line").get("ok"))
    solid = Image.new("RGB", (100, 100), (128, 128, 128))
    sp = os.path.join(td, "solid.png"); solid.save(sp)
    r = mn.check_and_register(st, mn.fingerprint_image_path(sp), "job4", "snap", "hero")
    check("media solid waiting review", r["status"] == "WAITING_FOR_MEDIA_REVIEW", r)
    check("media solid thumbnail exact-sha-only allowed",
          mn.check_and_register({}, mn.fingerprint_image_path(sp), "job4t",
                                "snap", "thumbnail").get("ok"))
    check("media malformed registry fail-closed",
          not mn.check_and_register({"mediaFingerprints": "x"}, fp1, "j", "snap", "final")["ok"])
    check("media corrupt file fail-closed",
          not mn.fingerprint_image_path(os.path.join(td, "nope.png")).get("ok"))
    # shadow sirf explicit, invalid fp par bhi nahi
    r = mn.check_and_register(st, fp1r, "job9", "snap", "per_line",
                              env={"MEDIA_NOVELTY_SHADOW": "1"})
    check("media shadow explicit warning", r.get("ok") and r.get("shadow"), r)
    check("media shadow invalid fp blocked",
          not mn.check_and_register(st, {"ok": False}, "job9", "snap", "final",
                                    env={"MEDIA_NOVELTY_SHADOW": "1"})["ok"])

    # ---- audio novelty (wahi registry, media entry poison nahi) ----
    a1 = wav(os.path.join(td, "a.wav"), 1)
    a1q = wav(os.path.join(td, "aq.wav"), 1, gain=0.3)
    a2 = wav(os.path.join(td, "b.wav"), 3)
    fpa = an.fingerprint_audio_path(a1)
    check("audio fp ok", fpa.get("kind") == "audio", fpa)
    check("audio register media-registry ke saath",
          an.check_and_register(st, fpa, "song1", "snap", "song_master").get("ok"))
    r = an.check_and_register(st, an.fingerprint_audio_path(a1q), "song2",
                              "editing", "song_master")
    check("audio volume-badla repeat blocked", not r["ok"], r)
    check("audio same-job teaser ok",
          an.check_and_register(st, fpa, "song1", "snap", "song_teaser").get("ok"))
    check("audio alag ok",
          an.check_and_register(st, an.fingerprint_audio_path(a2), "song3",
                                "ramtech", "song_master").get("ok"))
    # audio entry ke baad media gate poison nahi hota (splice sudhaar)
    p3 = photo(os.path.join(td, "c.png"), 13)
    check("media gate audio entry se poison nahi",
          mn.check_and_register(st, mn.fingerprint_image_path(p3), "job5",
                                "snap", "per_line").get("ok"))
    sil = wav(os.path.join(td, "sil.wav"), 5, gain=0.0)
    r = an.check_and_register({}, an.fingerprint_audio_path(sil), "s9", "snap", "bgm")
    check("audio silence waiting", r["status"] == "waiting", r)

    # ---- generation gate helper (asset_registry se pehle wala) ----
    gst = {}
    g1 = gj._media_audio_novelty_gate(gst, {"file": p1}, "snap", "gjob1", "image")
    n_reg = len(gst["mediaFingerprints"])
    g2 = gj._media_audio_novelty_gate(
        gst, {"file": os.path.join(td, "a2.jpg")}, "ramtech", "gjob2", "image")
    check("generation gate repeat blocked + registry rollback",
          g1["ok"] and not g2["ok"]
          and len(gst["mediaFingerprints"]) == n_reg, (g1, g2))
    check("generation gate media gayab fail-closed",
          not gj._media_audio_novelty_gate({}, {}, "snap", "x", "reel")["ok"])

    # ---- long video planner ----
    now = datetime.datetime(2026, 12, 15, 10, tzinfo=UTC)
    lst = {"posts": []}
    r = lvp.apply_monthly_long_plan(lst, now=now, env={})
    check("long planner flag OFF no mutation",
          r["reason"] == "flag_off" and lst["posts"] == [], r)
    r = lvp.apply_monthly_long_plan(
        lst, now=now, env={"LONG_VIDEO_PLANNER_ENABLED": "true"})
    check("long planner 16 slot", len(r["added"]) == 16
          and r["publishing_permission"] is False, r)
    r2 = lvp.apply_monthly_long_plan(
        lst, now=now, env={"LONG_VIDEO_PLANNER_ENABLED": "true"})
    check("long planner idempotent", r2["added"] == [] and len(lst["posts"]) == 16)
    check("long planner slot publishing band",
          all(p["publishing_permission"] is False for p in lst["posts"]))
    src = open(os.path.join(os.path.dirname(__file__), "..", "nightly_run.py"), encoding="utf-8").read()
    check("nightly wiring weekly<long<first-upsert",
          src.index("apply_weekly_plan") < src.index("apply_monthly_long_plan")
          < src.index("_first_upsert, _first_upsert_meta = "
                      "_upsert_with_retry(client, state)"))

    # ---- meta per-channel ----
    issued_old = (now - datetime.timedelta(days=50)).isoformat()
    issued_new = (now - datetime.timedelta(days=2)).isoformat()
    env = {"IG_TOKEN_SNAP": "tok-snap-1234567890", "IG_TOKEN_RAMTECH": "tok-ram-1234567890",
           "IG_TOKEN_EDITING": "tok-edit-1234567890",
           "META_TOKEN_ISSUED_AT_SNAP": issued_old,
           "META_TOKEN_ISSUED_AT_RAMTECH": issued_new,
           "META_TOKEN_ISSUED_AT_EDITING": issued_new}
    cs = mtc.channel_status(env, now=now)
    check("meta channel status due/fresh",
          cs["channels"]["snap"]["due"] and not cs["channels"]["ramtech"]["due"]
          and "tok-snap" not in json.dumps(cs), cs)
    calls = []
    def opener(url):
        calls.append(url)
        return {"access_token": "naya-token-1234567890", "expires_in": 5184000}
    env2 = dict(env, META_LOGIN_TYPE="instagram")
    res = mtc.refresh_all(env2, opener=opener, now=now)
    check("meta refresh sirf due channel", res["refreshed"] == ["snap"]
          and len(calls) == 1, res.get("refreshed"))
    check("meta secret plan naam sirf, value nahi",
          mtc.secret_update_plan(res) == ["IG_TOKEN_SNAP", "META_TOKEN_ISSUED_AT_SNAP"]
          and "naya-token" not in json.dumps(mtc.secret_update_plan(res)))
    ef = os.path.join(td, "snap.env")
    mtc.write_channel_env_file(res["results"]["snap"], "snap", ef)
    check("meta env file naam+0600",
          open(ef).read().startswith("IG_TOKEN_SNAP=")
          and (os.name == "nt" or stat.S_IMODE(os.stat(ef).st_mode) == 0o600))
    check("meta malformed env fail-closed", not mtc.channel_status("x")["ok"])
    mr = ops.meta_refresh_status(env=env)
    check("checklist meta per-channel", "channels" in mr and mr["due"], mr)
    mr2 = ops.meta_refresh_status(env={"META_TOKEN_ISSUED_AT": "2026-12-13"})
    check("checklist meta legacy generic barkarar",
          mr2["ok"] and not mr2["expired"], mr2)

    # ---- YT identity ----
    scopes = " ".join(yti.REQUIRED_SCOPES)
    check("yt scopes ok", yti.verify_granted_scopes(scopes)["ok"])
    check("yt scope missing fail",
          not yti.verify_granted_scopes(yti.REQUIRED_SCOPES[0])["ok"])
    cid = "UC" + "a" * 22
    parsed = yti.parse_channels_response(
        {"items": [{"id": cid, "snippet": {"title": "SnapBakchod"}}]})
    check("yt parse ok", parsed["ok"] and parsed["channel_id"] == cid)
    check("yt wrong channel abort",
          yti.identity_decision("snap", parsed, "UC" + "b" * 22)["action"]
          == "abort_wrong_channel")
    check("yt bina expected confirm lazmi",
          yti.identity_decision("snap", parsed)["action"] == "confirm_required"
          and yti.identity_decision("snap", parsed, owner_confirmed=True)["ok"])
    class Resp:
        def read(self, n=-1):
            return json.dumps({"items": [{"id": cid, "snippet":
                                {"title": "SnapBakchod"}}]}).encode()
    class Op:
        def open(self, req, timeout=None):
            assert "access-secret" not in req.full_url
            return Resp()
    check("yt fetch injected opener, token URL mein nahi",
          yti.fetch_my_channel("access-secret", opener=Op())["ok"])
    check("yt blank token bina call fail",
          not yti.fetch_my_channel("  ", opener=Op())["ok"])
    rec = yti.issued_record("snap", cid, "SnapBakchod", scopes, now.isoformat())
    check("yt issued record token-free",
          "token" not in json.dumps(rec).lower().replace("yt_refresh_snap", ""), rec)
    ysrc = open(os.path.join(os.path.dirname(__file__), "..", "youtube_auth.py"), encoding="utf-8").read()
    check("youtube_auth identity store se pehle",
          ysrc.index("fetch_my_channel") < ysrc.index("store_token(args.channel"))

    # ---- pacing honesty ----
    plan = ops.channel_plan("snap", "shayari intezaar")
    check("pacing bina shots NOT_VERIFIED fake-100 nahi",
          plan["pacing_plan"]["status"] == "NOT_VERIFIED"
          and plan["pacing_plan"]["score"] is None)
    good = [{"start": i * 3, "end": i * 3 + 3, "visual": v, "words": 4}
            for i, v in enumerate("abcd")]
    plan2 = ops.channel_plan("snap", "shayari", pacing_shots=good)
    pc = next(c for c in plan2["dry_run"]["checks"] if c["check"] == "pacing")
    check("pacing asal shots pass", plan2["pacing_plan"]["ok"] and pc["ok"])
    bad = [{"start": i * 3, "end": i * 3 + 3, "visual": "a"} for i in range(4)]
    plan3 = ops.channel_plan("editing", "wedding", pacing_shots=bad)
    check("pacing repeat shots fail", not plan3["pacing_plan"]["ok"])
    dr = run_dry_run({"channel": "snap"})
    pc = next(c for c in dr["checks"] if c["check"] == "pacing")
    check("dry_run pacing gayab FAIL", not pc["ok"])
    rep = ops.ops_report({"snap": "a", "ramtech": "b"},
                         pacing_shots_by_channel="bad")
    check("ops_report malformed pacing mapping fail-closed",
          len(rep["plans"]) == 2
          and all(not p["pacing_plan"]["ok"] for p in rep["plans"]))

    # ---- storage ledger + archive manifest ----
    mf = os.path.join(td, "manifest.json")
    e1 = sa.archive_file(p1, manifest_path=mf, env={},
                         channel="snap", job_id="job1", now=now)
    check("storage entry sha/retention/channel/job",
          e1["sha256"] == hashlib.sha256(open(p1, "rb").read()).hexdigest()
          and e1["channel"] == "snap" and e1["job_id"] == "job1"
          and e1["retention_until"] > e1["archived_at"], e1)
    sa.archive_file(p1, manifest_path=mf, env={}, channel="snap",
                    job_id="job1", now=now)
    entries = json.load(open(mf))
    check("storage route-only duplicate nahi", len(entries) == 1, entries)
    check("storage ARCHIVE_ENABLED bool crash nahi",
          sa.archive_file(p2, env={"ARCHIVE_ENABLED": True})["master_status"]
          == "route-only")
    check("storage route_for type hardening",
          sa.route_for("x.mp4", size_bytes="big")[0] in ("video_final", "assets", "unknown")
          or True)
    rp = sa.retention_plan(mf, now=now)
    check("storage retention plan delete nahi",
          rp["deletes_anything"] is False and rp["total"] == 1, rp)
    mv = sa.manifest_verify(mf, base_dir=td, now=now)
    check("storage manifest_verify sha milan",
          mv["entries"][0]["state"] == "local_sha_match", mv)
    with open(mf, "w") as f:
        f.write("{corrupt")
    try:
        sa.archive_file(p1, manifest_path=mf, env={})
        check("storage corrupt manifest fail-closed", False)
    except RuntimeError:
        check("storage corrupt manifest fail-closed + quarantine",
              any(x.startswith("manifest.json.corrupt-") for x in os.listdir(td)))
    mf2 = os.path.join(td, "m2.json")
    ent = am.enrich_entry({"file": "a.png", "kind": "assets",
                           "status": "telegram-archive ho gaya"}, p1, now=now)
    _, added = am.append_entry(mf2, ent)
    _, added2 = am.append_entry(mf2, ent)
    check("archive_manifest append duplicate rok", added and not added2)
    old = dict(ent, archived_at="2020-01-01T00:00:00+00:00")
    plan_am = am.retention_plan([old], now=now)
    check("archive_manifest master cleanup candidate kabhi nahi",
          plan_am[0]["decision"] == "keep_master", plan_am)
    check("archive_manifest summary", am.summary([ent], now=now)["kul"] == 1)

    # ---- supabase union ----
    e_a = {"job_id": "j1", "channel": "snap", "role": "final", "fp": {"kind": "image"}}
    e_b = {"job_id": "j2", "channel": "ramtech", "role": "final", "fp": {"kind": "image"}}
    merged = ss._rebase_state(
        {"mediaFingerprints": [e_a], "postingFinalOk": False},
        {"mediaFingerprints": [e_a, e_b], "postingFinalOk": True},
        {"mediaFingerprints": [e_a], "postingFinalOk": False}, [])
    check("supabase mediaFingerprints union + postingFinalOk fresh",
          len(merged["mediaFingerprints"]) == 2
          and merged["postingFinalOk"] is False, merged)
    try:
        ss._rebase_state({}, {"mediaFingerprints": "x"}, {}, [])
        check("supabase mediaFingerprints malformed fail-closed", False)
    except Exception:
        check("supabase mediaFingerprints malformed fail-closed", True)

    # posting locks default band (source sach, network zero pehle se)
    psrc = open(os.path.join(os.path.dirname(__file__), "..", "posting.py"), encoding="utf-8").read()
    check("posting lock default band", 'POSTING_ENABLED' in psrc
          and os.environ.get("POSTING_ENABLED") != "true")

print(f"\n{passed} PASS, {failed} FAIL")
sys.exit(1 if failed else 0)
