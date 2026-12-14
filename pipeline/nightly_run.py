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
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import generation_jobs
import supabase_sync


def _nightly_thumbnails(pack, env, uploader, out_dir, runner=None):
    """Har prompt ka thumbnail; URL prompt mein wapas (merge use IDEA
    post tak le jata hai). THUMBNAIL_NIGHTLY=true bina band — FLUX
    quota bina bole nahi jalega."""
    if env.get("THUMBNAIL_NIGHTLY") != "true":
        return []
    runner = runner or generation_jobs.make_prompt_thumbnail
    results = []
    for pr in pack.get("prompts") or []:
        if not isinstance(pr, dict):
            continue
        thumb_dir = os.path.join(
            out_dir, "thumbnails", str(pr.get("channel") or "snap"))
        try:
            r = runner(pr, thumb_dir, env=env, uploader=uploader)
        except Exception as e:  # noqa: BLE001 — thumbnail pack na roke
            r = {"channel": pr.get("channel"),
                 "generation_status": "blocked", "route": "",
                 "note": f"thumbnail fail: {type(e).__name__}: {e}"[:300],
                 "artifact": "", "thumbnail_url": ""}
        if r.get("thumbnail_url"):
            pr["thumbnail_url"] = r["thumbnail_url"]
        results.append(r)
    return results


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
    if env.get("ENSURE_REEL_JOB") != "true":
        return None
    import datetime
    today = datetime.date.today().isoformat()
    job_id = f"song-reel-{today.replace('-', '')}"
    for container in ("generation_jobs", "posts"):
        for item in state.get(container) or []:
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
    state.setdefault("posts", [])
    state["posts"] = [post] + [x for x in state["posts"]
                      if not (isinstance(x, dict)
                              and x.get("id") == job_id)]
    # Purana blocked job record bhi hatao, warna find_queued_jobs
    # post ko job ke peeche chhupa dega.
    if isinstance(state.get("generation_jobs"), list):
        state["generation_jobs"] = [
            x for x in state["generation_jobs"]
            if not (isinstance(x, dict) and x.get("id") == job_id)]
    return {"seeded": True, "id": job_id}


def ensure_reel_job(state, env, force=False):
    """ENSURE_REEL_JOB=true (workflow_dispatch) aur queue mein koi
    reel job na ho toh ek asal test-reel job seed karo — warna khaali
    queue par run 'success' hokar bhi koi MP4 nahi banta tha aur
    saboot kabhi milta hi nahi tha (14 Dec, ChatGPT QA). Din mein ek
    hi test reel (id tareekh se), done ho chuka ho toh dobara nahi.
    Wapas seed summary ya None."""
    if env.get("ENSURE_REEL_JOB") != "true":
        return None
    import datetime
    today = datetime.date.today().isoformat()
    job_id = f"test-reel-{today.replace('-', '')}"
    # Run #3 jad (14 Dec): queue mein purane reel job hon toh seed
    # ruk jata tha aur limit unhi par khatm — dispatch par MP4
    # kabhi banta hi nahi tha. Ab test reel hamesha seed + sabse
    # pehle chalegi (run_queued_jobs priority), purane job baad mein.
    for container in ("generation_jobs", "posts"):
        for item in state.get(container) or []:
            if not force and isinstance(item, dict) \
                    and item.get("id") == job_id and \
                    item.get("generation_status") == "done":
                return {"seeded": False,
                        "wajah": "aaj ki test reel ban chuki hai"}
    post = {"id": job_id, "channel": "snap", "platform": "", "destinations": ["youtube", "instagram"],
            "title": "Test reel — asal MP4 saboot",
            "script": "\n".join(TEST_REEL_LINES),
            "lines": TEST_REEL_LINES, "description": "", "caption": "",
            "source": "workflow_dispatch test", "rights": "green",
            "status": "MAKING", "generation_status": "queued",
            "generation_kind": "reel", "reel_kind": "shayari",
            "requested_at": today}
    state.setdefault("posts", [])
    state["posts"] = [post] + [p for p in state["posts"]
                      if not (isinstance(p, dict)
                              and p.get("id") == job_id)]
    return {"seeded": True, "id": job_id}


def run(env=None, pack=None, client=None, runners=None,
        out_dir="output/generation", pack_path="nightly-pack.json",
        summary_path="nightly-summary.json", thumbnail_runner=None):
    env = env if env is not None else os.environ
    client = client or supabase_sync.SupabaseState(env=env)
    state = None
    if pack is None:
        from nightly_pack import build_pack
        if client.ready:
            state = client.fetch()
            hashes, hooks = supabase_sync.extract_histories(state)
            pack = build_pack(history=hashes, hook_history=hooks,
                              history_source="supabase-state",
                              posts=state.get("posts"))
        else:
            pack = build_pack()
    summary = {"pack_built": pack.get("built"),
               "prompts": len(pack.get("prompts") or []),
               "reply_drafts": len(pack.get("replyDrafts") or []),
               "posting": pack.get("posting"),
               "history_source": pack.get("historySource"),
               "history_note": pack.get("historyNote"),
               "prompt_history": len(pack.get("promptHistory") or []),
               "hook_history": {ch: len(h) for ch, h in
                                (pack.get("hookHistory") or {}).items()},
               "thumbnails": [],
               "supabase": {"synced": False}, "generation_jobs": [],
               "posting_plans": []}

    if not client.ready:
        summary["supabase"] = {
            "synced": False, "skipped": True,
            "wajah": "GitHub Secret nahi hai: "
                     + ", ".join(client.missing())
                     + " — pack sirf artifact mein gaya, app mein "
                       "haath se import karna padega. Secret dalte hi "
                       "manual upload khatm ho jayega.",
            "secrets_present": {
                "SUPABASE_URL": bool(client.url),
                "SUPABASE_SERVICE_ROLE_KEY": bool(client._key)}}
        try:
            from telegram_alert import send_alert
            summary["telegram_alert"] = {
                k: v for k, v in send_alert(
                    "nightly pack bana par Supabase sync skip — "
                    "SUPABASE_URL/SERVICE_ROLE secret jaancho",
                    kind="error").items() if k != "payload"}
        except Exception as e:  # noqa: BLE001
            summary["telegram_alert"] = {"error": str(e)[:200]}
        # Supabase nahi toh thumbnail sirf artifact mein (URL nahi).
        summary["thumbnails"] = _nightly_thumbnails(
            pack, env, None, out_dir, runner=thumbnail_runner)
        _write(pack_path, pack)
        _write(summary_path, summary)
        return summary

    if state is None:
        state = client.fetch()
    summary["thumbnails"] = _nightly_thumbnails(
        pack, env, client.upload_media, out_dir,
        runner=thumbnail_runner)
    state, merge_summary = supabase_sync.merge_pack_into_state(state, pack)
    summary["merge"] = merge_summary
    # Pehla upsert generation se pehle: lamba ACE/render timeout par
    # bhi aaj ke prompt + dedupe/hook history state mein bach jayein,
    # warna agle raat wahi prompt/hook phir banta.
    client.upsert(state)

    _renew = getattr(client, "renew_signed_url", None)
    summary["signed_url_renewal"] = (
        supabase_sync.renew_signed_urls(state, _renew) if _renew
        else {"renewed": 0, "failed": [], "skipped_no_path": 0})
    summary["song_reel_seed"] = ensure_song_reel_job(state, env)
    try:
        import ramtech_p0 as _rp
        summary["ramtech_weekly_seed"] = _rp.weekly_seed(state)
    except Exception as e:
        summary["ramtech_weekly_seed"] = {"error": str(e)[:200]}
    # Test reel pehle se seed nahi: song reel MP4 de de toh dohra
    # render/quota bekaar. Neeche MP4 na bane tabhi fallback seed.
    uploader = client.upload_media
    jobs = generation_jobs.run_queued_jobs(
        state, out_dir, env=env, runners=runners, uploader=uploader,
        on_status=lambda st: client.upsert(st))
    summary["generation_jobs"] = jobs
    # Run #10 jad: aaj ki test reel done thi, song job blocked hua,
    # dispatch run mein MP4 ek bhi nahi bana aur ffprobe gate fail.
    # Ab dispatch par MP4 na bane toh test reel force-seed karke
    # ek aur chakkar — asal MP4 saboot har dispatch par milega,
    # song blocked ki wajah summary mein saaf rahegi.
    if env.get("ENSURE_REEL_JOB") == "true" and not any(
            j["generation_status"] == "done"
            and str(j.get("artifact") or "").endswith(".mp4")
            for j in jobs):
        summary["test_reel_seed"] = ensure_reel_job(state, env,
                                                    force=True)
        extra = generation_jobs.run_queued_jobs(
            state, out_dir, env=env, runners=runners,
            uploader=uploader, limit=1,
            on_status=lambda st: client.upsert(st))
        jobs = jobs + [j for j in extra
                       if str(j.get("id") or "").startswith("test-reel-")]
        summary["generation_jobs"] = jobs
    # Ledger table mein bhi hisaab (table na bani ho toh wajah, rukna nahi)
    ledger = [client.upsert_generation_job(j) for j in jobs
              if j["generation_status"] != "queued"]
    if ledger:
        summary["generation_ledger"] = {
            "ok": sum(1 for x in ledger if x.get("ok")),
            "errors": [x["error"] for x in ledger if not x.get("ok")]}
    # Asset registry DB mein bhi (public.asset_registry) — table na
    # bani ho toh summary mein saaf error, jhootha ok nahi.
    try:
        import asset_registry as _areg
        summary["asset_registry_db"] = _areg.sync_state_remote(state, env=env)
    except Exception as e:  # noqa: BLE001
        summary["asset_registry_db"] = {"ok": 0, "existing": 0,
                                        "errors": [str(e)[:200]]}

    local_files = {}
    for j in jobs:
        if j["generation_status"] == "done" and j.get("artifact"):
            path = os.path.join(out_dir, str(j["id"]), j["artifact"])
            if os.path.isfile(path):
                local_files[j["id"]] = path
    try:
        from comment_dm_engine import process_approved_replies
        summary["reply_sends"] = process_approved_replies(state)
    except Exception as e:
        summary["reply_sends"] = [{"status": "failed", "error": str(e)[:300]}]
    summary["posting_plans"] = generation_jobs.posting_plans(
        state, local_files=local_files)
    # Posting plan ka hisaab state mein bhi (app field judne par dikhega)
    state["nightlyPostingPlans"] = [
        {k: v for k, v in p.items() if k not in ("youtube", "instagram")}
        | {"youtube_dry_run": (p.get("youtube") or {}).get("dry_run"),
           "instagram_dry_run": (p.get("instagram") or {}).get("dry_run")}
        for p in summary["posting_plans"]]

    # Telegram khabar (backend e): taala band ho toh dry-run hisaab
    # summary mein, network nahi; khula ho toh approval/error khabar.
    # Alert fail ho toh bhi nightly nahi rukta (send_alert exception
    # nahi deta).
    try:
        from telegram_alert import send_alert
        done_n = sum(1 for j in jobs
                     if j["generation_status"] == "done")
        blocked_n = sum(1 for j in jobs
                        if j["generation_status"] == "blocked")
        summary["telegram_alert"] = {
            k: v for k, v in send_alert(
                f"nightly ho gaya: {done_n} job done, {blocked_n} blocked, "
                f"{len(summary['posting_plans'])} posting plan "
                f"({'dry-run' if not summary['posting_plans'] or not summary['posting_plans'][0].get('posting_allowed') else 'asal'})"
                " — approval ke liye Channel Manager kholo",
                kind="approval").items() if k != "payload"}
    except Exception as e:  # noqa: BLE001
        summary["telegram_alert"] = {"error": str(e)[:200]}

    client.upsert(state)
    summary["supabase"] = {"synced": True, "state_id": client.state_id,
                           "state_row_source": client.row_source,
                           "updated_at": state.get("updatedAt")}
    _write(pack_path, pack)
    _write(summary_path, summary)
    return summary


def _write(path, data):
    if path:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    result = run()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    # Sync skip ho toh bhi run pass (artifact fallback hai), par wajah
    # upar saaf dikhti hai. Asal error (HTTP fail) exception dega.
