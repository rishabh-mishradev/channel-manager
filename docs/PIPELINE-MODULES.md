# Pipeline modules — master checklist ka code naksha (13 Dec 2026)

| # | Module | Kya karta hai |
|---|---|---|
| 05 | `pipeline/media_host.py` | Resumable > Litterbox > Supabase signed URL; URL jaanch; IG container payload. Doc: `IG-MEDIA-HOST-AND-TOKEN.md` |
| 11 | `pipeline/meta_token_refresh.py` | 45-din refresh logic, env secrets, token print kabhi nahi, 0600 env file |
| 12 | `pipeline/brand_bible.json` + `brand_bible.py` | 3 channel ka ek sach; dynamic_prompt_engine yahi padhta hai |
| 18 | `pipeline/broll_mockup.py` (+ `clip_engine.py`) | B-roll query plan/dedup/variant pick/credit; phone+browser mockup; fallback card |
| 21 | `pipeline/hook_rotation.py` | 12 hook, cycle mein repeat nahi, winner wazan, JSON state |
| 22 | `pipeline/pacing.py` | Cuts/10s, max hold, hook-change, visual repeat, aHash duplicate, caption raftaar |
| 23 | `pipeline/thumbnail_engine.py` | HTML template + Pillow PNG 1280x720, Hinglish/Hindi font, A/B/C variant, contrast+safe-zone jaanch |
| 24 | `pipeline/human_ratio.py` | Face/own-voice/own-work rolling 14-din ratio, target bible se |
| 25 | `pipeline/safe_zones.py` | 9:16 + thumbnail zone lock, box/layout jaanch, ASS margin, overlay PNG, ffmpeg preview filter |
| 26/27 | `pipeline/growth_pack.py` | YT title/desc/chapters/pinned/playlist/funnel; IG caption/hashtag tier/cover/alt/location; auto-DM sirf comment jawab mein (guard) |
| 28 | `pipeline/analytics_api.py` | CSV + YT daily/video + IG media/insights/limit, normalize, winner/flop, `pull_all()` |
| 30 | `pipeline/comment_dm_engine.py` | Classify, Hinglish draft, dedup queue, spam/abuse flag, official payload |
| 31 | `pipeline/guardrails.py` | Kill switch (env/file) + daily cap (IST) + approval lock + ledger |
| 32 | `pipeline/dry_run.py` | Private dry-run checklist runner, ffprobe spec, YT private payload, MD/JSON report |

Test: `cd pipeline && python3 -m unittest discover -s tests`
Network test mein kabhi nahi (opener mock); token/key env se hi.
