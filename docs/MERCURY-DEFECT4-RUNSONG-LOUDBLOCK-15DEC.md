# Mercury Defect4 _run_song loud-block — 15 Dec 2026 04:15 IST jaanch

ChatGPT Phase 3 novelty-ledger abhi bhi atka (logged-out, koi active browser/subagent task nahi, duplicate prompt nahi bheja); VM par 04:10 ke baad koi naya Channel Manager file nahi (sirf ye draft).

Mercury ko Defect4 ka asal bacha hissa diya — corrected crash-guarded _run_song par silent/corrupt audio loud-block (kul 18,161 token do koshish mein: pehli mein sirf test aaye function gayab, dusri mein function). Kuch apply/post nahi hua, posting taale band.

## Muse jaanch (asal run)
- Diff corrected _run_song se sirf probe-fail vyavhaar mein hai (+ek formatting line): ACE probe exception/invalid/ok=False par turant _blocked (route + wajah + file path), fallback aur Kaggle dono NAHI chalte; Kaggle probe fail par bhi _blocked, _waiting/jobs-file nahi. problems list-na-ho toh invalid maan kar block (04:05 wali TypeError chook band), list ke non-string item str() se judte hain.
- Muse 9 stub probe asal run PASS: ACE silent/exception/problems=123/problems=[123,None] sab blocked bina fallback-Kaggle; Kaggle silent/invalid blocked bina jobs-file; happy done; non-probe submitter error par fallback, dono fail par Kaggle waiting+jobs-file barkarar.
- Mercury ke apne test mein ek ummeed galat thi (problems=123 par message mein '123' chahta tha) — function spec ke hisaab se invalid-block karta hai, isliye woh assert fail hua, function sahi hai.
- Draft apply-ready hai (corrected _run_song ke saath); asal pipeline/generation_jobs.py mein apply abhi nahi hua.

## Mercury draft (jaisa aaya)
```python
def _run_song(item, out_dir, env):
    if str(env.get("ACE_ENABLED") or "").strip().lower() == "false":
        return _blocked("ACE_ENABLED=false kill-switch laga hai — "
                        "gaana band")
    hf_ok = bool(env.get("HF_TOKEN")) or \
        env.get("ACE_ANONYMOUS") == "true"
    lines = _lines(item, limit=40)
    if not lines and (env.get("ACE_LYRICS") or "").strip():
        import reel_factory as rf
        lines = rf.current_lyrics(env=env)
    if not lines:
        return _blocked("gaane ke lyrics job mein nahi hain — lyrics/"
                        "lines/script mein apne shabd do; purana gaana "
                        "dobara nahi gaya jayega")
    import reel_factory as rf
    payload = rf.ace_payload(
        lines, bpm=item.get("bpm"), duration=item.get("duration"),
        style=item.get("style") or item.get("ace_style"), env=env)
    route = str(env.get("ACE_ROUTE") or item.get("ace_route")
                or "auto").strip().lower()
    if route not in ("auto", "official", "fallback"):
        return _blocked(f"ACE_ROUTE samajh nahi aaya: {route!r} — "
                        "auto/official/fallback mein se do")
    attempts = []
    quota_hit = False
    order = (["official", "fallback"] if route == "auto" else [route]) \
        if hf_ok else []
    if not hf_ok:
        attempts.append("HF_TOKEN nahi — seedha Kaggle")
    for name in order:
        try:
            job = ACE_SUBMITTERS[name](payload, out_dir, env)
        except Exception as e:
            attempts.append(f"{name}: exception: {str(e)[:160]}")
            if _quota_error(str(e)):
                quota_hit = True
                attempts.append("quota khatm — fallback nahi chalaya")
                break
            continue
        if not isinstance(job, dict):
            attempts.append(f"{name}: invalid result {repr(job)[:160]}")
            continue
        attempts.append(f"{name}: {job.get('status')}")
        if job.get("status") == "audio-ready" and \
                rf.is_audio_file(job.get("audio_file") or ""):
            try:
                from media_probe import probe_audio
                probe = probe_audio(job["audio_file"])
            except Exception as e:
                return _blocked(
                    f"ACE {name} route: ffprobe/silent-corrupt loud block — "
                    f"probe exception: {str(e)[:160]} — "
                    f"audio file: {job['audio_file']}")
            if not isinstance(probe, dict) or "ok" not in probe or \
                    "problems" not in probe or \
                    not isinstance(probe.get("problems"), list):
                return _blocked(
                    f"ACE {name} route: ffprobe/silent-corrupt loud block — "
                    f"invalid probe result — audio file: {job['audio_file']}")
            if not probe["ok"]:
                problems_text = "; ".join(
                    str(p) for p in probe["problems"])[:160]
                return _blocked(
                    f"ACE {name} route: ffprobe/silent-corrupt loud block — "
                    f"{problems_text} — audio file: {job['audio_file']}")
            return _done(job["audio_file"],
                         os.path.basename(job["audio_file"]),
                         {"route": f"ace-step-{name}",
                          "generation_note":
                              f"ACE {name} route, {len(lines)} line lyrics"})
        err = job.get("error") or job.get("status") or "anjaan fail"
        attempts[-1] += f" ({str(err)[:160]})"
        if _quota_error(err):
            quota_hit = True
            attempts.append("quota khatm — fallback nahi chalaya")
            break
    import kaggle_api
    kjob = {"id": str(item.get("id") or "ace-song"),
            "lyrics": payload["lyrics"], "style": payload["style"],
            "bpm": payload["bpm"], "duration": payload["duration"],
            "vocal_language": payload.get("vocal_language", "hi"),
            "seed": -1}
    try:
        kres = kaggle_api.run_song_job(kjob, out_dir, env=env)
    except Exception as e:
        attempts.append(f"kaggle: exception: {str(e)[:160]}")
        kres = {}
    else:
        if not isinstance(kres, dict):
            attempts.append(f"kaggle: invalid result {repr(kres)[:160]}")
            kres = {}
        else:
            attempts.append(f"kaggle: {kres.get('status')}")
    if kres.get("status") == "audio-ready" and \
            rf.is_audio_file(kres.get("audio_file") or ""):
        try:
            from media_probe import probe_audio
            probe = probe_audio(kres["audio_file"])
        except Exception as e:
            return _blocked(
                "kaggle route: ffprobe/silent-corrupt loud block — "
                f"probe exception: {str(e)[:160]} — "
                f"audio file: {kres['audio_file']}")
        if not isinstance(probe, dict) or "ok" not in probe or \
                "problems" not in probe or \
                not isinstance(probe.get("problems"), list):
            return _blocked(
                "kaggle route: ffprobe/silent-corrupt loud block — "
                f"invalid probe result — audio file: {kres['audio_file']}")
        if not probe["ok"]:
            problems_text = "; ".join(
                str(p) for p in probe["problems"])[:160]
            return _blocked(
                "kaggle route: ffprobe/silent-corrupt loud block — "
                f"{problems_text} — audio file: {kres['audio_file']}")
        return _done(kres["audio_file"],
                     os.path.basename(kres["audio_file"]),
                     {"route": "ace-step-kaggle-api",
                      "generation_note":
                          f"Kaggle API gaana, {len(lines)} line"})
    kaggle = _kaggle_jobs_file(item, payload, out_dir)
    out = _waiting("WAITING_FOR_FREE_QUOTA" if quota_hit else "WAITING_FOR_FREE_GPU",
                   "ACE-Step fail: " + " | ".join(attempts)
                   + " — " + str(kres.get("error") or "")[:200]
                   + ("; jobs file artifact mein surakshit hai"
                      if kaggle else ""))
    if kaggle:
        out["artifact"] = os.path.basename(kaggle)
        out["file"] = kaggle
    out["route"] = "ace-step-" + route
    return out
```
