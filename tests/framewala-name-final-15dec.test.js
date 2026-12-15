/* FrameWala naam FINAL (Rishabh, 15 Dec 2026) — dikhne wala naam har
   jagah FrameWala, Instagram @framewala.editing; andar ka id "editing"
   jaan-boojh kar waisa hi hai taaki purana data/history na toote.
   Posting taale band hi rehne chahiye. Network nahi. */
const fs = require("fs"), path = require("path"), assert = require("assert");
const root = path.join(__dirname, "..");
const read = (f) => fs.readFileSync(path.join(root, f), "utf8");
let n = 0; const ok = (c, m) => { assert.ok(c, m); n++; };

for (const f of ["app.js", "deploy/app.js"]) {
  const s = read(f);
  ok(s.includes('editing: { name:"FrameWala"'), f + " channel naam FrameWala");
  ok(s.includes('yt:"FrameWala"'), f + " YouTube naam FrameWala");
  ok(s.includes('insta:"@framewala.editing"'), f + " Instagram handle");
  ok(!s.includes('name:"Editing"') && !s.includes('yt:"Editing channel"')
     && !s.includes('insta:"Editing page"'), f + " purana dikhne wala naam nahi");
  ok(s.includes('channel:"editing"'), f + " purana id/data barkarar");
}
ok(read("app.js") === read("deploy/app.js"), "app/deploy app.js identical");
for (const f of ["index.html", "deploy/index.html"]) {
  const s = read(f);
  ok(s.includes('<option value="editing">FrameWala</option>'), f + " dropdown FrameWala, value purani");
  ok(!s.includes('>Editing</option>') && !s.includes("<h3>Editing</h3>"), f + " purana label nahi");
}
ok(read("index.html") === read("deploy/index.html"), "app/deploy index identical");
for (const f of ["manifest.webmanifest", "deploy/manifest.webmanifest"])
  ok(read(f).includes("SnapBakchod, RamTech Labs, FrameWala."), f + " description FrameWala");
ok(read("README.md").includes("**SnapBakchod, RamTech Labs, FrameWala.**"), "README FrameWala");
ok(read("pipeline/channel_manifest.py").includes(
  '"editing": {"name": "FrameWala", "handle": "@framewala.editing"'),
  "manifest FrameWala + handle, id editing barkarar");
ok(read("pipeline/brand_bible.json").includes('"name": "FrameWala"')
   && read("pipeline/brand_bible.json").includes('"handle": "@framewala.editing"'),
   "brand bible FrameWala");
ok(read("pipeline/youtube_auth.py").includes('"editing": "FrameWala (framewala.editing@gmail.com)"'),
   "youtube auth label FrameWala");
for (const f of [".github/workflows/nightly.yml", ".github/workflows/checklist-ops.yml"]) {
  const s = read(f);
  ok(s.includes('POSTING_ENABLED: "false"'), f + " posting band");
  ok(s.includes('POSTING_NOT_BEFORE: "2026-12-17"'), f + " 17 Dec floor");
}
console.log("framewala-name-final: " + n + "/" + n + " PASS");
