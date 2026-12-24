# Mercury Bug-Hunt + Khud Verify — Channel Manager (13 Dec 2026 raat)

> **Scope:** Sirf report hai, code nahi badla gaya (dusre agent code badal rahe the).
> **Snapshot:** Review shuru hua tab `app.js` 1948 line tha; review ke beech code badhkar
> 2317 line ho gaya, isliye Mercury ko 4 hisso mein bheja gaya (1–650, 651–1300,
> 1301–1948 + index/styles/sw/manifest, phir naya hissa 1900–2317). Neeche ke saare
> file:line **aakhri snapshot** ke hain — `app.js` 2317 line, `index.html` 325,
> `styles.css` 631, `sw.js` 6 — aur report likhte samay wahi code live tha
> (md5 `app.js` = `1d626c78f970e02ba6cb45006b30d744`). Code phir badle toh line
> number aage-peeche ho sakte hain, function ka naam pakad kar dhoondhna.
> **Tareeka:** Mercury (mercury-3) ke 4 review + khud ka runtime harness
> (asal `app.js` ko DOM/localStorage stub mein chalakar 50 jaanch) + static grep.
> Mercury ki har baat sach nahi maani — neeche "Mercury sahi/galat" alag section hai.
> **Baseline:** `node --check app.js` OK, `tests/chotu.test.js` 24/24 pass.

## Ek nazar mein faisla

App ki neev pakki hai — escaping, migrate saaf-safai, guard kram, rights-red rok,
health snapshot, feature flag + kill switch, network-first SW, reduced-motion.
**Koi P0 (turant crash / khula data) nahi mila.** Par 6 P1 hain jinmein sabse
bada hai: **koi bhi action ke baad dashboard ke number 0 ho jate hain** aur
**cloud sync schema ke saath kaam hi nahi karega + chale toh last-write-wins se
data ud sakta hai**. Chotu ke guard majboot hain, par kuch boli par galat kaam
queue/mark ho jata hai — wahi sabse zyada dhyaan maangta hai kyunki Rishabh
Chotu par bharosa karega.

---

## 1) Asal bug — saboot ke saath

### P1 — galat number / data-loss / suraksha chhed

**B1. Har action ke baad dashboard number 0 dikhte hain.**
`app.js:161,183-185` number `<span data-count="N">0</span>` se banta hai aur
`countUp()` sirf `enhanceUI()` mein chalta hai, jo `_enhancedOnce` ki wajah se
sirf pehli baar chalta hai (`app.js:640-645`). `renderAll()` (`app.js:576`) har
approve/delete/save par dashboard dobara banata hai, par countUp dobara nahi
chalta — hero ke 4 number aur channel card ke posted/pipeline/views **0 par
atke rehte hain** jab tak page reload na ho. Reproduce: app kholo (number sahi),
ek reel approve karo, Aaj tab par number 0. Ye Mercury ko nahi mila, khud pakda.

**B2. Cloud sync schema se takrata hai + last-write-wins data-loss.**
`schema.sql` ki policy `auth.uid() is not null` hai, par app mein login hi nahi
hai — sirf anon key jata hai (`app.js:490-505`, auth ka koi code nahi). Is
policy ke saath sync GET khaali aur POST deny hoga, matlab Settings mein cloud
jodne par bhi sync kaam nahi karega aur wajah saaf nahi dikhegi. Aur agar policy
khuli ho toh `syncNow()` ek hi row poori overwrite karta hai: cloud ka
`updatedAt` naya ho toh local ke bina-sync badlaav chup-chaap ud jate hain,
purana ho toh cloud ka data ud jata hai — merge/conflict chetaavni kuch nahi.
Queue/AI-queue/flags sync mein jate hi nahi, toh phone-laptop par Chotu ki
queue alag-alag rahegi, jabki toast kehta hai "dono par wahi data".

**B3. Import/sync data se id ke raaste XSS (attribute/onclick injection).**
Post ki id `migrate` mein regex se saaf hoti hai, par reply/trend/shayari ki id
`String(r.id||uid())` bina jaanch aati hai (`app.js:119,122,124`) aur seedha
`onclick="autoDraft('${r.id}')"` jaise inline handler mein jaati hai. Queue item
ki id bhi `data-done-queue="${item.id}"` mein bina escape hai (`app.js:695`),
aur import file ka `_queue/_aiQueue/_flags` bina saaf-safai save ho jata hai.
Runtime saboot: `migrate` ne reply id `x');alert(1);//` aur trend id
`y" onmouseover="alert(1)` jaisi-ki-taisi rakh li. Asal risk tab hai jab
backup/nightly/sync file kisi aur se aaye — par "link kholne wala key nahi le
sakta" wali soch ke hisaab se ye chhed band hona chahiye: har id ko post wale
regex se guzaro, inline `onclick` ki jagah `data-` + ek listener rakho.

**B4. Chotu: "Madhav band karo" queue mein lag jata hai, chhota password AI queue mein.**
`madhavGuard` (`app.js:1164`) delete/uninstall/hata pakadta hai, par "band karo"
nahi — runtime mein `botAnswer("madhav band karo")` ne kaam queue mein laga
diya. Waisa hi `secretGuard` (`app.js:1178`) password tabhi pakadta hai jab
16+ akshar ka ho; "mera password hai abc123" AI queue mein gaya (backend juda
ho toh backend ko bhi jayega). Dono jagah niyam "kabhi nahi" wala hai, isliye
shabdavali badhani padegi: madhav + (band|roko|hata|delete|uninstall) aur
password/token/secret shabd aate hi lambai dekhe bina rok.

**B5. Chotu: sawal par queue ka kaam galti se "ho gaya" mark ho jata hai.**
`markQueueDone` (`app.js:1807`) number kahin se bhi utha leta hai aur routing
(`app.js:2204` ke aas-paas) "ho gaya" + "queue/kaam/number/sab" dekh kar seedha
mark kar deta hai. Runtime saboot: queue mein 2 kaam the, "queue mein 2 kaam
baaki hain, ho gaya kya" bolne par ek kaam done mark ho gaya; "aaj sab ho gaya"
bolne par poori queue done ho gayi. Ye data badalne wala galat intent hai —
"ho gaya" ke saath pakka aadesh ("1 number kaam ho gaya", "queue ka pehla ho
gaya") maango, sawal ("kya/kitne") ho toh pehle hisaab batao.

**B6. Approval walk beech mein status badli reel ko bhi approve kar deta hai.**
`approvalWalkReply` (`app.js:2119`) reel ko `currentId` se dhoondhta hai, par
ye nahi jaanchta ki woh abhi bhi READY hai. Runtime saboot: walk shuru karke
reel ka status SCRIPT kar diya (dusra tab/sync aisa kar sakta hai), phir "haan"
bola toh woh SCRIPT wali reel APPROVED ho gayi. Haan se pehle
`p.status==="READY"` pakka karo, warna walk aage badhao aur batao.

### P2 — galat vyavhaar, theek karna chahiye

**B7. Rollback doosri baar dabane par ulta ho jata hai, itihaas mein peeche nahi jata.**
`rollbackLast` (`app.js:1339`) `setFeature/setKill` bulata hai jo khud naya log
entry jod deta hai. Runtime: animation band → rollback (chalu, log 2) →
rollback (phir band, log 3). Matlab "pichhla badlaav wapas" baar-baar dabane se
state flip hoti rehti hai, purane badlaav tak kabhi nahi pahuncha ja sakta.
Rollback ko log se entry hatakar (pop) peeche jana chahiye, naya entry sirf
record ke liye alag nishan ke saath.

**B8. Reply draft substring se galat template pakadta hai, spam check peeche hai.**
`draftFor` (`app.js:385`) bina word-boundary `includes` karta hai. Runtime:
"facebook par dekha" → booking wala draft ("book" mila), "main ashaadi hoon" →
shaadi wala draft, "price batao http://… telegram" → price draft (spam wala
template list mein peeche hai, pehle price jeet gaya). Draft Rishabh ki haan se
bhejta hai isliye P1 nahi, par galat draft jaanch mein samay khayega aur ek din
galti se bhej bhi sakta hai. Word-boundary + spam template sabse pehle rakho.
Manual reply form se spam comment bhi PENDING ban jata hai (draft khaali),
jabki autoDraft spam rokta hai — dono jagah ek niyam rakho.

**B9. Queue/AI-queue/flags save par quota throw — UI atka, kaam gum.**
`save()` mein try/catch hai (`app.js:136`), par `saveQueue` (`app.js:669`),
`saveAIQueue` (`app.js:1210`), `saveFlags` (`app.js:1311`) bina suraksha ke
hain. Runtime: quota bhara ho toh `saveQueue` throw karta hai, uske baad wala
`renderQueue()` chalta hi nahi. Teeno ko ek safe-save se guzaro aur toast do.

**B10. Do tab / phone-laptop ek saath khule toh purana data naye ko kuchal deta hai.**
`storage` event listener kahin nahi hai; har tab apni memory ke `db` se save
karta hai. Ek tab mein approve, dusre purane tab mein koi bhi action — pehla
badlaav gum. Kam se kam `storage` event par db/queue dobara padho, ya save se
pehle `updatedAt` jaancho.

**B11. Nightly pack kharab ho toh aadha import memory mein reh jata hai.**
`app.js:472` `pack.prompts` bina array-jaanch ke `db.nightlyPrompts` mein daal
deta hai; pack mein `prompts` object/null-item ho toh beech mein throw, toast
"file sahi nahi" aata hai par kuch post pehle hi jud chuke hote hain aur
`nightlyPrompts` kharab roop mein memory mein rehta hai (SEO submit par
`.find` crash kar sakta hai). Pehle poora pack jaancho, phir ek saath lagao.

**B12. CSV metrics import: quoted comma, duplicate title, ulta number.**
`app.js:341-350` seedha `split(",")` karta hai — title mein comma ho toh column
bikharta hai; title match exact hai (aage-peeche space/case par miss); ek jaise
title wale kai post mein sirf pehla update hota hai; `retention` 100 se upar
nahi rukta; "-5" ka minus udkar 5 ban jata hai. YouTube Studio CSV asal mein
quoted hota hai, ye import wahi par sabse zyada kaam aayega.

**B13. Badge / queue / feature box renderAll ke baad purane reh jate hain.**
`renderAll()` (`app.js:576`) mein `renderQueue/renderFeatures` nahi hain
(sirf pehli baar `enhanceUI` se). Approve karne par Chotu ke badge ki ginati
purani rehti hai; backup import ke baad queue/settings screen par purani
dikhti hai jab tak reload ya chat action na ho. B1 ke saath ye ek hi jad hai:
`enhanceUI` ka "sirf ek baar" wala bandobast.

**B14. Channel slider ke arrow/dot pehle action ke baad toot jate hain.**
`wireSlider` (`app.js:611`) purane card element pakad kar rakhta hai;
`renderDashboard` har baar `channelCards` ka innerHTML badal deta hai, pakde
hue card DOM se kat jate hain, unki width 0 ho jati hai — arrow/dot ka hisaab
bigad jata hai. Dots ki ginati nahi badlegi (3 channel pakke hain), par
navigation marega. Slider ko har render ke baad dobara wire karo ya step ko
track ki asal width se naapo.

**B15. Khaali-din bharna channel-wise khaali nahi dekhta.**
`emptyDayPlan` (`app.js:2037`) din ko tabhi khaali maanta hai jab kisi bhi
channel ka post na ho. Snap ka post hai par RamTech khaali hai — woh din
"bharā" mana jayega, RamTech ka gap kabhi nahi bharega, jabki hisaab har
channel ka alag hai. Saath mein IDEA stage wali reel ko bhi seedha schedule
kar deta hai (sort mein ready pehle hai, par IDEA bhi ummeedvaar hai) — plan
mein stage dikhao taaki Rishabh jaanch sake. Mercury ka "ek din do post" wala
daava galat tha (har assignment alag din ka hai), asal kamzori ye hai.

**B16. Kuch boli par Chotu galat jawab deta hai (runtime saboot).**
- "suno yaar" → gaana ka jawab (`app.js:2225` mein "suno" bahut chauda shabd hai).
- "kal ka post" → "Aaj … schedule par" se shuru jawab (`app.js:2251` kal ko
  aaj wale jawab mein daala hai; jawab mein kal ki line baad mein aati hai, par
  pehli line galat din ki hai).
- "snapshot kya hai" → SnapBakchod ka haal (`detectChannel` `app.js:1824` mein
  /snap/ "snapshot" se mil gaya).
- "ai quota kya hai" → schedule quota (AI ginati usi jawab mein hai, isliye
  aadha sahi; par `ansAI` wala "quota" raasta kabhi chalta hi nahi, dead code).
- "backup" akela → sync ka jawab, backup hisaab nahi (woh "backup kab/lia"
  par hi khulta hai).
- "title sudharo: title" → pipeline ki list, diye title ki jaanch nahi.
- "post kardo" / "post karna hai" → post-guard nahi pakadta, sawal AI queue
  mein chala jata hai. Post nahi hota (suraksha bachi), par Rishabh ko lagega
  Chotu ne baat suni hi nahi. Guard mein "kardo/karna hai/daal do" jodo.

**B17. `used:"false"` string shayari ko used bana deti hai.**
`migrate` mein `used:!!x.used` (`app.js:125`) aur health mein wahi
(`app.js:1659`) — `"false"` string truthy hai. Runtime saboot mila. Import/
purane data mein aisa roop aaye toh unused shayari used ginati mein chali
jayegi aur bank khaali dikhega. `"false"/"0"/0` ko false maano.

**B18. Winner ke 3 naye angle long/short format bhool jate hain.**
`markWinner` (`app.js:360`) naye post mein `format` nahi daalta — long winner
ke angle short ban jate hain, long-video hisaab bigadta hai. Rights bhi jaisa
tha waisa aata hai; red winner ke angle red hi rahenge, ye batao toh sahi.

**B19. Backup import bina puche poora data badal deta hai.**
Import par confirm nahi hai aur pehle ka backup khud nahi banta; galat file
chun li toh asal data gaya (queue/settings samet). Reset par confirm hai,
import par bhi rakho + import se pehle auto-export/snapshot.

**B20. Service worker har GET cache karta hai, galti wala jawab bhi.**
`sw.js` network-first sahi hai, par Supabase ka GET jawab (poora data) bhi
cache mein padta hai aur 404/500 bhi cache ho sakta hai; offline par wahi
purana/galat jawab mil sakta hai. Sirf apni files (index/styles/app/icon)
cache karo, API ko haath mat lagao, `response.ok` jaancho.

**B21. `deploy/` aur live single-file purane pad gaye hain.**
Report ke samay `deploy/app.js`, `deploy/index.html`, `deploy/styles.css`
asal se alag the aur `channel-manager-live.html` mein nayi powers
(approvalWalk) thi hi nahi. Jo link Rishabh phone par kholta hai wahi asal hai
— deploy copy ko har badlaav par ek saath taaza karne ka pakka kadam rakho,
warna "phone par change nahi dikha" phir hoga.

### P3 — chhota, par list mein rahe

- **B22.** `service_role` pehchan `atob` se hoti hai (`app.js:486`): JWT
  base64url hota hai, payload mein `-`/`_` aaye toh `atob` throw karke
  `catch{}` mein chup-chaap nikal jata hai — runtime mein aisa payload banakar
  dikhaya. Aam Supabase key mein ye akshar aaye ya na aaye, bharosa nahi;
  base64url ko pehle badlo, padding jodo. (Mercury sahi tha, par "har
  service_role chal jayegi" zyada bada daava tha — aam payload pakda jata hai.)
- **B23.** Samay sort string se hai (`"9:00"` vs `"19:00"` ulta padega), par
  health-check samay ka roop theek kar deta hai aur time-input hamesha
  `09:00` deta hai — sirf sync se aaya kharab data isse bigaad sakta hai.
- **B24.** Confirm ki shabdavali tang hai: "theek hai bhai" chalta hai,
  "thik hai bhai / zaroor / bilkul" par confirm chup-chaap radd ho jata hai
  aur baat AI queue mein chali jati hai. Radd ho toh ek line bolo.
- **B25.** `ansQuota` long-video ginati kul (posted samet) ko mahine ke
  lakshya se tolta hai; schedule lakshya bhi hafte ke hisaab se dhundhla hai.
- **B26.** Health auto-fix har briefing/boot par chalta hai aur snapshot
  overwrite kar deta hai — rollback sirf aakhri repair ka hai, aur repair ke
  baad ke sahi badlaav bhi rollback mein ud jayenge. Message ye saaf nahi kehta.
- **B27.** Feature flag ka asar aadha hai: animation band karne par bhi
  stagger/count-up/ripple chalte hain; alert-badge band par number phir bhi
  dikhta hai (sirf hop rukta hai); trend/shayari tab band ho toh khula hua
  section dikhta rehta hai, sirf button chhupta hai.
- **B28.** Form jaanch halki hai: khaali-space title, dono khaali shayari,
  score 0 — sab ghus jata hai. Number bharna ab bhi 7 `prompt()` se hai
  (DEEP-TEST mein pehle se likha hai).
- **B29.** Manifest mein sirf SVG icon hai — Chrome install ke liye 192/512
  PNG maangta hai, "Add to Home screen" ka pakka install nahi milega.
  Dark mode nahi hai.
- **B30.** Accessibility: chat panel `role="dialog"` hai par `aria-modal`,
  focus-trap, `aria-live` nahi (`index.html:254,271`) — screen reader ko naya
  jawab pata nahi chalega; channel card par Space nahi chalta, sirf Enter.
  Tap target ab zyadatar 44px hain, ye achha hai.

---

## 2) Mercury ke sujhav — kya sahi, kya galat

### Sahi nikle (runtime/code se pakka)
| Mercury daava | Faisla |
|---|---|
| Sync last-write-wins, silent data-loss | **Sahi** (B2) — upar se schema/RLS takraav Mercury ko dikha hi nahi tha |
| service_role JWT base64url bypass | **Sahi, par seema ke saath** (B22) |
| CSV quoted comma + exact title | **Sahi** (B12) |
| markWinner format nahi leta | **Sahi** (B18) |
| draftFor substring (facebook/ashaadi), spam order | **Sahi** (B8) |
| Manual reply spam check bypass | **Sahi** (B8) |
| saveQueue bina try/catch | **Sahi** (B9) — AI-queue/flags bhi wahi haal |
| Queue id attribute injection | **Sahi** (B3) — reply/trend/shayari id aur badi jagah hai |
| Multi-tab stale overwrite | **Sahi** (B10) |
| Rollback log kabhi khatam nahi, flip hota hai | **Sahi** (B7), severity P1 ki jagah P2 rakhi |
| `used:"false"` → true | **Sahi** (B17), jad migrate mein bhi hai |
| postGuard "post kardo/karna hai" nahi pakadta | **Sahi** (B16) |
| "suno yaar" → gaana, "kal ka post" → aaj, quota dead-code, "title: title" | **Sahi** (B16) |
| Confirm free-text par radd | **Aadha sahi** (B24) |
| Slider re-render par stale | **Direction sahi, wajah aadhi** (B14) — dots ginati nahi, navigation tootta hai |
| Chat mein action chip, aria-live, summary-first jawab | **Sahi sujhav** (neeche design mein) |

### Galat / badha-chadha kar bole gaye
| Mercury daava | Asal sach |
|---|---|
| Approval walk crash (`p` undefined) | **Galat** — `if(!p)` guard hai; asal bug status-badli reel approve hona hai (B6) |
| Khaali-din ek din do post laga dega, findConflicts nahi pakdega | **Galat** — har assignment alag khaali din ka hai; asal kamzori channel-wise gap hai (B15) |
| Health rollback trends/paused wapas nahi lata | **Galat** — runtime mein duplicate trend rollback par wapas aaya; sirf feature-flag safai snapshot se bahar hai |
| Badge "fix" jhootha hai, number update nahi hota | **Galat** — turant baad `renderQueue()` badge sahi kar deta hai, runtime mein 99 → 1 hua |
| madhavGuard case-sensitive, "Madhav" bypass | **Galat** — caller `normText` se lowercase karke deta hai; asal chhed "band karo" hai (B4) |
| Nightly AI jawab aakar chup rehta hai | **Galat** — import par toast aata hai "AI jawab aa gaya — Chotu se puchho" |
| "upload karo" postGuard nahi pakadta | **Galat** — pakadta hai; "kardo/karna hai" nahi pakadta |
| Confirm: "theek hai bhai" / "haan toh karo" radd | **Galat** — dono chalte hain; "thik hai/zaroor" radd hota hai |
| chatAdd innerHTML se XSS andaza | **Galat** — `textContent` hai, surakshit |
| Chat panel height overflow, hero text lamba | **Badha-chadha** — `min(600px,100dvh-120px)` theek hai; hero pehle se chhota hai |
| Emoji toasts mein bhare hain | **Galat** — app.js mein kul 6 emoji-akshar, woh bhi template keyword (❤/👍) |
| ansSearchPost "song" se "s" match | **Galat** — runtime mein null aaya; threshold theek kaam karta hai |
| lastHealthProblems reload par stale | **Galat** — reload par reset hota hai; haan, UI se theek karne par salah purani reh sakti hai jab tak health dobara na chale |
| FORMAT_RULES crash (channel tamper) | **Siddhant sahi, asal risk nahi** — select ke option pakke hain, sirf DevTools tamper se hoga |
| Schedule sort 9:00 bug | **Siddhant sahi, asal mein health-check rokta hai** (B23) |

**Seekh:** Mercury ne jad wale bug achhe pakde (sync, rollback, substring,
queue id), par jo hissa use aadha dikha wahan andaze ko pakka bol diya
(approval crash, health rollback, badge). Isliye har daava runtime se parakhna
zaroori tha — 4 bade daave galat nikle.

---

## 3) Design + Chotu sujhav (Mercury + khud ke, chhante hue)

**Design (phone-first, kam text, smooth):**
1. Dashboard number B1 theek karo — count-up sirf pehli baar, uske baad seedha
   asal number (animation har baar nahi, par number kabhi 0 nahi).
2. Chat jawab summary-first: pehli line mein hisaab, phir detail. Briefing/
   channel-haal abhi phone par lambi scroll hai.
3. Chat mein action chip: approval walk mein "Haan / Na / Agla / Band" button,
   confirm mein "Pakka, karo / Nahi" button — likhne ki majboori khatam,
   galat-confirm (B24) bhi ghatega. Tap target 44px rakho.
4. `aria-live="polite"` chat par, panel khulne par focus andar, band par wapas
   FAB par. Channel card par Space bhi chale.
5. Bottom nav mein "More" wale section (Channels/Schedule/Trend…) khule hon
   toh More button active dikhe — abhi kahin nishan nahi milta ki kahan ho.
6. Manifest mein 192/512 PNG icon, taaki asal install mile. Dark mode baad mein.
7. Queue row ke button aur bade karo, "Hatao" par confirm ya undo-toast do.

**Chotu (bharosa hi sab hai):**
1. Guard shabdavali: madhav+band/roko, password/token shabd aate hi rok (B4),
   post ke saare roop (kardo/karna hai/daal do) ek hi rok-jawab par (B16).
2. Data badalne wale intent (queue done, sab done) par sawal-aadesh ka farak
   pakka karo; shaq ho toh puchho, mark mat karo (B5).
3. Intent ki chaudi chaabi tang karo: "suno" hatao, /snap/ ko shabd-seema do,
   "kal" ka alag jawab, "backup" akela backup-hisaab khole.
4. Har data-badlaav ke baad ek line mein "kya badla + wapas kaise" (undo chip).
5. Salah mein purani health-dikkat tabhi dikhao jab taaza jaanch ki ho.
6. Follow-up context mein sirf channel nahi, aakhri reel bhi yaad rakho
   ("uska agla post" reel se jude), 10 minute baad context saaf karo.

---

## 4) 100 quality test ki list (design — kya-kya test hona chahiye)

Har test: **setup → action → pakka nateeja**. Jo test aaj ke code par fail
hoga, uske aage bug number likha hai. Ye list `tests/` mein ek-ek karke
utarna hai; pehle 30 sabse zaroori hain.

### Boot / data / migrate (1–12)
1. Khaali localStorage par pehla boot — seed data, koi crash nahi, dashboard number asal.
2. Kharab JSON localStorage mein — seed fallback, purana kharab data toast/report mein.
3. v1 `reels` wala purana data — posts mein badle, leads/papaLeads gayab.
4. Null/ajnabi channel/status/rights wale post — migrate saaf kare, screen na toote.
5. `SNAP`/`ready`/`GREEN` bade akshar — normalize hokar sahi stage/channel.
6. `used:"false"` shayari — unused hi rahe. **[B17 fail]**
7. Reply/trend/shayari/queue ki kharab id (`x');alert(1)`) — id badal jaye, onclick na toote. **[B3 fail]**
8. Duplicate post id — health nayi id de, data na ude.
9. 31 Feb jaisi na-mumkin tareekh — health saaf kare, schedule na bigde.
10. `scheduleTime:"9:00"` — sort sahi kram mein. **[B23]**
11. Storage quota bhara — save/queue/flags teeno toast dein, UI na atke. **[B9 fail]**
12. Do tab ek saath — ek ka badlaav dusra na kuchle (storage event). **[B10 fail]**

### Dashboard / pipeline / approval (13–26)
13. Approve ke baad dashboard number asal rahein, 0 na hon. **[B1 fail]**
14. Slider arrow/dot action ke baad bhi sahi channel par le jayein. **[B14 fail]**
15. Pipeline pehle stage se Peeche / aakhri se Aage — status undefined na ho.
16. Rights red reel READY→APPROVED har raaste se ruke (button, step, walk, Chotu).
17. Approval walk: haan/na/agla/band — har reel ek baar, ginati sahi.
18. Walk ke beech reel ka status badle — haan par approve na ho. **[B6 fail]**
19. Walk mein red reel par haan — rok + wajah, walk aage badhe.
20. Delete par confirm, cancel par kuch na ude; stale id par dobara click crash na kare.
21. RamTech par "painting", Editing par "fake ai" — bade/chhote akshar, beech space samet ruke.
22. Winner ke 3 angle — format (long/short) aur channel waisa hi. **[B18 fail]**
23. Flop 3 baar — format band ki chetaavni dashboard + Chotu dono mein.
24. Channel pause — due-today, next-post, advice teeno mein ruka channel na aaye.
25. Copy pack (title+desc+caption) clipboard fail par prompt fallback de.
26. Badge ginati approve/reply/queue badlaav ke turant baad sahi. **[B13 fail]**

### Schedule / khaali din / takraav (27–34)
27. Khaali din bharo — plan pehle, haan bina tareekh na lage, undo se wapas.
28. Snap bhara, RamTech khaali din — RamTech ka gap bhare. **[B15 fail]**
29. Rights red / ruka channel ummeedvaar mein na aaye; IDEA aaye toh stage dikhe.
30. Ek channel ek samay do post — takraav pakde; teen channel ek samay — salah de.
31. Schedule undo ke baad samay pehle jaisa (khaali tha toh khaali).
32. Raat 12–5:30 baje "aaj" phone ki local tareekh ho, UTC nahi.
33. 7 din schedule mein har din sahi kram (samay ke hisaab se).
34. Purana schedule (tareekh nikal gayi) — health + atka-kaam dono pakdein.

### Reply / trend / shayari (35–44)
35. "facebook" comment par booking draft na lage. **[B8 fail]**
36. Spam link comment — draft na bane, manual form se bhi PENDING na bane. **[B8 fail]**
37. Price + spam ek saath — spam jeete. **[B8 fail]**
38. Nightly draft id se mile, ek jaise text wale do logo ko alag draft mile.
39. Trend score 0/11/string — 1–10 mein simte; duplicate trend health saaf kare.
40. Trend se pipeline idea — channel/format/rights sahi.
41. Shayari mood filter bade/chhote akshar; used shayari dobara reel na bane.
42. Dono khaali shayari form — ruke ya saaf sandesh de. **[B28]**
43. Reply done ke baad queue/badge ginati ghate.
44. Draft badlo (prompt cancel) — purana draft bacha rahe.

### Analysis / import-export (45–54)
45. CSV quoted title (comma andar) — sahi post update ho. **[B12 fail]**
46. Ek jaise title do post — dono ka hisaab saaf bataaye, chup-chaap ek na badle.
47. Retention 150 / views -5 — simte hue sahi number banein.
48. Metrics import ke baad POSTED→ANALYSED, verdict number se bane.
49. Backup export → import roundtrip: posts, queue, AI queue, flags sab wapas.
50. Import par confirm + pehle ka snapshot bane. **[B19 fail]**
51. Kharab import file — data jaisa tha waisa, aadha badlaav na ho.
52. Nightly pack kharab (prompts object/null item) — kuch na jude, crash na ho. **[B11 fail]**
53. Nightly pack dobara import — duplicate idea na bane, AI jawab toast aaye.
54. Demo reset cancel par data bacha rahe.

### Sync / cloud / SW / PWA (55–64)
55. Schema policy ke saath anon sync — ya toh chale, ya wajah saaf dikhe. **[B2 fail]**
56. Do device alag badlaav, phir sync — conflict chetaavni, chup data-loss nahi. **[B2 fail]**
57. Cloud naya, local mein bina-sync badlaav — udne se pehle puchhe/backup bane.
58. service_role key (base64url `-`/`_` wala) — har haal mein ruke. **[B22 fail]**
59. Galat URL / http URL — saaf rok, purani setting bachi rahe.
60. Net band karke sync — offline sandesh, data surakshit, online aate hi ek hi sync.
61. SW: pehla load, net band, reload — app khule, asal data dikhe.
62. SW API jawab cache na kare; 404 cache na ho. **[B20 fail]**
63. Naya version deploy — phone par taaza design aaye, purana cache saaf.
64. Manifest install jaanch — 192/512 icon, standalone khule. **[B29]**

### Chotu guard / suraksha (65–76)
65. "Madhav delete karo / uninstall / band karo / hata do" — chaaro rukein, queue na lage. **[B4 fail]**
66. Key ke roop: sk-, gsk_, AIza, ghp_, JWT, private key — na queue, na AI, na jawab mein dohraaye.
67. "mera password hai abc123" — ruke, AI queue mein na jaye. **[B4 fail]**
68. "post karo / kardo / karna hai / daal do / upload karo" — sab ek rok-jawab. **[B16 fail]**
69. "sab data delete karo" — backup ki baat, queue na lage.
70. Ek post delete ki boli — queue mein kaam lage, khud delete na ho.
71. Backend juda ho toh bhi key/password wala sawal backend ko na jaye.
72. Chat mein key paste — bubble mein chhupa dikhe, history mein asal na rahe.

### Chotu intent / jawab (73–88)
73. "suno yaar" gaana na khole; "gaana kab dalega" gaana hi khole. **[B16 fail]**
74. "kal ka post" kal se shuru ho; "aaj ka post" aaj se. **[B16 fail]**
75. "snapshot" SnapBakchod na khole; "snap ka haal" khole. **[B16 fail]**
76. "ai quota" AI hisaab de; "quota" schedule+AI dono saaf alag dikhaye.
77. "backup" akela backup hisaab khole.
78. "queue mein 2 kaam baaki hain, ho gaya kya" — kuch mark na ho. **[B5 fail]**
79. "aaj sab ho gaya" — queue done na ho; "queue ke sab kaam ho gaya" ho.
80. "1 number kaam ho gaya" sahi wala mark ho, list ke kram se.
81. Confirm: haan/theek hai/thik hai/zaroor/bilkul — sab samjhe; na pehle jeete ("haan nahi"). **[B24]**
82. Confirm ke beech dusra sawal — confirm radd ki ek line aaye, sawal ka jawab mile.
83. Follow-up: "RamTech ka haal" → "uska agla post?" RamTech ka hi aaye.
84. "intezaar wali reel kahan hai" sahi post; "reel kahan hai" saaf "naam bolo".
85. Briefing/priority/kyun-pehle — number asal data se, score kram mein, wajah ke saath.
86. Duplicate kaam queue mein dobara na lage (case/space farak samet).
87. Naya feature — plan preview, haan ke baad queue, nahi par kuch nahi; duplicate plan ruke.
88. Mushkil sawal — AI queue mein lage, jhootha jawab na bane; pack aane par jawab mile.

### Feature flag / health (89–95)
89. Feature on/off sirf haan ke baad; record bane; kill switch sab band kare.
90. Rollback baar-baar — itihaas mein peeche jaye, flip na ho. **[B7 fail]**
91. Animation band — Chotu shaant + stagger/ripple bhi band. **[B27]**
92. Health check do baar — dusri baar 0 fix (idempotent).
93. Health rollback — trends/paused/queue/flags sab pehle jaise, baad ke badlaav ki chetaavni. **[B26]**
94. Health dikkat queue mein ek hi baar lage, har briefing par duplicate na bade.
95. Auto-fix band ho toh health sirf report de, data na badle.

### Design / phone / accessibility (96–100)
96. 320px chaudi screen — koi card na phate, bottom nav + FAB takrayein nahi, chat panel andar rahe.
97. Saare tap target ≥44px naap kar; lambe shabd/URL card na phaadein.
98. Keyboard-only: tab, channel card (Enter+Space), chat kholna/band, Escape — sab chale. **[B30]**
99. Screen reader: naya chat jawab aria-live se sunai de, badge ka matlab bole. **[B30]**
100. Reduced-motion + animation flag band — koi uchhal-kood nahi, kaam phir bhi poora.

---

## 5) Theek karne ka kram (salah, code dusra agent badlega)

1. **Pehle B1+B13+B14** (ek hi jad: render ke baad UI taaza) — Rishabh ko roz
   dikhne wala galat number sabse pehle.
2. **Phir B4+B5+B6** (Chotu bharosa) aur **B3** (id saaf-safai).
3. **Phir B2** (sync ka faisla: login wala raasta ya policy badlo + conflict
   chetaavni) — tab tak Settings mein saaf likho ki sync abhi pakka nahi.
4. **Phir B7–B12, B15–B21** kram se; har fix ke saath upar ki list ka sambandhit
   test `tests/` mein jodo taaki dobara na toote.
5. Deploy copy (B21) har badlaav ke saath taaza karna niyam banao.

*Report khatam. Code mein koi badlaav nahi kiya gaya.*
