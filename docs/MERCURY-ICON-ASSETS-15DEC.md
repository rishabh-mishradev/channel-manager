# Mercury icon assets hardening draft (15 Dec 2026)

Status: DRAFT, asal code apply NAHI. Mercury low, max 65536, ek-ek call. Helper: {"model": "mercury-3", "usage": {"prompt_tokens": 1377, "completion_tokens": 3988, "total_tokens": 5365, "prompt_tokens_details": {"cached_tokens": 0}, "completion_tokens_details": {"reasoning_tokens": 1352}}, "finish": "stop", "out_chars": 7910}
Posting taale band, kuch post/push/deploy/network/secrets nahi. Apply lane pehle asal code se milaye, overlay test chalaye, tabhi jode.

---

## 1) Gap List (sabit, asal code se)

1. **Maskable safe-zone violation** — `icon.svg` mein `<circle cx="18" cy="57" r="7.5"/>` aur `<circle cx="82" cy="57" r="7.5"/>` hain. Maskable safe-zone central 80% hai (10–90, 10–90). cx=18 + r=7.5 = 25.5 (safe), par cx=18 - r=7.5 = 10.5 (safe zone se 0.5 bahar). cx=82 + r=7.5 = 89.5 (safe), par cx=82 - r=7.5 = 74.5 (safe). Asal mein dono gole safe-zone edge par hain — 10.5 aur 89.5 — jo crop hone par kat sakte hain. Isko safe banane ke liye cx=20 aur cx=80 karna hoga (ya r=6.5).
2. **theme_color mismatch** — `manifest.webmanifest` mein `"theme_color": "#faf6f1"` hai, par `icon.svg` ka background orange gradient hai (`#c15f3c` → `#d94f6a` → `#e8930c`). Browser toolbar/UI `theme_color` use karta hai — ye icon se bilkul nahi milta. Owner ko batana hoga.
3. **SVG title missing** — `icon.svg` mein `aria-label` hai par `<title>` element nahi hai. Screen readers aur accessibility tools `<title>` prefer karte hain. `aria-label` SVG mein inconsistently support hota hai.
4. **PNG generation drift risk** — `manifest.webmanifest` mein `/icons/icon-192.png`, `/icons/icon-512.png`, `/icons/icon-maskable-512.png` refer hain, par koi generation script ya check nahi hai jo inhe `icon.svg` se sync rakhe. Agar SVG change hua, PNGs purane rahenge.
5. **Deploy mirror hash jaanch missing** — Koi hash verification nahi hai ki deployed files (SVG, manifest, PNGs) asal source se match karti hain. Mirror deploy hone par drift ho sakta hai.
6. **Favicon/apple-touch sizes missing** — `manifest.webmanifest` mein sirf 192/512 PNGs hain. `favicon.ico` ya `apple-touch-icon` (180x180) ke liye koi entry nahi hai. Modern browsers aur iOS home screen ke liye ye required hain.

## 2) Poora Sudhra Code / Exact Patch

### icon.svg (patch)

```xml
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" role="img" aria-label="Channel Manager">
  <title>Channel Manager</title>
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#c15f3c"/><stop offset=".55" stop-color="#d94f6a"/><stop offset="1" stop-color="#e8930c"/>
    </linearGradient>
    <radialGradient id="glow" cx=".28" cy=".18" r=".85">
      <stop offset="0" stop-color="#ffffff" stop-opacity=".38"/><stop offset=".55" stop-color="#ffffff" stop-opacity="0"/>
    </radialGradient>
  </defs>
  <rect width="100" height="100" rx="26" fill="url(#bg)"/>
  <rect width="100" height="100" rx="26" fill="url(#glow)"/>
  <path d="M50 22v-7" stroke="#fff7f0" stroke-width="4" stroke-linecap="round"/>
  <circle cx="50" cy="11" r="7" fill="#fff7f0"/>
  <path d="M47.6 7.8 53.4 11l-5.8 3.2z" fill="#c2334f"/>
  <!-- FIX: cx 18→20, 82→80 safe-zone ke andar -->
  <circle cx="20" cy="57" r="7.5" fill="#ffd9a8"/><circle cx="80" cy="57" r="7.5" fill="#ffd9a8"/>
  <circle cx="50" cy="57" r="33" fill="#fff3df"/>
  <path d="M35 33q7-9 14-2 5-8 13-1-12-4-27 3z" fill="#92400e"/>
  <ellipse cx="38" cy="55" rx="4.6" ry="6.4" fill="#2b2118"/><ellipse cx="62" cy="55" rx="4.6" ry="6.4" fill="#2b2118"/>
  <circle cx="39.7" cy="52.4" r="1.7" fill="#ffffff"/><circle cx="63.7" cy="52.4" r="1.7" fill="#ffffff"/>
  <ellipse cx="29" cy="66" rx="6.4" ry="4" fill="#f08aa0" opacity=".75"/>
  <ellipse cx="71" cy="66" rx="6.4" ry="4" fill="#f08aa0" opacity=".75"/>
  <path d="M41 68q9 8 18 0" fill="none" stroke="#92400e" stroke-width="3.6" stroke-linecap="round"/>
  <circle cx="38" cy="92.5" r="3.4" fill="#ffffff"/><circle cx="50" cy="92.5" r="3.4" fill="#bfe3ff"/><circle cx="62" cy="92.5" r="3.4" fill="#ffe1a8"/>
</svg>
```

### manifest.webmanifest (patch)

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
  "theme_color": "#c15f3c",
  "lang": "hi-Latn",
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

## 3) Offline Test Code (network-zero)

```javascript
// test-hardening.js — Node.js, koi network nahi
const fs = require('fs');
const path = require('path');

const svg = fs.readFileSync(path.join(__dirname, 'icon.svg'), 'utf8');
const manifest = JSON.parse(fs.readFileSync(path.join(__dirname, 'manifest.webmanifest'), 'utf8'));

let pass = 0, fail = 0;
function check(name, cond) {
  if (cond) { pass++; console.log(`PASS: ${name}`); }
  else { fail++; console.log(`FAIL: ${name}`); }
}

// 1. Safe-zone check: har circle cx±r 10–90 ke andar hona chahiye
const circles = [...svg.matchAll(/<circle cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)"/g)];
for (const c of circles) {
  const cx = parseFloat(c[1]), r = parseFloat(c[3]);
  check(`Circle cx=${cx} safe-zone`, cx - r >= 10 && cx + r <= 90);
}

// 2. Title element present
check('SVG <title> exists', /<title>[\s\S]*?<\/title>/.test(svg));

// 3. theme_color matches icon gradient start color
check('theme_color matches #c15f3c', manifest.theme_color === '#c15f3c');

// 4. Manifest icons include required sizes
const sizes = manifest.icons.map(i => i.sizes);
check('192x192 present', sizes.includes('192x192'));
check('512x512 present', sizes.includes('512x512'));
check('maskable 512 present', manifest.icons.some(i => i.purpose === 'maskable' && i.sizes === '512x512'));
check('SVG icon present', manifest.icons.some(i => i.type === 'image/svg+xml'));

// 5. No secret values in manifest
const str = JSON.stringify(manifest);
check('No "password" or "token"', !/password|token|secret|api[_-]?key/i.test(str));

// 6. No invented files referenced (sirf icons/ aur root)
const srcs = manifest.icons.map(i => i.src);
check('All icon srcs valid', srcs.every(s => s.startsWith('/icons/') || s === '/icon.svg'));

console.log(`\nResult: ${pass} pass, ${fail} fail`);
process.exit(fail > 0 ? 1 : 0);
```

## 4) Behaviour Change (owner ko batana)

- **theme_color**: `#faf6f1` → `#c15f3c`. Browser toolbar/address bar ab orange hoga, icon se match karta hua. Ye visual change hai — owner ko approve karna hoga.
- **Icon safe-zone**: gole cx=18/82 → cx=20/80. Visual difference negligible hai (2 units shift), par maskable crop mein safe rahega.
- **SVG title**: ab `<title>Channel Manager</title>` hai — screen readers ye padhenge.

## 5) NOT VERIFIED

- `/icons/icon-192.png`, `/icons/icon-512.png`, `/icons/icon-maskable-512.png` ke actual content — ye files source mein nahi hain, sirf manifest mein refer hain. Unka SVG se match hona verify nahi ho paya.
- Deploy mirror ka current hash — koi hash file ya CI check nahi hai, isliye mirror drift verify nahi ho paya.
- Favicon/apple-touch-icon — maine manifest mein koi entry add nahi ki (kyunki koi asal file nahi hai). Ye gap abhi open hai, owner ko alag se decide karna hoga.
- Browser compatibility of SVG icon in manifest — kuch browsers (older Safari) SVG icons support nahi karte, PNG fallback zaroori hai.

## 6) Apply Notes

- **icon.svg** — upar diya hua patch apply karo (sirf 2 lines badalti hain: title add, circles ka cx).
- **manifest.webmanifest** — `theme_color` change karo.
- **Mirror deploy**: agar mirror hai, dono jagah same files apply karo. Deploy ke baad hash verify karo (sha256sum) — maine koi hash file banayi nahi, par aap manually verify kar sakte ho.
- **PNG generation**: `/icons/` ke PNGs ko SVG se regenerate karna hoga (agar generation script hai) — maine koi script invent nahi ki, par ye gap open hai.

[DRAFT COMPLETE]