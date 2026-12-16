# Mercury Defect-4 gate draft — nightly_run.py (15 Dec 2026, 07:45 IST jaanch)

Poori file replacement draft. Asal pipeline mein apply abhi NAHI hua.
Probe: Muse ke 24 case asal copy par PASS (thumbnail channel traversal/https-only URL/secret-leak, ensure non-list container, _write symlink/atomic/non-serialisable, run pack/ready/hookHistory/jobs/posting_plans malformed).
Mercury chook: pehla combined round length-khaali (36,893 token), doosra draft tempfile import gayab + hookHistory non-list crash — corrected round mein hook band, posting_plans youtube/instagram non-dict par Muse ki 1 safai. Kul 61,370 token.
Agla gap: nightly_pack.

```python
"""Nightly chakkar — pack banao, queued job chalao, Supabase mein likho.

GitHub Actions nightly.yml yahi chalata hai (02:00 IST):
  1. Supabase app_state PEHLE padho (service role secret ho tabhi) —
     prompt/hook history wahi se aati hai, warna dedupe/rotation
     har raat zero se shuru hota tha (14 Dec fix).
  2. nightly_pack.build_pack(history, hook_history) — trend + dynamic
     prompt (hook rotation + dedupe ke saath) + analytics + reply
     draft + checklist ops + posting haalat. Key sirf GitHub Secrets.
     THUMBNAIL_NIGHTLY=true ho toh har prompt ka thumbnail bhi
     (Snap FLUX bg + Pillow text, baaki brand-rang) upload hokar
     prompt/IDEA post mein thumbnail_url banta hai.
  3. Pack state mein merge + PEHLA upsert (generation job timeout par
     bhi prompt/history bach jaye), phir job, phir doosra upsert.
  4. generation_status='queued' job asal pipeline se chalao
     (reel_factory / gen_images photo-route / ACE-Step), nateeja
     state mein wapas. Jo na chale woh 'blocked' + wajah.
  5. APPROVED post ke auto-post plan — posting.py ke dono taale
     (POSTING_ENABLED=false + POSTING_NOT_BEFORE=2026-12-17) band
     hon toh dry-run, network bilkul nahi.
  6. State Supabase mein upsert. App khulte hi sync se sab dikhega —
     nightly-pack.json haath se import karna khatm (Bug 2).

Secret (SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY) na ho toh sync saaf
skip hota hai aur nightly-pack.json artifact fallback bana rehta hai —
run fail nahi hota, par summary mein wajah saaf likhti hai. Secret
value kabhi print/log nahi hoti.
"""
import json
import os
import re
import sys
import tempfile
from urllib.parse import urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import generation_jobs
import supabase_sync


def _nightly_thumbnails(pack, env, uploader, out_dir, runner=None):
    """Har prompt ka thumbnail; URL prompt mein wapas (merge use IDEA
    post tak le jata hai). THUMBNAIL_NIGHTLY=true bina band — FLUX
    quota bina bole nahi jalega."""
    if not isinstance(env, dict) or env.get("THUMBNAIL_NIGHTLY") != "true":
        return []
    if not isinstance(pack, dict):
        return []
    if not isinstance(out_dir, str) or not out_dir:
        out_dir = "output/generation"
    allowed = {"snap", "ramtech", "editing"}
    runner = runner or generation_jobs.make_prompt_thumbnail
    results = []
    prompts = pack.get("prompts")
    if not isinstance(prompts, list):
        prompts = []
    for pr in prompts:
        if not isinstance(pr, dict):
            continue
        channel = pr.get("channel")
        if channel not in allowed:
            channel = "snap"
        thumb_dir = os.path.join(out_dir, "thumbnails", channel)
        try:
            r = runner(pr, thumb_dir, env=env, uploader=uploader)
        except Exception as e:  # noqa: BLE001
            r = {"channel": channel, "generation_status": "blocked",
                 "route": "", "note": f"thumbnail fail: {type(e).__name__}",
                 "artifact": "", "thumbnail_url": ""}
        if not isinstance(r, dict):
            r = {"channel": channel, "generation_status": "blocked",
                 "route": "", "note": "thumbnail fail: non-dict return",
                 "artifact": "", "thumbnail_url": ""}
        url = r.get("thumbnail_url")
        if isinstance(url, str) and url and _valid_thumbnail_url(url):
            pr["thumbnail_url"] = url
        else:
            r["thumbnail_url"] = ""
        results.append(r)
    return results


def _valid_thumbnail_url(url):
    if not isinstance(url, str) or not url:
        return False
    if re.search(r'\s', url) or any(c in url for c in '\r\n\t'):
        return False
    try:
        parts = urlparse(url)
    except Exception:
        return False
    if parts.scheme != "https" or not parts.netloc:
        return False
    if parts.username or parts.password:
        return False
    return True


TEST_REEL_LINES = ["Mohabbat ka khy kasur tha jalim",
                   "Galtiya toh humse hui thi",
                   "Tune hi bana diya ishq ko qaatil",
                   "Warna saanson mein bas tu hi thi bas tu hi thi"]


SONG_LYRICS = ["Abhi shok ke liye likhta hu",
               "Kabhi jarurat ban jayegi",
               "Aaj lafzon mein bayaan karta hoon,",
               "Kal yehi mohabbat ban jayegi"]


def ensure_song_reel_job(state, env):
    """Dispatch par song_reel queue seed system se (run #10 jad):
    app mein haath se queue na ho toh gaana video kabhi banta hi
    nahi tha, aur ACE step bhi skip ho jata tha. Din mein ek
    song-reel post; done ho toh dobara nahi, blocked ho toh
    dobara queue (retry), queued/running ho toh wahi chalega."""
    if not isinstance(env, dict) or env.get("ENSURE_REEL_JOB") != "true":
        return None
    if not isinstance(state, dict):
        return {"seeded": False, "id": "", "wajah": "invalid state"}
    import datetime
    today = datetime.date.today().isoformat()
    job_id = f"song-reel-{today.replace('-', '')}"
    for container in ("generation_jobs", "posts"):
        items = state.get(container)
        if not isinstance(items, list):
            continue
        for item in items:
            if isinstance(item, dict) and item.get("id") == job_id:
                st = item.get("generation_status")
                if st in ("done", "queued", "running"):
                    return {"seeded": False, "id": job_id,
                            "wajah": f"aaj ki song reel {st} hai"}
    post = {"id": job_id, "channel": "snap", "platform": "", "destinations": ["youtube", "instagram"],
            "title": "Gaana reel — Rishabh ke shabd",
            "script": "\n".join(SONG_LYRICS), "lines": SONG_LYRICS,
            "lyrics": "\n".join(SONG_LYRICS),
            "description": "", "caption": "",
            "source": "workflow_dispatch song seed", "rights": "green",
            "status": "MAKING", "generation_status": "queued",
            "generation_kind": "song_reel", "reel_kind": "song",
            "requested_at": today}
    posts = state.get("posts")
    if not isinstance(posts, list):
        posts = []
    state["posts"] = [post] + [x for x in posts
                      if not (isinstance(x, dict) and x.get("id") == job_id)]
    jobs = state.get("generation_jobs")
    if isinstance(jobs, list):
        state["generation_jobs"] = [
            x for x in jobs
            if not (isinstance(x, dict) and x.get("id") == job_id)]
    return {"seeded": True, "id": job_id}


def ensure_reel_job(state, env, force=False):
    """ENSURE_REEL_JOB=true (workflow_dispatch) aur queue mein koi
    reel job na ho toh ek asal test-reel job seed karo — warna khaali
    queue par run 'success' hokar bhi koi MP4 nahi banta tha aur
    saboot kabhi milta hi nahi tha (14 Dec, ChatGPT QA). Din mein ek
    hi test reel (id tareekh se), done ho chuka ho toh dobara nahi.
    Wapas seed summary ya None."""
    if not isinstance(env, dict) or env.get("ENSURE_REEL_JOB") != "true":
        return None
    if not isinstance(state, dict):
        return {"seeded": False, "id": "", "wajah": "invalid state"}
    import datetime
    today = datetime.date.today().isoformat()
    job_id = f"test-reel-{today.replace('-', '')}"
    for container in ("generation_jobs", "posts"):
        items = state.get(container)
        if not isinstance(items, list):
            continue
        for item in items:
            if not force and isinstance(item, dict) \
                    and item.get("id") == job_id and \
                    item.get("generation_status") == "done":
                return {"seeded": False, "wajah": "aaj ki test reel ban chuki hai"}
    post = {"id": job_id, "channel": "snap", "platform": "", "destinations": ["youtube", "instagram"],
            "title": "Test reel — asal MP4 saboot",
            "script": "\n".join(TEST_REEL_LINES),
            "lines": TEST_REEL_LINES, "description": "", "caption": "",
            "source": "workflow_dispatch test", "rights": "green",
            "status": "MAKING", "generation_status": "queued",
            "generation_kind": "reel", "reel_kind": "shayari",
            "requested_at": today}
    posts = state.get("posts")
    if not isinstance(posts, list):
        posts = []
    state["posts"] = [post] + [p for p in posts
                      if not (isinstance(p, dict) and p.get("id") == job_id)]
    return {"seeded": True, "id": job_id}


def run(env=None, pack=None, client=None, runners=None,
        out_dir="output/generation", pack_path="nightly-pack.json",
        summary_path="nightly-summary.json", thumbnail_runner=None):
    if env is None:
        env = os.environ
    elif not isinstance(env, dict):
        env = {}
    client = client or supabase_sync.SupabaseState(env=env)
    if pack is not None and not isinstance(pack, dict):
        pack = {}
    state = None
    if pack is None:
        from nightly_pack import build_pack
        if getattr(client, "ready", None) is True:
            try:
                state = client.fetch()
            except Exception as e:  # noqa: BLE001
                state = {}
                summary = {"pack_built": False, "error": type(e).__name__}
                _write(summary_path, summary)
                return summary
            if not isinstance(state, dict):
                state = {}
            hashes, hooks = supabase_sync.extract_histories(state)
            pack = build_pack(history=hashes, hook_history=hooks,
                              history_source="supabase-state",
                              posts=state.get("posts"))
        else:
            pack = build_pack()
    if not isinstance(pack, dict):
        pack = {}
    prompts = pack.get("prompts") if isinstance(pack.get("prompts"), list) else []
    reply_drafts = pack.get("replyDrafts") if isinstance(pack.get("replyDrafts"), list) else []
    prompt_history = pack.get("promptHistory") if isinstance(pack.get("promptHistory"), list) else []
    hook_history = pack.get("hookHistory") if isinstance(pack.get("hookHistory"), dict) else {}
    summary = {"pack_built": pack.get("built"),
               "prompts": len(prompts),
               "reply_drafts": len(reply_drafts),
               "posting": pack.get("posting"),
               "history_source": pack.get("historySource"),
               "history_note": pack.get("historyNote"),
               "prompt_history": len(prompt_history),
               "hook_history": {ch: (len(h) if isinstance(h, list) else 0)
                                for ch, h in hook_history.items()},
               "thumbnails": [],
               "supabase": {"synced": False}, "generation_jobs": [],
               "posting_plans": []}
    if getattr(client, "ready", None) is not True:
        try:
            missing = client.missing()
            if not isinstance(missing, list):
                missing = []
        except Exception:
            missing = []
        summary["supabase"] = {
            "synced": False, "skipped": True,
            "wajah": "GitHub Secret nahi hai: "
                     + ", ".join(str(x) for x in missing)
                     + " — pack sirf artifact mein gaya, app mein "
                       "haath se import karna padega. Secret dalte hi "
                       "manual upload khatm ho jayega.",
            "secrets_present": {
                "SUPABASE_URL": bool(getattr(client, "url", None)),
                "SUPABASE_SERVICE_ROLE_KEY": bool(getattr(client, "_key", None))}}
        try:
            from telegram_alert import send_alert
            alert = send_alert(
                "nightly pack bana par Supabase sync skip — "
                "SUPABASE_URL/SERVICE_ROLE secret jaancho",
                kind="error")
            if isinstance(alert, dict):
                summary["telegram_alert"] = {
                    k: v for k, v in alert.items() if k != "payload"}
            else:
                summary["telegram_alert"] = {"error": "non-dict alert"}
        except Exception as e:  # noqa: BLE001
            summary["telegram_alert"] = {"error": type(e).__name__}
        if not isinstance(out_dir, str) or not out_dir:
            out_dir = "output/generation"
        summary["thumbnails"] = _nightly_thumbnails(
            pack, env, None, out_dir, runner=thumbnail_runner)
        _write(pack_path, pack)
        _write(summary_path, summary)
        return summary
    if state is None:
        try:
            state = client.fetch()
        except Exception as e:  # noqa: BLE001
            state = {}
            summary["error"] = type(e).__name__
            _write(summary_path, summary)
            return summary
        if not isinstance(state, dict):
            state = {}
    if not isinstance(out_dir, str) or not out_dir:
        out_dir = "output/generation"
    summary["thumbnails"] = _nightly_thumbnails(
        pack, env, client.upload_media, out_dir,
        runner=thumbnail_runner)
    try:
        state, merge_summary = supabase_sync.merge_pack_into_state(state, pack)
        if not isinstance(state, dict):
            state = {}
        if not isinstance(merge_summary, dict):
            merge_summary = {"error": "non-dict merge"}
        summary["merge"] = merge_summary
    except Exception as e:  # noqa: BLE001
        summary["merge"] = {"error": type(e).__name__}
        if not isinstance(state, dict):
            state = {}
    try:
        client.upsert(state)
    except Exception as e:  # noqa: BLE001
        summary["upsert_error"] = type(e).__name__
    _renew = getattr(client, "renew_signed_url", None)
    if callable(_renew):
        try:
            summary["signed_url_renewal"] = supabase_sync.renew_signed_urls(state, _renew)
        except Exception as e:  # noqa: BLE001
            summary["signed_url_renewal"] = {"error": type(e).__name__}
    else:
        summary["signed_url_renewal"] = {"renewed": 0, "failed": [], "skipped_no_path": 0}
    summary["song_reel_seed"] = ensure_song_reel_job(state, env)
    try:
        import ramtech_p0 as _rp
        ramp = _rp.weekly_seed(state)
        if not isinstance(ramp, dict):
            ramp = {"error": "non-dict return"}
        summary["ramtech_weekly_seed"] = ramp
    except Exception as e:  # noqa: BLE001
        summary["ramtech_weekly_seed"] = {"error": type(e).__name__}
    uploader = client.upload_media
    try:
        jobs = generation_jobs.run_queued_jobs(
            state, out_dir, env=env, runners=runners, uploader=uploader,
            on_status=lambda st: client.upsert(st))
        if not isinstance(jobs, list):
            jobs = [j for j in jobs] if jobs else []
    except Exception as e:  # noqa: BLE001
        jobs = [{"generation_status": "blocked", "note": type(e).__name__, "id": "unknown"}]
    # sanitize jobs list
    jobs = [j if isinstance(j, dict) else {"generation_status": "blocked", "note": "non-dict job", "id": "unknown"} for j in jobs]
    summary["generation_jobs"] = jobs
    if env.get("ENSURE_REEL_JOB") == "true" and not any(
            str(j.get("generation_status")) == "done"
            and str(j.get("artifact") or "").endswith(".mp4")
            for j in jobs if isinstance(j, dict)):
        summary["test_reel_seed"] = ensure_reel_job(state, env, force=True)
        try:
            extra = generation_jobs.run_queued_jobs(
                state, out_dir, env=env, runners=runners,
                uploader=uploader, limit=1,
                on_status=lambda st: client.upsert(st))
            if not isinstance(extra, list):
                extra = []
        except Exception as e:  # noqa: BLE001
            extra = [{"generation_status": "blocked", "note": type(e).__name__, "id": "test-reel-"}]
        extra = [x for x in extra if isinstance(x, dict)]
        jobs = jobs + [j for j in extra
                       if str(j.get("id") or "").startswith("test-reel-")]
        summary["generation_jobs"] = jobs
    try:
        ledger = [client.upsert_generation_job(j) for j in jobs
                  if j.get("generation_status") != "queued"]
        if ledger:
            ok = sum(1 for x in ledger if isinstance(x, dict) and x.get("ok"))
            errors = []
            for x in ledger:
                if not isinstance(x, dict) or not x.get("ok"):
                    errors.append(str(x) if not isinstance(x, dict) else "error")
            summary["generation_ledger"] = {"ok": ok, "errors": errors[:5]}
    except Exception as e:  # noqa: BLE001
        summary["generation_ledger"] = {"error": type(e).__name__}
    try:
        import asset_registry as _areg
        ar = _areg.sync_state_remote(state, env=env)
        if not isinstance(ar, dict):
            ar = {"ok": 0, "existing": 0, "errors": ["non-dict return"]}
        summary["asset_registry_db"] = ar
    except Exception as e:  # noqa: BLE001
        summary["asset_registry_db"] = {"ok": 0, "existing": 0,
                                        "errors": [type(e).__name__]}
    local_files = {}
    for j in jobs:
        if isinstance(j, dict) and j.get("generation_status") == "done":
            art = j.get("artifact")
            jid = j.get("id")
            if isinstance(art, str) and isinstance(jid, str):
                # sanitize components
                if art in ("", ".", "..") or "/" in art or "\\" in art:
                    continue
                if jid in ("", ".", "..") or "/" in jid or "\\" in jid:
                    continue
                path = os.path.join(out_dir, jid, art)
                if os.path.isfile(path):
                    local_files[jid] = path
    try:
        from comment_dm_engine import process_approved_replies
        summary["reply_sends"] = process_approved_replies(state)
    except Exception as e:  # noqa: BLE001
        summary["reply_sends"] = [{"status": "failed", "error": type(e).__name__}]
    try:
        plans = generation_jobs.posting_plans(
            state, local_files=local_files)
        if not isinstance(plans, list):
            plans = []
    except Exception as e:  # noqa: BLE001
        plans = [{"error": type(e).__name__}]
    summary["posting_plans"] = plans
    if isinstance(state, dict):
        state["nightlyPostingPlans"] = [
            {k: v for k, v in p.items() if k not in ("youtube", "instagram")}
            | {"youtube_dry_run": (p.get("youtube") if isinstance(p.get("youtube"), dict) else {}).get("dry_run"),
               "instagram_dry_run": (p.get("instagram") if isinstance(p.get("instagram"), dict) else {}).get("dry_run")}
            for p in plans if isinstance(p, dict)]
    try:
        from telegram_alert import send_alert
        done_n = sum(1 for j in jobs
                     if j.get("generation_status") == "done")
        blocked_n = sum(1 for j in jobs
                        if j.get("generation_status") == "blocked")
        posting_allowed = bool(plans and isinstance(plans[0], dict) and plans[0].get("posting_allowed"))
        alert = send_alert(
            f"nightly ho gaya: {done_n} job done, {blocked_n} blocked, "
            f"{len(plans)} posting plan "
            f"({'dry-run' if not posting_allowed else 'asal'})"
            " — approval ke liye Channel Manager kholo",
            kind="approval")
        if isinstance(alert, dict):
            summary["telegram_alert"] = {
                k: v for k, v in alert.items() if k != "payload"}
        else:
            summary["telegram_alert"] = {"error": "non-dict alert"}
    except Exception as e:  # noqa: BLE001
        summary["telegram_alert"] = {"error": type(e).__name__}
    try:
        client.upsert(state)
        summary["supabase"] = {"synced": True, "state_id": getattr(client, "state_id", None),
                               "state_row_source": getattr(client, "row_source", None),
                               "updated_at": state.get("updatedAt") if isinstance(state, dict) else None}
    except Exception as e:  # noqa: BLE001
        summary["supabase"] = {"synced": False, "error": type(e).__name__}
    _write(pack_path, pack)
    _write(summary_path, summary)
    return summary


def _write(path, data):
    if not path or not isinstance(path, str):
        return
    if os.path.islink(path):
        return
    try:
        payload = json.dumps(data, ensure_ascii=False, indent=2)
    except Exception:
        return
    directory = os.path.dirname(os.path.abspath(path)) or "."
    fd, tmp = tempfile.mkstemp(dir=directory, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(payload)
        os.replace(tmp, path)
    except Exception:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


if __name__ == "__main__":
    result = run()
    print(json.dumps(result, ensure_ascii=False, indent=2))
```
