# Asal MP4 saboot raasta — 14 Dec 2026

## Jad jo mili (kyun "success" par bhi reel nahi banti thi)
1. Queue khaali ho toh nightly kuch render hi nahi karta tha — run
   success, MP4 zero. Yahi ChatGPT/Tab QA ka asal sach tha.
2. Reel ban bhi jati toh post READY stage par nahi jata tha —
   Approval player mein dikhta hi nahi.
3. Supabase storage bucket `media-temp` na ho toh media_url kabhi
   nahi banta tha (schema.sql haath se chalana padta tha).
4. `service_role` ko app_state par GRANT nahi tha — asal run #1
   isi par 403 fail hua tha (grant haath se diya gaya).

## Jo joda
- `ENSURE_REEL_JOB` (sirf workflow_dispatch): queue mein reel job
  na ho toh Rishabh ki shayari par ek test-reel job seed (din mein
  ek, done ho toh dobara nahi). Schedule par band.
- Done job + media_url => post `READY` (Approval player).
- Bucket na ho toh backend khud private bucket bana kar retry.
- schema.sql mein service_role grants pakke.
- Workflow mein ffprobe saboot-gate: dispatch run par asal MP4
  artifact mein na ho toh run FAIL.

## Saboot (asal, is session mein)
- Local render: 1080x1920 H.264 + AAC, 8.17s, 3.7 MB MP4 bana
  (RamTech drawn-mockup route, bina network).
- Tests: pipeline 14/14 file pass, naye working-reel-proof 4/4.
- Laptop commit `7ed5e5c` (Rishabh naam). Push Rishabh karega.

## Jo abhi bhi saboot se baaki hai (jhooth nahi)
- GitHub Actions par asal run: push ke baad Run workflow dabane par
  hi pata chalega. Snap shayari reel ko runner par Cloudflare FLUX
  photo + Edge TTS awaaz chahiye; quality gate rok de toh status
  blocked + wajah state mein aayegi, MP4 artifact mein phir bhi
  hoga, par READY nahi hoga.
- Gaana (ACE-Step HF free): code juda hai, asal gaya gaana abhi ek
  bhi nahi bana. Anonymous try fail hue (Space error, ZeroGPU
  quota). HF_TOKEN secret se ace-song workflow chalane par hi asal
  jaanch hogi; quota ~5 min GPU/roz, pakka vaada nahi.
- Posting dono taale band (16 Dec + final OK), kuch post nahi hua.
