# Apply Batch28 — 2 Mercury drafts (15 Dec 2026 raat)

Har draft asal code se milaya; invented/galti wala hissa saboot ke saath
reject. Posting taale band (`POSTING_ENABLED: "false"`,
`POSTING_NOT_BEFORE: "2026-12-17"`). Laptop/push/deploy/post/network
kuch nahi.

## Kya juda (asal gap)
1. **Retention curve learning** (`pipeline/analytics_learning.py`):
   pehle sirf scalar `retention` median <40 par generic
   `retention_low` banta tha — log kis second par gaye, pata hi nahi
   tha. Ab `_clean_retention_curve` + `_find_drop_point` (pichhle
   point se >30% relative drop) + `detect_weaknesses` mein
   `retention_hook_low` (median drop ≤2s) / `retention_pacing_low`
   (≤10s) / `retention_value_block_low` (>10s), aur `_EXPERIMENT`
   mapping bhi (draft ne chhod diya tha, fallback generic tha).
   Curve post par ya `metrics` dict mein — dono jagah se, par
   missing/galat curve = `None`, kabhi 0/`[]` nahi; ek bhi point
   galat (bool/string/NaN/inf/>100/non-increasing second) = poori
   curve reject. Scalar `retention_low` apni jagah chalta hai.
   Confidence purana niyam: n≥6 `ok`, warna `low`; status
   `IDEA_ONLY`, `publishing_permission` hamesha False.
2. **Best-time recommendation** (`pipeline/best_time.py`, naya):
   `recommend_best_time(channel, history)` advisory-only — asal post
   shape par: channel key `snap`/`ramtech`/`editing`, aware
   `posted_at` → IST 2-ghante slot, engagement
   `(likes+comments+shares)/views` (realworld_analytics wala
   formula). Kul valid ≥30 (`CONFIDENT_SAMPLE`) aur slot sample ≥6
   (`MIN_SAMPLE`) tabhi top-3 suggestion; warna `ok=False` + wajah
   + exclude-ginti (other-channel/bad-time/missing-metric/malformed).
   Input/`scheduleDate` kabhi mutate nahi, post kabhi nahi.

## Draft daave jo galat nikle (code saboot, reject)
- **Retention curve ka source** — repo mein curve ka koi producer
  nahi: `analytics_api.normalize_rows`/`apply_metrics_to_posts` sirf
  scalar `retention` dete hain, `retention_curve` kahin exist nahi
  karta tha. Isliye sirf fail-closed ingest joda, source ka daava
  nahi. Draft ki line 320-323 asal mein 325-327 hai (shift).
- **Draft retention test 3** `[(0,100),(1,98),(15,70)]` →
  `retention_value_block_low` galat: uske apne >30%-from-prev niyam
  par 70 !< 98×0.7=68.6, drop hai hi nahi. Test (15,60) se sudhara,
  exactly-30% drop par trigger-na-hona bhi test hai. Draft ka
  `_find_drop_point` malformed curve par crash karta — sakht
  validation joda. Pacing fix "pacing slow karo" ulta tha —
  "pacing tez karo" rakha.
- **Best-time channel naam** `SnapBakchod`/`RamTech Labs`/`FrameWala`
  invented shape: asal code har jagah key hai
  (`analytics_learning.CHANNELS`, `supabase_sync.CHANNEL_NAMES` ke
  keys, `channel_manifest.CHANNELS`, generation_jobs ki jaanch).
  Draft function har asal post reject karta. Display naam ab
  `invalid_channel` hai, test ke saath.
- **Best-time history `{timestamp, engagement}`** invented:
  `engagement` field kahin nahi, aur draft ka
  `entry.get("engagement", 0)` missing ko fake 0 banata tha — band.
  Asal `posted_at` + scalar metrics se formula banaya; missing
  metric exclude+ginti. Naive timestamp draft seedha bucket karta
  tha (UTC/IST ghul jata) — ab naive exclude, aware ko IST convert.
  `scheduleDate` fallback nahi (iraada ≠ asal post samay).
- **Draft best-time test galtiyaan**: 35 mein 1 malformed par
  `bad_timestamps` expect tha par draft code 34 valid par `ok=True`
  deta (code/test takraav) — ab exclude+ginti saaf dikhta hai.
  "Sab zero engagement par bhi suggestion" reject: asal 0 = signal
  nahi, `no_engagement_signal`. Ek-post wala slot jeet sakta tha —
  slot minimum 6 joda. `avg_engagement` round-2 (0.0123→0.01)
  jaankari khata tha — round-6 rakha.
- **generation_jobs integration** (`_analytics_history` call line
  3167 se pehle) reject: woh variable/source exist nahi, UI caller
  bhi nahi; posting path mein dead advisory call taale ke paas
  jokhim hai. Module standalone hai, caller wiring NOT VERIFIED.

## Test
- Naya `pipeline/tests/test_apply_batch28_15dec.py` 42/42 PASS
  (retention 25 + best-time 16 + posting taale 1).
- Related PASS: analytics_learning hardening, analytics_api
  hardening, analytics_map_apply, channel_manifest hardening
  (101/101), posting hardening, nightly_pack hardening.
- Secret scan exit 0 (binary skip warnings purane).

## NOT VERIFIED
- Retention curve ka asal producer (YT/IG API se curve aata hai ya
  nahi, kis shape mein) — jab source judega tab ingest shape
  dobara milana hoga. 30% drop threshold aur 2s/10s seema asal data
  par calibrated nahi, provisional hain.
- Best-time ka caller/UI (suggestion owner ko kahan dikhega),
  asal posted history ka volume (30+ valid post kab honge), aur
  slot/engagement threshold asal data par calibration.
- Live/CI/laptop kuch nahi chala — sirf local test.

## Batch28 poora saar (sab 10 draft)
Visual-review producer, rights journal, photo-post 4:5 renderer, teaser
best-segment, retention curve, best-time advisory, BGM mood, cover frame,
thumbnail variant novelty, TTS pronunciation fail-closed — sab asal code
se verify karke jude, invented hissa reject, gate dheela nahi.
Suite: Python 199/199 file PASS (parallel 191 + timeout sequential PASS +
batch10 comment-date sudhaar, song_two_mp4 sequential PASS), JS 22/22,
app/deploy mirror byte-identical, secret scan exit 0, taale band.
NOT VERIFIED: Gemini vision live, rights owner-review producer/DB, photo
renderer caller, teaser asal alignment, retention producer/calibration,
best-time caller, cover consumer, mood sunaai, thumbnail calibration,
Windows laptop, CI. Laptop copy/commit/push baaki.
