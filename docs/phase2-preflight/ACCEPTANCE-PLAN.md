# Phase 2 Preflight — Acceptance Plan (14 Dec 2026)
Phase 2 tabhi shuru jab Phase 1.3R ek exact SHA par ChatGPT se accepted
ho aur CI green ho. Posting phir bhi 16 Dec ke baad + final OK par hi.

## Acceptance jaanch (sab offline test + ek asal saboot)
1. Reach/views alag: IG row jismein sirf reach ho -> views null,
   reach bhara; score reach se nahi banta.
2. Missing metric null: adhoori row `metrics_complete:false`, winner
   rank se bahar; 0 gadha nahi gaya — test se pakka.
3. Matched cohort: alag channel/platform/format ke post ek rank mein
   nahi aate; cohort <6 par `enough_data:false`.
4. Snapshot band: 24h/72h/7d due-jaanch ghadi (IST) se; band miss =
   age_hours asal, band ka jhootha naam nahi. Append-only — purana
   snapshot badla/mita nahi.
5. TrendObservation bina channel/platform/source_url ke band;
   expired trend istemal nahi hota; novelty takraav par rejected.
6. Quota: unknown/khatm quota par WAITING_FOR_FREE_QUOTA, zero
   network call (spy test); 429 par retry loop nahi.
7. Chhe contract (3 channel x 2 platform) har ek ka fixture test —
   token na ho toh saaf skip, nakli number zero.
8. Asal saboot: ek nightly run jismein kam se kam ek asal snapshot
   ya trend observation state mein dikhe (summary + app), sirf
   green tick nahi. Post kuch nahi hoga is jaanch mein.

## Owner faisle jo Phase 2 se pehle chahiye
- FrameWala/RamTech 6/week = 6 master cross-post ya 6 per platform.
- Publication clock times; primary KPI har channel ka.
- Approved saved Instagram references (trend evidence ke liye).
