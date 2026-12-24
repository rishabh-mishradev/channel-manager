# Mercury Cycle101 — runtime reader laundering (16 Dec 2026, 08:00 IST run)

## Bug (node reproduce, asal vyavhaar)
Cycle90–100 migrate/_cleanPost band hue, par runtime reader abhi bhi
String() coercion karte the (raw db/generation_jobs seedha padhne
wale path):
- media_url=["https://cdn.example/x.mp4"] safeMediaUrl se asal URL;
  {toString:()=>"https://..."} object bhi
- generation_status=["done"] + media array + post READY → "Ready";
  generation_lifecycle=["ready"] → "Ready"; ["queued"] → "Queued"
- media_url=[url] truthy hasMedia → done par nakli Ready saboot
- rawLc ["ready"] lifecycleOk, asset_sha256=[sha] asal pehchan,
  reason_code=["EXACT"] exact_blocked, effect_id=["beat_pop"] blocked

## Mercury audit
3431 completion token, HIGH severity, **APPROVE ek tweak ke saath**:
malformed status skip karke agla asal string (fail-closed sirf jab
koi asal string na ho); 4 auxiliary reader (mediaUrlExpired, stored
sha, effectCooldown, novelty rcOf) bhi isi cycle mein. Asal writer
array/object kabhi nahi likhta.
Muse sudhaar: sha/rcOf/effect par sentinel fail-closed (malformed
reason_code cleared na gina jaye, kharab SHA saboot mite nahi);
mediaUrlExpired non-string/null par true (play saboot nahi);
genLifecycle hasMedia safeMediaUrl se.

## Fix (app.js + deploy/app.js identical)
- safeMediaUrl: sirf asal string, baaki ""
- genLifecycle: _firstStr asal-string chain; hasMedia safeMediaUrl
- rawLc map typeof-string hi; mediaUrlExpired non-string → true
- stored sha present-malformed → sentinel; rcOf/effect_id malformed
  → sentinel; normal string vyavhaar barkarar

## Test
`pipeline/tests/test_cycle101_runtime_reader_laundering_16dec.py` —
ALL PASS (dono copy 7-7 + identical). Cycle90–100 regression PASS,
node --check OK, app.js == deploy/app.js.

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.
ChatGPT lane ~02:40 IST se cloud-browser sign-in par atki (Package
16/18 + RamTech kit verify pending, duplicate nahi); Copilot aakhiri
nishaan 15 Dec COPILOT-CONTINUE doc, laptop par Rishabh chalata hai.
