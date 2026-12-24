# Apply batch 2 — Defect 4 creative/silent-audio (15 Dec 2026, VM copy)

Pehla batch: `docs/APPLY-BATCH-15DEC.md` (Defect 1/2/7/3/5). Ye dusra
batch Defect 4 ke apply-ready drafts ko asal pipeline mein splice karta
hai. Laptop repo abhi chhua nahi; posting taale band; koi network/post/
deploy/push nahi hua.

## Asal pipeline mein applied (verify karke)
- `pipeline/media_probe.py`: poori hardened file (volumedetect loudness
  gate, malformed ffprobe fail-closed, max/mean_volume_db keys, CLI
  barkarar).
- `pipeline/dry_run.py`: `probe_media` loudness gate + `import re`.
- `pipeline/clip_engine.py`: poori hardened file (concat_clips missing/
  silent audio loud fail, apply_loudnorm silent/nan/inf block) +
  `word_caption` alias (purana template naam, caller compatibility).
- `pipeline/generation_jobs.py`: `_run_song` loud-block, `_run_image`,
  `_flux_bg`, `_run_thumbnail`, `make_prompt_thumbnail`, `_run_reel`,
  `_run_template` (+`import math`), `run_job`, `run_queued_jobs`,
  `_download_media` (SSRF/private-IP/size gate).
- `pipeline/reel_factory.py`: audio_path diya ho toh missing/silent par
  ValueError, music-bed fallback band.
- `pipeline/song_video.py`: probe_audio strict ok/duration gate.
- `pipeline/whisper_captions.py`: caption_video silent/missing audio
  error, valid audio mux, `audio` key mein label.

## Draft ki kamiyaan jo splice par sudhaari (andha nahi lagaya)
1. `_run_song` draft mein `limit=40` aur `_run_reel` draft mein
   `limit=6` wapas tha — dono `limit=None` kiye, warna Defect 5
   (poori lyrics) ulta ho jata.
2. `run_queued_jobs` draft `env=None` par `{}` kar deta tha — purana
   contract `dict(os.environ)` wapas rakha.
3. `run_queued_jobs` ALLOWED mein `rendered` gayab tha — asal
   lifecycle status joda (test_generate_lifecycle ne pakda).
4. clip_engine naye registry mein `word_caption` naam gayab tha —
   alias joda, warna caption template toot-ta.
5. song_video draft `problems` join non-string par crash karta —
   `str(p)` kiya.
6. caption draft `audio` key mein asal path deta tha — label kiya.
7. `test_tab_followup.py` khaali file ko ready maan raha tha — asal
   file ke saath sudhaara (zero-byte ab ready nahi, yahi hardening hai).
8. `run_queued_jobs`/`run_job` ALLOWED mein asal lifecycle status
   (`rendered`, `WAITING_FOR_FREE_GPU/QUOTA`, `running`, `uploaded`)
   gayab the — jode (test_generate_lifecycle + test_tab_qa ne pakda).
9. Queue limit ginati badli hui thi (channel-blocked job seema nahi
   khaate the) — purana contract wapas: seema ke baad wale queued +
   wajah, chahe channel galat ho.
10. Broll-clip poori file ne purane concat/loudnorm loud-block gira
    diye the: loudnorm silent pass ho raha tha, concat silent audio
    pass, missing clip naam gayab. Corrected loudnorm dobara splice,
    concat audio volumedetect gate, missing naam wapas.
11. Caption draft sirf has_audio dekhta tha — silent track pass ho
    raha tha. Volumedetect loudness gate joda (probe_audio video file
    par loudness nahi deta, isliye seedha volumedetect).

## Tests (offline, sab asal run)
- Naya `pipeline/tests/test_defect4_apply_batch2_15dec.py`: **17/17 PASS**
  (silent/loud probe, dry_run, concat missing, loudnorm silent,
  caption silent/missing, reel_factory/song_video missing audio,
  download private-IP/http block, queue env=None, _run_song silent
  blocked bina fallback).
- `test_backend_def.py` 30/30, `test_backend_abc_14dec.py` 17/17,
  `test_generate_lifecycle.py` 11/11, `test_master_checklist.py` 18/18,
  `test_tab_qa_backend.py` 47/47, `test_tab_followup.py` 6/6,
  `test_song_two_mp4.py` PASS (long+teaser asal render+ffprobe),
  `test_song_video.py` PASS, `test_frontend_backend_milan.py` 15/15,
  `test_working_reel_proof.py` 5/5, `test_upload_telegram_broll.py`
  12/12, `test_reel_factory.py` 6/6,
  `test_defect_apply_batch_15dec.py` 19/19, `test_posting.py` 18/18.
- Beech mein 4 asal regression mile aur theek hue (upar 8-11); antim
  run mein upar wale sab pass.

## Ab bhi draft / baaki
- Defect 6 Supabase CAS: ab bhi draft, caller integration adhoora.
- Baaki `MERCURY-DEFECT4-*-GATE` hardening drafts (posting/ig/yt/token/
  media_host/analytics/supabase-storage/asset-kaggle/nightly/brand/
  formats/manifest/checklist/commentdm/growth/effect/framewala/
  safezones/pacing/novelty/trends/broll_mockup): draft hi hain.
- Phase 2/3 runtime: nahi.

## Laptop copy list (is batch se)
`pipeline/media_probe.py`, `pipeline/dry_run.py`,
`pipeline/clip_engine.py`, `pipeline/generation_jobs.py`,
`pipeline/reel_factory.py`, `pipeline/song_video.py`,
`pipeline/whisper_captions.py`, `pipeline/tests/test_tab_followup.py`,
`pipeline/tests/test_defect4_apply_batch2_15dec.py`
(+ pehle batch ki 6+1 files, agar abhi tak copy nahi hui).
Phir laptop par tests, Rishabh ke naam commit, Rishabh khud push,
exact-SHA CI. Posting 17 Dec 2026 se pehle nahi, tab bhi final OK par.
