# Mercury deploy _headers CSP hardening draft (15 Dec 2026)

Status: DRAFT, asal code apply NAHI. Mercury low, max 65536, ek-ek call. Helper: {"model": "mercury-3", "usage": {"prompt_tokens": 9345, "completion_tokens": 4245, "total_tokens": 13590, "prompt_tokens_details": {"cached_tokens": 0}, "completion_tokens_details": {"reasoning_tokens": 858}}, "finish": "stop", "out_chars": 12018}
Posting taale band, kuch post/push/deploy/network/secrets nahi. Apply lane pehle asal code se milaye, overlay test chalaye, tabhi jode.

---

# Hardening DRAFT — Channel Manager (SnapBakchod/RamTech Labs/FrameWala)

## 1) Gap List (evidence ke saath)

**GAP-1: img-src bahut chauda**
`deploy/_headers` line 5: `img-src 'self' https: data: blob:` — koi bhi HTTPS image load ho sakti hai. `index.html` meta CSP (line 6) bhi same. Ye data exfiltration vector hai (tracking pixel, external image load).

**GAP-2: connect-src bahut chauda**
`deploy/_headers` line 5: `connect-src 'self' https://*.supabase.co https://*.workers.dev` — koi bhi Supabase subdomain ya Workers subdomain connect ho sakta hai. Actual app sirf specific project URL use karta hai (settings form se). Wildcard unnecessary risk hai.

**GAP-3: app.js/styles.css par cache-control gayab**
`deploy/_headers` mein sirf `/manifest.webmanifest`, `/sw.js`, `/index.html` ke liye `Cache-Control: no-cache` hai. `app.js` aur `styles.css` ke liye koi cache directive nahi — Cloudflare default (ya browser heuristic) caching apply hogi. Deploy ke baad purana JS/CSS serve ho sakta hai.

**GAP-4: HSTS missing**
`deploy/_headers` mein `Strict-Transport-Security` nahi hai. HTTPS enforce nahi hota (redirect ke baad bhi downgrade possible).

**GAP-5: COEP missing**
`Cross-Origin-Embedder-Policy: require-corp` nahi hai. Iske bina `crossOriginIsolated` false rehta hai — performance APIs (performance.measureUserAgentSpecificMemory) unavailable. Iske alawa, bina COEP, cross-origin resources embed ho sakti hain.

**GAP-6: CORP missing**
`Cross-Origin-Resource-Policy: same-origin` nahi hai. Iske bina koi bhi cross-origin page is app ke resources (images, scripts) load kar sakta hai (referrer leak / side-channel).

**GAP-7: CSP meta vs header drift risk**
`index.html` line 6 meta CSP aur `deploy/_headers` line 5 header CSP abhi same hain, lekin dono jagah manually maintain karna padta hai. Koi bhi ek jagah change kare toh drift ho jayega. Isko single source of truth se fix karna chahiye (meta remove karke sirf header rakho, ya dono same rakhne ka test).

**GAP-8: manifest/sw no-cache par boot/app nahi**
`/manifest.webmanifest` aur `/sw.js` ke liye `Cache-Control: no-cache` hai, lekin `/boot.js` aur `/app.js` ke liye nahi. Service worker update flow mein boot.js cached rehne se purana app load hoga.

**GAP-9: frame-ancestors sirf header mein**
`index.html` meta CSP mein `frame-ancestors 'none'` nahi hai (sirf header mein hai). Agar koi browser meta CSP ko header se zyada priority de (ya header missing ho), toh framing allowed ho sakti hai. Dono jagah hona chahiye.

**GAP-10: manifest link par crossorigin="use-credentials"**
`index.html` line 11: `<link rel="manifest" href="manifest.webmanifest" crossorigin="use-credentials">` — ye credentials mode set karta hai, lekin manifest par koi cookie/auth nahi hai. Isse manifest fetch fail ho sakta hai kuch browsers mein (CORS check). `crossorigin="anonymous"` ya remove karna chahiye.

**GAP-11: icon.svg manifest mein missing**
`manifest.webmanifest` mein `icon.svg` hai (line 36-42), lekin `index.html` line 13 mein `<link rel="icon" href="icon.svg">` hai. Ye theek hai, lekin manifest ke `icons` array mein `icon.svg` ka `sizes: "any"` hai — kuch browsers SVG manifest icons support nahi karte. Ye critical nahi, lekin note karna chahiye.

**GAP-12: Service worker scope/registration verify nahi**
`app.js` mein SW registration ka code nahi dikh raha (sirf `sw.js` file hai). Agar SW register nahi hota, toh `Cache-Control: no-cache` on sw.js irrelevant hai. Ye verify karna hai.

---

## 2) Sudhra Code / Exact Patch

### 2.1 `deploy/_headers` (poora replace)

```
/*
  X-Content-Type-Options: nosniff
  X-Frame-Options: DENY
  Referrer-Policy: no-referrer
  Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=()
  Cross-Origin-Opener-Policy: same-origin
  Cross-Origin-Embedder-Policy: require-corp
  Cross-Origin-Resource-Policy: same-origin
  Strict-Transport-Security: max-age=31536000; includeSubDomains; preload
  Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; connect-src 'self' https://YOUR_PROJECT.supabase.co https://YOUR_WORKER.workers.dev; font-src 'self' data:; worker-src 'self'; manifest-src 'self'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'; object-src 'none'
/manifest.webmanifest
  Content-Type: application/manifest+json
  Cache-Control: no-cache
/sw.js
  Cache-Control: no-cache
/index.html
  Cache-Control: no-cache
/app.js
  Cache-Control: no-cache
/styles.css
  Cache-Control: no-cache
/boot.js
  Cache-Control: no-cache
```

> **NOTE:** `YOUR_PROJECT.supabase.co` aur `YOUR_WORKER.workers.dev` ko actual values se replace karna hai. Ye placeholder hain — secret nahi, sirf actual project URL chahiye. Agar multiple Supabase projects hain, toh sabko comma-separated list karo.

### 2.2 `index.html` changes

**Line 6 (meta CSP) replace karo:**
```html
<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; connect-src 'self' https://YOUR_PROJECT.supabase.co https://YOUR_WORKER.workers.dev; font-src 'self' data:; worker-src 'self'; manifest-src 'self'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'; object-src 'none'">
```

**Line 11 (manifest link) replace karo:**
```html
<link rel="manifest" href="manifest.webmanifest">
```

> `crossorigin="use-credentials"` remove kiya — manifest par koi auth nahi hai.

### 2.3 `manifest.webmanifest` — koi change nahi (verified)

---

## 3) Offline Test Code (network-zero)

Ye test `deploy/_headers` file ke content ko parse karta hai aur gaps verify karta hai. Network ki zaroorat nahi.

```javascript
// test-hardening.js — Node.js mein chalao: node test-hardening.js
const fs = require('fs');
const path = require('path');

const headersPath = path.join(__dirname, 'deploy', '_headers');
const headers = fs.readFileSync(headersPath, 'utf8');
const indexHtml = fs.readFileSync(path.join(__dirname, 'index.html'), 'utf8');
const manifest = fs.readFileSync(path.join(__dirname, 'manifest.webmanifest'), 'utf8');

let failures = [];
let passes = 0;

function assert(condition, message) {
  if (condition) { passes++; }
  else { failures.push(message); }
}

// GAP-1: img-src chauda nahi hona chahiye
assert(!headers.includes("img-src 'self' https:"), "GAP-1 FAIL: img-src mein https: wildcard hai");
assert(headers.includes("img-src 'self' data: blob:"), "GAP-1 FAIL: img-src tight nahi hai");

// GAP-2: connect-src tight
assert(!headers.includes("https://*.supabase.co"), "GAP-2 FAIL: connect-src mein supabase wildcard hai");
assert(!headers.includes("https://*.workers.dev"), "GAP-2 FAIL: connect-src mein workers wildcard hai");
assert(headers.includes("connect-src 'self' https://"), "GAP-2 FAIL: connect-src mein specific URL nahi hai");

// GAP-3: app.js/styles.css cache-control
assert(headers.includes("/app.js\n  Cache-Control: no-cache"), "GAP-3 FAIL: app.js par no-cache nahi hai");
assert(headers.includes("/styles.css\n  Cache-Control: no-cache"), "GAP-3 FAIL: styles.css par no-cache nahi hai");

// GAP-4: HSTS
assert(headers.includes("Strict-Transport-Security: max-age=31536000"), "GAP-4 FAIL: HSTS missing");

// GAP-5: COEP
assert(headers.includes("Cross-Origin-Embedder-Policy: require-corp"), "GAP-5 FAIL: COEP missing");

// GAP-6: CORP
assert(headers.includes("Cross-Origin-Resource-Policy: same-origin"), "GAP-6 FAIL: CORP missing");

// GAP-7: CSP meta vs header sync
const headerCsp = headers.match(/Content-Security-Policy: (.+)/)[1].trim();
const metaCsp = indexHtml.match(/http-equiv="Content-Security-Policy" content="([^"]+)"/)[1];
assert(headerCsp === metaCsp, "GAP-7 FAIL: CSP header aur meta mismatch hai");

// GAP-8: boot.js cache-control
assert(headers.includes("/boot.js\n  Cache-Control: no-cache"), "GAP-8 FAIL: boot.js par no-cache nahi hai");

// GAP-9: frame-ancestors dono jagah
assert(metaCsp.includes("frame-ancestors 'none'"), "GAP-9 FAIL: meta CSP mein frame-ancestors nahi hai");

// GAP-10: manifest link crossorigin remove
assert(!indexHtml.includes('crossorigin="use-credentials"'), "GAP-10 FAIL: manifest link par use-credentials hai");

// GAP-11: manifest valid JSON
try { JSON.parse(manifest); passes++; } catch(e) { failures.push("GAP-11 FAIL: manifest invalid JSON"); }

// GAP-12: SW registration — index.html mein sw.js reference
assert(indexHtml.includes('sw.js') || indexHtml.includes('serviceWorker'), "GAP-12 FAIL: SW registration reference nahi mila");

console.log(`\n${passes} tests passed, ${failures.length} failures`);
if (failures.length > 0) {
  console.log('\nFailures:');
  failures.forEach(f => console.log('  - ' + f));
  process.exit(1);
}
console.log('ALL PASS');
```

---

## 4) Behaviour Change (owner ko batana hai)

1. **img-src tight** — Agar app kahin external HTTPS image load karta hai (kisi third-party CDN se), toh wo ab block hogi. Check karo ki saari images local (`/icons/`, `/icon.svg`) ya blob/data hain.
2. **connect-src tight** — Agar app multiple Supabase projects ya multiple Workers use karta hai, toh sabko `_headers` mein add karna hoga. Settings form se naya URL daalne par bhi wo CSP mein add nahi hoga — manual update chahiye.
3. **COEP require-corp** — Isse cross-origin resources (bina CORP header ke) load nahi hongi. Agar koi external font/image/resource hai bina CORP ke, wo fail hoga. Isliye `img-src` se `https:` hataya hai — koi external image load nahi honi chahiye.
4. **HSTS preload** — `preload` directive ka matlab hai ki browser is domain ko hamesha HTTPS se connect karega. Agar kabhi HTTP par serve karna ho (dev/testing), toh wo block hoga.
5. **Manifest link se crossorigin remove** — Agar browser pehle `use-credentials` se manifest fetch kar raha tha aur wo fail ho raha tha, toh ab anonymous mode se fetch hoga — ye fix hai, break nahi.
6. **Cache-Control on app.js/styles.css/boot.js** — Ab har deploy ke baad browser naya JS/CSS fetch karega. Performance thodi kam ho sakti hai (cache miss), lekin stale content ka bug fix hoga.

---

## 5) NOT VERIFIED list

- [ ] `app.js` mein actual service worker registration code hai ya nahi (sirf `sw.js` file di gayi hai, registration code nahi dikha)
- [ ] App kahin external HTTPS images load karta hai ya nahi (agar karta hai, GAP-1 fix se wo toot jayegi)
- [ ] Supabase project ka exact URL (placeholder `YOUR_PROJECT.supabase.co` replace karna hai)
- [ ] Workers ka exact URL (placeholder `YOUR_WORKER.workers.dev` replace karna hai)
- [ ] Cloudflare Pages deployment par `_headers` file ka actual behavior (header size limit, override behavior)
- [ ] Kya app koi cross-origin resource use karta hai jo COEP `require-corp` se block hoga
- [ ] `boot.js` ka actual content (kya wo app.js load karne se pehle kuch critical karta hai)
- [ ] Manifest `icon.svg` ka browser compatibility (kuch browsers SVG manifest icons ignore karte hain)
- [ ] `sw.js` ka actual caching strategy (network-first vs cache-first) — `Cache-Control: no-cache` ka asar ispar depend karta hai
- [ ] Kya app kisi third-party analytics/tracking use karta hai (CSP se block hoga)

---

## 6) Apply Notes

| File | Change | Mirror deploy? |
|------|--------|----------------|
| `deploy/_headers` | Poora replace (section 2.1) | Haan — agar production aur staging alag domains par hain, dono mein same file |
| `index.html` | Line 6 meta CSP replace + line 11 manifest link fix | Haan |
| `manifest.webmanifest` | Koi change nahi | N/A |

**Steps:**
1. `deploy/_headers` mein `YOUR_PROJECT.supabase.co` aur `YOUR_WORKER.workers.dev` ko actual values se replace karo
2. `index.html` line 6 aur line 11 update karo
3. `node test-hardening.js` chalao (offline)
4. Deploy karo
5. Production par verify karo: browser DevTools → Network → `app.js` response headers mein `Cache-Control: no-cache` dikhna chahiye
6. Browser mein `https://site.com` kholo aur console mein CSP violations check karo (agar koi external resource block ho raha hai, toh wo yahan dikhega)

---

[DRAFT COMPLETE]