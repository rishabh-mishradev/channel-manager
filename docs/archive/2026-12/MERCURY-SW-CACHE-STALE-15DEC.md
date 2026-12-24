# Mercury Draft — SW-CACHE-STALE (15 Dec 2026, cycle batch25)

Draft hai, asal code apply NAHI. Posting taale band.

# DRAFT — Service Worker Cache Analysis (mgmt-v19)
**Channel Manager: Mercury | FrameWala (final naam)**
**Status: NOT VERIFIED | POSTING_ENABLED=false | Draft file only**

---

## 1) Gap List (Line Number / Saboot ke Saath)

### Gap A — Stale app.js/index mismatch (offline galat version)
**Saboot:** Line 16–19 (navigation network-first), Line 22–25 (subresource network-first)
**Problem:** Online ho to har fetch network se aata hai (fresh). Offline hone par fallback cached version serve karta hai. Cached index.html (line 17 me `"index.html"` key par) aur cached app.js (line 23 me request URL par) alag-alag time par cache hue ho sakte hain. Example: index.html v5 cache hua, phir app.js v6 cache hua, phir offline → index.html v5 + app.js v6 mismatched combo serve hoga. UI toot sakti hai.

### Gap B — Update par user ko naya version kab milega? Koi notification nahi
**Saboot:** Line 8 (`skipWaiting()`), Line 9 (`clients.claim()`) — dono hain, but koi `message` event listener nahi, koi `controllerchange` handler nahi.
**Problem:** Naya SW deploy hone par browser naya SW detect karta hai (next navigation ya 24h me). Naya SW install → `skipWaiting()` se turant activate → `clients.claim()` se control le leta hai. But jo tab already khula hai usme purana version dikh raha hai. User ko batane ka koi mechanism nahi. User tabhi naya version dekhega jab manually refresh karega.

### Gap C — Install failure silently swallowed (partial cache)
**Saboot:** Line 8: `.catch(()=>{})`
**Problem:** FILES me se koi ek bhi file fail ho (404, network error), to catch sab swallow kar leta hai. SW install "successful" maana jata hai, but cache incomplete. Baad me offline fallback fail hoga kyunki required files cache me nahi.

### Gap D — CACHE version hardcoded (manual bump required)
**Saboot:** Line 5: `const CACHE="mgmt-v19"`
**Problem:** Har file change par developer ko manually version bump karna padta hai. Bhool jaye to activate handler (line 9) purani caches delete nahi karega (key same hai), aur stale files persist karengi. Koi auto-detect mechanism nahi.

### Gap E — Navigation fallback undefined risk
**Saboot:** Line 19: `.catch(()=>caches.match("index.html"))`
**Problem:** Agar `caches.match("index.html")` undefined return kare (cache me entry nahi), to `respondWith(undefined)` → network error. Koi fallback-to-fallback nahi (e.g., offline page).

### Gap F — Unhandled promise rejections
**Saboot:** Line 17: `caches.open(CACHE).then(c=>c.put("index.html",cp))` — return nahi kiya, no `.catch()`. Line 23: same pattern.
**Problem:** Agar `caches.open` fail ho (quota exceeded), unhandled rejection. Response break nahi karta (floating promise), but console errors + debugging mushkil.

### Gap G — HTTP cache interference (browser purana app.js de sakta hai)
**Saboot:** Line 6–7: FILES me `"app.js"`, `"styles.css"` bina version query ke. Line 16, 22: `fetch(e.request)` default cache mode use karta hai.
**Problem:** SW ke andar `fetch()` browser ke HTTP cache ko use karta hai (unless `cache: "no-store"` diya jaye). Agar browser ne purana app.js HTTP cache me rakha hai, to SW naya version fetch nahi karega — stale serve hoga.

### Gap H — No quota management
**Saboot:** Line 22–25: Har successful basic response cache hota hai (network-first).
**Problem:** Dynamic same-origin responses bhi cache hote hain. Time ke saath cache grow karti hai. Koi eviction policy nahi.

---

## 2) Patch Sketch (Actual Function Names ke Saath)

### Patch 1 — Install failure ko silent mat rakho (Gap C)
```javascript
// Line 8 replace karo:
self.addEventListener("install", e => {
  self.skipWaiting();
  e.waitUntil(
    caches.open(CACHE)
      .then(c => c.addAll(FILES))
      .catch(err => {
        console.error("[SW] Install cache addAll failed:", err);
        throw err; // fail fast — partial cache na bane
      })
  );
});
```

### Patch 2 — Fetch me no-store + fallback check (Gap G, E)
```javascript
// Line 16 replace karo:
e.respondWith(
  fetch(e.request, { cache: "no-store" }).then(r => {
    if (cacheable(r)) {
      const cp = r.clone();
      caches.open(CACHE).then(c => c.put("index.html", cp)).catch(err => {
        console.warn("[SW] Cache put index.html failed:", err);
      });
    }
    return r;
  }).catch(async () => {
    const cached = await caches.match("index.html");
    if (cached) return cached;
    return new Response("Offline: app load nahi ho paya", {
      status: 503,
      headers: { "Content-Type": "text/plain" }
    });
  })
);

// Line 22 replace karo:
e.respondWith(
  fetch(e.request, { cache: "no-store" }).then(r => {
    if (cacheable(r)) {
      const cp = r.clone();
      caches.open(CACHE).then(c => c.put(e.request, cp)).catch(err => {
        console.warn("[SW] Cache put", e.request.url, "failed:", err);
      });
    }
    return r;
  }).catch(() => caches.match(e.request))
);
```

### Patch 3 — Update notification mechanism (Gap B)
```javascript
// Line 9 ke baad add karo:
self.addEventListener("message", e => {
  if (e.data && e.data.type === "SKIP_WAITING") {
    self.skipWaiting();
  }
});

// Line 9 activate handler modify karo:
self.addEventListener("activate", e => {
  e.waitUntil(
    caches.keys()
      .then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
      .then(() => self.clients.matchAll())
      .then(clients => {
        clients.forEach(client => client.postMessage({
          type: "NEW_VERSION_ACTIVE",
          version: CACHE
        }));
      })
  );
});
```

### Patch 4 — CACHE version auto-detect (Gap D) — *sirf agar /version.json exist kare*
```javascript
// Line 5 ke baad add karo (optional):
// fetch('/version.json').then(r => r.json()).then(v => {
//   const newCache = 'mgmt-v' + v.build;
//   if (newCache !== CACHE) { /* cache migrate logic */ }
// });
// NOTE: Abhi ke liye manual version bump hi chahiye.
```

---

## 3) Tests (Field Mein Chalane Ke Liye)

**Test 1 — Offline version consistency (Gap A)**
1. Online app load karo (index.html + app.js cache ho jayenge).
2. Server par app.js update karo.
3. Online refresh karo → naya app.js fetch hoga, cache update hoga.
4. Offline ho jao, refresh karo.
5. Check: index.html aur app.js dono naye version? Agar nahi → Gap A confirmed.

**Test 2 — Update notification (Gap B)**
1. App kholo, tab khula rakho.
2. Server par naya SW deploy karo.
3. 30 sec wait karo (ya next navigation trigger karo).
4. Check: user ko koi notification/banner aaya? Agar nahi → Gap B confirmed.

**Test 3 — Install failure (Gap C)**
1. Server par FILES me se ek file delete karo (e.g., icon-512.png).
2. Naya user app kholo (ya SW update trigger karo).
3. Check: SW install hua? Cache complete? Agar partial cache → Gap C confirmed.

**Test 4 — Version bump miss (Gap D)**
1. app.js me ek change karo.
2. CACHE version bump mat karo (same "mgmt-v19" rakho).
3. SW update karo.
4. Check: purani cache entries delete hui? Stale files serve ho rahi? Agar haan → Gap D confirmed.

**Test 5 — Navigation fallback (Gap E)**
1. Cache clear karo (dev tools).
2. Offline ho jao.
3. Refresh karo.
4. Check: kya response aaya? Network error → Gap E confirmed.

**Test 6 — HTTP cache interference (Gap G)**
1. App load karo.
2. Server par app.js update karo.
3. Browser HTTP cache me purana app.js hai (agar browser ne cache kiya).
4. Online refresh karo.
5. Check: naya app.js load hua ya purana? Purana → Gap G confirmed.

---

## 4) Behaviour Jo Owner Ko Batana Hai

1. **Manual version bump required:** CACHE version ("mgmt-v19") har deploy par manually badalna padta hai. Bhool jao to stale files serve hongi. Build process me version injection automate karna chahiye.

2. **User ko update ka pata nahi chalega:** Naya version deploy hone par already-open tabs me purana version dikhta rahega. User ko refresh prompt nahi milega. Frontend me `controllerchange` listener add karke banner dikhana hoga.

3. **Install failure silent hai:** Static file deploy me miss ho to SW install "successful" maana jayega but cache incomplete. Offline experience toot sakta hai.

4. **HTTP cache interference possible:** SW ke `fetch()` browser HTTP cache use karta hai. Purana app.js HTTP cache me ho to SW naya version fetch nahi karega. `cache: "no-store"` ya version query strings (`app.js?v=123`) chahiye.

5. **Offline version mismatch:** Cached index.html aur app.js alag versions ke ho sakte hain. UI toot sakti hai (index.html naya function call kare jo purane app.js me nahi).

6. **No quota management:** Cache unboundedly grow karti hai. Long-term use me size badh sakti hai.

---

## 5) NOT VERIFIED

Ye draft sirf code analysis par based hai. Koi bhi test field mein nahi chalaya gaya. Sab gaps theoretical hain aur actual environment me verify karna hoga. Code review nahi hua. Ye draft apply ke liye nahi hai — sirf internal analysis file hai. POSTING_ENABLED=false, POSTING_NOT_BEFORE=2026-12-17. Final OK bina kuch post nahi hoga.