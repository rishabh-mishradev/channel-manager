# Mercury PWA hash-pin version + CSP meta + attribute-breakout draft (15 Dec 2026)

Gap: docs/MERCURY-PWA-FALSEPASS-SW-FIXES-15DEC.md ki imaandaar kami — cache-version haath se bump karna padta tha; saath PWA review C4 CSP + S1 attribute-breakout bache the. Duplicate check: asal sw.js ab bhi CACHE="mgmt-v18" manual, cache-version.json repo mein nahi, index.html mein CSP meta nahi, breakout test nahi. Verify asal code se: CSP _headers mein pehle se hai (root+deploy mirror same) par 'unsafe-inline' ke saath — index mein 2 inline script aur app.js generated HTML mein 28 inline onclick hain, isliye strict script-src 'self' abhi sambhav nahi, daava nahi kiya. S1 par esc() (&<>"') + safeMediaUrl (quote/space/<>\\ reject, sirf https/blob/relative) pehle se hai — kami sirf breakout test ki thi.

Mercury kul 18,272 + 16,844 (length-khaali) + 3,484 + 6,690 + 5,159 = 50,449 token, 4 round. Chook pakdi: round1 sw.js fetch handler ensureNewCache bulata hi nahi tha (sirf app.js badle, sw.js na badle toh naya cache kabhi nahi — asal stale bug wapas), recover sorted-first hash + activate delete naye cache ko uda sakta tha, attribute test FileReader invented-global par crash, workflow diff mein step naam invent ("Check token", asal "Cloudflare token Pages permission jaanch"). Corrected round asal code ke saath; check3 grep spacing Muse splice par sudhaari.

## Muse verification (/tmp splice copy, asal pipeline apply NAHI)
- gen-cache-version: hash h0d4158d45260 bana (splice index CSP-meta samet), --check PASS; app.js badalne par hash-pin test + --check dono FAIL exit 1 (yahi pin hai), restore par PASS.
- cache-version.test 5/5, csp-policy.test 4/4, attribute-breakout.test 9/9 (onerror/script/javascript:/backtick/single-quote/data:/protocol-relative sab band, legit https mp4+poster chalta hai).
- Apna SW vm probe PASS: legacy mgmt-v18 saaf, sirf app.js+version badalne par fetch se naya hash cache bana purana uda, restart+offline navigate fallback + naya app.js, version file cache nahi, cross-origin/POST untouched.
- Poori JS suite splice par PASS: app-cas 10/10, auth-refresh 6, chotu 24, generate-lifecycle 6/6, mercury-bughunt 18, quality100 110/110, tab-qa 28/28 (check3 naye roop ke saath).
- IMAANDAAR KAMI: CSP ab bhi 'unsafe-inline' hai (inline script/onclick refactor alag bada kaam); meta sirf header-na-mile haal mein bachaav hai, frame-ancestors meta mein kaam nahi karta woh header mein hi hai. Hash apply ke samay dobara generate karna hai (doosre worker app.js badal sakte hain) — upar wala hash splice ka hai, final nahi. Deploy workflow asal run nahi hua.
- Apply order: tools/gen-cache-version.js + 3 naye test + check3 replacement + sw.js/deploy mirror + index meta dono mirror + _headers dono mirror + workflow patch, PHIR node tools/gen-cache-version.js chalakar cache-version.json root+deploy commit. Posting taale band, kuch post/deploy/push/network nahi hua.

---

## 1. tools/gen-cache-version.js (new)
```js
#!/usr/bin/env node
'use strict';

/*
 * Deterministic cache version generator (zero deps).
 *
 * Computes sha256 over the precache file set (name bytes, sorted by name).
 * Writes `cache-version.json` at both repo root and deploy/.
 * `--check` verifies without writing; exits 1 if any file is missing/stale.
 */

const crypto = require('crypto');
const fs = require('fs');
const path = require('path');

// NOTE: sw.js is intentionally excluded from the hash. A change to sw.js
// replaces the service worker natively, which already triggers a cache
// refresh via install/activate. Hashing sw.js would needlessly bump the
// version on every SW tweak even when app content is unchanged.
const PRECACHE_FILES = [
  'app.js',
  'index.html',
  'styles.css',
  'manifest.webmanifest',
  'icon.svg',
  'icons/icon-192.png',
  'icons/icon-512.png',
  'icons/icon-maskable-512.png',
  'icons/apple-touch-icon.png',
];

const VERSION_RE = /^h[0-9a-f]{12}$/;

function computeVersion(rootDir) {
  const hash = crypto.createHash('sha256');
  const sorted = PRECACHE_FILES.slice().sort();

  for (const name of sorted) {
    const buf = fs.readFileSync(path.join(rootDir, name));
    hash.update(name);
    hash.update('\0');
    const n = buf.length;
    hash.update(Buffer.from([(n >>> 24) & 0xff, (n >>> 16) & 0xff, (n >>> 8) & 0xff, n & 0xff]));
    hash.update(buf);
  }

  return 'h' + hash.digest('hex').slice(0, 12);
}

function main() {
  const rootDir = path.resolve(__dirname, '..');
  const checkOnly = process.argv.includes('--check');

  let version;
  try {
    version = computeVersion(rootDir);
  } catch (err) {
    console.error(`gen-cache-version: cannot read precache files under ${rootDir}: ${err.message}`);
    process.exit(1);
  }

  if (!VERSION_RE.test(version)) {
    console.error(`gen-cache-version: internal error: computed bad version '${version}'`);
    process.exit(1);
  }

  const payload = JSON.stringify({ version }, null, 2) + '\n';
  const targets = [
    path.join(rootDir, 'cache-version.json'),
    path.join(rootDir, 'deploy', 'cache-version.json'),
  ];

  let stale = false;

  for (const target of targets) {
    let existing = null;
    if (fs.existsSync(target)) {
      existing = fs.readFileSync(target, 'utf8').trim();
    }

    if (existing === payload.trim()) {
      console.log(`${target} up-to-date (${version})`);
      continue;
    }

    if (checkOnly) {
      console.error(`gen-cache-version: STALE or MISSING ${target}`);
      console.error('  run: node tools/gen-cache-version.js');
      stale = true;
      continue;
    }

    const dir = path.dirname(target);
    if (!fs.existsSync(dir)) {
      fs.mkdirSync(dir, { recursive: true });
    }
    fs.writeFileSync(target, payload);
    console.log(`wrote ${target} -> ${version}`);
  }

  if (checkOnly && stale) {
    process.exit(1);
  }
}

if (require.main === module) {
  main();
}

module.exports = { computeVersion, PRECACHE_FILES };
```

## 2. sw.js complete replacement (deploy/sw.js mirror same)
```js
/* Channel Manager service worker — cache suraksha (Tab QA):
   sirf same-origin GET, sirf r.ok, sirf basic type cache hoga.
   Cross-origin (Supabase/auth/API) aur error page kabhi cache nahi —
   warna purana/private jawab offline mein chipka reh sakta hai. */

const VERSION_URL = '/cache-version.json';
const VERSION_RE = /^h[0-9a-f]{12}$/;
const CACHE_PREFIX = 'mgmt-';
const LEGACY_VERSION_RE = /^mgmt-v\d+$/;
const CHECK_INTERVAL_MS = 60000; /* refresh check at most 1/min */

/* cache-version.json is intentionally NOT in FILES: never cached. */
const FILES = ["/","index.html","styles.css","app.js","manifest.webmanifest","icon.svg",
 "icons/icon-192.png","icons/icon-512.png","icons/icon-maskable-512.png","icons/apple-touch-icon.png"];

let currentCache = null;
let lastVersionCheck = 0;

const cacheable = r => !!r && r.ok && r.type === "basic";
const isVersionCache = name => name.startsWith(CACHE_PREFIX) && VERSION_RE.test(name.slice(CACHE_PREFIX.length));

/**
 * Fetch cache-version.json (no-store), validate the hash string, populate the
 * new mgmt-h... cache, then delete every other mgmt-* cache (legacy v18
 * included). At most one attempt per minute. Never rejects.
 */
async function ensureNewCache() {
  const now = Date.now();
  if (now - lastVersionCheck < CHECK_INTERVAL_MS) return;
  lastVersionCheck = now;

  let res;
  try {
    res = await fetch(VERSION_URL, { cache: 'no-store' });
  } catch (e) {
    return; /* offline: keep serving from whatever cache exists */
  }
  if (!res.ok) return;

  let data;
  try {
    data = await res.json();
  } catch (e) {
    return;
  }
  if (!data || typeof data.version !== 'string' || !VERSION_RE.test(data.version)) return;

  const desired = CACHE_PREFIX + data.version;
  if (desired === currentCache) return;

  let cache;
  try {
    cache = await caches.open(desired);
    await cache.addAll(FILES);
  } catch (e) {
    /* new cache is incomplete — remove it so we never serve a partial set */
    try { await caches.delete(desired); } catch (_) {}
    return;
  }

  currentCache = desired;

  let keys;
  try {
    keys = await caches.keys();
  } catch (e) {
    return;
  }
  await Promise.all(
    keys.filter(k => k.startsWith(CACHE_PREFIX) && k !== desired)
        .map(k => caches.delete(k))
  );
}

/**
 * After a restart we may not know the current version yet. We cannot order
 * hashes, so the safe rule is: keep every mgmt-h... cache and serve from any
 * of them (they all contain the same app files). We pick one deterministically
 * (sorted) as the active cache for cache.put() bookkeeping; nothing is deleted
 * unless a freshly validated version succeeded.
 */
async function recoverCurrentCache() {
  if (currentCache) return currentCache;
  try {
    const keys = await caches.keys();
    const mgmt = keys.filter(isVersionCache).sort();
    if (mgmt.length === 0) return null;
    for (const name of mgmt) {
      if (await caches.has(name)) {
        currentCache = name;
        return name;
      }
    }
    return null;
  } catch (e) {
    return null;
  }
}

self.addEventListener("install", e => {
  self.skipWaiting();
  // Best-effort prefill; ensureNewCache never rejects, and a network failure
  // simply leaves the old cache in charge until the next check.
  e.waitUntil(ensureNewCache());
});

self.addEventListener("activate", e => {
  e.waitUntil((async () => {
    await recoverCurrentCache();

    // Only delete legacy caches (mgmt-v<digits>) — h-caches are managed only
    // by ensureNewCache after a validated version fetch.
    try {
      const keys = await caches.keys();
      await Promise.all(
        keys.filter(k => LEGACY_VERSION_RE.test(k))
            .map(k => caches.delete(k))
      );
    } catch (e) { /* ignore */ }

    await self.clients.claim();
    setInterval(ensureNewCache, CHECK_INTERVAL_MS);
  })());
});

self.addEventListener("fetch", e => {
  if (e.request.method !== "GET") return;

  let url;
  try {
    url = new URL(e.request.url);
  } catch (err) {
    return;
  }
  if (url.origin !== self.location.origin) return; /* Supabase/API seedha net se */

  const pathname = url.pathname.replace(/\/+$/, "") || "/";
  /* Never cache the version file; also skip the SW itself. */
  if (pathname === "/cache-version.json" || pathname === "/sw.js") return;

  // Trigger throttled version check for any same-origin GET (navigate or assets)
  e.waitUntil(ensureNewCache());

  if (e.request.mode === "navigate") {
    e.respondWith((async () => {
      try {
        const r = await fetch(e.request);
        if (cacheable(r)) {
          const cp = r.clone();
          const targetCache = currentCache || await recoverCurrentCache();
          if (targetCache) {
            caches.open(targetCache).then(c => c.put("index.html", cp));
          }
        }
        return r;
      } catch (err) {
        const cached = await caches.match("index.html");
        return cached || Response.error();
      }
    })());
    return;
  }

  e.respondWith((async () => {
    try {
      const r = await fetch(e.request);
      if (cacheable(r)) {
        const cp = r.clone();
        const targetCache = currentCache || await recoverCurrentCache();
        if (targetCache) {
          caches.open(targetCache).then(c => c.put(e.request, cp));
        }
      }
      return r;
    } catch (err) {
      const cached = await caches.match(e.request);
      return cached || Response.error();
    }
  })());
});
```

## 3. tests/cache-version.test.js (new, hash-pin CI)
```js
'use strict';

const assert = require('assert');
const fs = require('fs');
const path = require('path');
const { computeVersion } = require('../tools/gen-cache-version.js');

const root = path.resolve(__dirname, '..');
const deploy = path.join(root, 'deploy');

const PRECACHE = [
  'app.js',
  'index.html',
  'styles.css',
  'manifest.webmanifest',
  'icon.svg',
  'icons/icon-192.png',
  'icons/icon-512.png',
  'icons/icon-maskable-512.png',
  'icons/apple-touch-icon.png',
];

function readJSON(file) {
  try {
    return JSON.parse(fs.readFileSync(file, 'utf8'));
  } catch (e) {
    return null;
  }
}

let pass = 0;
let fail = 0;

function t(name, fn) {
  try {
    fn();
    console.log('PASS ' + name);
    pass++;
  } catch (e) {
    console.log('FAIL ' + name + ': ' + e.message);
    fail++;
  }
}

const computed = computeVersion(root);

t('root/cache-version.json exists and matches computed version', () => {
  const j = readJSON(path.join(root, 'cache-version.json'));
  assert(j && typeof j.version === 'string' && /^h[0-9a-f]{12}$/.test(j.version),
    'missing/invalid cache-version.json — run `node tools/gen-cache-version.js`');
  assert.strictEqual(j.version, computed);
});

t('deploy/cache-version.json matches computed version', () => {
  const j = readJSON(path.join(deploy, 'cache-version.json'));
  assert(j, 'missing deploy/cache-version.json — run `node tools/gen-cache-version.js`');
  assert.strictEqual(j.version, computed);
});

t('root and deploy cache-version.json are identical', () => {
  const a = fs.readFileSync(path.join(root, 'cache-version.json'), 'utf8');
  const b = fs.readFileSync(path.join(deploy, 'cache-version.json'), 'utf8');
  assert.strictEqual(a, b);
});

t('root/deploy mirrors are byte-identical for precache files', () => {
  for (const f of PRECACHE) {
    const a = fs.readFileSync(path.join(root, f));
    const b = fs.readFileSync(path.join(deploy, f));
    assert(a.equals(b), `${f} differs between root and deploy/`);
  }
});

t('root/deploy mirrors are byte-identical for sw.js and _headers', () => {
  for (const f of ['sw.js', '_headers']) {
    const a = fs.readFileSync(path.join(root, f));
    const b = fs.readFileSync(path.join(deploy, f));
    assert(a.equals(b), `${f} differs between root and deploy/`);
  }
});

console.log(`cache-version.test: ${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
```

## 4. tests/csp-policy.test.js (new)
```js
'use strict';

const assert = require('assert');
const fs = require('fs');
const path = require('path');

const root = path.resolve(__dirname, '..');

function headerPolicy() {
  const txt = fs.readFileSync(path.join(root, '_headers'), 'utf8');
  const m = txt.match(/Content-Security-Policy:\s*(.+)/);
  assert(m, 'CSP header directive missing in _headers');
  return m[1].trim();
}

function metaPolicy() {
  const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
  const m = html.match(/<meta http-equiv="Content-Security-Policy" content="([^"]+)">/);
  assert(m, 'CSP meta tag missing in index.html');
  return m[1];
}

function parse(policy) {
  const out = {};
  for (const part of policy.split(/;\s*/)) {
    if (!part) continue;
    const i = part.indexOf(' ');
    assert(i > 0, `malformed directive: ${part}`);
    out[part.slice(0, i)] = part.slice(i + 1);
  }
  return out;
}

let pass = 0;
let fail = 0;

function t(name, fn) {
  try {
    fn();
    console.log('PASS ' + name);
    pass++;
  } catch (e) {
    console.log('FAIL ' + name + ': ' + e.message);
    fail++;
  }
}

t('meta CSP equals header CSP minus frame-ancestors', () => {
  const header = parse(headerPolicy());
  const meta = parse(metaPolicy());
  delete header['frame-ancestors'];
  assert.deepStrictEqual(meta, header);
});

t('script-src / style-src / connect-src present (unsafe-inline acknowledged)', () => {
  const meta = parse(metaPolicy());
  assert.strictEqual(meta['script-src'], "'self' 'unsafe-inline'");
  assert.strictEqual(meta['style-src'], "'self' 'unsafe-inline'");
  assert.ok(meta['connect-src'], 'connect-src missing');
});

t('connect-src is only self + supabase', () => {
  const meta = parse(metaPolicy());
  const srcs = meta['connect-src'].split(/\s+/);
  assert.deepStrictEqual(srcs, ["'self'", 'https://*.supabase.co']);
});

t('intersection does not block current origins viahttps img/media allowed; connect allowed)', () => {
  const header = parse(headerPolicy());
  const meta = parse(metaPolicy());
  const merged = {};
  for (const key of new Set([...Object.keys(header), ...Object.keys(meta)])) {
    merged[key] = Array.from(new Set([
      ...(header[key] ? header[key].split(/\s+/) : []),
      ...(meta[key] ? meta[key].split(/\s+/) : []),
    ]));
  }
  assert(merged['img-src'].includes('https:'));
  assert(merged['media-src'].includes('https:'));
  assert(merged['connect-src'].includes('https://*.supabase.co'));
});

console.log(`csp-policy.test: ${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
```

## 5. tests/attribute-breakout.test.js (new, S1)
```js
"use strict";
/* Tab QA frontend fix test — generation sach, SW cache suraksha, format guard,
   YouTube CSV, approval media player, approve sach, #7 polish.
   Chalao: node tests/attribute-breakout.test.js  (management_app folder se) */
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const assert = require("assert");

function makeEl() {
  const el = {
    children: [], dataset: {}, style: { setProperty() {} }, handlers: {},
    classList: { add() {}, remove() {}, toggle() {}, contains: () => false },
    textContent: "", innerHTML: "", value: "", title: "", disabled: false, hidden: false,
    scrollTop: 0, scrollHeight: 0, scrollLeft: 0, clientWidth: 300, offsetWidth: 100,
    addEventListener(ev, fn) { (el.handlers[ev] = el.handlers[ev] || []).push(fn); },
    appendChild(c) { el.children.push(c); return c; },
    querySelectorAll: () => [], querySelector: () => null,
    getBoundingClientRect: () => ({ width: 100, height: 40, left: 0, top: 0 }),
    focus() {}, remove() {}, scrollTo() {}, closest: () => null, matches: () => false, reset() {},
  };
  return el;
}

function loadApp(seedStore, opts) {
  opts = opts || {};
  const store = new Map(Object.entries(seedStore || {}));
  const els = new Map();
  const cacheDeleted = [];
  const sandbox = {
    console, setTimeout, clearTimeout, Date, JSON, Math, Promise, URL,
    atob: s => Buffer.from(s, "base64").toString("binary"),
    btoa: s => Buffer.from(s, "binary").toString("base64"),
    AbortController, performance: { now: () => 0 },
    requestAnimationFrame: () => 0, cancelAnimationFrame: () => {},
    matchMedia: () => ({ matches: true }),
    addEventListener() {},
    confirm: opts.confirm || (() => true),
    prompt: () => null,
    fetch: opts.fetch || (() => Promise.reject(new Error("test mein net nahi"))),
    navigator: { onLine: true },
    caches: {
      keys: async () => ["mgmt-v13", "mgmt-v15"],
      delete: async k => { cacheDeleted.push(k); return true; },
      open: async () => ({ put: async () => {}, addAll: async () => {} }),
      match: async () => undefined,
    },
    FormData: class { constructor(t) { this.m = t._fields || {}; } get(k) { return this.m[k]; } },
    localStorage: {
      getItem: k => (store.has(k) ? store.get(k) : null),
      setItem: (k, v) => store.set(k, String(v)),
      removeItem: k => store.delete(k),
    },
    document: {
      body: makeEl(),
      getElementById: id => { if (!els.has(id)) els.set(id, makeEl()); return els.get(id); },
      createElement: () => makeEl(),
      addEventListener() {},
      querySelectorAll: () => [], querySelector: () => null,
    },
  };
  sandbox.window = sandbox;
  sandbox.globalThis = sandbox;
  const code = fs.readFileSync(path.join(__dirname, "..", "app.js"), "utf8");
  const hook = `\n;globalThis.__t={FORMAT_RULES,formatViolation,addPipelineItem,guardedPush,
   parseCSV,mapMetricsRow,mediaPlayerHTML,hasMedia,markApproved,cloudRowId,migrate,
   renderApproval,renderAll,renderAnalysis,renderPipeline,syncNow,botAnswer,
   renderQueue,adviceScored,ansPriority,ansNext,ansTrend,esc,safeMediaUrl,
   getDb:()=>db,setDb:d=>{db=d;},save};`;
  vm.runInNewContext(code + hook, sandbox, { filename: "app.js" });
  return { t: sandbox.__t, win: sandbox };
}

const { t: api, win } = loadApp();
const mediaPlayerHTML = api.mediaPlayerHTML;
const esc = api.esc;
const safeMediaUrl = api.safeMediaUrl;

const PAYLOADS = [
  '" onerror="alert(1)',
  '"><script>alert(1)</script>',
  'javascript:alert(1)',
  'https://x.test/a.mp4" onerror="alert(1)',
  '` onerror="alert(1)`',
  "' onerror='alert(1)",
  'data:text/html,<script>alert(1)</script>',
  '//evil.test/a.mp4',
];

let pass = 0;
let fail = 0;

function t(name, fn) {
  try {
    fn();
    console.log('PASS ' + name);
    pass++;
  } catch (e) {
    console.log('FAIL ' + name + ': ' + e.message);
    fail++;
  }
}

for (let i = 0; i < PAYLOADS.length; i++) {
  const payload = PAYLOADS[i];
  t(`payload ${i + 1} does not break out of attributes: ${JSON.stringify(payload)}`, () => {
    const html = mediaPlayerHTML({
      video_url: payload,
      thumbnail_url: 'https://x.test/thumb.jpg',
    });
    assert(!/onerror\s*=/i.test(html), 'onerror attribute leaked');
    assert(!/<script/i.test(html), '<script leaked');
    assert(!/javascript:/i.test(html), 'javascript: scheme leaked');
    assert(!new RegExp(`src="${payload.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}"`).test(html),
      'raw unescaped payload present in src attribute');
  });
}

t('legit https mp4 + poster still renders', () => {
  const html = mediaPlayerHTML({
    video_url: 'https://cdn.x.test/video.mp4',
    thumbnail_url: 'https://cdn.x.test/poster.jpg',
  });
  assert(html.includes('src="https://cdn.x.test/video.mp4"'), 'video src missing');
  assert(html.includes('poster="https://cdn.x.test/poster.jpg"'), 'poster missing');
  assert(!html.includes('onerror='), 'onerror present in legit output');
});

console.log(`attribute-breakout.test: ${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
```

## 6. tests/tab-qa-frontend.test.js check 3 replacement
```js
check("3 sw.js: same-origin + r.ok + basic hi cache, version hash wala", async () => {
  const sw = fs.readFileSync(path.join(__dirname, "..", "sw.js"), "utf8");
  assert.ok(sw.includes("const VERSION_URL = '/cache-version.json';"));
  assert.ok(sw.includes("const VERSION_RE = /^h[0-9a-f]{12}$/;"));
  assert.ok(sw.includes("const CACHE_PREFIX = 'mgmt-';"));
  assert.ok(sw.includes("const LEGACY_VERSION_RE = /^mgmt-v\\d+$/;"));
  assert.ok(sw.includes("url.origin !== self.location.origin"));
  assert.ok(sw.includes("r.ok") && sw.includes('r.type === "basic"'));
  assert.ok(sw.includes('e.request.method !== "GET"'));
  assert.ok(sw.includes("e.waitUntil(ensureNewCache())"));
  assert.ok(sw.includes('pathname === "/cache-version.json" || pathname === "/sw.js"'));

  const handlers = {};
  const puts = [];
  let fetchResp = { ok: false, status: 500, type: "basic", clone() { return this; } };
  const versionFetchResp = { ok: true, status: 200, type: "basic", clone() { return this; }, json: async () => ({ version: "haaaaaaaaaaaa" }) };

  const cacheStore = {};
  const sandbox = {
    URL, console,
    fetch: async (url, opts) => {
      if (String(url).includes("/cache-version.json")) return versionFetchResp;
      return fetchResp;
    },
    caches: {
      open: async (name) => {
        if (!cacheStore[name]) cacheStore[name] = {};
        return {
          put: async (k) => { puts.push(String(k && k.url || k)); cacheStore[name][String(k && k.url || k)] = true; },
          addAll: async () => {}
        };
      },
      keys: async () => Object.keys(cacheStore),
      has: async (name) => !!cacheStore[name],
      delete: async (name) => { delete cacheStore[name]; return true; },
      match: async () => "cached-index"
    },
  };
  sandbox.self = {
    addEventListener: (ev, fn) => { handlers[ev] = fn; },
    location: { origin: "https://app.test" },
    skipWaiting() {},
    clients: { claim() {} },
  };

  const waitUntilPromises = [];
  sandbox.self.waitUntil = (p) => waitUntilPromises.push(p);

  vm.runInNewContext(sw, sandbox, { filename: "sw.js" });

  const evt = (req) => {
    let p = null;
    return {
      request: req,
      respondWith(x) { p = x; },
      waitUntil(fn) { waitUntilPromises.push(fn); },
      get p() { return p; }
    };
  };

  const trigger = async (e) => {
    handlers.fetch(e);
    while (waitUntilPromises.length) {
      const p = waitUntilPromises.shift();
      await p;
    }
    if (e.p) await e.p;
  };

  /* cross-origin Supabase: respondWith hi nahi, cache sawal hi nahi */
  let e = evt({ method: "GET", mode: "cors", url: "https://liwfvgotjqzpjeuttdhg.supabase.co/rest/v1/app_state" });
  await trigger(e);
  assert.strictEqual(e.p, null);

  /* same-origin version file: respondWith nahi, cache nahi */
  e = evt({ method: "GET", mode: "cors", url: "https://app.test/cache-version.json" });
  await trigger(e);
  assert.strictEqual(e.p, null);
  assert.ok(!puts.includes("https://app.test/cache-version.json"), "version file cache hua: " + puts);

  /* navigate error page cache nahi hoga */
  e = evt({ method: "GET", mode: "navigate", url: "https://app.test/" });
  await trigger(e);
  assert.strictEqual(puts.length, 0, "error page cache hua: " + puts);

  /* same-origin ok basic cache hoga after version refresh */
  fetchResp = { ok: true, status: 200, type: "basic", clone() { return this; } };
  e = evt({ method: "GET", mode: "cors", url: "https://app.test/app.js" });
  await trigger(e);
  // The version fetch triggers ensureNewCache -> opens desired cache, but the put on this asset should happen.
  assert.strictEqual(puts.length, 1, "expected 1 put, got: " + puts);
  assert.ok(puts[0] === "https://app.test/app.js", "wrong put target: " + puts);

  /* opaque/cross type cache nahi */
  fetchResp = { ok: true, status: 200, type: "opaque", clone() { return this; } };
  e = evt({ method: "GET", mode: "cors", url: "https://app.test/app.js" });
  await trigger(e);
  assert.strictEqual(puts.length, 1);
});
```

## 7. index.html head patch (root+deploy mirror) — theme-color meta ke baad
```html
<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' https: data: blob:; media-src 'self' https: blob:; connect-src 'self' https://*.supabase.co; font-src 'self' data:; worker-src 'self'; manifest-src 'self'; base-uri 'self'; form-action 'self'; object-src 'none'">
```

## 8. _headers patch (root+deploy mirror) — ant mein jodo
```
/cache-version.json
  Cache-Control: no-cache
```

## 9. .github/workflows/deploy-pages.yml patch
Trigger paths mein jodo: "cache-version.json", "tools/gen-cache-version.js". Steps mein checkout ke baad, "Cloudflare token Pages permission jaanch" se pehle:
```yaml
      - uses: actions/setup-node@v4
        with:
          node-version: "20"
      - name: Cache version generate (hash, haath se bump nahi)
        run: node tools/gen-cache-version.js
```
Isse deploy kabhi stale version nahi bhejega, commit mein bhool ho tab bhi; CI hash-pin test bhool ko pehle hi FAIL karega.
