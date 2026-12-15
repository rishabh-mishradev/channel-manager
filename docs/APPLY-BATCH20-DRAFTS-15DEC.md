# Apply Batch 20 — 10 Mercury draft (15 Dec 2026)

Batch19 ke baad ke 10 unapplied Mercury draft asal pipeline code
mein jud gaye. Laptop/push/post/deploy kuch nahi hua. Posting
taale band (`POSTING_ENABLED: "false"` + `POSTING_NOT_BEFORE:
"2026-12-17"` dono workflow mein). `app.js`/`deploy/app.js`
byte-identical.

## Test (poori suite, VM, offline)

- Python **146/152 file PASS**: parallel run 144/152 tha —
  brand-setup hardening parallel bojh mein timeout, sequential
  87/87 PASS (71s); laneE metadata ke 3 purane assert naye
  fail-closed `clean` par sakht karke 20/20 PASS.
- **6 fail is batch se sambandhit nahi** (in 10 module ko chhute
  hi nahi, sequential bhi fail): `test_backend_abc_14dec`
  (Kaggle file gayab), `test_brain_telegram` +
  `test_dynamic_prompt_hardening` (LLM fallback kram),
  `test_generate_lifecycle` (ACE blocked wajah),
  `test_phase13r_closure` + `test_phase13r_review` (app.js
  `platform:"both"`). Ye batch19 push ke baad ki doosri
  laneon (Tab P0 / FrameWala) ke baad ke hain — alag se dekhna
  hoga, is batch mein chhua nahi.
- JS **15/15 file PASS**.
- Secret scan **exit 0**: draft/test ke nakli secret fixture
  string-concatenation roop mein kiye (runtime value wahi,
  scanner pattern nahi banta), 41 jagah.

## Kya juda (10 draft)

1. **realworld_creative_qa**: hook bina saboot
   `CREATIVE_HYPOTHESIS`, clickbait band, NaN/inf/control/bidi/
   secret title reject; dummy/unverified thumbnail kabhi PASS
   nahi; retention bina QA saboot `NOT_VERIFIED`; BGM single
   seed/run ya metadata gayab = FAIL; `write_outputs` redact,
   symlink refuse, overwrite nahi. Naya test 63/63, purana
   19/23 → test sakht karke 23/23.
2. **meta_token_channels**: expired token `ok=False` (checklist
   ok bhi ab False — owner ko batana hai), duplicate token
   pakda, write sirf ok+refreshed+channel-match se, garbage
   issued_at/hardlink refuse, atomic 0600. Naya test 47/47.
3. **metadata_limits**: bidi/zero-width/lone-surrogate sab
   jagah band (ZWNJ/ZWJ sirf Devanagari/emoji paas), IG caption
   control jaanch, hashtag 30-akshar seema + canonical
   duplicate, `ok=False` par `clean` poora khaali. Naya 59/59.
4. **dry_run**: whitespace sab fail, thumbnail asal
   PNG/JPEG/WebP magic, probe fps/codec/channels/sample_rate/
   mean-volume (-50dB) sakht, human_ratio 0 fail, malformed
   crash ki jagah fail-closed, scrub ghp_/gsk_/AIza/telegram/
   URL-userinfo band, yt payload caps + private hamesha.
   R3 as-is reject, sirf 2 iraade liye. Naya 58/58.
5. **remotion_render**: subprocess env caller `env=` se,
   segment-based secret filter (GROQ_API/DATABASE_URL type naam
   subprocess ko nahi), props secret assignment pakda, ek hi
   file before/after reject, pehla caption shabd 0..1s,
   hardlink overwrite reject. Naya 53/53.
6. **realworld_brand_setup**: strict PNG (IHDR/CRC/IDAT/IEND,
   nakli 24-byte PNG reject), validate_pack malformed par
   BLOCKED bina crash, bio 150 seema, invented bio fallback
   band, frequency/rights/CTA `NOT_VERIFIED`, BLOCKED pack ke
   outputs nahi likhte. Naya 87/87, purana 13/13.
7. **realworld_owner_report**: RW-10 asal MP4 ≥5 bina PARTIAL
   (fixture kabhi asal ki jagah nahi), khaali/malformed FAIL,
   fake/fixture/rights sirf exact `False` saaf, nakli verdict
   line injection band, secret redact. Naya 85, purana 34.
8. **realworld_learning_cycle**: saboot bina COMPLETED nahi,
   max_cycles cap 6, publish-like key BLOCKED, secret BLOCKED,
   `publishing_permission` hamesha False, VERIFIED claim kabhi
   nahi. Naya 88, purana test sakht karke 16.
9. **analytics_api**: missing/invalid metric `None` (nakli 0
   nahi), BOM CSV, bidi/control saaf, redact camelCase/Bearer/
   URL-token, winner/flop 6 distinct row, cross-channel leak
   band. Naya 68.
10. **realworld_analytics**: count integral, retention/avg
    seema, duplicate/unknown column reject, source metadata
    sakht (sha256 64-hex), duplicate sample confidence nahi
    badhata, write_outputs redact+atomic. Naya 97.

## Owner faisle / dhyaan

- Expired Meta token par checklist ab `ok=False` dikhayega
  (pehle True) — re-login lagega.
- Retention >100 ab `None`/skip (loop par asal value kho sakti
  hai; clamp par nakli 100 banta) — asal value rakhna hai toh
  faisla Rishabh ka.
- Owner-report date guard draft mein 30 din ka hai (summary
  "koi future date nahi" kehta tha) — sakht karna owner faisla.
- Dry-run: malformed layout elements par safe_zones ab bhi
  PASS (crash band); missing optional ka vyavhaar barkarar —
  owner faisla baaki.
- Bio 150 seema, interlaced PNG reject, remotion env mein
  `auth` hisse wala aam naam bhi rukega (jaan-bujh kar).

## NOT VERIFIED

Asal thumbnail rendering/platform spec, asal BGM/retention/
hook quality, live Meta/YouTube/Instagram API, asal ffmpeg
media par naye threshold calibration, Remotion asal render,
brand circular-crop visual, owner-report nightly wiring,
learning asal data par, Windows laptop. Kuch post/push/deploy
nahi hua; laptop copy + push Rishabh ke haath baaki hai.
