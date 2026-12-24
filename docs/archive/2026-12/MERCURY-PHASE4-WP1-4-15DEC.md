# Mercury Phase 4 WP1–4 Draft — 15 Dec 2026

ChatGPT assignment: `docs/CHATGPT-PHASE4-BULK-15DEC.md` ([PHASE4 BULK COMPLETE], Think-mode chat).
Mercury ko WP1–4 bulk ek saath diye: Snap plan/history propagation, strict per-line photo-source, voice/audio enforcement, RamTech real-demo vs concept.
Asal pipeline mein apply NAHI kiya (apply workers chal rahe the). Draft `/tmp` copy par laga kar offline probe chalaya.

## Mercury rounds aur pakdi kamiyaan

- Round 1: 40,202 token, length par kata, reasoning-narration bahut.
- Round 2 (corrected, compact): 13,863 token. Kamiyaan pakdi:
  - WP3 CRITICAL: `mix_peak` (linear 0..1) ko `bed_peak_dbfs` (dB) se compare kiya — units galat.
  - WP2c line_prompt formula 4 scene ke baad phir repeat.
  - WP2d sirf drawn-fallback par raise, hero/borrowed fallback bacha.
  - WP2e provenance model hardcoded `flux-2-klein-4b`, sha truncated, `route_file` scope mein nahi.
  - WP2b PIL missing par fail-open, geometry sirf Schnell par.
  - WP1 test galat: `orig_done` undefined, `kind` ki jagah `reel_kind`, probe mock nahi.
  - WP4 gate ka `hold` status `_blocked` mein kho jata; `ramtech_p0` mein `os` import nahi.
- Round 3 bina code ke: naam invent ho gaye (snap_flow, build_line_prompt) — reject. Seekh: corrected round mein asal code hamesha do.
- Round 4 code ke saath: 24,492 token, behtar, par phir bhi: WP1 patches gayab, route naam `ovh` likha jabki asal `ovh-sdxl` hai, WP2d cached route-unknown bacha, WP2e provenance galat jagah (`_run_reel`), WP4 real_demo file-jaanch aur direct gate gayab.

## Asal code par verified sthiti (apply batches 1–5 ke baad)

Pehle se band, repeat nahi: `probe_media` volumedetect loud gate; `quality_gate` snap draft-route (pollinations/ovh/route-unknown/hero/borrowed/drawn) block; queued RamTech CONCEPT/HOLD gate; `synth_voice` validation.
Bache asal gaps confirm hue: `_run_reel` job dict mein `snap_history` nahi jaata; `_done` result mein `snap_plan` nahi; lines pehle se hon toh plan banta nahi; `generate()` ROUTES mein pollinations/ovh-sdxl; Schnell fallback width/height nahi bhejta, geometry check nahi; `line_prompt` modulo repeat; `quality_gate` voice sirf shayari; RamTech gate direct `_run_reel` par nahi; `real_demo` flag/`visual_source` label par bharosa, file jaanch nahi; ramtech/editing drawn mockup `quality_gate` pass kar sakta hai.

## Corrected patches — copy par probe PASS (25/25)

Ye patches Mercury draft ko sudhaar kar `/tmp/p4test` copy par lagaye aur offline probe chalaya, zero network:

1. **WP1** `generation_jobs._run_reel`: job dict mein `snap_history` type-safe copy; snap channel par lines pehle se hon tab bhi `script_lines` chalega (plan bane); `_done` extra mein `snap_plan`. Probe: history andar gayi, plan result mein aaya, done.
2. **WP2a** `gen_images.generate`: pollinations/ovh-sdxl default band, sirf `REEL_FACTORY_DRAFT_ROUTES=1` par chalenge. Probe: draft route call nahi hue.
3. **WP2b** `gen_images`: `_check_geometry` PIL decode + orientation, cloudflare dono path + zhipu; Schnell payload mein width/height. Probe: square portrait par fail, portrait pass.
4. **WP2c** `reel_factory.line_prompt`: scene cycle + deterministic composition/camera/light variation. Probe: teeno kind ke 24 prompt distinct, painting-shabd nahi.
5. **WP3** `reel_factory.quality_gate`: voice shayari+bakchodi dono lazmi; `voice_line_durations` count==lines, har duration >0; `voice_offsets` badhte hue; mix_peak/bed_peak checks dono par. Probe: dono kind voice ke saath pass, bina voice fail, duration-count fail.
6. **WP4** `generation_jobs._run_reel` direct RamTech gate, hold = `_waiting("waiting", ...)`; `ramtech_p0.gate` asal screenshot/screen-record file existence lazmi, `visual_source` label akela saboot nahi, `import os`; `quality_gate` ramtech/editing mockup/drawn bg_source block. Probe: mockup hold, flag-bina-file hold, label hold, asal file ok, 72h blocked, direct `_run_reel` waiting, mockup quality fail.

Repo tests patched copy par: `test_snap_engine` + `test_ramtech_p0` pass; `test_real_photo_rules` ke 2 test fail — unke fixture `audio_meta` mein `voice_line_durations` nahi hai (asal render audio_meta mein hai, reel_factory line ~2049). Apply par fixture update karna hoga. 1 error copy mein app/deploy path na hone se, patch se sambandh nahi.

## Abhi design hi hai, probed NAHI

- **WP2d** `backgrounds()` snap missing-photo par `SnapPhotoUnavailable` raise (hero/borrowed/drawn/cached-route-unknown sab par) aur `render_with_meta`/`_run_reel` mein WAIT status mapping — Mercury design hai, copy par laga kar probe nahi hua. Abhi quality_gate baad mein block karta hai, render waste hota hai.
- **WP2e** cache provenance metadata (route ke saath model/dims/poora sha256 sidecar) — design hai, probed nahi. Model route se pakka derive nahi hota (cloudflare klein/schnell dono), isliye model ya toh generate() return kare ya `unknown` rahe.
- **WP1 blocked paths** par `snap_plan` propagation (quality/probe fail wale return) — done path probed hai, blocked path baaki.
- Song kind ka sung-vocal gate WP3 mein nahi chhua (WP7 ka hissa).

## Apply-ready hai ya nahi

Upar wale 6 corrected patches apply-ready hain (copy-probe 25/25), shart: apply batch 6 `reel_factory.py` ko saath-saath badal raha tha (md5 session ke beech badla), isliye apply se pehle asal file dobara padh kar splice karna, andha copy nahi. WP2d/WP2e/blocked-path abhi draft design hain.

## Agla hissa

Phase 4 WP5–8: FrameWala actual effect application, whisper/pacing QA, song_video/media_probe acceptance, thumbnail quality enforcement. Uske baad WP9–12 template contract, generation_jobs common gate, nightly handoff, app status display.

Kuch post/deploy/push nahi hua, posting taale band, koi live provider call nahi.
