# Mercury Phase 4 Acceptance Hisaab — 15 Dec 2026

Assignment: `docs/CHATGPT-PHASE4-BULK-15DEC.md` §16 gates P4-A..P4-O.
Draft saboot: `MERCURY-PHASE4-WP1-4-15DEC.md` (25/25 copy-probe),
`MERCURY-PHASE4-WP5-8-15DEC.md` (28/28), `MERCURY-PHASE4-WP9-12-15DEC.md` (11/11 + JS 6/6).
Mercury se gate hisaab + on_status draft karwaya (10,172 token), phir Muse ne asal code/saboot
se verify karke 4 verdict sudhaare (neeche nishaan) aur on_status patch sudhaar kar copy par
probe kiya. Asal pipeline apply NAHI kiya. Kuch post/deploy/push nahi, posting taale band.

## Sach pehle

Phase 4 ke WP1–12 patches abhi **draft hain, asal pipeline mein apply nahi hue** — grep se
confirm: `vocal_verified`, `_verify_song_vocals`, `caption_qa`, `validate_audio_signal`
asal `pipeline/*.py` mein maujood nahi. Apply batches 1–6 + Defect6 CAS lage hain, par unmein
Phase 4 WP patches shamil nahi. Isliye koi gate PASS nahi ho sakta: copy-probe pass = PARTIAL.

## Gate-by-gate verdict

| Gate | Verdict | Saboot | Baaki |
|---|---|---|---|
| P4-A Engine/caller audit | PARTIAL | ChatGPT audit + WP1–12 verified gaps; grep se missing wiring confirm | Apply ke baad dobara audit |
| P4-B Snap shayari/comedy asal render | PARTIAL | 14 Dec shayari reel READY app mein chali (pre-patch); comedy asal render aur post-patch render nahi | Post-patch shayari + comedy render |
| P4-C Real song + dono MP4 | PARTIAL | Kaggle take1 MP3 maujood, Rishabh ko sahi laga; do-MP4 alag sha + probe asal pipeline mein; post-patch dono MP4 verify nahi | Post-patch long+teaser render + sha/probe |
| P4-D Per-line provenance, banned fallback band | PARTIAL* | WP2a draft-route band, WP2b geometry, WP2c distinct prompt probed; WP2d WAIT-raise + WP2e provenance sidecar sirf design | WP2d/2e probe + apply |
| P4-E RamTech demo vs mockup HOLD | PARTIAL | Queued CONCEPT/HOLD gate asal pipeline mein; direct gate + file-jaanch WP1–4 draft mein probed, apply nahi | Apply + asal demo/HOLD saboot |
| P4-F FrameWala input→edit output | NOT VERIFIED | Effect manifest + before_after same-file/silent reject draft-probed; asal input se edit output ka saboot nahi | Asal jodi par render saboot |
| P4-G Voice/audio waveform | PARTIAL | probe_media/probe_audio loud gate asal pipeline mein; vocal stub-probed; asal gaane par neeche jaanch | Asal vocal/lyric jaanch (NOT VERIFIED, neeche) |
| P4-H Captions/timing | PARTIAL | caption_qa + caption_video draft-probed (WP5–8); asal code mein nahi | Apply + asal render par QA |
| P4-I Thumbnail format/safe-zone | PARTIAL* | WP5–8: contrast ≥4.5, font raise, badge/cta, title_box, teeno channel A/B render copy-probe pass; apply nahi | Apply + asal thumbnail saboot |
| P4-J Template renderer | PARTIAL | Template QA manifest + silent=waiting draft-probed; Remotion asal render NOT VERIFIED (dry-run hi) | Apply + asal Remotion render ya band ghoshna |
| P4-K Phase 3 novelty/privacy/lifecycle | PARTIAL | RamTech privacy gate hai; Phase 3 draft bulk1/2 apply-ready nahi, reservation/CAS wiring baaki | Phase 3 apply + integration |
| P4-L Provider quota/₹0 routing | PARTIAL* | WAITING_FOR_FREE_QUOTA/GPU + auto-requeue band asal pipeline mein; eligibility/quota asal jaanch NOT VERIFIED; draft-route band patch apply nahi | Apply + eligibility jaanch |
| P4-M Offline regression + fault injection | PARTIAL | Apply batches ke test pass; Phase 4 patches ke saath poori suite nahi chali; test_real_photo_rules 2 fixture fail (voice_line_durations) | Apply ke baad poori suite + fixture sudhaar |
| P4-N Exact-SHA CI | FAIL | VM copy git repo nahi; aaj laptop push/CI nahi hua (Rishabh ne saaf kaha) | Laptop copy/commit, Rishabh push, exact-SHA CI |
| P4-O Real-artifact + approval eligibility | FAIL | Pre-patch artifact hai; post-patch koi asal render Approval mein nahi gaya | Post-patch render Approval player mein chalao |

\* Mercury ne P4-D/P4-I ko NOT VERIFIED aur P4-B/P4-L ko FAIL kaha tha — saboot ke hisaab se
sudhaara: WP2a–c aur thumbnail probe maujood hain (PARTIAL), pre-patch reel aur WAITING
vyavhaar maujood hai (PARTIAL). Kul verdict par asar nahi.

**Kul verdict: NOT ACCEPTED.** 0 PASS, 12 PARTIAL, 1 NOT VERIFIED, 2 FAIL. Phase 4 complete
nahi hai; sabse badi wajah patches ka apply na hona, phir post-patch asal render aur CI ka na hona.

## on_status fail propagation — draft + probe PASS (4/4)

Asal kami confirm: `run_queued_jobs` mein dono `on_status(state)` call `except: pass` se
nigle jaate hain; caller nightly ka Supabase CAS upsert hai, fail chhup jata hai, summary
jhootha saaf dikhta hai.

Mercury draft ki kamiyaan pakdi: (1) error `state["on_status_error"]` mein rakha — state
Supabase app_state mein upsert hota hai, gandagi jaati; (2) row anchor invent
(`row = _row(...)`, asal `summary.append(_row(...))` hai); (3) probe helper ki copy thi,
asal code test nahi hua, secret-redact probe us helper se fail hota.

Sudhaara patch (copy par laga, asal pipeline nahi):
1. `_row(..., on_status_error="")` param + dict field `_redact()` se.
2. Job loop mein local `_on_status_error = ""`; pehla (running-mark) fail record hota hai,
   job aage badhta hai (abort par duplicate uthaane ka khatra; final upsert poori state
   bhejta hai isliye pehla fail final success se bhar jata hai).
3. Final call ok ho toh error saaf (sach mein sync ho gaya); fail ho toh
   `Type: message[:200]` redacted record, status done barkarar par error row mein dikhta hai.
4. Final `summary.append(_row(..., on_status_error=_on_status_error))`.

Probe asal `run_queued_jobs` par (fake ACE submitter, offline): dono fail + secret →
`done`, error `'RuntimeError: upsert fail token=[REDACTED]'`, state ganda nahi;
pehla fail dusra ok → error saaf, 2 call; dono ok → saaf; dusra fail →
`'ConnectionError: final upsert timeout'` — **4/4 PASS**. Caller signature nahi toota.
Note: nightly summary consumer ko `on_status_error` dikhana hoga, warna error sirf row mein
rahega — apply ke saath woh chhota hissa bhi.

## Asal gaane par vocal jaanch — offline jo hua, jo NOT VERIFIED

Fixture `output/kaggle_ace/take1-roman-hi.mp3` par asal offline jaanch (15 Dec):
ffprobe mp3, 48000 Hz, 2 channel, 60.0s, 1,441,196 bytes; volumedetect mean −18.2 dB,
max −1.6 dB (silent nahi, clipping nahi); sha256
`71d55597b9f47abab7263894c9dc58f3a65ed1f380d88240f4e84a2e5e54d9fd`.

**NOT VERIFIED saaf:** lyric shabd-milan, sung-vs-TTS, pronunciation — faster-whisper
installed nahi, Groq network istemal mana hai, isliye `_verify_song_vocals` ka transcribe
hissa asal gaane par nahi chala. Rishabh ka "pehla take sahi laga" manav jaanch hai, offline
metric nahi. Ye jaanch tab hogi jab local ASR mile ya Rishabh network jaanch ki ijazat de.

## Apply-ready hai ya nahi

on_status sudhaara patch apply-ready hai (copy-probe 4/4), shart wahi: apply se pehle asal
file dobara padh kar splice, nightly summary mein error display jodna. Phase 4 kul mila kar
apply-ready **nahi** hai jab tak WP1–12 apply + poori suite + post-patch asal render +
exact-SHA CI na ho.

## Agla hissa (apply order)

1. WP1–4 → WP5–8 → WP9–12 patches asal pipeline mein splice (har baar asal file dobara padh kar), saath on_status patch + nightly error display, test_real_photo_rules fixture sudhaar.
2. Poori offline suite applied tree par.
3. Post-patch asal render: shayari + comedy + song long/teaser, Approval player saboot.
4. Laptop copy/commit (Rishabh ke naam), Rishabh khud push bole tab, exact-SHA CI.
5. Phir P4-A..O dobara verdict; Phase 3 integration aur asal vocal jaanch alag lane mein.

Kuch post/deploy/push/network/secrets nahi hue, posting taale band hain.
