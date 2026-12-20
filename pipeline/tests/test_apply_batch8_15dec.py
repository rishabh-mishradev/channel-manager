"""Apply batch 8 — Phase 3 splice jaanch (offline).
Chalao: python3 pipeline/tests/test_apply_batch8_15dec.py"""
import os
import sys
import tempfile
import threading

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import channel_manifest as cm
import generation_jobs
import novelty_integration as ni
import novelty_registry as nr
import ramtech_p0 as rp
import supabase_sync

PASS = 0
NOW = "2026-12-15T12:00:00+00:00"


def check(name, fn):
    global PASS
    fn()
    PASS += 1
    print("PASS", name)


def fresh():
    return {"noveltyLedger": [], "noveltyEvents": [],
            "noveltyReservations": []}


def t_61_last60():
    st = fresh()
    for i in range(61):
        r = nr.record(st, "snap", job_id=f"j{i}",
                      script=f"bilkul alag kahani number {i} shabdon ke saath")
        assert r["ok"], r
    assert len(st["noveltyEvents"]) == 61  # history trim nahi
    # sabse purana window se bahar, naya repeat band
    assert nr.gate(st, "snap",
                   script="bilkul alag kahani number 0 shabdon ke saath")["ok"]
    assert not nr.gate(
        st, "snap",
        script="bilkul alag kahani number 60 shabdon ke saath")["ok"]
    # channel alag
    assert nr.gate(st, "editing",
                   script="bilkul alag kahani number 60 shabdon ke saath")["ok"]


def t_camelcase_and_bag():
    st = fresh()
    item = {"script": "mohabbat ka kya kasur tha jalim galtiya humse hui",
            "hook_line": "mohabbat ka kya kasur", "title": "Shayari"}
    res = ni.reserve_before_generation(st, item, "snap", "job1", NOW)
    assert res["ok"], res
    bag = res["candidate"]
    assert bag["_fp"]["script_fingerprint"]["shingle_hashes"]
    assert bag["_fp"]["script_fingerprint"]["minhash"]
    rec = ni.commit_after_generation(
        st, res["reservation_id"], res["lease_version"],
        "sha256-" + "a" * 64, NOW, "snap", "job1", bag,
        candidate_kwargs={"script": item["script"],
                          "hook": item["hook_line"]})
    assert rec["ok"], rec
    assert "novelty_events" not in st
    assert st["noveltyEvents"]
    entry = st["noveltyLedger"][-1]
    assert entry["_fp"]["script_fingerprint"]["shingle_hashes"]
    # raw script kahin stored nahi
    assert "mohabbat" not in str(st["noveltyLedger"])
    assert "mohabbat" not in str(st["noveltyEvents"])
    # near-duplicate (ek shabd badla) reserve par band
    item2 = dict(item, script="mohabbat ka kya kasur tha jalim galtiya tumse hui")
    res2 = ni.reserve_before_generation(st, item2, "snap", "job2", NOW)
    assert not res2["ok"], res2


def t_reservation_conflict_release():
    st = fresh()
    item = {"script": "hostel ki raat aur maggi ki kahani doston ke saath",
            "hook_line": "hostel ki raat", "title": "Comedy"}
    r1 = ni.reserve_before_generation(st, item, "snap", "a1", NOW)
    assert r1["ok"], r1
    # same job retry idempotent
    r1b = ni.reserve_before_generation(st, item, "snap", "a1", NOW)
    assert r1b["ok"] and r1b.get("already"), r1b
    # dusra job same candidate: adopted vyavhaar (16 Dec) — wahi
    # creative reservation saunp kar chalega, duplicate nahi banega.
    # Alag script (hissa milta) ab bhi band hai.
    # turant dusra job band (concurrency), 30 min purani atki
    # reservation adopted
    r2 = ni.reserve_before_generation(st, item, "snap", "a2", NOW)
    assert not r2["ok"], r2
    import datetime as _dt
    _later = (_dt.datetime.fromisoformat(NOW.replace("Z", "+00:00"))
              + _dt.timedelta(minutes=30)).isoformat()
    r2 = ni.reserve_before_generation(st, item, "snap", "a2", _later)
    assert not r2["ok"], r2  # alag job same script block (adoption band)
    r2b = ni.reserve_before_generation(
        st, dict(item, script="hostel ki raat aur maggi ki kahani "
                              "doston ke saath bilkul alag ant"),
        "snap", "a2b", _later)
    assert not r2b["ok"], r2b
    # release ke baad dusra job chal sakta hai (ledger mein record nahi)
    rel = ni.release_on_failure(st, r1["reservation_id"], "failed", NOW)
    assert rel["ok"], rel
    r3 = ni.reserve_before_generation(st, item, "snap", "a3", NOW)
    assert r3["ok"], r3


def t_concurrency_one_winner():
    st = fresh()
    item = {"script": "exam ki raat syllabus adhura neend gayab tension full",
            "hook_line": "exam ki raat", "title": "Comedy"}
    results = []

    def worker(n):
        results.append(ni.reserve_before_generation(
            st, item, "snap", f"c{n}", NOW)["ok"])

    threads = [threading.Thread(target=worker, args=(i,))
               for i in range(20)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    assert results.count(True) == 1, results


def t_ramtech_legacy_per_field():
    st = fresh()
    # purana persisted record: legacy sig per-field
    st["noveltyLedger"].append({
        "channel": "ramtech", "job_id": "old1",
        "topic_sig": rp._sig_legacy("Cafe QR ordering"),
        "hook_sig": rp._sig_legacy("Cafe ki line khatm"),
        "demo_sig": rp._sig_legacy("real"),
        "cta_sig": rp._sig_legacy("Comment DEMO")})
    assert not rp.ledger_check(st, topic="Cafe QR ordering")["ok"]
    assert not rp.ledger_check(st, hook="Cafe ki line khatm")["ok"]
    assert not rp.ledger_check(st, cta="Comment DEMO")["ok"]
    assert rp.ledger_check(st, topic="Clinic billing system")["ok"]
    # naya record per-field sig stored, repeat band, duplicate job band
    r = rp.ledger_record(st, topic="Clinic billing system",
                         hook="Parchi se system", demo="clinic screen record",
                         cta="Comment BILLING", job_id="n1")
    assert r["ok"], r
    entry = st["noveltyLedger"][-1]
    assert entry["topic_sig"] == rp._sig("Clinic billing system")
    assert entry["cta_sig"] == rp._sig("Comment BILLING")
    assert not rp.ledger_check(st, topic="Clinic billing system")["ok"]
    n = len(st["noveltyLedger"])
    rp.ledger_record(st, topic="Clinic billing system", job_id="n1")
    assert len(st["noveltyLedger"]) == n
    # ramtechLedger purana merge barkarar
    st2 = {"noveltyLedger": [], "noveltyEvents": [],
            "noveltyReservations": [],
            "ramtechLedger": [{"job_id": "x",
                               "topic_sig": rp._sig("Gym demo")}]}
    assert not rp.ledger_check(st2, topic="Gym demo")["ok"]
    assert "ramtechLedger" not in st2


def t_manifest_fail_closed():
    st = fresh()
    assert cm.novelty_gate(st, "snap", script="naya vishay yahan")["ok"]
    assert cm.novelty_record(st, "snap", job_id="1",
                             script="naya vishay yahan")["ok"]
    assert not cm.novelty_gate(st, "snap",
                               script="naya vishay yahan")["ok"]
    assert not cm.novelty_gate({}, "snap", script="x")["ok"]
    assert not cm.novelty_gate({"noveltyLedger": [42]}, "snap",
                               script="x")["ok"]
    # rich forward: topic se ramtech primary
    assert cm.novelty_gate(fresh(), "ramtech",
                           topic="Cafe QR demo")["ok"]


def t_supabase_merge_novelty():
    base = fresh()
    local = fresh()
    local["noveltyEvents"].append({"event_id": "e-local",
                                   "event_type": "NOVELTY_RESERVED",
                                   "channel": "snap"})
    local["noveltyLedger"].append({"channel": "snap", "job_id": "l1",
                                   "script_sig": "a" * 16})
    fresh_st = fresh()
    fresh_st["noveltyEvents"].append({"event_id": "e-fresh",
                                      "event_type": "NOVELTY_RESERVED",
                                      "channel": "snap"})
    fresh_st["postingFinalOk"] = True
    notes = []
    merged = supabase_sync._rebase_state(base, local, fresh_st, notes)
    ids = {e["event_id"] for e in merged["noveltyEvents"]}
    assert ids == {"e-local", "e-fresh"}, merged
    assert merged["noveltyLedger"], merged
    assert merged["postingFinalOk"] is True
    # malformed novelty = conflict, fresh chup-chaap nahi jeet-ta
    bad = fresh()
    bad["noveltyEvents"] = "kharab"
    try:
        supabase_sync._rebase_state(base, bad, fresh_st, [])
        raise AssertionError("malformed merge pass ho gaya")
    except supabase_sync.SupabaseConflictError:
        pass


def _textured_bg(path, seed):
    # Batch19: solid-color fixture media_novelty gate par sahi
    # WAITING_FOR_MEDIA_REVIEW deta tha — gate dheela nahi, fixture
    # asal photo jaisi textured (seed se har job ki alag).
    import random
    from PIL import Image, ImageDraw
    rnd = random.Random(seed)
    img = Image.new("RGB", (1080, 1920), (24, 32, 54))
    d = ImageDraw.Draw(img)
    for _ in range(900):
        x, y = rnd.randint(0, 1080), rnd.randint(0, 1920)
        r = rnd.randint(10, 110)
        d.ellipse([x - r, y - r, x + r, y + r],
                  fill=(rnd.randint(35, 225), rnd.randint(30, 200),
                        rnd.randint(40, 230)))
    img.save(path)
    return path


def _done_runner(item, out_dir, env):
    # WP10 common gate: nakli bytes done nahi — asal chhota MP4
    import subprocess
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "out.mp4")
    bg = _textured_bg(os.path.join(out_dir, "bg.png"),
                      str(item.get("id")) + str(item.get("script")))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-loop", "1",
                        "-framerate", "30", "-i", bg,
                        "-f", "lavfi", "-i",
                        "sine=frequency=440:duration=3.2",
                        "-t", "3.2",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-shortest", path], check=True)
    return generation_jobs._done(path, "out.mp4", {"route": "test"})


def _uploader(path, object_path):
    # Asal Supabase upload remote read-back verify karke deta hai;
    # bina uske READY proof gate sahi rokta hai.
    return {"url": "https://x.test/" + object_path,
            "remote_verified": True,
            "remote_size": os.path.getsize(path)}


def _job_state(script="line ek line do bilkul nayi kahani yahan"):
    return {"noveltyLedger": [], "noveltyEvents": [],
            "noveltyReservations": [],
            "posts": [{"id": "p1", "channel": "snap", "title": "T",
                       "script": script, "status": "MAKING",
                       "generation_status": "queued"}],
            "generation_jobs": [{"id": "j1", "post_id": "p1",
                                 "channel": "snap", "title": "T",
                                 "script": script,
                                 "generation_kind": "reel",
                                 "generation_status": "queued"}]}


def t_generation_commit_and_repeat():
    state = _job_state()
    with tempfile.TemporaryDirectory() as d:
        jobs = generation_jobs.run_queued_jobs(
            state, d, env={}, runners={"reel": _done_runner},
            uploader=_uploader)
    assert jobs[0]["generation_status"] == "done", jobs
    assert state["noveltyLedger"], state
    assert state["noveltyReservations"][0]["status"] == "GENERATED"
    # wahi script dobara queued = reserve par blocked, runner nahi
    state["generation_jobs"][0].update(id="j2",
                                      generation_status="queued")
    state["posts"][0]["generation_status"] = "queued"
    with tempfile.TemporaryDirectory() as d:
        jobs = generation_jobs.run_queued_jobs(
            state, d, env={}, runners={"reel": _done_runner},
            uploader=_uploader)
    # novelty takkar: hard-block nahi, queued resume (fresh content)
    assert jobs[0]["generation_status"] == "queued", jobs


def t_generation_fail_release():
    def fail_runner(item, out_dir, env):
        return {"generation_status": "blocked",
                "generation_error": "test fail"}
    state = _job_state("fail wala bilkul alag script yahan hai dost")
    with tempfile.TemporaryDirectory() as d:
        jobs = generation_jobs.run_queued_jobs(
            state, d, env={}, runners={"reel": fail_runner},
            uploader=_uploader)
    assert jobs[0]["generation_status"] == "blocked", jobs
    assert state["noveltyReservations"][0]["status"] == "RELEASED"
    assert not state["noveltyLedger"]


def t_app_seed_keys():
    root = os.path.join(os.path.dirname(__file__), "..", "..")
    for rel in ("app.js", os.path.join("deploy", "app.js")):
        text = open(os.path.join(root, rel), encoding="utf-8").read()
        assert "noveltyEvents:[]" in text, rel
        assert "noveltyReservations:[]" in text, rel
        assert "_objs(d.noveltyEvents)" in text, rel
        assert "_objs(d.noveltyReservations)" in text, rel


if __name__ == "__main__":
    check("61-entry last-60 + history", t_61_last60)
    check("camelCase + candidate_bag shingle", t_camelcase_and_bag)
    check("reservation conflict/release", t_reservation_conflict_release)
    check("concurrency one winner", t_concurrency_one_winner)
    check("ramtech legacy per-field", t_ramtech_legacy_per_field)
    check("manifest fail-closed", t_manifest_fail_closed)
    check("supabase novelty merge", t_supabase_merge_novelty)
    check("generation commit+repeat", t_generation_commit_and_repeat)
    check("generation fail release", t_generation_fail_release)
    check("app seed/migrate keys", t_app_seed_keys)
    print(f"batch8 {PASS}/{PASS} PASS")
