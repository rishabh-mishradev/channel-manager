# Mercury boot.js hardening draft (15 Dec 2026)

Status: DRAFT, asal code apply NAHI. Mercury low, max 65536, ek-ek call. Helper: {"model": "mercury-3", "usage": {"prompt_tokens": 9340, "completion_tokens": 21791, "total_tokens": 31131, "prompt_tokens_details": {"cached_tokens": 0}, "completion_tokens_details": {"reasoning_tokens": 19068}}, "finish": "stop", "out_chars": 10282}
Posting taale band, kuch post/push/deploy/network/secrets nahi. Apply lane pehle asal code se milaye, overlay test chalaye, tabhi jode.

---

**1) GAP LIST**

**Gap 1 — installBtn default visible:**  
`index.html` line `<button id="installBtn" class="btn ghost" type="button">App lagao</button>` mein `hidden` attribute nahi hai → beforeinstallprompt se pehle hi button dikhta hai.

**Gap 2 — appinstalled handler missing:**  
`boot.js` mein sirf `beforeinstallprompt` listener hai. `appinstalled` event par installBtn hide nahi hota, `window.__installPrompt` clear nahi hota.

**Gap 3 — moreBtn par `aria-expanded` nahi:**  
`index.html` mein `<button type="button" id="moreBtn" aria-haspopup="true">` — `aria-expanded` missing → screen reader ko pata nahi chalta ki sheet khuli hai ya band.

**Gap 4 — moreSheet par `role="dialog"` / `aria-modal` nahi:**  
`index.html` mein `<div class="more-sheet" id="moreSheet" hidden>` — role/aria-modal missing → accessibility kharaab.

**Gap 5 — Escape key handling nahi:**  
`boot.js` mein koi keydown listener nahi → sheet khuli ho toh Escape dabane par band nahi hoti.

**Gap 6 — Focus management nahi:**  
`boot.js` mein sheet khulte/band karte waqt focus move nahi hota → khulte waqt focus sheet ke andar nahi jata, band karte waqt moreBtn par wapas nahi aata.

**Gap 7 — SW update handling missing:**  
`navigator.serviceWorker.register('/sw.js').catch(function(){});` — `updatefound` listener nahi, `controllerchange` nahi, reload loop prevention nahi.

**Gap 8 — Click handler `e.target.closest` par depend:**  
SVG elements par `closest` purane browsers mein exist nahi karta → SVG par click karne par moreBtn toggle nahi hota.

**Gap 9 — boot.js script head mein bina `defer` ke:**  
`<script src="boot.js"></script>` — HTML parsing block hoti hai, DOMContentLoaded delay hota hai.

---

**2) POORA SUDHRA CODE**

**boot.js (complete replacement):**

```js
/* boot.js — head mein load, strict-CSP safe bootstrap (inline script ki jagah) */
window.__installPrompt = null;

function closestEl(el, selector) {
  while (el && el.nodeType === 1) {
    if (el.matches && el.matches(selector)) return el;
    el = el.parentNode;
  }
  return null;
}

window.addEventListener('beforeinstallprompt', function(e) {
  e.preventDefault();
  window.__installPrompt = e;
  var b = document.getElementById('installBtn');
  if (b) b.hidden = false;
});

window.addEventListener('appinstalled', function() {
  window.__installPrompt = null;
  var b = document.getElementById('installBtn');
  if (b) b.hidden = true;
});

if ('serviceWorker' in navigator) {
  navigator.serviceWorker.register('/sw.js', { scope: '/' }).then(function(reg) {
    reg.addEventListener('updatefound', function() {
      var newWorker = reg.installing;
      if (!newWorker) return;
      newWorker.addEventListener('statechange', function() {
        if (newWorker.state === 'installed' && navigator.serviceWorker.controller) {
          if (!sessionStorage.getItem('cm-sw-reloaded')) {
            sessionStorage.setItem('cm-sw-reloaded', '1');
            newWorker.postMessage({ type: 'SKIP_WAITING' });
          }
        }
      });
    });
  }).catch(function() {});
  
  navigator.serviceWorker.addEventListener('controllerchange', function() {
    if (sessionStorage.getItem('cm-sw-reloaded')) {
      sessionStorage.removeItem('cm-sw-reloaded');
      window.location.reload();
    }
  });
}

function openMoreSheet() {
  var s = document.getElementById('moreSheet');
  var btn = document.getElementById('moreBtn');
  if (!s || !btn) return;
  s.hidden = false;
  btn.setAttribute('aria-expanded', 'true');
  var closeBtn = document.getElementById('moreClose');
  if (closeBtn) closeBtn.focus();
}

function closeMoreSheet() {
  var s = document.getElementById('moreSheet');
  var btn = document.getElementById('moreBtn');
  if (!s || !btn) return;
  s.hidden = true;
  btn.setAttribute('aria-expanded', 'false');
  btn.focus();
}

document.addEventListener('DOMContentLoaded', function() {
  document.addEventListener('click', function(e) {
    var s = document.getElementById('moreSheet');
    if (!s) return;
    
    if (closestEl(e.target, '#moreBtn')) {
      if (s.hidden) {
        openMoreSheet();
      } else {
        closeMoreSheet();
      }
      return;
    }
    
    if (closestEl(e.target, '#moreClose')) {
      closeMoreSheet();
      return;
    }
    
    if (e.target === s) {
      closeMoreSheet();
      return;
    }
    
    if (closestEl(e.target, '.more-grid [data-tab]')) {
      closeMoreSheet();
    }
  });
  
  document.addEventListener('keydown', function(e) {
    if (e.key === 'Escape') {
      var s = document.getElementById('moreSheet');
      if (s && !s.hidden) {
        closeMoreSheet();
      }
    }
  });
});
```

**index.html exact patches:**

Patch 1 — installBtn hidden:  
```html
- <button id="installBtn" class="btn ghost" type="button">App lagao</button>
+ <button id="installBtn" class="btn ghost" type="button" hidden>App lagao</button>
```

Patch 2 — moreBtn aria-expanded:  
```html
- <button type="button" id="moreBtn" aria-haspopup="true">
+ <button type="button" id="moreBtn" aria-haspopup="true" aria-expanded="false">
```

Patch 3 — moreSheet role/aria-modal:  
```html
- <div class="more-sheet" id="moreSheet" hidden>
+ <div class="more-sheet" id="moreSheet" role="dialog" aria-modal="true" hidden>
```

Patch 4 — boot.js defer:  
```html
- <script src="boot.js"></script>
+ <script src="boot.js" defer></script>
```

---

**3) OFFLINE TEST CODE**

```js
// Offline test — browser console mein chalayein (page load ke baad)
const results = [];
function assert(name, cond) {
  results.push({ name, pass: !!cond });
  console.log((cond ? 'PASS' : 'FAIL') + ': ' + name);
}

// 1. installBtn hidden by default
const installBtn = document.getElementById('installBtn');
assert('installBtn hidden by default', installBtn && installBtn.hasAttribute('hidden'));

// 2. beforeinstallprompt shows installBtn
const evt = new Event('beforeinstallprompt', { cancelable: true });
evt.preventDefault = () => {};
window.dispatchEvent(evt);
assert('beforeinstallprompt shows installBtn', installBtn && !installBtn.hidden);

// 3. appinstalled hides installBtn and clears prompt
window.dispatchEvent(new Event('appinstalled'));
assert('appinstalled hides installBtn', installBtn && installBtn.hidden);
assert('appinstalled clears __installPrompt', window.__installPrompt === null);

// 4. moreBtn aria-expanded initial
const moreBtn = document.getElementById('moreBtn');
assert('moreBtn aria-expanded initial false', moreBtn && moreBtn.getAttribute('aria-expanded') === 'false');

// 5. click moreBtn opens sheet
moreBtn.click();
const moreSheet = document.getElementById('moreSheet');
assert('moreSheet opens on moreBtn click', moreSheet && !moreSheet.hidden);
assert('moreBtn aria-expanded true after open', moreBtn.getAttribute('aria-expanded') === 'true');
const moreClose = document.getElementById('moreClose');
assert('focus moved to moreClose', document.activeElement === moreClose);

// 6. Escape closes sheet
document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
assert('moreSheet closes on Escape', moreSheet.hidden);
assert('moreBtn aria-expanded false after close', moreBtn.getAttribute('aria-expanded') === 'false');
assert('focus returned to moreBtn', document.activeElement === moreBtn);

// 7. click moreBtn toggles closed
moreBtn.click();
assert('moreSheet closes on second moreBtn click', moreSheet.hidden);

// 8. click backdrop closes
moreBtn.click(); // open
moreSheet.click();
assert('moreSheet closes on backdrop click', moreSheet.hidden);

// 9. click grid button closes
moreBtn.click(); // open
const gridBtn = moreSheet.querySelector('.more-grid [data-tab]');
gridBtn.click();
assert('moreSheet closes on grid button click', moreSheet.hidden);

// 10. closestEl works with SVG
const svgEl = moreBtn.querySelector('svg');
assert('closestEl finds moreBtn from SVG', closestEl(svgEl, '#moreBtn') === moreBtn);

// 11. boot.js has defer
const bootScript = document.querySelector('script[src="boot.js"]');
assert('boot.js has defer', bootScript && bootScript.hasAttribute('defer'));

// Summary
const failed = results.filter(r => !r.pass);
console.log(`\n${results.length - failed.length}/${results.length} tests passed`);
if (failed.length) {
  console.log('Failed:');
  failed.forEach(f => console.log(' - ' + f.name));
}
```

---

**4) BEHAVIOUR CHANGES (Owner ko batana)**

1. **installBtn ab default hidden hai** — sirf beforeinstallprompt ke baad dikhega. Pehle woh hamesha dikhta tha.  
2. **App install hone ke baad** (appinstalled) installBtn apne aap chhup jayega aur prompt clear ho jayega.  
3. **More button ab aria-expanded attribute rakhta hai** — screen readers ko batata hai ki sheet khuli hai ya band.  
4. **More sheet ab dialog role aur aria-modal rakhti hai** — accessibility behtar.  
5. **Escape dabane se more sheet band hogi**, aur focus more button par wapas aayega.  
6. **Naya service worker version milne par ek baar auto-reload hoga** (sessionStorage guard ke saath taaki loop na bane).  
7. **boot.js ab defer ke saath load hota hai** — page parsing block nahi hogi, performance behtar.

---

**5) NOT VERIFIED**

- **Service worker update handling:** Humne maana ki sw.js `SKIP_WAITING` message handle karta hai. Agar nahi karta, toh auto-reload kaam nahi karega. Isko sw.js ke saath verify karna hoga.  
- **beforeinstallprompt event simulation:** Test mein humne fake event banaya hai, lekin asli browser event alag ho sakta hai. Real device par test karna hoga.  
- **SW scope:** Humne `{ scope: '/' }` add kiya hai. Agar app subdirectory mein host hoti hai, toh `/sw.js` path galat ho sakta hai. Hosting setup verify karo.  
- **Focus management:** Test mein check kiya ki focus moreClose par jata hai, lekin agar moreClose hidden hai toh kya hoga? Ensure karo ki moreClose visible hai jab sheet khulti hai.

---

**6) APPLY NOTES**

- **File: index.html** — 4 patches apply karo (installBtn hidden, moreBtn aria-expanded, moreSheet role/aria-modal, boot.js defer).  
- **File: boot.js** — poori file replace karo (upar diya gaya code).  
- **Deploy:** Dono files ko ek saath deploy karo. Agar mirror deploy hai (e.g., GitHub Pages + Cloudflare), toh dono jagah same files daalo.  
- **Test:** Deploy ke baad offline test code browser console mein chalao.

---

[DRAFT COMPLETE]