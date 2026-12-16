# Mercury Cycle54 — app-side photo_post queue draft (16 Dec 2026 ~03:55 IST)

> 03:50 IST 5-min check: Cycle53 backend runner Muse ne apply kiya
> (21/21 test pass); agla gap app side mila — app.js queueGeneration
> kind whitelist mein photo_post nahi, maangne par chup-chaap reel
> ban jata hai. Mercury ko Cycle54 draft diya, 7,068 tokens, stop.
>
> Muse-verify kami (apply se pehle sudhaarni hain):
> 1. VALID_KINDS/TOAST_MAP constants app.js mein hain hi nahi —
>    whitelist aur toast map dono queueGeneration ke andar inline
>    hain; diff asal inline line par lagega.
> 2. Validation par throw galat hai — app ka pattern toast + return
>    null hai (formatViolation/lyrics waisa hi karte hain); throw
>    UI tod sakta hai. Whitespace-only caption/title bhi rokna hai,
>    sirf empty nahi; caption/title >500 par bhi app-side rok
>    (backend limit 500 pakki hai, UNKNOWN nahi).
> 3. reel_kind asal code mein photo_post par post.reel_kind||""
>    jayega (undefined nahi) — apply par photo_post ke liye ""
>    pakka karna hai, test 11 ka expected sudharna hoga.
> 4. image_prompt faisla sahi hai: photo_post par script kabhi
>    nahi, post.image_prompt -> topic -> title.
> Agla kadam: in sudhaaron ke saath app.js + deploy/app.js apply,
> JS test, button wiring dhoondhna. Ek aur draft nahi.

---

**Mercury bol raha hai — Cycle54 draft taiyaar hai. Neeche exact diff, faisle, tests, aur risks hain. Sab kuch ek hi baar mein, bina kisi invention ke.**

---

### 1. Exact Diff — `queueGeneration` mein `photo_post` jodna

**Diff 1: Whitelist (line ~15)**
```diff
- const VALID_KINDS = ["reel","song","song_reel","thumbnail","image"];
+ const VALID_KINDS = ["reel","song","song_reel","thumbnail","image","photo_post"];
```

**Diff 2: Toast Map (line ~20)**
```diff
- const TOAST_MAP = {reel:"Reel", song:"Gaana", song_reel:"Gaana video", thumbnail:"Thumbnail", image:"Photo"};
+ const TOAST_MAP = {reel:"Reel", song:"Gaana", song_reel:"Gaana video", thumbnail:"Thumbnail", image:"Photo", photo_post:"Photo Post"};
```

**Diff 3: `image_prompt` logic (job object ke andar)**
```diff
- image_prompt: post.script || post.title,
+ image_prompt: (kind === 'photo_post') 
+   ? (post.image_prompt || post.topic || post.title) 
+   : (post.script || post.title),
```

**Diff 4: Fail-closed validation (`queueGeneration` ke shuruaat mein, `formatViolation` ke baad)**
```diff
+ if (kind === 'photo_post' && !post.caption && !post.title) {
+   throw new Error('photo_post ke liye caption ya title zaroori hai');
+ }
```

**Diff 5: `reel_kind` guard (check karo, change nahi)**
- Agar pehle se `if (kind === 'reel' || kind === 'song_reel') { job.reel_kind = ... }` hai, toh kuch change nahi chahiye. Bas confirm karo ki `photo_post` is condition mein nahi aata. Agar koi generic `if (kind !== 'image')` jaisa hai, toh use `photo_post` ke liye bhi `reel_kind` set kar dega — woh galat hai. Isliye ensure karo ki `reel_kind` sirf `reel`/`song_reel` ke liye set ho.

---

### 2. `image_prompt` ka faisla

**Faisla:** `photo_post` ke liye `post.script || post.title` **sahi nahi** hai.

**Wajah:** Backend runner `image_prompt/prompt/topic/title` se prompt leta hai. `script` usually lambi hoti hai (paragraph jaisi). Diffusion image models ko concise, descriptive prompt chahiye hota hai — lambi script se subject dilute ho jata hai, artifacts aate hain, aur output random ho jata hai. Isliye:

- Pehle `post.image_prompt` (agar field exist karti hai) — yeh sabse specific hai.
- Warna `post.topic` — yeh short aur focused hota hai.
- Warna `post.title` — yeh bhi short hota hai.

`script` ko `photo_post` ke liye kabhi use nahi karna chahiye. (Diff 3 mein yeh implement kiya hai.)

---

### 3. Caption/Title validation — Fail-closed salah

**Faisla:** App side pehle hi rokna chahiye (fail-closed).

**Wajah:** Backend render dry_run hai, lekin job queue mein jayega aur process hoga. Agar `caption` bhi khaali hai aur `title` bhi khaali hai, toh backend ke paas kuch bhi nahi hoga — woh fail karega ya garbage output dega. Isliye app ko pehle hi error throw karna chahiye.

**Implementation:** Diff 4 mein `throw new Error(...)` add kiya hai. Title ki length ka threshold UNKNOWN hai (context mein nahi diya), isliye sirf empty check kiya hai. Agar tumhe length limit chahiye, toh woh alag se define karni padegi.

---

### 4. UI Button Wiring — Muse ko kya dhoondhna hoga

Muse ko `app.js` mein yeh cheezein dhoondhni hain:

1. **`generateForPost(id, kind)`** — yeh main function hai jo `queueGeneration` ko call karta hai. Isko dhoondh kar dekho ki `kind` kaise pass hota hai.
2. **Button rendering pattern** — `onClick={() => generateForPost(post.id, 'reel')}` jaisa kuch. Search karo `'reel'`, `'song'`, `'thumbnail'`, `'image'` strings ko UI components mein.
3. **Dropdown/menu component** — agar ek dropdown hai jo kinds dikhata hai, toh usme `photo_post` add karna hoga. Search karo `VALID_KINDS` ya `TOAST_MAP` ka use UI mein.
4. **Conditional rendering based on channel** — `formatViolation` pehle se hai, lekin UI mein bhi channel ke hisaab se buttons dikhate honge. Search karo `post.channel` aur `kind` ka combination.
5. **`handleGenerate` ya `createJob`** — koi wrapper function ho sakta hai jo `queueGeneration` ko call karta hai. Wahan bhi `kind` whitelist check ho sakta hai.

**Note:** Button ki exact position UNKNOWN hai — sirf patterns bataye hain.

---

### 5. Tests ki List (10+)

Style: Node.js se chalne wala, `app.js` source par regex + behaviour dono.

| # | Test Naam | Input | Expected |
|---|-----------|-------|----------|
| 1 | `Whitelist contains photo_post` | `app.js` source read karo | Regex `/["']photo_post["']/` `VALID_KINDS` array mein match ho |
| 2 | `Toast map has photo_post` | Source regex | `photo_post:\s*["']Photo Post["']` match ho |
| 3 | `image_prompt uses post.image_prompt for photo_post` | Mock `post = {image_prompt: 'custom prompt', topic: 'topic', title: 'title', script: 'long script'}`; call `queueGeneration(id, 'photo_post')` | `job.image_prompt === 'custom prompt'` |
| 4 | `image_prompt falls back to topic` | `post = {topic: 'topic', title: 'title', script: 'long'}` | `job.image_prompt === 'topic'` |
| 5 | `image_prompt falls back to title` | `post = {title: 'title', script: 'long'}` | `job.image_prompt === 'title'` |
| 6 | `image_prompt for non-photo_post still uses script` | `post = {script: 'script', title: 'title'}`; `kind='reel'` | `job.image_prompt === 'script'` |
| 7 | `Validation throws if caption and title empty` | `post = {caption: '', title: ''}`; `kind='photo_post'` | `expect(() => queueGeneration(...)).toThrow()` |
| 8 | `Validation passes if caption exists` | `post = {caption: 'cap', title: ''}` | No throw, job ban jata hai |
| 9 | `Validation passes if title exists` | `post = {caption: '', title: 'title'}` | No throw |
| 10 | `Duplicate prevention works for photo_post` | Pehle call karo, phir same `post_id` + `kind='photo_post'` se dobara call karo | Doosri call existing job return kare, naya nahi banaye |
| 11 | `reel_kind is undefined for photo_post` | `kind='photo_post'` job banao | `job.reel_kind === undefined` (ya null) |
| 12 | `No fallback to reel for photo_post` | Source regex check karo ki `kind === 'reel'` fallback `photo_post` ke liye nahi hai | Regex `/photo_post[\s\S]*?reel/` match na ho |
| 13 | `formatViolation allows photo_post for all channels` | `post.channel = 'snap'/'ramtech'/'editing'`; `kind='photo_post'` | `formatViolation` false return kare (koi error nahi) |

---

### 6. Risk List

1. **Purane kinds ka regression:** `image_prompt` logic change kiya hai — agar `kind === 'photo_post'` ka guard sahi nahi laga, toh `reel`/`song` ke liye bhi `image_prompt` galat ho sakta hai (script ki jagah topic use hoga). Diff 3 mein guard hai, lekin test 6 se confirm karo.
2. **Duplicate prevention:** `_mine` filter `generation_kind===kind` use karta hai. Agar `photo_post` ko kisi aur jagah `reel` mein normalize kiya jata hai (jaise pehle ho raha tha), toh duplicate prevention fail ho jayega — do alag jobs ban sakti hain. Ensure karo ki `kind` `photo_post` hi rahe.
3. **Sync issue:** Backend `photoPostSeenHashes` inject karta hai. Agar app `channel` sahi nahi bhejta (ya `kind` galat hai), toh backend seen-hash match nahi kar payega — duplicate posts generate ho sakti hain (dry_run mein nahi dikhega, lekin production mein problem).
4. **post.status MAKING:** Jab job banta hai, `post.status` shayad `MAKING` set hota hai. Agar `photo_post` is status transition mein handle nahi hota, toh post stuck ho sakti hai. Check karo ki `MAKING` status kis condition par set hota hai.
5. **reel_kind field:** Agar `photo_post` ke liye `reel_kind` set ho jata hai (galat condition ki wajah se), toh backend usse ignore karega ya error dega. Test 11 se confirm karo.
6. **Toast map missing:** Agar `photo_post` toast map mein nahi hai, toh `undefined` dikhega (ya crash). Diff 2 mein fix kiya hai, lekin test 2 se confirm karo.
7. **Validation edge case:** Title lamba ho (e.g., 500 chars) lekin caption khaali ho — abhi sirf empty check hai, length check nahi. Isse backend par poor prompt ja sakta hai. (Threshold UNKNOWN hai, isliye abhi implement nahi kiya.)

---

**Final note:** Yehi draft hai. Muse ko sirf upar ke diffs apply karne hain, tests chalane hain, aur risk list check karni hai. Koi posting path nahi banaya gaya hai — sab dry_run hai.