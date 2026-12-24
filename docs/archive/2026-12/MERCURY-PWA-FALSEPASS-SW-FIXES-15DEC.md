# Mercury PWA false-pass + stale SW cache fix draft (15 Dec 2026)

Gap: docs/MERCURY-PWA-TESTS-REVIEW-15DEC.md ke C1/C2/C3/C5 review ke baad fix draft nahi bana tha — yahi untouched gap tha. Verify: tests/tab-qa-frontend.test.js ant mein console.assert ab bhi tha, quality100 grep block ab bhi tha, sw.js CACHE="mgmt-v18" manual tha. Legacy archive nahi chhua.

Mercury kul 7,800 + 26,530 = 34,330 token, 2 round. Pehla round reject: invented t.movePost/t.approve/t.postingFinalOk API, galat post shape (stage/media_sha), SW CACHE_VERSION restart par reset, adhoora probe. Dusra round neeche hai.

## Muse verification (/tmp copy splice, asal pipeline apply NAHI)
- check 7 rights=red + check 8 postingFinalOk strict-true: PASS. Poora tab-qa 30/30 PASS (purana 28/28).
- quality100 grep block hatane par 99/99 PASS (purana 110/110; 11 grep check gaye).
- sw-cache-probe: PASS — cross-origin/POST/404 cache nahi, offline navigate fallback, version file cache nahi, restart ke baad v19 cache naam se recover, offline naya app.js.
- Draft kamiyaan splice par sudhaari: probe Response.json() gayab tha, swFetch relative URL par tootta tha; purana check("3 sw.js") naye sw.js ke string/simulation se takra raha tha (waitUntil stub + caches.keys mein mgmt-v19 chahiye); quality100 ke 4 asal negative check (no eval, no document.write, no hardcoded api key, no password field value) Mercury poora block hata raha tha — woh bachane hain, sirf grep-positive hatane hain.
- IMAANDAAR KAMI: cache-version.json ka version ab bhi haath se bump karna hai — bhoolne ki samasya sw.js se cache-version.json par sarki, khatm nahi hui. Apply-ready tabhi maano jab saath mein hash-pin test jude (app.js/index.html/styles.css hash badle aur version na badle toh CI test FAIL) ya deploy par version auto-generate ho. Bina uske ye draft aadha hai.
- Apply par: sw.js + deploy/sw.js dono mirror, cache-version.json root + deploy root, check3 update, probe tests/ mein jodo. Posting taale band, kuch post/deploy/push nahi hua.

---

## 1. `cache-version.json` (new file)

```json
{ "version": 19 }
```

## 2. `sw.js` — complete replacement

```js
const CACHE_PREFIX = "mgmt-v";
const FILES = [
  "/",
  "index.html",
  "styles.css",
  "app.js",
  "manifest.webmanifest",
  "icon.svg",
  "icons/icon-192.png",
  "icons/icon-512.png",
  "icons/icon-maskable-512.png",
  "icons/apple-touch-icon.png"
];

let currentCacheName = null;
let versionCheckPromise = null;
let lastVersionCheck = 0;

const VERSION_CHECK_INTERVAL_MS = 60 * 1000;

function cacheNameFromVersion(version) {
  return CACHE_PREFIX + version;
}

async function readVersionFromNetwork() {
  const res = await fetch("/cache-version.json", { cache: "no-store" });
  if (!res.ok) {
    throw new Error("cache-version.json request failed");
  }

  const data = await res.json();
  const version = parseInt(data.version, 10);

  if (!Number.isInteger(version) || version < 1) {
    throw new Error("invalid cache version");
  }

  return version;
}

async function findCurrentCacheName() {
  if (currentCacheName) {
    return currentCacheName;
  }

  const keys = await caches.keys();
  const versions = keys
    .filter((key) => key.startsWith(CACHE_PREFIX))
    .map((key) => ({
      name: key,
      version: Number(key.slice(CACHE_PREFIX.length))
    }))
    .filter((entry) => Number.isInteger(entry.version))
    .sort((a, b) => b.version - a.version);

  currentCacheName = versions.length ? versions[0].name : null;
  return currentCacheName;
}

async function refreshCacheVersion() {
  const now = Date.now();

  if (now - lastVersionCheck < VERSION_CHECK_INTERVAL_MS) {
    return;
  }

  lastVersionCheck = now;

  if (versionCheckPromise) {
    return versionCheckPromise;
  }

  versionCheckPromise = (async () => {
    try {
      const version = await readVersionFromNetwork();
      const nextName = cacheNameFromVersion(version);
      const currentName = await findCurrentCacheName();

      if (currentName === nextName) {
        return;
      }

      const cache = await caches.open(nextName);
      await cache.addAll(FILES);

      currentCacheName = nextName;

      const keys = await caches.keys();
      await Promise.all(
        keys
          .filter((key) => key.startsWith(CACHE_PREFIX) && key !== nextName)
          .map((key) => caches.delete(key))
      );
    } catch (error) {
      // Keep the current cache if the version file is unreachable.
    } finally {
      versionCheckPromise = null;
    }
  })();

  return versionCheckPromise;
}

self.addEventListener("install", (event) => {
  event.waitUntil((async () => {
    const version = await readVersionFromNetwork();
    const name = cacheNameFromVersion(version);
    const cache = await caches.open(name);
    await cache.addAll(FILES);

    currentCacheName = name;
    await self.skipWaiting();
  })());
});

self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    const name = await findCurrentCacheName();

    if (name) {
      const keys = await caches.keys();
      await Promise.all(
        keys
          .filter((key) => key.startsWith(CACHE_PREFIX) && key !== name)
          .map((key) => caches.delete(key))
      );
    }

    await self.clients.claim();
  })());
});

self.addEventListener("fetch", (event) => {
  const request = event.request;

  if (request.method !== "GET") {
    return;
  }

  const url = new URL(request.url);

  if (url.origin !== self.location.origin) {
    return;
  }

  // The version file is never cached.
  if (url.pathname === "/cache-version.json") {
    event.respondWith(fetch(request, { cache: "no-store" }));
    return;
  }

  event.waitUntil(refreshCacheVersion());

  event.respondWith((async () => {
    await refreshCacheVersion();

    const cacheName = await findCurrentCacheName();
    const cache = cacheName ? await caches.open(cacheName) : null;

    if (request.mode === "navigate") {
      try {
        const response = await fetch(request);

        if (response.ok && cache) {
          await cache.put("index.html", response.clone());
        }

        return response;
      } catch (error) {
        if (cache) {
          const fallback = await cache.match("index.html");
          if (fallback) {
            return fallback;
          }
        }

        throw error;
      }
    }

    try {
      const response = await fetch(request);

      if (response.ok && cache && (response.type === "basic" || response.type === "default")) {
        await cache.put(request, response.clone());
      }

      return response;
    } catch (error) {
      if (cache) {
        const cached = await cache.match(request);
        if (cached) {
          return cached;
        }
      }

      throw error;
    }
  })());
});
```

---

## 3. `tests/tab-qa-frontend.test.js` — replacement for the `console.assert` tail

Delete the existing `console.assert(...)` substring block. Replace it with:

```js
check("7 rights=red blocks approve + movePost", () => {
  const { t, win } = loadApp();

  t.setDb({
    version: 2,
    postingFinalOk: true,
    posts: [{
      id: "p-red",
      status: "READY",
      rights: "red",
      video_url: "https://example.com/a.mp4",
      asset_sha256: "sha256-" + "a".repeat(64)
    }]
  });

  win.approvePost("p-red");
  assert.strictEqual(
    t.getDb().posts.find((post) => post.id === "p-red").status,
    "READY"
  );

  win.movePost("p-red", "APPROVED");
  assert.strictEqual(
    t.getDb().posts.find((post) => post.id === "p-red").status,
    "READY"
  );
});

check("8 postingFinalOk strict-true migration", () => {
  const { t } = loadApp();

  assert.strictEqual(
    t.migrate({ posts: [], postingFinalOk: 1 }).postingFinalOk,
    false
  );

  assert.strictEqual(
    t.migrate({ posts: [], postingFinalOk: "true" }).postingFinalOk,
    false
  );

  assert.strictEqual(
    t.migrate({ posts: [], postingFinalOk: true }).postingFinalOk,
    true
  );

  assert.strictEqual(
    t.migrate({ posts: [], postingFinalOk: undefined }).postingFinalOk,
    false
  );
});
```

---

## 4. `tests/quality100.test.js` — remove grep security block

Delete lines 45–58 inclusive. Those lines are the `grep` security block containing: `madhav` + `delete`, key-word/substring checks, `service_role` presence, and `escape|textContent`.

NOT VERIFIED: I do not have the byte-exact current text of those lines. The removal target is the whole block described above. The replacement at that location should be only:

```js
  // Security grep block removed.
  // Substring grep is not a security boundary; these checks were not
  // behavioural invariants. The remaining quality checks are unchanged.
```

Leave every other check in `tests/quality100.test.js` untouched.

---

## 5. `tests/sw-cache-probe.test.js` — complete Node vm probe

```js
'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const ORIGIN = 'http://localhost:8080';

const SW_PATH = path.join(__dirname, '..', 'sw.js');
const SW_CODE = fs.readFileSync(SW_PATH, 'utf8');

const FILES = [
  '/',
  '/index.html',
  '/styles.css',
  '/app.js',
  '/manifest.webmanifest',
  '/icon.svg',
  '/icons/icon-192.png',
  '/icons/icon-512.png',
  '/icons/icon-maskable-512.png',
  '/icons/apple-touch-icon.png'
];

const network = new Map();
let networkDown = false;

const cacheStore = new Map();

class Response {
  constructor(body, options = {}) {
    this._body = body;
    this.status = options.status ?? 200;
    this.ok = this.status >= 200 && this.status < 300;
    this.type = options.type || 'basic';
    this.url = options.url || ORIGIN;
  }

  clone() {
    return new Response(this._body, {
      status: this.status,
      type: this.type,
      url: this.url
    });
  }

  text() {
    return this._body;
  }
}

class Request {
  constructor(url, options = {}) {
    this.url = url;
    this.method = options.method || 'GET';
    this.mode = options.mode || 'same-origin';
    this.headers = options.headers || {};
  }
}

function normalizeKey(key) {
  if (typeof key === 'string') {
    return new URL(key, ORIGIN).href;
  }

  if (key instanceof Request) {
    return key.url;
  }

  return String(key);
}

async function swFetch(input) {
  const request = input instanceof Request
    ? input
    : new Request(String(input));

  const url = new URL(request.url);

  if (url.origin !== ORIGIN) {
    return new Response('', { status: 200, type: 'opaque' });
  }

  if (networkDown) {
    throw new TypeError('NetworkError');
  }

  const file = network.get(url.pathname);

  if (!file) {
    return new Response('not found', { status: 404 });
  }

  return new Response(file.body, { status: file.status });
}

async function openCache(name) {
  if (!cacheStore.has(name)) {
    cacheStore.set(name, new Map());
  }

  const map = cacheStore.get(name);

  return {
    async addAll(urls) {
      for (const url of urls) {
        const absolute = new URL(url, ORIGIN).href;
        const response = await swFetch(absolute);

        if (!response.ok) {
          throw new Error('addAll failed: ' + absolute);
        }

        map.set(absolute, response.clone());
      }
    },

    async put(request, response) {
      map.set(normalizeKey(request), response.clone());
    },

    async match(request) {
      const hit = map.get(normalizeKey(request));
      return hit ? hit.clone() : undefined;
    }
  };
}

const caches = {
  open: openCache,
  async keys() {
    return Array.from(cacheStore.keys());
  },
  async delete(name) {
    return cacheStore.delete(name);
  }
};

function writeInitialFiles(version, appBody) {
  network.clear();

  for (const file of FILES) {
    let body;

    if (file === '/') {
      body = '<html>root</html>';
    } else if (file === '/app.js') {
      body = appBody;
    } else {
      body = 'content-for-' + file;
    }

    network.set(file, { status: 200, body });
  }

  network.set('/cache-version.json', {
    status: 200,
    body: JSON.stringify({ version })
  });
}

function allCacheEntries() {
  const entries = [];

  for (const [cacheName, map] of cacheStore) {
    for (const key of map.keys()) {
      entries.push({ cacheName, key });
    }
  }

  return entries;
}

function createSwContext() {
  const eventHandlers = {};

  const sandbox = {
    self: {
      location: { origin: ORIGIN },
      skipWaiting: async () => {},
      clients: { claim: async () => {} },
      addEventListener(type, handler) {
        if (!eventHandlers[type]) {
          eventHandlers[type] = [];
        }
        eventHandlers[type].push(handler);
      }
    },
    caches,
    fetch: swFetch,
    Request,
    Response,
    URL,
    console
  };

  vm.createContext(sandbox);
  vm.runInContext(SW_CODE, sandbox, { filename: 'sw.js' });

  async function dispatch(type, event) {
    const waitPromises = [];

    event.waitUntil = (promise) => {
      waitPromises.push(Promise.resolve(promise));
    };

    const handlers = eventHandlers[type] || [];

    for (const handler of handlers) {
      await handler.call(sandbox, event);
    }

    await Promise.all(waitPromises);
  }

  return {
    async install() {
      await dispatch('install', { type: 'install' });
    },

    async activate() {
      await dispatch('activate', { type: 'activate' });
    },

    async fetch(request) {
      let responded = false;
      let responsePromise;

      const event = {
        type: 'fetch',
        request,
        respondWith(promise) {
          responded = true;
          responsePromise = Promise.resolve(promise);
        }
      };

      await dispatch('fetch', event);

      if (!responded) {
        return undefined;
      }

      return responsePromise;
    }
  };
}

(async () => {
  writeInitialFiles(18, 'app-old');

  // Pre-existing stale cache from an older deployment.
  const stale = await caches.open('mgmt-v17');
  await stale.put('/stale.js', new Response('stale'));

  let sw = createSwContext();
  await sw.install();
  await sw.activate();

  assert.ok(cacheStore.has('mgmt-v18'), 'v18 cache should exist');
  assert.ok(!cacheStore.has('mgmt-v17'), 'activate should delete v17 cache');

  // Cross-origin GET is not handled by the service worker.
  const crossOriginResponse = await sw.fetch(
    new Request('https://cdn.example.test/x.js', { mode: 'no-cors' })
  );
  assert.equal(crossOriginResponse, undefined);
  assert.ok(
    !allCacheEntries().some((entry) => entry.key.includes('cdn.example.test')),
    'cross-origin request should not be cached'
  );

  // POST is not cached.
  const postResponse = await sw.fetch(
    new Request(ORIGIN + '/api', { method: 'POST' })
  );
  assert.equal(postResponse, undefined);
  assert.ok(
    !allCacheEntries().some((entry) => entry.key.endsWith('/api')),
    'POST should not be cached'
  );

  // !ok responses are not cached.
  network.set('/missing', { status: 404, body: 'not found' });
  const notFoundResponse = await sw.fetch(new Request(ORIGIN + '/missing'));
  assert.equal(notFoundResponse.status, 404);
  assert.ok(
    !allCacheEntries().some((entry) => entry.key.endsWith('/missing')),
    '404 should not be cached'
  );

  // Offline navigation falls back to cached index.html.
  networkDown = true;
  const navigationResponse = await sw.fetch(
    new Request(ORIGIN + '/some/page', { mode: 'navigate' })
  );
  assert.equal(navigationResponse.text(), 'content-for-/index.html');
  networkDown = false;

  // Version file is never cached.
  assert.ok(
    !allCacheEntries().some((entry) => entry.key.includes('cache-version.json')),
    'cache-version.json should not be cached'
  );

  // Deploy: app.js changes and version file bumps to v19.
  network.set('/app.js', { status: 200, body: 'app-new' });
  network.set('/cache-version.json', {
    status: 200,
    body: JSON.stringify({ version: 19 })
  });

  // Restart: new VM context, same shared cacheStore/network.
  sw = createSwContext();

  // A normal online fetch should trigger the version refresh.
  const appResponse = await sw.fetch(new Request(ORIGIN + '/app.js'));
  assert.equal(appResponse.text(), 'app-new');

  assert.ok(cacheStore.has('mgmt-v19'), 'v19 cache should be created');
  assert.ok(!cacheStore.has('mgmt-v18'), 'v18 cache should be deleted');

  // Restart again, then go offline. The current cache name must be
  // recovered from the cache names, not from a global variable.
  sw = createSwContext();
  networkDown = true;

  const offlineAppResponse = await sw.fetch(new Request(ORIGIN + '/app.js'));
  assert.equal(offlineAppResponse.text(), 'app-new');

  networkDown = false;

  // Version file is still never cached.
  assert.ok(
    !allCacheEntries().some((entry) => entry.key.includes('cache-version.json')),
    'version file must remain uncached after refresh/restart'
  );

  console.log('PASS sw-cache-probe');
})().catch((error) => {
  console.error('FAIL sw-cache-probe', error);
  process.exit(1);
});
```

---

## Apply notes

1. Add `cache-version.json` to the deployment root. Do **not** add it to `FILES`.
2. Replace the existing `sw.js` with the version above and mirror it at `/sw.js`.
3. On every future deploy that changes `app.js` or other precached files, also bump the `version` value in `cache-version.json`.
4. The service worker refreshes the cache version at most once per minute; old `mgmt-v*` caches are deleted after the new one is successfully populated.
5. If `cache-version.json` is unreachable, the current cache is left untouched. Therefore the version file must be deployed before or with the assets it describes.
6. No build step, lock, secret, or external network dependency is required.
