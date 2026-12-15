# Apply Batch 16 — Mercury drafts (15 Dec 2026)

49 unapplied Mercury draft asal pipeline/app code mein jud gaye (7 file-group
parallel + 1 integration lane). Laptop copy/commit/push **nahi** hua — woh
agla kadam hai. Koi deploy/post/network/secrets/migration nahi hua.
Posting taale band: workflows mein `POSTING_ENABLED: "false"`,
17 Dec 2026 IST floor barkarar.

## Test nateeja (poori suite, VM)

- Python: **109/109 test file PASS** (parallel run mein 106 pass, 1 fail
  `test_backend_abc` hook_id allowlist sudhaar ke baad pass, 2 timeout
  `test_laneE` 70s aur `test_song_two_mp4` 215s sequential dobara pass —
  dono CI ke 300s timeout ke andar hain).
- JS: **12/12 test file PASS**. `app.js` aur `deploy/app.js` byte-identical.
- Secret scan: `python3 tools/secret_scan.py --root .` exit 0.
- Sach note: integration jaanch ke ek probe mein purane galat patch point
  ki wajah se ek asal network koshish hui thi (HTTP error, koi secret nahi
  gaya); sudhaar ke baad ke saare run mock/offline hain.

## Kya juda (group-wise)

**A. App (app.js + deploy/app.js):** backup export integrity (checksum
metadata, khud-verify, import par chetaavni, legacy pehchan), reply spam
detection + snap-safe draft, metrics import safety (strict number,
percent/count/duration jaanch, 5MB cap, kharab JSON par toast). Approval
par `player_checked` strict true sirf asal play ke baad.

**B. Novelty (7 module):** lifecycle (expired commit block, REJECTED→
PUBLISHED band, ttl/lease jaanch), similarity (comparable history na ho
toh blocked, script Jaccard ≥0.80 / hook-topic ≥0.90 block), persistence
(malformed merge fail-closed, dusre owner ki duplicate block), fingerprints
(multi-frame hash badla, caps), dashboard (override bypass band, CSV
formula escape), migration (atomic apply, alag conflict key), integration
(malformed history block). Canon/shingle wiring: near-duplicate text pakad
ab real gate path mein hai, canon sirf in-memory (raw script store nahi);
reserve ttl 21600s.

**C. Song (7 module):** asset linkage (bina visual BLOCKED, duplicate sha
block, rollback surakshit), derivative verify, audio quality (duration
mismatch, TP/LUFS/channels fail, Windows-safe capped decode), vocal
quality (ulta lyric score 0.25), media acceptance (NaN awaaz/luma fail-
closed), lyric alignment (khaali line WAITING), photo gate (empty HOLD,
near-duplicate hash, GIF/animated HOLD). Injected backgrounds visual asset
bankar linkage ko jate hain, two-MP4 test pass.

**D. Queue/worker/shadow (9 draft):** weekly + long planner refill (blocked
slot ka refill naye slot par, purani id reuse nahi), worker lease fencing
(commit sirf active lease, version+1, replay band), provider quota ledger
(double-count band, corrupt fail-closed), worker router hardening (kharab
quota = invalid_quota zero select, duplicate skip), nightly report
hardening (secret scrub, IST date, "OPEN" sirf teeno taale khulne par),
shadow run hardening (waiting = PARTIAL, sha saboot lazmi), shadow day
runner + evidence hash-chain (naye module). Nightly wiring: shadow plan
flag exact "1" par persist, router quotas/conflicts report ko, lease
owner+version fence result commit par.

**E. Reel/generation (7 draft):** BGM seed variation pehle (10 family,
seed=None legacy byte-identical, caller job-hash seed, similarity_fine sirf
BGM jodi par; 12 seed/kind probe mein koi jodi ≥0.80 nahi), phir reel
component novelty (per-line/screenshot/voiceover/BGM fingerprint gate,
rollback), thumbnail safe-zone gate asal mein chalu, safe_zones/pacing
hardening (hash format badla), Remotion props contract + TSX guard,
metadata_limits naya module + posting wiring (silent truncation band,
poster-zero fail-closed), stale-running crashloop cap (requeue cap 3,
corrupt counter fail-closed, rendered retry≥3 blocked).

**F. Analytics/approval/archive/secret (7 draft):** competitor stats
enrichment (views/likes/comments/duration, hidden=None), analytics
map/apply nakli-zero band, research + analytics-learning hardening (future
competitor score nahi, secret whitelist, retention >100 None), approval
core hardening (rights bypass band, fingerprint collision band,
POSTING_ENABLED sirf exact "true"), archive manifest hardening (stored
class trust nahi, traversal block), secret leak guard (.gitignore +
tools/secret_scan.py + CI step tests.yml mein).

**G. Brand/etc (9 draft):** hook rotation (channel canonical, cycle sahi),
human ratio (duplicate ek ginega, exact need), brand bible drift (supplied
bible validate, hex lazmi, format drift band), checklist ops (SSRF/scrub,
ops_report allow_network default band, nightly caller mein true), channel
formats (nakli before-after/demo block, atomic render), growth pack
(chapters ≥3 hi, tags 500 budget, DM phone/URL reject), YT channel
identity (extra scope par token store band), dynamic prompt (secret scrub,
canonical hash, BAN script reject), legacy guard (opt-in sirf 21 naam,
host-aware magic).

Integration: approval_sha ambiguous guard, fixture sudhaar (master
chapters 3-segment, brain telegram patch point, novelty cand1, render
smoke expectation), hook_id allowlist + slug exemption.

## Baaki / NOT VERIFIED

- Laptop copy + laptop test + commit + Rishabh ka push + exact-SHA CI.
- Evidence hash-chain persist nahi: run_shadow output mein per-day
  verdict/repeat/quota/approval saboot hi nahi hai; invent karna jhootha
  saboot hota. Shadow plan persist hai.
- Provider quota caller nahi juda — provider order (HF-first banam
  Kaggle-first) owner faisla hai.
- Browser/phone par asal app load, export/import, player — NOT VERIFIED.
- Live sab NOT VERIFIED: YouTube/Instagram API, analytics number,
  competitor quota, LLM, Kaggle/HF gaana, Remotion asal render/TSX compile,
  pexels/translate fetch, nightly keepalive/Telegram, 7-din shadow run
  NOT EXECUTED.
- Threshold calibration asal media/content par nahi hui: similarity
  0.80/0.90, BGM waiting jodiyan, song audio/photo/lyric/vocal kasauti,
  safe-zone/pacing.
- Purani shingle-only novelty history par near-duplicate pakad kamzor;
  purane multi-frame/average hash match nahi honge; purani kharab novelty
  state ho toh merge rukega, pehle saaf karni padegi.

## Owner faisle / behaviour badlav (batana zaroori)

- Backup checksum mismatch par import block nahi, chetaavni ke saath haan
  par hota hai; sakht block chahiye toh bole.
- Phone number wala asal graahak comment bhi spam rukega; snap par
  price/booking draft generic hoga; negative revenue (refund) reject.
- Bina visual song package BLOCKED; ulta lyric score girega; GIF photo
  HOLD; media acceptance mein max_volume bilkul −55.0 ab bhi pass,
  long ≤180s banam default 600 takraav owner ka.
- Refill slot id aage badhegi; malformed lease/duplicate job manual repair
  bina aage nahi; kharab quota zero select; shadow PASS sakht (sha 64-char
  jaanch, hex lazmi karna owner bole toh fixture badlega); per-channel
  shadow distribution enforce nahi.
- Wahi voiceover cache dusre job mein gate rokega (no-repeat niyam).
- Ambiguous-field post dobara approval mangega; stored retention_class
  ignore; append kharab entry par RuntimeError; duplicate analytics row
  mein aakhri jeetegi; roz competitor query ginti (abhi 30 video, 100 ke
  liye pagination baaki), description state mein rakhna hai ya nahi.
- Chapters ≥3 hi banenge; duplicate human post ek ginega (ratio gir sakta
  hai); extra YT scope par dobara login; identical before-after block;
  DM mein phone/URL reject; BAN-shabd wala LLM script reject (sirf
  "painting BAN hai" likha ho toh bhi reject ho sakta hai).
- Rendered retry≥3 ab blocked; crash requeue cap 3; Instagram duplicate
  hashtag / khaali caption block; YouTube lamba title block (kat-ta nahi).
