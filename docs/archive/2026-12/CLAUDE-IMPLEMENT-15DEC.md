# Claude audit — analysis + implementation (15 Dec 2026)

Claude (web chat) ne repo padh kar audit diya, koi video/gaana/Chotu
jawab nahi banaya — ye usne khud saaf bola. Neeche har baat code se
milakar jaanchi gayi hai: kya sahi tha, kya aadha, aur jo code mein
ho sakta tha woh is lane mein implementation mein aa gaya hai.
Posting taale band hain (`POSTING_ENABLED: "false"`,
`POSTING_NOT_BEFORE=2026-12-17` IST). Push nahi hua.

## Claude ki baaton ka sach

| Claude ki baat | Sach |
|---|---|
| Repo PUBLIC hai, private karo | **Sahi, jaan-bujh kar public hai** ChatGPT/Mercury jaanch ke liye (Rishabh faisla 14 Dec). Kaam hote hi private karna Muse ki zimmedari hai. Abhi private karne se ChatGPT/Mercury repo nahi padh payenge — isliye waqt Rishabh tay karega. |
| Supabase URL + publishable key code mein hai | **Aadha sahi.** Publishable/anon key public hone ke liye hi bani hai; asal suraksha RLS hai — `schema.sql` mein anon ke grant revoke, authenticated sirf apni row. **Asal khatra dusra hai:** legacy `id='rishabh'` row abhi har authenticated ko SELECT milti hai (migration ke liye rakhi thi). Signup khula ho toh naya account woh row padh sakta hai. Isiliye signup band + legacy-read hatana dono zaroori (neeche Rishabh kadam). App mein signup code hai hi nahi, sirf password login hai. |
| Storage niyam nahi nibhta: localStorage 37 jagah, SW cache, pipeline `output/` | **Aadha sahi.** Asal render pehle se GitHub runner par hota hai (nightly workflow), MP4 private bucket `media-temp` mein upload hokar signed URL (7 din) se Approval mein chalta hai, artifact 14 din. `output/` wali 21 purani script pehle se opt-in guard (`CM_ALLOW_LEGACY_MAKE=1`) ke peeche thi — **ek khuli thi: `make_reel.py`, woh ab band hai** (neeche). localStorage app ka data-cache/sync hai (login, queue, state copy), video/photo wahan nahi jata; SW cache sirf app files (<1 MB), Supabase/API kabhi cache nahi. Phone/laptop par media storage nahi hai — ye niyam asal mein nibh raha hai, bas shabdon mein Claude ko aadha dikha. |
| Pehla gaana abhi nahi bana | **Purana sach, ab aadha.** Kaggle se asal gaana ban chuka hai, pehla take Rishabh ko sahi laga (14 Dec). Par system ke andar se gaana → do MP4 → Approval tak ka poora saboot abhi NOT VERIFIED hai; vocal review baaki hai. |
| Cloud se video Approval tak saboot nahi | **Aadha.** Asal READY reel bani aur app mein chali (14 Dec, run #9). Par uske baad ke bade badlav (batch 1–18) ke baad dobara asal video Approval tak saabit nahi hui. Yehi asal baaki kaam hai. |
| Chotu AI backend nahi juda, aiAnswers SKIPPED | **Sahi tha — aur jad yahi thi:** Chotu ke sawal sirf phone ke localStorage mein rehte the, nightly tak pahunchte hi nahi the, isliye jawab ban hi nahi sakta tha. **Ab code mein jud gaya hai** (neeche), live saboot baaki. |
| Photo real-life quality saabit nahi | **Sahi.** Ye sirf Rishabh ki aankh se pakka hoga, asal video dekh kar. |

## Is lane mein implementation mein aaya

1. **Remote read-back saboot** (`pipeline/supabase_sync.py`):
   upload ke baad bucket list se wahi object + size milaya jata hai.
   Object na mile ya size alag ho toh fail-closed error, signed URL
   nahi banta, job READY nahi hota, retry hota hai. Upload 200 milna
   ab saboot nahi hai. Safal par `remote_verified`, `remote_size`,
   exact `sha256`, `bytes` wapas aata hai.
2. **Approval-pending pakka record** (`pipeline/generation_jobs.py`,
   `pipeline/supabase_sync.py`, `app.js` + `deploy/app.js`):
   done + uploaded media par `approval_pending` record banta hai —
   job, channel, kind, exact SHA-256, bytes, bucket, path, rights,
   probe_ok, remote_verified, status pending. State mein persist
   hota hai, app migrate mein udta nahi. **READY ab bina remote
   saboot ke nahi milta** (premature READY band).
3. **Chotu queue sync poora raasta** (`app.js` + `deploy/app.js`,
   `pipeline/nightly_run.py`, `pipeline/supabase_sync.py`):
   sawal ab `db.aiQueue` mein bhi rehta hai jo cloud sync hota hai;
   nightly state se queue uthakar `chotu_brain.answer_queue` chalata
   hai (Groq → Gemini → NVIDIA, key GitHub Secrets mein); jawab
   pack merge se `state.aiQueue` mein answered bankar wapas aata
   hai; app sync par padh kar Chotu suna sakta hai. Haath se pack
   import zaroori nahi raha. Queue khaali ho toh koi LLM quota nahi
   jalta. Backend Worker deploy ab bhi owner ki haan ke bina nahi —
   turant jawab chahiye toh woh alag faisla hai, raat wala raasta
   ab code mein poora hai.
4. **Laptop render band** (`pipeline/legacy_guard.py`,
   `pipeline/make_reel.py`): `make_reel.py` bhi opt-in guard ke
   peeche gaya — ab 22 purani script, koi bhi bina
   `CM_ALLOW_LEGACY_MAKE=1` ke laptop par output nahi likhegi.
   Asal render runner par hi hoga.
5. **Schema hardening note** (`schema.sql` ke aakhir mein):
   signup band karne ka exact dashboard raasta, legacy-read ka
   khatra, storage bucket/policy jaanch ke SQL — sab likha hai taaki
   Rishabh ko andaze se kuch na karna pade.

Test: naya `pipeline/tests/test_claude_implement_15dec.py` **7/7
PASS** (read-back match/missing/mismatch, approval-pending,
remote-mismatch rendered, Chotu queue merge, storage guard).
Jude hue suite PASS: media-host hardening 72, working-reel-proof
5/5, legacy-guard 18, chotu-brain 13, supabase-CAS 23,
apply-batch7 55/55, batch15-laneD, frontend-milan 15/15,
tab-qa-backend 47/47, backend-abc 17; JS chotu 24, chotu-copilot
12, app-cas 10/10, generate-lifecycle 6/6. Secret scan exit 0.
`app.js`/`deploy/app.js` byte-identical.

## Rishabh ke kadam (code se nahi honge)

1. **Supabase signup band** (2 min): Supabase dashboard >
   Authentication > Sign In / Providers > Email > "Allow new users
   to sign up" OFF. Phir `schema.sql` ke aakhir wale jaanch SQL se
   bucket `public=false` aur storage policy dekho. Legacy-read
   hatana tabhi jab user-id row par poora data + ek nightly pakka
   ho jaye (schema.sql mein exact SQL comment mein hai).
2. **Repo private**: kaam (ChatGPT/Mercury jaanch) khatm hote hi.
   GitHub > repo > Settings > General > Danger Zone > Change
   visibility > Private. Muse yaad dilayega, chhodna nahi hai.
3. **Pehli video saboot**: GitHub > Actions > nightly-channel-loop
   > Run workflow (haath wala run khud test-reel seed karta hai).
   Run hara ho toh app > Approval mein video chalao. Photo
   painting/cartoon lage toh screenshot bhejo — wahi quality ka
   asal faisla hai. Run laal ho toh error text bhejo.
4. **Pehla gaana system se**: GitHub > Actions > ace-song > Run
   workflow, lyrics khaali (Rishabh ke shabd lagenge). **Ek hi baar
   chalao** — HF free quota ~5 min GPU/roz hai. Artifact se audio
   sunkar batao asal gaaya laga ya nahi. Fail ho toh Kaggle raasta
   hai, quota 24 ghante baad reset.
5. **Chotu jawab saboot**: app mein mushkil sawal puchho (jaise
   "agli video ka hook kya ho"), phir Sync karo, agle nightly ke
   baad dobara puchho — jawab aaya toh raasta pakka. Turant jawab
   chahiye toh backend Worker deploy ki haan deni hogi (free,
   card nahi, key Worker secret mein).

## Claude ko kaam karwane ke liye kya dena hoga

Claude web chat ka sandbox tumhare GitHub Secrets, Supabase,
Cloudflare aur live app tak **kabhi nahi** pahunchega, prompt kitna
bhi achha ho. Woh sirf padh kar bata sakta hai. Usse asal kaam
karwana hai toh ye dena hoga, isse zyada nahi:

- **Repo access**: private hone par GitHub collaborator invite
  (read, ya branch par PR ke liye write). Main branch par seedha
  push kabhi nahi — PR aaye, Muse jaanche, Rishabh merge kare.
- **Actions saboot**: run ke link ya error/log ka text copy karke.
  Claude khud workflow nahi chala sakta web chat se.
- **Aankh ka saboot**: Approval ka screenshot, Chotu ke jawab copy.
- **Kabhi nahi dena**: koi key, token, password, Supabase/
  Cloudflare dashboard login. Keys GitHub Secrets mein hi rahengi;
  Claude ko sirf secret ke **naam** batao, value kabhi nahi.
- Asal output (video/gaana/Chotu jawab) yahin ke system se aayega
  — Claude us par salah/jad bata sakta hai, bana nahi sakta.

## NOT VERIFIED (saaf)

- Remote read-back ka live Supabase par asal chalna (mock par PASS,
  asal bucket list shape live jaanch baaki — pehle nightly run par
  dikhega; fail ho toh job rendered/retry rahega, READY jhootha
  nahi hoga).
- Chotu queue ka live phone → cloud → nightly → jawab poora chakkar.
- Batch 18 ke baad asal video Approval tak, gaana do MP4 tak.
- Photo quality, Chotu awaaz ki mithaas — Rishabh ki aankh/kaan.
- Supabase signup asal mein band hai ya nahi, schema live chala
  hai ya nahi.

## Badli files (laptop copy ke liye)

- `pipeline/supabase_sync.py`, `pipeline/generation_jobs.py`,
  `pipeline/nightly_run.py`, `pipeline/legacy_guard.py`,
  `pipeline/make_reel.py`, `app.js`, `deploy/app.js`, `schema.sql`
- Test: `pipeline/tests/test_claude_implement_15dec.py` (naya),
  `test_media_host_hardening_15dec.py`, `test_working_reel_proof.py`,
  `test_legacy_guard.py`, `test_apply_batch7_15dec.py`,
  `test_batch15_laneD_15dec.py` (mock/guard hisaab sudhra)
- Ye report: `docs/CLAUDE-IMPLEMENT-15DEC.md`
