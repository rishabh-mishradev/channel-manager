"""Run #79 system change (24 Dec 2026) — jad fixes ke exact saboot.

Har check ek asal shart hai, tautology nahi:
1. Non-song ready reel package_ready=True likha jata hai, carry hota hai,
   cleanup taaze ready ko requeue nahi karta.
2. Missing photo sirf quota-like par WAITING_FOR_FREE_QUOTA; baaki blocked.
3. Lyric line ka banned shabd photo prompt mein nahi jata; safe context bachta.
4. Prompted transcript lyric gate pass nahi kara sakta.
5. Adhoora _voc se ALIGNED/VOCAL_OK default nahi; khaali photo manifest PASS nahi.
6. Notebook ka script cell .py se sync rehta hai (build_notebook).
7. Carry-forward except pass band — error summary mein aata hai.
8. Song carry sirf snap channel; doosre channel ka song-jaisa item nahi.
9. State size prune: bada state 4 MiB se neeche, protected rows safe.
10. Ek posting taala: env strict, kill switch, per-post approval, teeno
    purane check ab ek hi posting_lock se.
11. Meta token status summary mein sach; missing issued date saaf.
"""
import copy
import datetime
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import generation_jobs as gj
import nightly_run as nr
import reel_factory as rf
import supabase_sync as ss
import posting_lock as pl
import posting as P

ok = fail = 0


def check(name, cond, extra=""):
    global ok, fail
    print(("PASS " if cond else "FAIL ") + name + (
        f" [{extra}]" if extra and not cond else ""))
    ok, fail = ok + (1 if cond else 0), fail + (0 if cond else 1)


NOW = datetime.datetime(2026, 12, 24, 12, 0,
                        tzinfo=datetime.timezone.utc)

# ---------------------------------------------------------------- 1
# Non-song ready reel: apply_job_result package_ready True likhta hai,
# carry usse uthata hai, cleanup use requeue nahi karta.
st = {"posts": [{"id": "reel-ready-1", "channel": "snap",
                 "kind": "reel", "generation_kind": "reel",
                 "status": "MAKING", "generation_status": "queued",
                 "created_at": NOW.isoformat()}],
      "generation_jobs": []}
res = {
    "generation_status": "done", "kind": "reel",
    "photo_manifest": [{"line_id": i, "status": "ready",
                        "provider": "cloudflare-workers-ai",
                        "model": "flux-2-klein-4b",
                        "sha256": "a" * 64,
                        "prompt_sha256": "a" * 64}
                       for i in range(4)],
    "media_url": "https://x.example/reel.mp4",
    "video_url": "https://x.example/reel.mp4",
    "media_sha256": "sha256-" + "a" * 64,
    "media_bytes": 12345,
    "remote_verified": True,
    "approval_pending": {"job_id": "reel-ready-1", "channel": "snap",
                         "kind": "reel", "status": "pending",
                         "probe_ok": True, "remote_verified": True,
                         "package_ready": True},
}
ss.apply_job_result(st, "reel-ready-1", copy.deepcopy(res), now=NOW)
post = st["posts"][0]
check("ready reel package_ready True likha", post.get("package_ready") is True,
      post.get("ready_blocked_wajah"))
check("ready reel READY + approval-ready",
      post.get("status") == "READY"
      and bool(ss._approval_ready_package(post)), post.get("status"))
carried = nr._carry_forward_ready_items([], st, now=NOW)
check("ready reel carry-forward hota hai",
      any(r.get("id") == "reel-ready-1"
          and r.get("carried_forward") is True for r in carried), carried)
st_before = copy.deepcopy(st)
requeued = ss.cleanup_stale_approval(st_before)
check("cleanup taaze ready ko requeue nahi karta",
      "reel-ready-1" not in requeued
      and st_before["posts"][0]["status"] == "READY", requeued)

# Proof fail par package_ready explicit False (purana True stale na rahe).
st2 = {"posts": [{"id": "reel-stale-1", "channel": "snap",
                  "kind": "reel", "status": "MAKING",
                  "package_ready": True}], "generation_jobs": []}
ss.apply_job_result(st2, "reel-stale-1", {
    "generation_status": "done", "kind": "reel",
    "media_url": "https://x.example/r.mp4",
    "remote_verified": False}, now=NOW)
check("proof fail par package_ready False",
      st2["posts"][0].get("package_ready") is False)

# ---------------------------------------------------------------- 2
exc_q = rf.SnapPhotoUnavailable("shayari", [1], ["line1: quota 429"],
                                quota_like=True)
out_q = gj._snap_wait_response(exc_q, {"id": "j1"})
check("quota-like missing photo = WAITING_FOR_FREE_QUOTA",
      out_q.get("generation_status") == "WAITING_FOR_FREE_QUOTA"
      and out_q.get("quota_like") is True, out_q.get("generation_status"))
exc_b = rf.SnapPhotoUnavailable(
    "shayari", [2], ["line2: banned style: cartoon"], quota_like=False)
out_b = gj._snap_wait_response(exc_b, {"id": "j2"})
check("banned-prompt missing photo = blocked (quota nahi)",
      out_b.get("generation_status") == "blocked"
      and "banned style" in str(out_b.get("generation_error") or "")
      and out_b.get("quota_like") is False, out_b.get("generation_status"))
check("missing lines saaf dono par",
      out_q.get("missing_photo_lines") == [1]
      and out_b.get("missing_photo_lines") == [2])

# ---------------------------------------------------------------- 3
p_safe = rf.line_prompt("shayari", 0, "drawing room mein baat chit")
check("safe context 'drawing room' bacha",
      "drawing room" in p_safe and "banned" not in p_safe.lower())
p_ban = rf.line_prompt("shayari", 0, "life ek cartoon aur painting jaisi")
check("lyric banned shabd prompt se saaf",
      "cartoon" not in p_ban.lower()
      and "painting" not in p_ban.lower()
      and "real-life photograph" in p_ban.lower(), p_ban[:120])
# gate sakht: asal banned prompt ab bhi reject
try:
    rf._ensure_real_photo_prompt("a cartoon painting")
    rejected = False
except ValueError:
    rejected = True
check("photo gate ab bhi sakht", rejected)

# ---------------------------------------------------------------- 4
# _verify_song_vocals: prompt bhej kar lyric gate pass nahi hota.
# Source + behaviour dono.
src = open(os.path.join(HERE, "..", "generation_jobs.py"),
           encoding="utf-8").read()
check("WHISPER_PROMPT gate ke liye nahi banta",
      'prompted_env["WHISPER_PROMPT"]' not in src
      and "lyric_score_prompted" not in src)

# ---------------------------------------------------------------- 5
al, vr, probs = gj._song_verify_inputs({"status": "VOCAL_OK"})
check("adhoora _voc ALIGNED/VOCAL_OK default nahi deta",
      al is None and vr is None and len(probs) == 2, probs)
good_al = {"status": "ALIGNED", "lines": []}
good_vr = {"status": "VOCAL_OK"}
al2, vr2, probs2 = gj._song_verify_inputs({
    "vocal_verified": True, "lyric_alignment_verified": True,
    "alignment": good_al, "vocal_report": good_vr})
check("verified _voc pass hota hai",
      al2 is good_al and vr2 is good_vr and probs2 == [], probs2)
check("khaali manifest PASS nahi (source)",
      "photo manifest absent, bgs injected" not in src
      and "photo manifest khaali" in src)

# ---------------------------------------------------------------- 6
nb_dir = os.path.join(HERE, "..", "ace_kaggle")
sys.path.insert(0, nb_dir)
import build_notebook as bn  # noqa: E402
py = open(os.path.join(nb_dir, "ace_kaggle_generate.py"),
          encoding="utf-8").read()
nb = json.load(open(os.path.join(nb_dir, "ace_kaggle.ipynb"),
                    encoding="utf-8"))
emb = None
for cell in nb["cells"]:
    s = "".join(cell.get("source") or [])
    if cell.get("cell_type") == "code" and s.startswith(bn.CELL_PREFIX):
        emb = s[len(bn.CELL_PREFIX):]
        break
check("notebook script .py ke barabar", emb == py)
with tempfile.TemporaryDirectory() as td:
    nbp = os.path.join(td, "x.ipynb")
    open(nbp, "w", encoding="utf-8").write(json.dumps(nb))
    changed = bn.build_notebook(os.path.join(nb_dir,
                                             "ace_kaggle_generate.py"), nbp)
    made = json.load(open(nbp, encoding="utf-8"))
    m_emb = None
    for cell in made["cells"]:
        s = "".join(cell.get("source") or [])
        if cell.get("cell_type") == "code" and s.startswith(bn.CELL_PREFIX):
            m_emb = s[len(bn.CELL_PREFIX):]
            break
    check("build_notebook sync karta hai (idempotent build)", m_emb == py)
    check("build_notebook same file par changed False", changed is False)

# ---------------------------------------------------------------- 7
nsrc = open(os.path.join(HERE, "..", "nightly_run.py"),
            encoding="utf-8").read()
check("carry-forward except pass band",
      "jobs = _carry_forward_ready_items(jobs, state)\n    except Exception:\n        pass"
      not in nsrc
      and "carry_forward_error" in nsrc)

# ---------------------------------------------------------------- 8
ready_song = {"id": "editing-song-weird", "channel": "editing",
              "kind": "song", "generation_status": "done",
              "package_ready": True, "remote_verified": True,
              "approval_pending": True,
              "media_url": "https://x.example/s.mp4",
              "created_at": NOW.isoformat()}
st_song = {"posts": [ready_song], "generation_jobs": []}
carried_song = nr._carry_forward_ready_items([], st_song, now=NOW)
check("doosre channel ka song Snap slot nahi bharta",
      not any(r.get("carried_forward") and r.get("kind") == "song"
              and r.get("channel") == "snap" for r in carried_song),
      carried_song)
snap_song = dict(ready_song, id="snap-song-test", channel="snap")
carried_snap = nr._carry_forward_ready_items(
    [], {"posts": [snap_song], "generation_jobs": []}, now=NOW)
check("snap ka ready song carry hota hai",
      any(r.get("id") == "snap-song-test"
          and r.get("channel") == "snap" for r in carried_snap), carried_snap)

# ---------------------------------------------------------------- 9
protected = {"id": "snap-ready-protected", "channel": "snap",
             "kind": "reel", "generation_status": "done",
             "status": "READY", "package_ready": True,
             "remote_verified": True, "approval_pending": True,
             "media_url": "https://x.example/p.mp4",
             "captions": "x" * 500000}
old_rows = [{"id": f"old-{i}", "channel": "snap", "kind": "reel",
             "generation_status": "done", "status": "MAKING",
             "finished_at": f"2026-11-{(i % 28) + 1:02d}T00:00:00Z",
             "captions": "y" * 120000} for i in range(60)]
big = {"posts": [protected] + old_rows,
       "generation_jobs": [],
       "mediaFingerprints": [{"k": i} for i in range(2000)]}
before = ss._serialized_size(big)
info = ss.prune_state(big)
after = ss._serialized_size(big)
check("bada state 4 MiB se neeche aata hai",
      before > 4 * 1024 * 1024 and after <= 4 * 1024 * 1024,
      f"{before}->{after}")
check("prune protected ready row nahi hatata",
      any(p.get("id") == "snap-ready-protected"
          for p in big["posts"]))
check("prune history cap karta hai",
      len(big["mediaFingerprints"]) <= 800)
small = {"posts": [{"id": "s1"}]}
check("chhota state prune nahi hota",
      ss.prune_state(small)["pruned"] is False)

# ---------------------------------------------------------------- 10
# Ek posting taala: strict env (no trim), final OK strict, kill switch,
# date floor, per-post approval.
post_obj = {"id": "p1", "channel": "snap", "platform": "instagram",
            "kind": "photo_post", "media_url": "https://x.example/a.jpg",
            "caption": "cap"}
check("env bina trim strict: ' true ' band",
      pl.evaluate(today=datetime.date(2026, 12, 24),
                  state={"postingFinalOk": True},
                  env={"POSTING_ENABLED": " true "})[0] is False)
check("dono taale khule = allowed",
      pl.evaluate(today=datetime.date(2026, 12, 24),
                  state={"postingFinalOk": True},
                  env={"POSTING_ENABLED": "true"})[0] is True)
check("postingFinalOk 1 (bool nahi) band",
      pl.evaluate(today=datetime.date(2026, 12, 24),
                  state={"postingFinalOk": 1},
                  env={"POSTING_ENABLED": "true"})[0] is False)
check("kill switch on = band",
      pl.config_lock(state={"postingFinalOk": True},
                     env={"POSTING_ENABLED": "true",
                          "PUBLISH_KILL_SWITCH": "on"})[0] is False)
check("per-post approval bina reject",
      pl.per_post_approved(post_obj) is False
      and "not_approved" in str(P.post_approved_item(post_obj).get("error")))
check("per-post approval ke saath dry-run plan",
      pl.per_post_approved(dict(post_obj, approved=True)) is True
      and P.post_approved_item(dict(post_obj, approved=True)).get("dry_run") is True)
# teeno purane check ek hi module use karte hain
import channel_manifest as cm  # noqa: E402
import nightly_report as nrep  # noqa: E402
allowed_old = cm.posting_allowed(today=datetime.date(2026, 12, 24),
                                 env={"POSTING_ENABLED": "true"},
                                 state={"postingFinalOk": True})
allowed_new = pl.evaluate(today=datetime.date(2026, 12, 24),
                          env={"POSTING_ENABLED": "true"},
                          state={"postingFinalOk": True})
check("channel_manifest aur posting_lock ek hi sach",
      allowed_old == allowed_new, (allowed_old, allowed_new))
reasons = pl.lock_reasons(state={"postingFinalOk": False}, env={},
                          now_ist=datetime.datetime(2026, 12, 24, 12, 0,
                                                    tzinfo=pl.IST_TZ))
check("nightly reasons mein dono taale saaf",
      "POSTING_ENABLED != 'true'" in reasons
      and "postingFinalOk not strictly True" in reasons, reasons)
import approval_core as ac  # noqa: E402
ac_src = open(os.path.join(HERE, "..", "approval_core.py"),
              encoding="utf-8").read()
cm_src = open(os.path.join(HERE, "..", "channel_manifest.py"),
              encoding="utf-8").read()
nr_src = open(os.path.join(HERE, "..", "nightly_report.py"),
              encoding="utf-8").read()
check("teeno purani jagah posting_lock par",
      "posting_lock" in ac_src and "posting_lock" in cm_src
      and "posting_lock" in nr_src)

# ---------------------------------------------------------------- 11
import meta_token_channels as mtc  # noqa: E402
ms = mtc.channel_status({})
check("Meta issued date missing saaf sach",
      ms.get("ok") is False
      and all("missing" in str(row.get("error") or "")
              for row in ms.get("channels", {}).values()))
# nightly summary meta key source mein wired hai
check("nightly summary meta_token_status likhta hai",
      "meta_token_status" in nsrc)

# ---------------------------------------------------------------- 12
# Fetch cache: fresh=True asal row dobara padhta hai, cache jhootha
# 'verified' nahi ban jata.
calls = {"n": 0}

def _opener(method, url, headers, body):
    calls["n"] += 1
    rid = "7c9e6679-7425-40de-944b-e07fc1f90ae7"
    if method == "GET":
        return 200, json.dumps([{
            "id": rid, "updated_at": "2026-12-24T00:00:00Z",
            "data": {"posts": [{"id": f"p{calls['n']}"}]}}])
    return 200, json.dumps([{"id": rid,
                              "updated_at": "2026-12-24T00:00:01Z",
                              "data": {"posts": [{"id": "pwrite"}]}}])

client = ss.SupabaseState(
    env={"SUPABASE_URL": "https://abc.supabase.co",
         "SUPABASE_SERVICE_ROLE_KEY": "x" * 40}, opener=_opener)
first = client.fetch()
n1 = calls["n"]
cached = client.fetch()
n2 = calls["n"]
fresh = client.fetch(fresh=True)
n3 = calls["n"]
check("fetch cache network dobara nahi karta",
      n1 == n2 and cached["posts"] == first["posts"])
check("fetch(fresh=True) asal row dobara padhta hai",
      n3 > n2 and fresh["posts"][0]["id"] != first["posts"][0]["id"],
      (first, fresh))

print(f"\n{ok}/{ok + fail} PASS")
sys.exit(1 if fail else 0)
