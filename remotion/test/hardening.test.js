/* Batch24: Mercury remotion package draft apply (15 Dec 2026).
   Juda: engines node>=18, license UNLICENSED, typecheck+test script,
   tsconfig noEmit + noUncheckedIndexedAccess + include test,
   lockfile root engines/deps parity.
   REJECT (invented/unverified, isliye yahan bandish ke roop mein):
   - packageManager npm@10.8.2 pin: asal npm yahan 10.9.4 hai; purana pin
     corepack se network download mangega, fayda sabit nahi.
   - render --overwrite: flag asal CLI mein hai ya nahi, node_modules
     bina sabit nahi; galat flag render tod sakta hai.
   - skipLibCheck:false / exactOptionalPropertyTypes: tsc chalaye bina
     (install band) dep types par fail ka jokhim, draft khud NOT VERIFIED.
   Network nahi, sirf local files. */
const { test } = require("node:test");
const assert = require("node:assert");
const fs = require("fs");
const path = require("path");

const here = path.join(__dirname, "..");
const pkg = JSON.parse(fs.readFileSync(path.join(here, "package.json"), "utf8"));
const lock = JSON.parse(fs.readFileSync(path.join(here, "package-lock.json"), "utf8"));
const ts = JSON.parse(fs.readFileSync(path.join(here, "tsconfig.json"), "utf8"));
const rootTsx = fs.readFileSync(path.join(here, "src", "Root.tsx"), "utf8");

test("engines + license + private", () => {
  assert.strictEqual(pkg.engines.node, ">=18.0.0");
  assert.strictEqual(pkg.license, "UNLICENSED");
  assert.strictEqual(pkg.private, true);
  assert.ok(!("packageManager" in pkg), "invented npm pin nahi");
});

test("scripts: typecheck/test jude, render barkarar bina --overwrite", () => {
  assert.strictEqual(pkg.scripts.typecheck, "tsc --noEmit");
  assert.strictEqual(pkg.scripts.test, "node --test");
  const comps = { "render:before-after": "BeforeAfter",
                  "render:caption": "WordCaption", "render:hook": "HookCard" };
  for (const [name, comp] of Object.entries(comps)) {
    assert.ok(pkg.scripts[name].includes("remotion render src/index.ts " + comp + " "),
              name + " composition " + comp);
    assert.ok(!pkg.scripts[name].includes("--overwrite"), name + " unverified flag nahi");
    assert.ok(rootTsx.includes('id="' + comp + '"'), "Root.tsx mein " + comp + " hai");
  }
  assert.strictEqual(pkg.scripts.studio, "remotion studio src/index.ts");
});

test("deps exact pinned + lockfile parity (drift band)", () => {
  for (const deps of [pkg.dependencies, pkg.devDependencies])
    for (const v of Object.values(deps))
      assert.ok(/^\d+\.\d+\.\d+$/.test(v), "exact pin: " + v);
  const lockRoot = lock.packages[""];
  assert.deepStrictEqual(lockRoot.dependencies, pkg.dependencies);
  assert.deepStrictEqual(lockRoot.devDependencies, pkg.devDependencies);
  assert.deepStrictEqual(lockRoot.engines, pkg.engines);
  assert.strictEqual(lock.name, pkg.name);
  assert.strictEqual(lock.version, pkg.version);
});

test("tsconfig: noEmit + noUncheckedIndexedAccess, skipLibCheck barkarar", () => {
  const c = ts.compilerOptions;
  assert.strictEqual(c.strict, true);
  assert.strictEqual(c.noEmit, true);
  assert.strictEqual(c.noUncheckedIndexedAccess, true);
  assert.strictEqual(c.skipLibCheck, true, "false wala hissa reject");
  assert.ok(!("exactOptionalPropertyTypes" in c), "unverified flag nahi");
  assert.deepStrictEqual(ts.include, ["src", "test"]);
});

test("WordCaption index access noUncheckedIndexedAccess-safe hai", () => {
  const s = fs.readFileSync(path.join(here, "src", "textUtils.ts"), "utf8");
  assert.ok(s.includes("const last = out[out.length - 1];"));
  assert.ok(!s.includes("out[out.length - 1].end"), "seedha .end index nahi");
});
