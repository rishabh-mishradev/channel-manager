# Apply batch 5 — bache GATE drafts (15 Dec 2026, VM copy)

Pehle batch: `APPLY-BATCH-15DEC.md`, `APPLY-BATCH2-DEFECT4-15DEC.md`,
`APPLY-BATCH3-POSTING-15DEC.md`, `APPLY-BATCH4-DATA-NIGHTLY-15DEC.md`.
Laptop repo chhua nahi; koi network/post/deploy/push/secrets nahi;
naye Mercury draft nahi bane. Posting taale band: 17 Dec 2026 se
pehle kuch nahi, uske baad bhi sirf Rishabh ke final OK par.

## Asal pipeline mein applied (ek-ek splice + verify)
- `pipeline/brand_bible.py`, `pipeline/channel_formats.py`
- `pipeline/channel_manifest.py`, `pipeline/checklist_ops.py`
- `pipeline/comment_dm_engine.py`, `pipeline/dry_run.py`
  (batch-1/2 merge, neeche)
- `pipeline/growth_pack.py`, `pipeline/human_ratio.py`
- `pipeline/effect_recipe.py`, `pipeline/framewala_variety.py`
- `pipeline/safe_zones.py`, `pipeline/pacing.py`
- `pipeline/novelty_registry.py`, `pipeline/official_trends.py`
- `pipeline/broll_mockup.py` (`clip_engine.py` NAHI badla — batch-2
  mein corrected loud-block samet jud chuka tha; draft poori file
  wohi purani thi jo loud-block gira deti thi)
- `pipeline/p0_amal.py`, `pipeline/real_photo_rules.py`
- `pipeline/gen_images.py`, `pipeline/thumbnail_engine.py`
- `pipeline/ramtech_p0.py`, `pipeline/snap_engine.py`
  (batch-1 privacy + legacy sig, neeche)
- `pipeline/asset_registry.py` chhota sudhaar: `check()` same
  job+channel par idempotent (batch-4 ka `(None or "")` channel
  compare bug — wahi job dobara register hamesha blocked tha).

## Sig/hash compatibility (persisted record jaanch kar)
- `novelty_registry._sig`: hash bilkul wahi (str input par) —
  purane noveltyLedger record match barkarar.
- `channel_manifest` approval SHA: draft mein wahi hisaab.
- `effect_recipe.combo_key` / `framewala_variety.combo_key`:
  valid pick par hash wahi.
- `ramtech_p0._sig` hash BADLA (canonical) aur ye sig persisted
  noveltyLedger mein jaata hai — isliye `_sig_legacy` joda:
  `ledger_check` naya + purana dono hash compare karta hai,
  purana record repeat pakda jayega, naya record naye hash se.
- `snap_engine.signatures` hash BADLA aur sig persisted
  snapHistory mein jaata hai — `_legacy_signatures` joda:
  `pick_plan` candidate ke naye + purane dono sig banned se
  jaanchta hai.
- `p0_amal.sig` hash badla, par iska koi caller/persisted istemal
  code mein nahi mila (novelty shared registry se jaata hai).

## Draft ki kamiyaan jo splice par sudhaari (andha nahi lagaya)
1. `comment_dm_engine` draft batch-1 se pehle ka tha: `persist`
   param aur `outcome_unknown` gayab — dono merge kiye
   (persist network se pehle, timeout/5xx = outcome_unknown,
   dobara bhejna band, approved_at akela approve nahi draft wala
   sakht niyam barkarar).
2. `dry_run` draft `probe_media` mein batch-2 loudness gate +
   max/mean keys gayab the — batch-2 wala probe barkarar rakha,
   draft ka fps check joda.
3. `channel_manifest`/`checklist_ops`/`snap_engine` draft `env`
   ko sirf `dict` maante the — asal `os.environ` par posting gate
   hi band ho jata. `collections.abc.Mapping` kiya.
4. `channel_manifest` draft mein purana public `re_fullmatch_hex`
   naam gayab — alias wapas. `POSTING_NOT_BEFORE` floor se peeche
   ho toh draft hamesha ke liye band kar deta tha — purana
   `max(floor, env)` contract wapas (env sirf aage badha sakta hai).
5. `channel_formats` draft exact allowed `animation_2d` ko bhi
   banned substring se rok raha tha — exact allowed naam pehle
   pass, baaki banned jaanch waisi hi.
6. `checklist_ops` morning alert na bhejne par `dry_run` key
   gayab thi — jodi. `snap_engine.nightly_limits` draft quota
   mein env bhool gaya tha — `nightly_quota(env)` wapas.
7. Test fixtures asal-jaisi ki (master checklist comment id
   digit wali; phase11 source-jaanch naye strict roop par) —
   code ki sakhti nahi ghataayi.

## Tests (offline, sab asal run)
- Naya `pipeline/tests/test_apply_batch5_15dec.py`: **36/36 PASS**
  (taale 16 Dec/final-OK/truthy band, comment timeout
  outcome_unknown + persist pehle + dobara band, dry_run loudness
  keys, novelty/ramtech/snap legacy sig repeat, privacy flag
  bypass band, format painting band + allowed animation_2d pass,
  baaki module malformed fail-closed).
- Poori suite `pipeline/tests/test_*.py` chalayi: batch1 19/19,
  batch2 17/17, batch3 27/27, batch4 25/25, master checklist
  18/18, phase01/11/12/13/13r, final closure, schedule-novelty,
  snap/ramtech/p0/real-photo/effect/framewala/checklist, backend
  abc/def, lifecycle 11/11, tab QA 47/47, frontend milan 15/15,
  working reel 5/5 — sab PASS.
- `test_song_two_mp4.py` suite run mein 180s timeout par kata;
  alag se dobara chalaya toh PASS (long+teaser render+ffprobe).

## Ab bhi draft / baaki
- Is batch ke listed drafts mein `clip_engine` draft jaanboojh kar
  nahi lagaya (upar wajah) — uska corrected roop batch-2 mein
  asal code mein hai.
- Defect 6 Supabase CAS: ab bhi draft, caller integration adhoora.
- Phase 2/3 runtime: nahi. Laptop push/CI: nahi hua — ye done
  nahi hai.

## Laptop copy list (is batch se)
`pipeline/brand_bible.py`, `pipeline/channel_formats.py`,
`pipeline/channel_manifest.py`, `pipeline/checklist_ops.py`,
`pipeline/comment_dm_engine.py`, `pipeline/dry_run.py`,
`pipeline/growth_pack.py`, `pipeline/human_ratio.py`,
`pipeline/effect_recipe.py`, `pipeline/framewala_variety.py`,
`pipeline/safe_zones.py`, `pipeline/pacing.py`,
`pipeline/novelty_registry.py`, `pipeline/official_trends.py`,
`pipeline/broll_mockup.py`, `pipeline/p0_amal.py`,
`pipeline/real_photo_rules.py`, `pipeline/gen_images.py`,
`pipeline/thumbnail_engine.py`, `pipeline/ramtech_p0.py`,
`pipeline/snap_engine.py`, `pipeline/asset_registry.py`,
`pipeline/tests/test_apply_batch5_15dec.py`,
`pipeline/tests/test_master_checklist.py`,
`pipeline/tests/test_phase11_review.py`
(+ batch 1/2/3/4 ki files agar abhi tak copy nahi hui).
Phir laptop par upar wale tests, Rishabh ke naam commit, Rishabh
khud push, exact-SHA CI. Posting 17 Dec 2026 se pehle nahi, tab
bhi final OK par hi.
