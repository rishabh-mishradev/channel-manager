# Mercury remotion package.json hardening draft (15 Dec 2026)

Status: DRAFT, asal code apply NAHI. Mercury low, max 65536, ek-ek call. Helper: {"model": "mercury-3", "usage": {"prompt_tokens": 689, "completion_tokens": 21093, "total_tokens": 21782, "prompt_tokens_details": {"cached_tokens": 0}, "completion_tokens_details": {"reasoning_tokens": 18386}}, "finish": "stop", "out_chars": 9326}
Posting taale band, kuch post/push/deploy/network/secrets nahi. Apply lane pehle asal code se milaye, overlay test chalaye, tabhi jode.

---

# Remotion Hardening DRAFT

## 1) Gap List

**Gap 1 — engines missing:** `remotion/package.json` me koi `engines` field nahi. Koi bhi Node version chal sakta hai; Remotion 4.0.290 ko Node 18+ chahiye. Proof: package.json me `"engines"` key exist nahi karti.

**Gap 2 — packageManager missing:** `packageManager` field nahi. npm/yarn/pnpm teeno use ho sakte hain → lockfile format drift (package-lock.json vs yarn.lock vs pnpm-lock.yaml). Proof: package.json me `"packageManager"` nahi.

**Gap 3 — No test script:** `scripts` me `"test"` entry nahi. Koi automated test nahi chala sakta. Proof: scripts object me sirf `render:*` aur `studio` hain.

**Gap 4 — No typecheck script:** `"typecheck"` script nahi. `tsc --noEmit` manually chalana padta hai; koi enforce nahi karta. Proof: scripts me `typecheck` nahi.

**Gap 5 — Render output path relative + no --overwrite:** `render:*` scripts me `out/before-after.mp4` relative path hai. `npm run` se CWD package dir hota hai, lekin direct `npx remotion render` se CWD alag ho sakta hai. `--overwrite` flag bhi nahi — Remotion ka default overwrite hai, lekin explicit flag na hone se future version me behavior change ho sakta hai. Proof: scripts me `out/...` relative + koi `--overwrite` nahi.

**Gap 6 — License field missing:** `"private": true` hai, lekin `"license"` field nahi. Description me "Free license shart: team <=3 log" hai, lekin ye formal nahi. Proof: package.json me `"license"` key nahi.

**Gap 7 — Lockfile drift risk:** Direct deps exact pinned hain (4.0.290, 18.3.1), lekin lockfile enforcement nahi. Agar `package-lock.json` committed nahi ya out-of-sync, toh transitive deps drift karengi. `npm ci` ka koi reference nahi. Proof: package.json me koi `preinstall`/`npm ci` enforcement nahi.

**Gap 8 — noUncheckedIndexedAccess missing:** tsconfig me `"strict": true` hai, lekin `"noUncheckedIndexedAccess"` nahi. Array/object indexing `T | undefined` return nahi karta → undefined access bugs catch nahi hote. Proof: tsconfig compilerOptions me ye flag nahi.

**Gap 9 — exactOptionalPropertyTypes missing:** `"exactOptionalPropertyTypes"` set nahi. Optional properties ko explicitly `undefined` assign kiya ja sakta hai → subtle bugs. Proof: tsconfig me ye flag nahi.

**Gap 10 — skipLibCheck true:** `"skipLibCheck": true` hai → saare .d.ts files type-check nahi hote, dependencies ke type errors chup jate hain. Proof: tsconfig me `"skipLibCheck": true`.

**Gap 11 — Tests include nahi:** `"include": ["src"]` — sirf src. Agar tests `test/` ya `src/__tests__/` me hain, wo type-check nahi honge. Proof: include array me sirf "src".

**Gap 12 — noEmit missing:** tsconfig me `"noEmit"` nahi. `tsc` chalane par JS emit hongi (is project me unwanted — Remotion apna bundler use karta hai). Proof: tsconfig me `noEmit` nahi.

---

## 2) Improved Code

### remotion/package.json (full replace)

```json
{
  "name": "channel-manager-remotion",
  "version": "1.0.0",
  "private": true,
  "license": "UNLICENSED",
  "description": "Channel Manager motion-graphics templates (Remotion). Free license shart: team <=3 log (RamTech 2 bhai = theek). Roz ka render FFmpeg hai; ye sirf khaas motion-graphics ke liye, local/haath se — nightly GH Actions mein band (minutes + Chromium bhaari).",
  "engines": {
    "node": ">=18.0.0"
  },
  "packageManager": "npm@10.8.2",
  "dependencies": {
    "@remotion/cli": "4.0.290",
    "react": "18.3.1",
    "react-dom": "18.3.1",
    "remotion": "4.0.290"
  },
  "devDependencies": {
    "@types/react": "18.3.3",
    "typescript": "5.5.4"
  },
  "scripts": {
    "render:before-after": "remotion render src/index.ts BeforeAfter out/before-after.mp4 --overwrite",
    "render:caption": "remotion render src/index.ts WordCaption out/word-caption.mp4 --overwrite",
    "render:hook": "remotion render src/index.ts HookCard out/hook-card.mp4 --overwrite",
    "studio": "remotion studio src/index.ts",
    "typecheck": "tsc --noEmit",
    "test": "node --test"
  }
}
```

### remotion/tsconfig.json (full replace)

```json
{
  "compilerOptions": {
    "esModuleInterop": true,
    "exactOptionalPropertyTypes": true,
    "forceConsistentCasingInFileNames": true,
    "jsx": "react-jsx",
    "module": "ESNext",
    "moduleResolution": "bundler",
    "noEmit": true,
    "noUncheckedIndexedAccess": true,
    "skipLibCheck": false,
    "strict": true,
    "target": "ES2020"
  },
  "include": ["src", "test"]
}
```

---

## 3) Offline Test Code

### remotion/test/hardening.test.js (naya file)

```js
const { test } = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const path = require('path');

const pkg = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'package.json'), 'utf8'));
const tsconfig = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'tsconfig.json'), 'utf8'));

test('Gap 1: engines present', () => {
  assert.ok(pkg.engines, 'engines missing');
  assert.ok(pkg.engines.node, 'engines.node missing');
});

test('Gap 2: packageManager present', () => {
  assert.ok(pkg.packageManager, 'packageManager missing');
});

test('Gap 3: test script present', () => {
  assert.ok(pkg.scripts.test, 'test script missing');
});

test('Gap 4: typecheck script present', () => {
  assert.ok(pkg.scripts.typecheck, 'typecheck script missing');
});

test('Gap 5: render scripts have --overwrite', () => {
  for (const [name, cmd] of Object.entries(pkg.scripts)) {
    if (name.startsWith('render:')) {
      assert.ok(cmd.includes('--overwrite'), `${name} missing --overwrite`);
    }
  }
});

test('Gap 6: license present', () => {
  assert.ok(pkg.license, 'license missing');
});

test('Gap 8: noUncheckedIndexedAccess true', () => {
  assert.strictEqual(tsconfig.compilerOptions.noUncheckedIndexedAccess, true);
});

test('Gap 9: exactOptionalPropertyTypes true', () => {
  assert.strictEqual(tsconfig.compilerOptions.exactOptionalPropertyTypes, true);
});

test('Gap 10: skipLibCheck false', () => {
  assert.strictEqual(tsconfig.compilerOptions.skipLibCheck, false);
});

test('Gap 11: test in include', () => {
  assert.ok(tsconfig.include.includes('test'));
});

test('Gap 12: noEmit true', () => {
  assert.strictEqual(tsconfig.compilerOptions.noEmit, true);
});
```

Chalane ka tarika: `cd remotion && npm test` — network zero, sirf local fs/path/assert.

---

## 4) Behaviour Changes

1. **Node >=18 required** — `engines` add karne se Node <18 par npm warning degi (`engine-strict=true` ho toh fail). Confirm karo ki environment Node 18+ hai.
2. **npm version pinned** — `packageManager: npm@10.8.2`; corepack enabled ho toh ye version use hoga, warna ignore.
3. **Stricter type checking** — `noUncheckedIndexedAccess` + `exactOptionalPropertyTypes` on → naye type errors surface honge. Source me fixes lagani pad sakti hain (jaise `arr[i]` ab `T | undefined` return karega).
4. **skipLibCheck false** — dependency .d.ts files ab type-check hongi. Agar Remotion ya kisi dep ke types me errors hain, `tsc --noEmit` fail karega. Tab ya toh dep update karo ya skipLibCheck wapas true (phir gap khula).
5. **noEmit true** — `tsc` ab JS emit nahi karega. Ye sahi hai (Remotion apna bundler use karta hai), lekin agar koi tsc se build kar raha tha, wo ab fail hoga.
6. **--overwrite flag** — render scripts ab explicitly overwrite karte hain. Pehle bhi default overwrite tha, ab explicit hai.
7. **License field** — `UNLICENSED` set kiya. Description me "Free license shart" ab bhi sirf description me hai — formal LICENSE file alag se banani padegi.
8. **Test script** — `node --test` add kiya. Abhi koi test file nahi, toh `npm test` 0 tests ke saath pass karega. Asli tests likhne padenge.

---

## 5) NOT VERIFIED

- `src/Root.tsx` me composition IDs (`BeforeAfter`, `WordCaption`, `HookCard`) render scripts se match karte hain — Root.tsx provided nahi tha.
- `package-lock.json` exist/committed hai ya nahi — file list me nahi tha.
- Node 18+ owner ke environment me available hai ya nahi.
- Remotion 4.0.290 `skipLibCheck: false` ke saath type-check pass karta hai — test karna padega.
- `npm@10.8.2` sahi pinned version hai — latest npm verify karo.
- `out/` directory gitignored hai — .gitignore provided nahi tha.
- `node --test` Node 18 me experimental hai (warning de sakta hai); Node 20+ me stable.
- Package name `channel-manager-remotion` vs FrameWala final naam — owner confirm kare ki rename karna hai ya nahi.
- Remotion render `out/` directory khud banata hai ya nahi — verify karo.

---

## 6) Apply Notes

- **Modify karo:**
  - `remotion/package.json` — upar diya full content replace.
  - `remotion/tsconfig.json` — upar diya full content replace.
  - `remotion/test/hardening.test.js` — naya file (directory create karo agar nahi hai).
- **Mirror deploy:** Agar production/staging dono me ye package hai, dono jagah same changes apply karo.
- **Post-apply:**
  1. `cd remotion && npm install` — lockfile update.
  2. `npm run typecheck` — types pass karte hain confirm karo.
  3. `npm test` — hardening test chalao.
  4. `npm run render:before-after` — render ab bhi kaam karta hai confirm karo.
- **Rollback:** Sirf `skipLibCheck: false` se type errors aayein, toh wo ek flag wapas `true` karo; baaki changes rakho.
- **Posting locks untouched:** `POSTING_ENABLED=false`, `POSTING_NOT_BEFORE=2026-12-17` — is draft me koi change nahi.

[DRAFT COMPLETE]