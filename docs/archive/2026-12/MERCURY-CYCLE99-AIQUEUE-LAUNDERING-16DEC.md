# Mercury Cycle99 — aiQueue laundering (16 Dec 2026, 07:50 IST run)

## Bug (node reproduce, asal migrate vyavhaar)
Cycle95–98 generation_jobs/post/replies/trends/shayari band hue, par
aiQueue mein String() laundering bacha tha — migrate() aur
sanitizeAIQueue() dono jagah:
- question=["sawal"], answer=["nakli jawab"], provider=["Groq"],
  when=[timestamp] asal answered entry ban jate the
- answer=123 → "123", provider={} → "[object Object]", status
  "answered" barkarar
- nakli "answered" loadAIQueue merge mein asal pending sawal ko daba
  deta tha (answered pending par jeet-ta hai) — nightly jawab deta
  hi nahi, Chotu ka sawal chup-chaap mar jata
- aiAnswersStatus=["ready"] → "ready", nightlyPackBuilt=[timestamp]
  → asal "Pack bana" samay

## Mercury audit
2969 completion token, high severity, verdict **READY-WITH-CONDITIONS**:
malformed question sentinel nahi drop karo (sentinel sawal nightly ko
asal pending ban kar jata), answered sirf asal answer ke saath warna
pending (kharab jawab par dobara jawab behtar), provider malformed
omit, when malformed par sentinel upstream mat bhejo ("" rakha,
absent jaisa), drop/demote par console.warn saboot.

## Fix (app.js + deploy/app.js identical)
- naya shared `_cleanAIQueue` — migrate() aur sanitizeAIQueue()
  dono yahi chalate hain, drift nahi
- question sirf asal non-empty string; malformed drop + warn
- answered sirf status="answered" + asal non-empty string answer;
  warna pending + warn; answer/provider malformed par omit
- when asal string warna ""; normal entry byte-identical
- aiAnswersStatus/nightlyPackBuilt `_cleanFpStr` (malformed sentinel)

## Test
`pipeline/tests/test_cycle99_aiqueue_laundering_16dec.py` — ALL PASS
(dono copy 9-9 + delegate/identical). Cycle80–98 regression PASS
(95–98 test harness mein _cleanAIQueue grab joda), node --check OK,
app.js == deploy/app.js.

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.
ChatGPT lane ~02:40 IST se cloud-browser sign-in par atki (Package
16/18 + RamTech kit verify pending, duplicate nahi); Copilot aakhiri
nishaan 15 Dec COPILOT-CONTINUE doc, laptop par Rishabh chalata hai.
