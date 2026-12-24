# Mercury Cycle56 — photo_post SHA/fingerprint gap (16 Dec 2026 ~04:08 IST)

> Muse-verify: Mercury ke dono UNKNOWN suljhe — mediaShaHex asset_sha256||media_sha256 padhta hai (app.js:973); generation_jobs SHA block (~1861) generic hai (fpath par, kind-band nahi), supabase_sync.py:1983-86 result.media_sha256 ko item.media_sha256+asset_sha256 dono mein likhta hai. Code-chain poori hai; live photo_post run abhi bhi NOT VERIFIED. Verdict NOT-READY (live saboot baaki) sahi.

**Gap3 Verdict (Photo SHA/Fingerprint):**
- **Pakka:** Backend me SHA generate karne ka code hai (`pipeline/generation_jobs.py` ~1861-1875, `media_sha256` + `sha256` set hota hai). Frontend me `approvalFingerprint` `mediaShaHex(p)` use karta hai; agar empty hai, approve block hota hai.
- **UNKNOWN:** Kya photo_post ka specific job path us line (1861-1875) tak pahunchta hai? `mediaShaHex` kaunsa field padhta hai (`media_sha256` ya `sha256`)? Photo job ke liye ye SHA set hota hai ya nahi.
- **Check kahan karna hai:** `pipeline/generation_jobs.py` me line 1861-1875 ke aas-paas ka control flow (kya generic upload branch photo ke liye chalta hai). `app.js` me `mediaShaHex` function ki definition (kaunsa key read karta hai).

**Remaining Gaps (Blocking pehle):**
1.  **Gap3 (Blocking):** Photo SHA generation ka integration proof. **Saboot chahiye:** Live run of a photo_post job (ya ek minimal unit test) jo output JSON me `media_sha256` check kare.
2.  **Release/Deploy Gap:** Deploy nahi hua, posting block hai (Rishabh final OK + 17 Dec 2026). **Saboot chahiye:** Staging deploy + end-to-end manual test (queue -> job -> preview -> approve button enabled).

**Agla Sabse Chhota Kadam (Muse ke liye):**
- `pipeline/generation_jobs.py` me ek photo_post job trigger karo (ya ek test likho jo photo job simulate kare) aur dekho ki result JSON me `media_sha256` populate hota hai ya nahi. Agar nahi hota, to photo branch me SHA generation add karo (line 1861-1875 ke pattern par).

**Final Verdict:**
- **NOT-READY.** Wajah: Gap1/Gap2 solve ho gaye, lekin Gap3 (photo SHA generation) ka integration proof abhi UNKNOWN hai, aur deploy/live test bhi pending hai.