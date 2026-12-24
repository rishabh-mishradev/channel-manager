# Mercury index.html hardening draft (15 Dec 2026)

Status: DRAFT, asal code apply NAHI. Mercury low, max 65536, ek-ek call. Helper: {"model": "mercury-3", "usage": {"prompt_tokens": 9087, "completion_tokens": 25825, "total_tokens": 34912, "prompt_tokens_details": {"cached_tokens": 0}, "completion_tokens_details": {"reasoning_tokens": 20530}}, "finish": "stop", "out_chars": 16952}
Posting taale band, kuch post/push/deploy/network/secrets nahi. Apply lane pehle asal code se milaye, overlay test chalaye, tabhi jode.

---

# Hardening DRAFT — index.html

## 1) Gap List

**Gap 1 — Tab semantics missing**  
Evidence: `<nav class="tabs" id="tabs">` (line ~24) ke buttons par sirf `data-tab` aur `class="active"` hai — koi `role="tablist"`, `role="tab"`, `aria-selected`, `aria-controls` nahi. Sections (`<section id="tab-dashboard" class="tab active">`) par `role="tabpanel"` aur `aria-labelledby` nahi. Screen reader tab pattern samajh nahi sakta.

**Gap 2 — Tab buttons missing `type="button"`**  
Evidence: `<nav class="tabs">` ke saare 12 buttons (lines 25–36) par `type` attribute nahi. Default `type="submit"` hai. Abhi form ke bahar hain, isliye submit nahi hota, par koi future form nesting accidental submission de sakti hai. Hardening ke liye explicit `type="button"` chahiye.

**Gap 3 — No skip link**  
Evidence: `<body>` seedha `<header class="topbar">` se khulta hai (line ~20). Koi skip-to-content link nahi. Keyboard user ko poora header + 12-tab nav tab karke main content tak pahunchna padta hai.

**Gap 4 — No noscript**  
Evidence: Document mein kahin `<noscript>` nahi. JS band hone par page khali sections dikhata hai bina kisi explanation ke.

**Gap 5 — Live regions missing**  
Evidence:  
- `<span id="netStatus" class="pill">…</span>` (line ~22) — JS update karta hai, `aria-live` nahi.  
- `<div id="toast"></div>` (line ~290) — `aria-live` nahi.  
- `<p class="hint" id="loginState"></p>`, `<p class="hint" id="cloudState"></p>`, `<p class="hint" id="aiKeyState"></p>`, `<p class="hint" id="aiBackendState"></p>` — sab dynamically update hote hain, kisi par `aria-live` nahi.

**Gap 6 — Chat input lacks accessible name**  
Evidence: `<input id="chatInput" autocomplete="off" placeholder="Puchho…">` (line ~310) — na `<label>` hai, na `aria-label`. Placeholder accessible name nahi hota.

**Gap 7 — shayariFilter lacks accessible name + autocomplete**  
Evidence: `<input id="shayariFilter" placeholder="Mood se chhano…">` (line ~230) — na label, na aria-label, na `autocomplete="off"`. Browser autofill interfere kar sakta hai.

**Gap 8 — Hidden file inputs not keyboard accessible**  
Evidence: `<input id="metricsFile" type="file" accept=".csv,application/json" hidden>` (line ~200), `<input id="nightlyPackFile" type="file" accept="application/json" hidden>` (line ~265), `<input id="importFile" type="file" accept="application/json" hidden>` (line ~285) — `hidden` attribute inhe tab order se hata deta hai. Keyboard user file picker khol nahi sakta.

**Gap 9 — Chat dialog missing modal semantics**  
Evidence: `<div class="chat-panel" id="chatPanel" role="dialog" aria-label="Chotu chat">` (line ~292) — `aria-modal` nahi, `aria-labelledby` nahi jo visible heading ko reference kare. `aria-label` duplicate hai, heading se link nahi.

**Gap 10 — moreBtn/moreSheet missing ARIA state**  
Evidence: `<button type="button" id="moreBtn" aria-haspopup="true">` (line ~330) — `aria-expanded` nahi. `<div class="more-sheet" id="moreSheet" hidden>` (line ~333) — `role` nahi, `aria-labelledby` nahi.

**Gap 11 — Cloud form anon key missing autocomplete**  
Evidence: `<input name="anon" type="password" placeholder="publishable key">` (line ~255) — `autocomplete` nahi. Password manager is publishable key ko password samajh kar save karne ki peshkash kar sakta hai.

**Gap 12 — Bottom nav active state missing aria-current**  
Evidence: `<button type="button" data-tab="dashboard" class="active">` (line ~320) — `class="active"` hai par `aria-current="page"` nahi. Screen reader user ko current nav item pata nahi chalta.

---

## 2) Exact Patch

Neeche find/replace operations hain. Order mein apply karo.

### P1: Skip link + noscript
**Find:**  
```html
<body>
 <header class="topbar">
```
**Replace:**  
```html
<body>
 <a class="skip-link" href="#main-content">Main content par jao</a>
 <noscript><p class="noscript-warn">Yeh app JavaScript ke bina nahi chalega. Kripya JavaScript chalu karo.</p></noscript>
 <header class="topbar">
```

### P2: Main id
**Find:** `<main>`  
**Replace:** `<main id="main-content">`

### P3: Tabs nav role
**Find:** `<nav class="tabs" id="tabs">`  
**Replace:** `<nav class="tabs" id="tabs" role="tablist" aria-label="Main tabs">`

### P4: Tab buttons (12 replacements)

| # | Find | Replace |
|---|---|---|
| 1 | `<button data-tab="dashboard" class="active">` | `<button type="button" role="tab" id="tab-btn-dashboard" data-tab="dashboard" class="active" aria-selected="true" aria-controls="tab-dashboard">` |
| 2 | `<button data-tab="channels">` | `<button type="button" role="tab" id="tab-btn-channels" data-tab="channels" aria-selected="false" aria-controls="tab-channels">` |
| 3 | `<button data-tab="schedule">` | `<button type="button" role="tab" id="tab-btn-schedule" data-tab="schedule" aria-selected="false" aria-controls="tab-schedule">` |
| 4 | `<button data-tab="pipeline">` | `<button type="button" role="tab" id="tab-btn-pipeline" data-tab="pipeline" aria-selected="false" aria-controls="tab-pipeline">` |
| 5 | `<button data-tab="approval">` | `<button type="button" role="tab" id="tab-btn-approval" data-tab="approval" aria-selected="false" aria-controls="tab-approval">` |
| 6 | `<button data-tab="replies">` | `<button type="button" role="tab" id="tab-btn-replies" data-tab="replies" aria-selected="false" aria-controls="tab-replies">` |
| 7 | `<button data-tab="analysis">` | `<button type="button" role="tab" id="tab-btn-analysis" data-tab="analysis" aria-selected="false" aria-controls="tab-analysis">` |
| 8 | `<button data-tab="trends">` | `<button type="button" role="tab" id="tab-btn-trends" data-tab="trends" aria-selected="false" aria-controls="tab-trends">` |
| 9 | `<button data-tab="shayari">` | `<button type="button" role="tab" id="tab-btn-shayari" data-tab="shayari" aria-selected="false" aria-controls="tab-shayari">` |
| 10 | `<button data-tab="generate">` | `<button type="button" role="tab" id="tab-btn-generate" data-tab="generate" aria-selected="false" aria-controls="tab-generate">` |
| 11 | `<button data-tab="ai">` | `<button type="button" role="tab" id="tab-btn-ai" data-tab="ai" aria-selected="false" aria-controls="tab-ai">` |
| 12 | `<button data-tab="settings">` | `<button type="button" role="tab" id="tab-btn-settings" data-tab="settings" aria-selected="false" aria-controls="tab-settings">` |

### P5: Section roles (12 replacements)

| # | Find | Replace |
|---|---|---|
| 1 | `<section id="tab-dashboard" class="tab active">` | `<section id="tab-dashboard" class="tab active" role="tabpanel" aria-labelledby="tab-btn-dashboard">` |
| 2 | `<section id="tab-channels" class="tab">` | `<section id="tab-channels" class="tab" role="tabpanel" aria-labelledby="tab-btn-channels">` |
| 3 | `<section id="tab-schedule" class="tab">` | `<section id="tab-schedule" class="tab" role="tabpanel" aria-labelledby="tab-btn-schedule">` |
| 4 | `<section id="tab-pipeline" class="tab">` | `<section id="tab-pipeline" class="tab" role="tabpanel" aria-labelledby="tab-btn-pipeline">` |
| 5 | `<section id="tab-approval" class="tab">` | `<section id="tab-approval" class="tab" role="tabpanel" aria-labelledby="tab-btn-approval">` |
| 6 | `<section id="tab-replies" class="tab">` | `<section id="tab-replies" class="tab" role="tabpanel" aria-labelledby="tab-btn-replies">` |
| 7 | `<section id="tab-analysis" class="tab">` | `<section id="tab-analysis" class="tab" role="tabpanel" aria-labelledby="tab-btn-analysis">` |
| 8 | `<section id="tab-trends" class="tab">` | `<section id="tab-trends" class="tab" role="tabpanel" aria-labelledby="tab-btn-trends">` |
| 9 | `<section id="tab-shayari" class="tab">` | `<section id="tab-shayari" class="tab" role="tabpanel" aria-labelledby="tab-btn-shayari">` |
| 10 | `<section id="tab-generate" class="tab">` | `<section id="tab-generate" class="tab" role="tabpanel" aria-labelledby="tab-btn-generate">` |
| 11 | `<section id="tab-ai" class="tab">` | `<section id="tab-ai" class="tab" role="tabpanel" aria-labelledby="tab-btn-ai">` |
| 12 | `<section id="tab-settings" class="tab">` | `<section id="tab-settings" class="tab" role="tabpanel" aria-labelledby="tab-btn-settings">` |

### P6: Live regions

| Find | Replace |
|---|---|
| `<span id="netStatus" class="pill">…</span>` | `<span id="netStatus" class="pill" aria-live="polite">…</span>` |
| `<div id="toast"></div>` | `<div id="toast" aria-live="assertive"></div>` |
| `<p class="hint" id="loginState"></p>` | `<p class="hint" id="loginState" aria-live="polite"></p>` |
| `<p class="hint" id="cloudState"></p>` | `<p class="hint" id="cloudState" aria-live="polite"></p>` |
| `<p class="hint" id="aiKeyState"></p>` | `<p class="hint" id="aiKeyState" aria-live="polite"></p>` |
| `<p class="hint" id="aiBackendState"></p>` | `<p class="hint" id="aiBackendState" aria-live="polite"></p>` |

### P7: Chat input
**Find:** `<input id="chatInput" autocomplete="off" placeholder="Puchho…">`  
**Replace:** `<input id="chatInput" autocomplete="off" placeholder="Puchho…" aria-label="Chotu se puchho">`

### P8: shayariFilter
**Find:** `<input id="shayariFilter" placeholder="Mood se chhano…">`  
**Replace:** `<input id="shayariFilter" placeholder="Mood se chhano…" aria-label="Shayari mood se chhano" autocomplete="off">`

### P9: Hidden file inputs

| Find | Replace |
|---|---|
| `<input id="metricsFile" type="file" accept=".csv,application/json" hidden>` | `<input id="metricsFile" type="file" accept=".csv,application/json" class="visually-hidden">` |
| `<input id="nightlyPackFile" type="file" accept="application/json" hidden>` | `<input id="nightlyPackFile" type="file" accept="application/json" class="visually-hidden">` |
| `<input id="importFile" type="file" accept="application/json" hidden>` | `<input id="importFile" type="file" accept="application/json" class="visually-hidden">` |

### P10: Chat dialog
**Find:** `<div class="chat-panel" id="chatPanel" role="dialog" aria-label="Chotu chat">`  
**Replace:** `<div class="chat-panel" id="chatPanel" role="dialog" aria-modal="true" aria-labelledby="chatTitle">`

**Find:** `<h3>Chotu</h3>`  
**Replace:** `<h3 id="chatTitle">Chotu</h3>`

### P11: moreBtn/moreSheet
**Find:** `<button type="button" id="moreBtn" aria-haspopup="true">`  
**Replace:** `<button type="button" id="moreBtn" aria-haspopup="true" aria-expanded="false">`

**Find:** `<div class="more-sheet" id="moreSheet" hidden>`  
**Replace:** `<div class="more-sheet" id="moreSheet" role="dialog" aria-labelledby="moreSheetTitle" hidden>`

**Find:** `<h3>Sab kuch</h3>`  
**Replace:** `<h3 id="moreSheetTitle">Sab kuch</h3>`

### P12: Cloud form anon key
**Find:** `<input name="anon" type="password" placeholder="publishable key">`  
**Replace:** `<input name="anon" type="password" placeholder="publishable key" autocomplete="off">`

### P13: Bottom nav aria-current
**Find:** `<button type="button" data-tab="dashboard" class="active">`  
**Replace:** `<button type="button" data-tab="dashboard" class="active" aria-current="page">`

---

## 3) Offline Test Code

`offline-test.js` — `node offline-test.js` chalao, network-zero.

```javascript
#!/usr/bin/env node
const fs = require('fs');
const html = fs.readFileSync('index.html', 'utf8');
const fails = [];
const ok = (cond, label) => { if (!cond) fails.push(label); };

ok(/class="skip-link"/.test(html), 'skip link');
ok(/id="main-content"/.test(html), 'main id');
ok(/<noscript>/.test(html), 'noscript');

ok(/<nav class="tabs"[^>]*role="tablist"/.test(html), 'tabs role=tablist');
const tabsNav = html.match(/<nav class="tabs"[\s\S]*?<\/nav>/);
if (tabsNav) {
  const btns = tabsNav[0].match(/<button[^>]*>/g) || [];
  ok(btns.length === 12, '12 tab buttons (got ' + btns.length + ')');
  for (const b of btns) {
    ok(b.includes('type="button"'), 'tab type: ' + b.slice(0,50));
    ok(b.includes('role="tab"'), 'tab role: ' + b.slice(0,50));
    ok(b.includes('aria-selected='), 'tab aria-selected: ' + b.slice(0,50));
    ok(b.includes('aria-controls='), 'tab aria-controls: ' + b.slice(0,50));
  }
}

const sections = html.match(/<section id="tab-[^"]*"[^>]*>/g) || [];
ok(sections.length === 12, '12 sections (got ' + sections.length + ')');
for (const s of sections) {
  ok(s.includes('role="tabpanel"'), 'section tabpanel: ' + s.slice(0,60));
  ok(s.includes('aria-labelledby='), 'section labelledby: ' + s.slice(0,60));
}

ok(/id="netStatus"[^>]*aria-live="polite"/.test(html), 'netStatus live');
ok(/id="toast"[^>]*aria-live="assertive"/.test(html), 'toast live');
for (const id of ['loginState','cloudState','aiKeyState','aiBackendState']) {
  ok(new RegExp('id="' + id + '"[^>]*aria-live="polite"').test(html), id + ' live');
}

ok(/id="chatInput"[^>]*aria-label="Chotu se puchho"/.test(html), 'chat input aria-label');
ok(/id="shayariFilter"[^>]*aria-label="Shayari mood se chhano"/.test(html), 'shayariFilter aria-label');
ok(/id="shayariFilter"[^>]*autocomplete="off"/.test(html), 'shayariFilter autocomplete');

for (const id of ['metricsFile','nightlyPackFile','importFile']) {
  const m = html.match(new RegExp('id="' + id + '"[^>]*'));
  ok(m && !m[0].includes('hidden'), id + ' not hidden');
  ok(m && m[0].includes('visually-hidden'), id + ' visually-hidden');
}

ok(/id="chatPanel"[^>]*aria-modal="true"/.test(html), 'chat aria-modal');
ok(/id="chatPanel"[^>]*aria-labelledby="chatTitle"/.test(html), 'chat labelledby');
ok(/id="chatTitle"/.test(html), 'chat title id');

ok(/id="moreBtn"[^>]*aria-expanded="false"/.test(html), 'moreBtn aria-expanded');
ok(/id="moreSheet"[^>]*role="dialog"/.test(html), 'moreSheet role');
ok(/id="moreSheetTitle"/.test(html), 'moreSheet title id');

ok(/name="anon"[^>]*autocomplete="off"/.test(html), 'anon key autocomplete');
ok(/data-tab="dashboard"[^>]*aria-current="page"/.test(html), 'bottom nav aria-current');

if (fails.length) {
  console.error('FAIL (' + fails.length + '):');
  fails.forEach(f => console.error('  - ' + f));
  process.exit(1);
}
console.log('PASS: all checks verified (12 gaps, 40+ assertions)');
```

---

## 4) Behaviour Changes for Owner

1. **JS tab switching must sync `aria-selected`**: Jo JS `class="active"` toggle karta hai, use `aria-selected="true/false"` tab buttons par aur `aria-current` bottom nav par bhi update karna hoga. Warna ARIA state stale rahegi.
2. **JS must toggle `aria-expanded` on moreBtn**: MoreSheet kholte/band karte waqt `aria-expanded` update karo.
3. **CSS additions required** (styles.css mein, is patch se alag): `.skip-link` (focus hone tak off-screen), `.visually-hidden` (file inputs ke liye), `.noscript-warn` (styling). Ye teeno naye rules hain.
4. **File input interaction change**: Pehle `hidden` (sirf mouse via label). Ab `visually-hidden` — keyboard user Tab se input tak pahunch kar Enter/Space se file picker khol sakta hai. Label click behavior unchanged hai.
5. **Chat dialog semantics**: `aria-modal="true"` add hua — screen reader panel ko modal treat karega. Agar app focus trap implement nahi karti, to confusion ho sakti hai. JS mein focus trap add karne par vichar karo.

---

## 5) NOT VERIFIED

- **app.js behavior**: Verify nahi ho paya ki existing JS naye ARIA attributes se conflict nahi karegi (e.g., agar tab container par `innerHTML` set hota hai, to `role="tabpanel"` wipe ho sakta hai).
- **styles.css**: Verify nahi ho paya ki `.skip-link`, `.visually-hidden`, `.noscript-warn` pehle se exist karte hain ya nahi. Agar karte hain, to Behaviour Changes #3 unnecessary hai.
- **Focus trap**: Chat dialog par `aria-modal="true"` hai par HTML mein koi focus trap nahi. app.js mein hai ya nahi — unknown.
- **More sheet role**: `role="dialog"` chuna based on structure. Agar sheet menu ki tarah behave karti hai, `role="menu"` zyada sahi hota — owner confirmation chahiye.
- **inputmode**: Koi field aisi nahi mili jise `type` ke alawa `inputmode` chahiye (number, date, time, email sab proper types hain). Agar koi custom text field numeric-only expect karta hai, `inputmode="numeric"` chahiye — verify nahi hua.
- **Tabs nav `aria-label`**: "Main tabs" use kiya — owner ko alag label pasand ho to badal sakte hain.

---

## 6) Apply Notes

- **File**: `index.html` only.
- **Mirror deploy**: Agar GitHub Pages aur Cloudflare Workers static dono par deploy hota hai, dono copies par same patch apply karo.
- **Order**: P1 → P13 sequence mein apply karo. Har find string file mein unique hai.
- **Post-apply**: `node offline-test.js` chalao.
- **CSS additions** (styles.css mein, alag commit):
  ```css
  .skip-link { position: absolute; left: -9999px; top: 0; z-index: 9999; background: #111; color: #fff; padding: 8px 16px; }
  .skip-link:focus { left: 0; }
  .visually-hidden { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
  .noscript-warn { background: #fff3cd; border: 1px solid #ffeeba; padding: 12px; margin: 8px; border-radius: 8px; }
  ```
- **JS changes** (app.js mein, alag commit): Tab switch par `aria-selected` sync karo; moreBtn par `aria-expanded` toggle karo.

[DRAFT COMPLETE]