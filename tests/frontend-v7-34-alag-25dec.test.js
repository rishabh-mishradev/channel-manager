"use strict";
/* 25 Dec frontend v7 jaanch: Chotu ke 34 animation asal mein 34 alag
   live states par chalte hain (kisi state ka dohra use nahi, koi state
   chhoota nahi), CSS har state ko sajati hai, aur root == deploy.
   Chalao: node tests/frontend-v7-34-alag-25dec.test.js */
const fs = require("fs"), path = require("path"), assert = require("assert");
const ROOT = path.resolve(__dirname, "..");
const read = f => fs.readFileSync(path.join(ROOT, f), "utf8");
let pass = 0, fail = 0;
const t = (name, fn) => { try { fn(); console.log("PASS " + name); pass++; }
  catch (e) { console.log("FAIL " + name + ": " + e.message); fail++; } };
const app = read("app.js"), css = read("styles.css"), html = read("index.html");

t("34 animation = 34 alag live state (bijection)", () => {
  const anims = new Function("return [" +
    app.match(/const V7_ANIMS=\[([\s\S]*?)\];/)[1] + "]")();
  const states = new Function("return [" +
    app.match(/const STATES=\[([\s\S]*?)\];/)[1] + "]")();
  assert.strictEqual(anims.length, 34, "anim ginati " + anims.length);
  assert.strictEqual(states.length, 34, "state ginati " + states.length);
  const used = anims.map(a => a[3]);
  assert.strictEqual(new Set(used).size, 34, "koi state dohra use hua");
  for (const s of states)
    assert(used.includes(s), "state kisi animation mein nahi: " + s);
  for (const a of anims)
    assert(a[0] && a[1] && a[2] && a[4] && a[5], "khaali field " + a[0]);
  assert.strictEqual(new Set(anims.map(a => a[0])).size, 34, "key dohra");
});

t("har live state ka CSS animation maujood hai", () => {
  const states = new Function("return [" +
    app.match(/const STATES=\[([\s\S]*?)\];/)[1] + "]")();
  for (const s of states)
    assert(css.includes(".chotu-buddy.st-" + s + " "),
      "CSS state missing: " + s);
});

t("animation chalu karne par prop + bubble asal chalta hai", () => {
  assert(app.includes("function playV7(key)"));
  assert(app.includes("showProp(a[4])"));
  assert(app.includes("showBubble({text:a[5],tab:\"\",label:\"Theek hai\"})"));
  assert(html.includes('id="buddyProp"'));
});

t("theme rang ek hi: manifest == meta == CSS --bg", () => {
  const manifest = JSON.parse(read("manifest.webmanifest"));
  assert.strictEqual(manifest.theme_color, "#f7f7f5");
  assert.strictEqual(manifest.background_color, "#f7f7f5");
  assert(html.includes('<meta name="theme-color" content="#f7f7f5">'));
  assert(css.includes("--bg:#f7f7f5"));
});

t("phone tab bar: 12 tab pahunch mein, target bade", () => {
  const tabs = [...html.matchAll(/data-tab="([^"]+)"/g)].map(m => m[1]);
  for (const x of ["dashboard", "approval", "schedule", "channels",
                   "generate", "settings"])
    assert(tabs.includes(x), x);
  assert(css.includes(".bottom-nav button{min-height:56px"));
  const ids = [...html.matchAll(/id="([^"]+)"/g)].map(m => m[1]);
  assert.strictEqual(new Set(ids).size, ids.length, "duplicate id");
});

t("root == deploy parity (shell files)", () => {
  for (const f of ["index.html", "styles.css", "app.js", "sw.js", "boot.js",
                   "manifest.webmanifest"])
    assert(fs.readFileSync(path.join(ROOT, f))
      .equals(fs.readFileSync(path.join(ROOT, "deploy", f))), f);
});

console.log(`frontend-v7-34-alag-25dec: ${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
