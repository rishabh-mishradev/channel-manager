# Workflows jaanch + fix — 16 Dec 2026

Repo mein 6 workflow files hain (52 runs honge, files 6):
ace-song, checklist-ops, deploy-chotu-worker, deploy-pages
(deploy-channel-manager), nightly, tests.

## Fix kiye (asal error)
1. **Node 20 actions** — checkout@v4/setup-python@v5/setup-node@v4/
   upload-artifact@v4 Node 20 runtime par the (runner se Node 20
   hat chuka, har run warning/risk). Pehle Node-24 majors par:
   checkout@v5, setup-python@v6, setup-node@v5, upload-artifact@v6.
   tests.yml node-version 20 -> 22 (20 EOL).
2. **tests.yml JS glob** sirf tests/*.test.js tha —
   chotu-worker-hardening .test.mjs CI mein chalta hi nahi tha.
   Ab dono glob.
3. **tests.yml unpinned pillow/numpy** — ab requirements-render.txt
   (nightly wale pin) + pyyaml==6.0.2.
4. **ace-song branch guard gayab tha** — dispatch kisi branch se
   HF/Kaggle secrets ke saath chal sakta tha. Baaki workflows jaisa
   main-only guard joda.
5. **Stale artifact saboot** — repo mein padi purani
   checklist-report.json / nightly-pack.json / nightly-summary.json /
   output/ace_step_test manifest fail run par bhi fresh artifact
   bankar upload ho sakti thi, MP4 probe purana summary padh sakta
   tha. Teeno workflows mein run shuru mein purani file hatayi.
6. **deploy-chotu-worker order** (parallel lane se pehle hi sudhra
   mila, verify kiya): pehle Deploy, phir Set secrets — pehla
   deploy 'No access to the specified resource' par atka tha.

## Jaancha, sahi mila (badla nahi)
- YAML sab 6 OK, bash syntax sab run blocks OK, referenced scripts
  maujood, permissions contents:read, concurrency, persist-
  credentials false, posting taale band (false + 2026-12-17).
- deploy-pages paths filter sahi hai — jin commits par deploy nahi
  chala, unmein deploy files badli hi nahi thi.

## Owner kadam (code se fix nahi hoga, run laal rahega tab tak)
- deploy-chotu-worker preflight: CHOTU_OWNER_EMAIL +
  SUPABASE_ANON_KEY GitHub secrets (abhi set verified nahi) +
  Cloudflare token ko Workers Scripts Edit permission.
- checklist-ops: META_TOKEN_ISSUED_AT secret (fail-closed iraada,
  missing par roz laal).
- Supabase schema live apply (generation_jobs PGRST205 jad).

## Test
Workflow contract tests 7/7 PASS, JS guard PASS, .mjs test PASS,
secret scan workflows PASS. Push nahi kiya — laptop copy/commit/
push baaki (Batch23-26 ke saath).
