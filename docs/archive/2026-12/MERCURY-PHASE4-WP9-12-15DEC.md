# Mercury Phase 4 WP9–12 Draft — 15 Dec 2026

ChatGPT assignment: `docs/CHATGPT-PHASE4-BULK-15DEC.md`. WP5–8: `docs/MERCURY-PHASE4-WP5-8-15DEC.md`.
Mercury ko WP9–12 bulk ek saath diye: template/common render QA, generation_jobs common
gate/result propagation, nightly handoff/quota WAIT, app truthful status, plus song
vocal_verified/lyric_alignment_verified asal jaanch wiring. Asal pipeline mein apply NAHI
kiya. Sudhaare patches `/tmp/wp912` copy par laga kar offline probe chalaya, zero network.

## Mercury rounds aur pakdi kamiyaan

- Round 1 (8,919 token): anchor invent, `from . import` relative import galat (pipeline flat
  import hai), probe shape invent, status naam invent (`hold`/`error`/`intermediate`
  generation_status mein), `_run_template`/`run_job` ka asal shape galat.
- Round 2 asal code ke saath: length par kata (21,393 token, jawab adhoora).
- Round 3 do hisso mein (WP9+song 8,843 token, WP10–12 14,317 token): kaam ka, par kamiyaan —
  remotion dry_run par bhi title maangta aur render ka dry_run/error dict ignore karke
  file daava karta; `mp.get("has_audio")` probe_media mein hai hi nahi (asal `ok`);
  quality_gate song return shape galat (`{status,reason}` asal `{ok,reasons,...}` hai);
  `_verify_song_vocals` probe_media (MP4) use karta, transcribe return dict hai list nahi,
  shabd-milan ulta (transcript shabd lyrics mein) aur alignment jaanch adhoori;
  WP11 on_status raasta invent (`result["on_status_error"]` kahin banta nahi).
  Isliye final patches Mercury draft ko sudhaar kar Muse ne copy par splice kiye.

## Asal code par verified sthiti

Pehle se band, repeat nahi: WAITING_* auto-requeue band (quota nahi jalega), ramtech gate
queue+direct, probe_media/probe_audio volumedetect loud gate, song do MP4 alag sha.
Bache asal gaps confirm hue: `_tpl_remotion` asal Remotion bulata hi nahi, hook_card nakli
render; silent template `_run_template` mein done; `run_job` done par sirf file exists;
`_row` summary mein probe/quality/vocal flag girte hain; nightly alert waiting nahi ginata,
pehla upsert fail ho tab bhi `synced: True`; app genLifecycle lowercase ke baad uppercase
compare (be-kaar shart), waiting/qa_failed/hold naam nahi, done+READY bina media Ready;
song `voice: True` daava bina saboot, quality_gate song voice jaanchta hi nahi;
`_run_template` kw mein `demo_name` hi nahi tha (ramtech_demo hamesha blocked).

## Corrected patches — copy par probe PASS (11/11 + JS 6/6)

1. **WP9** `clip_engine._tpl_remotion`: asal `remotion_render.render(composition, props,
   out_mp4, env)`; dry_run/error = RuntimeError wajah ke saath, nakli file/hook_card nahi.
2. **WP9** `clip_engine.render_template`: result mein `qa` manifest {audio_expected,
   audio_ok (probe_media ok se), width, height, duration, final_or_intermediate, status};
   ramtech_demo/silent = waiting/intermediate, audio fail = blocked.
3. **WP9** `generation_jobs._run_template`: silent/concept template `_waiting("waiting")`,
   done nahi; `demo_name` kw field joda.
4. **Song wiring** `generation_jobs._verify_song_vocals(audio_path, lines, env)`:
   probe_audio loud gate + transcribe_words shabd-milan ratio ≥0.60 = vocal_verified,
   word timing badhta/duration andar = lyric_alignment_verified; fail = dono False + wajah.
   Song raaste mein render se pehle job mein flag, pass na ho toh waiting + wajah.
   `song_video` audio_meta voice/flag job se, hardcoded True band. `reel_factory.
   quality_gate` song mein dono flag lazmi.
5. **WP10** `run_job` common gate: reel/template MP4 probe_media ok, song probe_audio,
   thumbnail/image png/jpg magic; fail = blocked, file/artifact/probe barkarar.
6. **WP10** `_row` summary: probe/quality/qa/vocal_verified/lyric_alignment_verified/
   snap_plan/variety propagation, caller summary row bhi.
7. **WP11** `nightly_run`: summary waiting_count + waiting_reasons, telegram alert mein
   waiting ginati, pehla upsert fail ho toh `synced: False` sach.
8. **WP12** `app.js` genLifecycle: lowercase bug sudhaara, Waiting/QA Failed/Hold naam,
   done bina media Ready nahi. deploy/app.js par wahi patch apply samay.

Probe: hook qa waiting, silent template waiting, ramtech demo waiting, remotion dry raise +
nakli file nahi, song gate unverified block/verified pass, vocal stub verified, transcribe
fail unverified, silent song blocked, run_job silent reel blocked — **11/11 PASS**.
JS genLifecycle **6/6 PASS**. Repo `test_song_video` copy par PASS print ke baad
`.github/workflows/nightly.yml` copy mein na hone se ruka — patch se sambandh nahi.

## Caller impact — apply se pehle jaancho

- Silent template (hook_card/ken_burns bina audio) ab done nahi, waiting rahega — final
  reel ke liye audio lazmi hai, ye jaan-boojh kar hai. Preview chahiye toh alag raasta.
- Gaana tab tak waiting rahega jab tak transcribe jaanch pass na ho; Whisper quota/route
  na mile toh wajah ke saath waiting, preview-ready nahi. Asal ACE gaane par jaanch
  NOT VERIFIED (stub se probed hai).
- `run_job` gate har done MP4 par probe_media chalata hai — dheema par sachcha; thumbnail
  sirf magic jaanch hai, asal quality `_run_thumbnail` ki hai.
- on_status upsert fail ab bhi generation_jobs mein nigla jata hai; summary tak raasta
  Mercury draft mein invent tha, is draft mein nahi lagaya — alag kaam hai.

## Apply-ready hai ya nahi

Upar wale 8 corrected patches apply-ready hain (copy-probe 11/11 + JS 6/6), shart: apply
workers saath file badal rahe hon toh apply se pehle asal file dobara padh kar splice
karna, deploy/app.js par WP12 patch dohrana. Asal gaane par vocal jaanch NOT VERIFIED.

## Agla hissa

Phase 4 acceptance gates P4-A..P4-O ka hisaab, on_status fail propagation, asal ACE
gaane par vocal/alignment jaanch, exact-SHA CI. Phase 4 isse complete nahi hai.

Kuch post/deploy/push nahi hua, posting taale band, koi live provider call nahi.
