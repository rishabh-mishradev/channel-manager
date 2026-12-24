# Mercury Defect4 _run_song corrected draft (15 Dec 04:05 IST)

- ChatGPT Phase 3 novelty-ledger atka (koi active browser/subagent task nahi, duplicate prompt nahi bheja); VM par 04:00 ke baad koi naya Channel Manager commit/file nahi (sirf ye draft).
- Mercury ko _run_song ki bachi 2 chook ka corrected round diya (4,327 token): kaggle exception par dohari attempt entry, aur probe_audio None/non-dict/missing-keys par TypeError/KeyError crash.
- Verify: Muse ke 7 stub case asal run mein — kaggle exception par ab ek hi "kaggle: exception" entry (dohari "kaggle: None" gayi), kaggle non-dict par ek "invalid result" entry, probe None ACE dono route + Kaggle route par fail-closed WAITING (crash nahi, done nahi), probe missing-keys bhi fail-closed, happy path done barkarar.
- Chhoti bachi chook: probe["problems"] list na ho (jaise int) toh "; ".join par TypeError abhi bhi — asal probe_audio hamesha list deta hai, isliye risk kam; agle round mein isinstance(problems, list) jaanch jod sakte hain.
- Kuch apply/post nahi hua, posting taale band.

---
DRAFT — not applied. Mercury ka jawab neeche jaisa aaya:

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
    order = ((["official", "fallback"] if route == "auto" else [route])
             if hf_ok else [])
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
                attempts[-1] += " (ffprobe exception: " + str(e)[:160] + ")"
                continue
            if not isinstance(probe, dict) or "ok" not in probe or \
                    "problems" not in probe:
                attempts[-1] += " (ffprobe fail: invalid probe result)"
                continue
            if not probe["ok"]:
                attempts[-1] += " (ffprobe fail: " + \
                    "; ".join(probe["problems"])[:160] + ")"
                continue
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
            attempts.append("kaggle ffprobe fail: " + str(e)[:160])
        else:
            if not isinstance(probe, dict) or "ok" not in probe or \
                    "problems" not in probe:
                attempts.append("kaggle ffprobe fail: invalid probe result")
            elif probe["ok"]:
                return _done(kres["audio_file"],
                             os.path.basename(kres["audio_file"]),
                             {"route": "ace-step-kaggle-api",
                              "generation_note":
                                  f"Kaggle API gaana, {len(lines)} line"})
            else:
                attempts.append("kaggle ffprobe fail: "
                                + "; ".join(probe["problems"])[:160])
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
