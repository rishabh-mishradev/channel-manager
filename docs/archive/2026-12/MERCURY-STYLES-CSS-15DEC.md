# Mercury styles.css hardening draft (15 Dec 2026)

Status: DRAFT, asal code apply NAHI. Mercury low, max 65536, ek-ek call. Helper: {"model": "mercury-3", "usage": {"prompt_tokens": 14383, "completion_tokens": 37671, "total_tokens": 52054, "prompt_tokens_details": {"cached_tokens": 0}, "completion_tokens_details": {"reasoning_tokens": 33646}}, "finish": "stop", "out_chars": 12192}
Posting taale band, kuch post/push/deploy/network/secrets nahi. Apply lane pehle asal code se milaye, overlay test chalaye, tabhi jode.

---

# Channel Manager — styles.css Hardening DRAFT

## 1) Gap List (11 gaps, sab asal code se sabit)

**G1 — Focus outline contrast kam**  
v7 mein `:focus-visible{outline:3px solid rgba(168,74,40,.55)}` — 55% alpha white par blend hokar ~#CF9B89 banta hai, contrast ~2.39:1 (WCAG 1.4.11 ka 3:1 se kam).

**G2 — Form/chat input focus indicator almost invisible**  
`.form input:focus` ka `box-shadow:0 0 0 4px rgba(224,82,110,.16)` — 16% alpha ring ~1.17:1 contrast (dikhta hi nahi). `.chat-form input:focus` mein sirf `border-color:var(--accent)` — koi ring nahi. Sirf 1px border change bacha hai.

**G3 — `.chat-voice` touch target chhota**  
`min-height:38px` — 44px (WCAG 2.5.5) se kam.

**G4 — `.queue-item .q-btn.q-del` bahut chhota**  
`padding:0 2px;font-size:15px` — icon-only ~19px, koi min-width/height nahi. 24px minimum se bhi kam.

**G5 — Slider dots non-text contrast**  
`.slider-dots button::after{background:var(--line)}` — #e9e6e0 vs white = 1.27:1, 3:1 se kam.

**G6 — Dark mode missing**  
Poori file mein `@media (prefers-color-scheme: dark)` kahin nahi; saare rang hardcoded light.

**G7 — Devanagari overflow**  
Sirf `.meta,.item h3,.card` par `overflow-wrap:anywhere` hai. `.chat-head h3`, `.queue-item .q-text`, `.hero h2`, `.hero p`, `.today`, `.hint`, `.stage-col>h3`, `.more-card h3` — kisi par nahi.

**G8 — `ff-no-anim` feature flag incomplete**  
Sirf `body::before`, `.stage-empty::before`, `.card.meta::before`, `.sahayak-char .eye` band hote hain. Miss hota hai: `.badge` (badgePop), `.emptyBob`, `chotuIdle`, `chotuAlert`, typing `blink`, `.ripple`, `.skel::after` shimmer, `msgIn`, `riseIn`, `tabIn`, `sheetUp`, `navPop`, `chotuBlink`.

**G9 — Chat panel mobile height overflow**  
`height:min(600px,calc(100dvh - 120px))` + `bottom:calc(88px + env(safe-area-inset-bottom))` → top = 32px − inset; inset ≥32px par top negative (clip).

**G10 — `body::before` infinite animation**  
`animation:bgDrift 36s ease-in-out infinite alternate` — `position:fixed` element par hamesha chalne wala transform; mobile par continuous repaint/battery drain.

**G11 — Hidden scrollbars**  
`.tabs`, `.slider`, `.chat-chips` par `scrollbar-width:none` + `::-webkit-scrollbar{display:none}` — horizontal scroll affordance gayab.

---

## 2) Patch (styles.css ke end par append karo)

```css
/* ============================================================
   HARDENING DRAFT (accessibility/quality) — append-only
   ============================================================ */

/* G1: solid focus outline */
:focus-visible{outline:3px solid var(--accent);outline-offset:2px}

/* G2: form/chat inputs — solid 2px ring + soft halo */
.form input:focus,.form select:focus,.form textarea:focus,.row input:focus,
.chat-form input:focus{outline:none;border-color:var(--accent);
  box-shadow:0 0 0 2px var(--accent),0 0 0 4px var(--accent-soft)}

/* G3+G4: touch targets ≥44px */
.chat-voice{min-height:44px}
.queue-item .q-btn.q-del{min-width:44px;min-height:44px;display:grid;place-items:center}

/* G5: slider dots meet 3:1 */
.slider-dots button::after{background:var(--muted)}

/* G7: Devanagari long-line overflow */
.chat-head h3,.queue-item .q-text,.hero h2,.hero p,.today,.hint,
.stage-col>h3,.more-card h3{overflow-wrap:anywhere}

/* G8: feature flag kills ALL animation */
body.ff-no-anim *,body.ff-no-anim *::before,body.ff-no-anim *::after{
  animation:none!important;transition:none!important}

/* G9: chat panel top stays inside viewport */
@media(max-width:760px){
  .chat-panel{height:min(600px,calc(100dvh - 88px - env(safe-area-inset-bottom)))}
}

/* G10: bg drift only on desktop hover devices */
@media(hover:none),(max-width:760px){
  body::before{animation:none}
}

/* G11: visible thin scrollbars on horizontal scrollers */
.tabs,.slider,.chat-chips{scrollbar-width:thin;scrollbar-color:var(--line) transparent}
.tabs::-webkit-scrollbar,.slider::-webkit-scrollbar,.chat-chips::-webkit-scrollbar{
  height:6px;display:block}
.tabs::-webkit-scrollbar-thumb,.slider::-webkit-scrollbar-thumb,
.chat-chips::-webkit-scrollbar-thumb{background:var(--line);border-radius:99px}

/* G6: dark mode */
@media (prefers-color-scheme: dark){
  :root{
    --bg:#161412;--surface:#221f1b;--surface-2:#2c2823;
    --text:#ece7e0;--muted:#b3aba0;--faint:#8a8278;--line:#3b352d;
    --accent:#e07a52;--accent-soft:#3a2a20;
    --green:#7cc7a2;--yellow:#e0b86a;--red:#ef8a8a;
    --snap:#f08aa0;--ramtech:#6db8e8;--editing:#f0b860;
    --shadow:0 1px 2px rgba(0,0,0,.5),0 8px 24px rgba(0,0,0,.35);
    --shadow-lg:0 12px 40px rgba(0,0,0,.55);
  }
  body{background:var(--bg)}
  body::before{background:
      radial-gradient(38vmax 30vmax at 8% -4%,rgba(224,82,110,.12),transparent 65%),
      radial-gradient(36vmax 28vmax at 102% 6%,rgba(31,143,209,.10),transparent 65%),
      radial-gradient(34vmax 30vmax at 88% 108%,rgba(232,147,12,.12),transparent 65%),
      radial-gradient(28vmax 24vmax at -6% 96%,rgba(193,95,60,.10),transparent 65%),
      var(--bg)}
  body::after{opacity:.3}
  ::selection{background:#4a3428;color:var(--text)}
  .topbar{background:rgba(30,27,23,.88);border-color:var(--line)}
  .pill{background:var(--surface);border-color:var(--line)}
  .tabs button:hover{background:var(--surface-2);border-color:var(--line)}
  .hero{background:
      radial-gradient(340px 200px at 96% -10%,rgba(224,82,110,.10),transparent 65%),
      radial-gradient(300px 190px at -4% 112%,rgba(31,143,209,.08),transparent 65%),
      linear-gradient(180deg,var(--surface),var(--surface-2));
    border-color:var(--line)}
  .stat:nth-child(4n+1){background:#2e2024}
  .stat:nth-child(4n+2){background:#1d2831}
  .stat:nth-child(4n+3){background:#2e2718}
  .stat:nth-child(4n+4){background:#2c211b}
  .hero-chip{background:var(--surface);border-color:var(--line)}
  .hero-chip:hover{background:var(--surface-2)}
  .today{background:linear-gradient(120deg,#2e241c,#2e2024 60%,#1d2831);border-color:var(--line)}
  .card,.item{background:var(--surface);border-color:var(--line)}
  .item:hover{border-color:#4a4238}
  .tag{background:var(--surface-2);color:var(--muted)}
  .tag.green{background:#1d2e24;color:var(--green)}
  .tag.yellow{background:#2e2818;color:var(--yellow)}
  .tag.red{background:#2e1e1e;color:#f08a8a}
  .progress{background:var(--surface-2)}
  .stage-col{background:rgba(40,36,31,.75);border-color:var(--line)}
  .stage-empty,.queue-empty,.card.meta{
    background:radial-gradient(120px 70px at 50% 0,rgba(232,147,12,.10),transparent 70%),var(--surface-2);
    border-color:#4a4238}
  .btn.ghost{background:var(--surface);border-color:var(--line)}
  .btn.ghost:hover{background:var(--surface-2)}
  .btn.danger{background:#4a2a2a;color:#f08a8a}
  .btn.danger:hover{background:#543030}
  .badge,.chat-fab .fab-badge{background:#c04a4a}
  .form input,.form select,.form textarea,.row input{
    background:var(--surface);border-color:var(--line)}
  .form input:hover,.form select:hover,.form textarea:hover,.row input:hover{border-color:#4a4238}
  th{color:var(--accent)}
  tbody tr:hover td{background:var(--surface-2)}
  .chat-fab{background:linear-gradient(180deg,var(--surface),var(--surface-2));border-color:#4a4238}
  .chat-panel{background:var(--surface);border-color:var(--line)}
  .chat-head{background:linear-gradient(120deg,#2e241c,#2e2024 60%,#1d2831)}
  .chat-avatar{background:var(--surface-2)}
  .chat-close{background:var(--surface-2);color:var(--muted)}
  .chat-close:hover{background:#3b352d}
  .chat-voice{background:var(--surface-2);color:var(--muted)}
  .msg.bot{background:var(--surface);border-color:var(--line)}
  .chat-chips button{background:var(--surface);border-color:var(--line)}
  .chat-chips button:hover{background:var(--surface-2);border-color:#4a4238}
  .chat-form input{background:var(--surface-2);border-color:var(--line)}
  .queue-item{background:var(--surface-2)}
  .queue-item .q-status{background:#2e2818;color:var(--yellow)}
  .queue-item .q-status.done{background:#1d2e24;color:var(--green)}
  .queue-item .q-btn{background:var(--surface);border-color:var(--line)}
  .more-card{background:linear-gradient(180deg,var(--surface),var(--surface-2))}
  .more-grid button{background:var(--surface);border-color:var(--line)}
  .more-grid .ic-svg{background:#2c211b}
  .more-grid button:nth-child(3n+1) .ic-svg{background:#2e2024}
  .more-grid button:nth-child(3n+2) .ic-svg{background:#1d2831}
  .more-grid button:nth-child(3n+3) .ic-svg{background:#2e2718}
  .more-close{background:var(--surface-2)}
  .bottom-nav{background:rgba(30,27,23,.92);border-color:var(--line)}
  .bottom-nav button.active{background:linear-gradient(160deg,#2e2024,#2e241c);color:var(--accent)}
  .slider-dots button::after{background:var(--muted)}
  .skel::after{background:linear-gradient(100deg,transparent 30%,rgba(255,255,255,.06) 50%,transparent 70%)}
  .human-upload{background:linear-gradient(180deg,var(--surface),var(--surface-2));border-color:#4a4238}
  .tag.human-tag{background:#2e2818;color:#e8c89a}
  .media-empty{border-color:var(--line);color:var(--muted)}
}
```

---

## 3) Offline Test Code (network-zero)

```js
// offline-test.js — node offline-test.js (styles.css same folder mein)
const fs=require('fs');const css=fs.readFileSync('styles.css','utf8');
let p=0,f=0;const ck=(n,c)=>{c?(p++,console.log('PASS '+n)):(f++,console.log('FAIL '+n))};
ck('G1 focus solid',/focus-visible\{[^}]*outline:3px solid var\(--accent\)/.test(css));
ck('G2 chat-input ring',/\.chat-form input:focus\{[^}]*box-shadow/.test(css));
ck('G3 chat-voice 44',/\.chat-voice\{[^}]*min-height:44px/.test(css));
ck('G4 q-del 44',/\.queue-item \.q-btn\.q-del\{[^}]*min-width:44px/.test(css));
ck('G5 dots muted',/\.slider-dots button::after\{[^}]*background:var\(--muted\)/.test(css));
ck('G6 dark mode',/@media \(prefers-color-scheme: dark\)/.test(css));
ck('G7 overflow-wrap',/\.chat-head h3,\.queue-item \.q-text,\.hero h2,\.hero p,\.today,\.hint,\.stage-col>h3,\.more-card h3\{[^}]*overflow-wrap:anywhere/.test(css));
ck('G8 ff-no-anim all',/body\.ff-no-anim \*,body\.ff-no-anim \*::before,body\.ff-no-anim \*::after\{[^}]*animation:none!important/.test(css));
ck('G9 panel height',/\.chat-panel\{[^}]*height:min\(600px,calc\(100dvh - 88px - env\(safe-area-inset-bottom\)\)\)/.test(css));
ck('G10 drift gated',/@media\(hover:none\),\(max-width:760px\)\{[^}]*body::before\{animation:none/.test(css));
ck('G11 scrollbar thin',/\.tabs,\.slider,\.chat-chips\{[^}]*scrollbar-width:thin/.test(css));
console.log(`\n${p} passed, ${f} failed`);process.exit(f?1:0);
```

---

## 4) Behaviour Changes (owner ko batana)

1. **Dark mode** — OS dark mode users ko ab dark UI dikhegi.
2. **Slider dots darker** — inactive dots ab `--muted` (#5f5d58) hain, pehle #e9e6e0.
3. **Focus outline solid** — ab `--accent` solid 3px, pehle 55% alpha.
4. **Chat voice + queue delete buttons bade** — 44px touch target.
5. **Background drift animation mobile/touch par band** — static background.
6. **Tabs/slider/chips par thin scrollbar dikhegi** — pehle hidden.
7. **Chat panel height** — mobile par safe-area ke hisaab se thoda adjust.

---

## 5) NOT VERIFIED

- `.progress i{width:0}` — agar JS inline width set karta hai toh theek; nahi toh progress bars khali dikhengi. JS code check karna hai.
- Dark mode completeness — kuch hardcoded colors miss ho sakte hain; har screen par visual QA chahiye.
- G9 panel height fix — safe-area inset ≥32px wale devices par test karna hai.
- `body::before` z-index:-1 painting — cross-browser visual QA.
- Focus ring har interactive element par — keyboard walkthrough.
- `scrollbar-color` Firefox vs WebKit — cross-browser check.

---

## 6) Apply Notes

- **File:** `styles.css` (single file, append-only patch — end par paste karo).
- **Mirror deploy:** agar staging + production alag hain (ya CDN + origin), dono par same patch lagao.
- **HTML/JS changes:** koi nahi.
- **Test:** patch ke baad `node offline-test.js` chalao — 11/11 PASS hona chahiye.
- **Rollback:** patch block ko hatao — baaki sab unchanged.
- **Posting locks:** `POSTING_ENABLED=false`, `POSTING_NOT_BEFORE=2026-12-17` — ye draft CSS ko chhoota nahi; locks unchanged rahenge.
- **FrameWala** final naam hai — is draft mein koi naam change nahi.

[DRAFT COMPLETE]