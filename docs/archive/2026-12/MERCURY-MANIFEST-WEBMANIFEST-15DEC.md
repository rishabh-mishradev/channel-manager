# Mercury manifest.webmanifest hardening draft (15 Dec 2026)

Status: DRAFT, asal code apply NAHI. Mercury low, max 65536, ek-ek call. Helper: {"model": "mercury-3", "usage": {"prompt_tokens": 9460, "completion_tokens": 13316, "total_tokens": 22776, "prompt_tokens_details": {"cached_tokens": 0}, "completion_tokens_details": {"reasoning_tokens": 10983}}, "finish": "stop", "out_chars": 8006}
Posting taale band, kuch post/push/deploy/network/secrets nahi. Apply lane pehle asal code se milaye, overlay test chalaye, tabhi jode.

---

## 1) GAP LIST (asal code se sabit)

**Gap 1 — Manifest `dir` field missing**
`manifest.webmanifest` mein `"lang": "hi-Latn"` hai par `"dir"` key bilkul nahi. W3C Web App Manifest spec §3.2 ke mutabik `dir` base direction define karta hai. `hi-Latn` Latin script hai → LTR, par bina explicit `dir` ke browser `auto` assume karta hai jo kabhi-kabhi galat render kar sakta hai. Proof: manifest file mein `"lang"` ke baad koi `"dir"` nahi.

**Gap 2 — Manifest `related_applications` missing**
Manifest mein `related_applications` field nahi hai. Is app ke koi native app counterparts nahi hain. Spec ke mutabik explicit `[]` declare karna chahiye taaki browser native app dhundhne ki koshish na kare. Proof: pura manifest scan karo — koi `related_applications` key nahi.

**Gap 3 — Manifest `prefer_related_applications` missing**
`prefer_related_applications` bhi missing hai. Isse `false` hona chahiye taaki web app ko hamesha prefer kiya jaye. Proof: manifest mein ye key maujood nahi.

**Gap 4 — HTML manifest link par `crossorigin="use-credentials"` galat**
`index.html` line 9: `<link rel="manifest" href="manifest.webmanifest" crossorigin="use-credentials">`. Ye same-origin resource hai — `crossorigin` attribute sirf cross-origin ke liye hai. `use-credentials` mode browser ko credentials ke saath fetch karne ko kehta hai jo kuch browsers mein CORS preflight trigger karke manifest load fail kar sakta hai. Proof: `index.html` line 9 exact yehi code hai.

**Gap 5 — HTML `<html>` tag missing `dir="ltr"`**
`index.html` line 1: `<html lang="hi-Latn">` — `lang` hai par `dir` nahi. Manifest aur HTML dono mein direction consistent hona chahiye. Proof: `index.html` pehli line.

## 2) SUDHRA CODE

### `manifest.webmanifest` (root) — pura naya content:
```json
{
  "name": "Channel Manager",
  "short_name": "Channel Mgr",
  "description": "3 channel, ek jagah — SnapBakchod, RamTech Labs, FrameWala.",
  "id": "/",
  "start_url": "/",
  "scope": "/",
  "display": "standalone",
  "orientation": "portrait",
  "background_color": "#faf6f1",
  "theme_color": "#faf6f1",
  "lang": "hi-Latn",
  "dir": "ltr",
  "related_applications": [],
  "prefer_related_applications": false,
  "icons": [
    {
      "src": "/icons/icon-192.png",
      "sizes": "192x192",
      "type": "image/png",
      "purpose": "any"
    },
    {
      "src": "/icons/icon-512.png",
      "sizes": "512x512",
      "type": "image/png",
      "purpose": "any"
    },
    {
      "src": "/icons/icon-maskable-512.png",
      "sizes": "512x512",
      "type": "image/png",
      "purpose": "maskable"
    },
    {
      "src": "/icon.svg",
      "sizes": "any",
      "type": "image/svg+xml",
      "purpose": "any"
    }
  ]
}
```

### `index.html` — exact patch (2 lines):

**Line 1 (badlo):**
```
SE: <html lang="hi-Latn">
NAYA: <html lang="hi-Latn" dir="ltr">
```

**Line 9 (badlo):**
```
SE: <link rel="manifest" href="manifest.webmanifest" crossorigin="use-credentials">
NAYA: <link rel="manifest" href="manifest.webmanifest">
```

### `deploy/manifest.webmanifest` — wahi pura naya content jo upar hai (mirror).

## 3) OFFLINE TEST CODE (network-zero)

File: `offline-test.js` (project root mein rakho, `node offline-test.js` chalao):

```javascript
// offline-test.js — network-zero manifest hardening test
const fs = require('fs');
const path = require('path');

let failures = [];
let passes = 0;
const total = 6;

// --- Test 1: manifest has dir:"ltr" ---
const manifest = JSON.parse(fs.readFileSync(path.join(__dirname, 'manifest.webmanifest'), 'utf8'));
if (manifest.dir === 'ltr') { passes++; } else { failures.push('manifest.dir !== "ltr"'); }

// --- Test 2: manifest has related_applications:[] ---
if (Array.isArray(manifest.related_applications) && manifest.related_applications.length === 0) { passes++; } else { failures.push('manifest.related_applications !== []'); }

// --- Test 3: manifest has prefer_related_applications:false ---
if (manifest.prefer_related_applications === false) { passes++; } else { failures.push('manifest.prefer_related_applications !== false'); }

// --- Test 4: manifest lang/dir consistent ---
if (manifest.lang === 'hi-Latn' && manifest.dir === 'ltr') { passes++; } else { failures.push('manifest lang/dir mismatch'); }

// --- Test 5: HTML manifest link has no crossorigin ---
const html = fs.readFileSync(path.join(__dirname, 'index.html'), 'utf8');
const linkMatch = html.match(/<link\s+rel="manifest"\s+href="manifest\.webmanifest"[^>]*>/);
if (linkMatch && !linkMatch[0].includes('crossorigin')) { passes++; } else { failures.push('manifest <link> still has crossorigin'); }

// --- Test 6: HTML <html> has dir="ltr" ---
const htmlTag = html.match(/<html\s+lang="hi-Latn"[^>]*>/);
if (htmlTag && htmlTag[0].includes('dir="ltr"')) { passes++; } else { failures.push('<html> missing dir="ltr"'); }

console.log(`PASS: ${passes}/${total}`);
if (failures.length) {
  console.log('FAILURES:');
  failures.forEach(f => console.log('  ✗ ' + f));
  process.exit(1);
}
console.log('ALL MANIFEST HARDENING TESTS PASSED');
process.exit(0);
```

Ye test sirf local files padhta hai — zero network. 6 checks: 5 gaps + 1 lang/dir consistency.

## 4) BEHAVIOUR CHANGE (owner ko batana)

1. **Manifest `dir: "ltr"`** — koi visual change nahi, par spec compliance behtar. Browser ab direction explicitly jaanega.
2. **`related_applications: []` + `prefer_related_applications: false`** — koi visual change nahi. Browser ab native app suggest nahi karega, hamesha web app install karega.
3. **`crossorigin="use-credentials"` removal** — Manifest fetch ab same-origin normal mode mein hoga. Kuch browsers (purane Safari) mein pehle manifest load fail ho sakta tha; ab nahi hoga.
4. **HTML `<html dir="ltr">`** — koi visual change nahi. Screen readers aur browser direction ab explicitly LTR samjhenge.

Koi data, UI, ya functionality change nahi hota. Sirf PWA install reliability aur spec compliance sudharta hai.

## 5) NOT VERIFIED LIST

1. **`styles.css` actual background color** — `#faf6f1` manifest aur meta tag mein match karta hai, par main `styles.css` nahi dekh sakta. Agar CSS body background alag hai, toh `background_color`/`theme_color` galat hoga. Owner ko CSS verify karna hai.
2. **Icon files existence** — `/icons/icon-192.png`, `/icons/icon-512.png`, `/icons/icon-maskable-512.png`, `/icon.svg`, `/icons/favicon-32.png`, `/icons/apple-touch-icon.png` — inme se koi bhi file exist karti hai ya nahi, main verify nahi kar sakta. Agar missing hain toh install fail hoga.
3. **`deploy/manifest.webmanifest` deployment path** — deploy process manifest ko root par serve karta hai ya `/deploy/` ke andar? Agar `/deploy/` se serve hota hai toh `id`/`start_url`/`scope` (`"/"`) origin root par point karenge, jo shayad sahi hai, par deploy setup verify karna hai.
4. **Server MIME type** — server `manifest.webmanifest` ko `application/manifest+json` MIME type ke saath serve karta hai ya nahi. Galat MIME type par kuch browsers manifest reject kar dete hain.
5. **`POSTING_ENABLED=false` / `POSTING_NOT_BEFORE=2026-12-17`** — ye manifest mein nahi hain (sahi hai), par main verify nahi kar sakta ki ye backend mein enforce hain. Manifest changes inhe dheela nahi karte.

## 6) APPLY NOTES

1. **`manifest.webmanifest` (root)** — pura content replace karo (Section 2 wala).
2. **`deploy/manifest.webmanifest`** — same content replace karo (mirror deploy). Dono files identical rehni chahiye.
3. **`index.html`** — 2 line changes apply karo (Section 2 ke patch se).
4. **`offline-test.js`** — project root mein rakho, `node offline-test.js` chalao. Sab 6 tests PASS aane chahiye.
5. **Deploy ke baad** — `deploy/` directory mein bhi test chalao (wahan `manifest.webmanifest` aur `index.html` copy karke).
6. **NOT VERIFIED items** — deploy se pehle owner se verify karwao (khaas kar icon files aur CSS colors).
7. **Regression** — app install karke test karo (Chrome/Edge: address bar ka install icon; Android: Add to Home Screen). Install successful hona chahiye.

[DRAFT COMPLETE]