/* Batch24: Mercury manifest.webmanifest draft apply (15 Dec 2026).
   Juda: dir=ltr, related_applications=[], prefer_related_applications=false,
   <html dir="ltr"> — root + deploy mirror dono.
   REJECT: crossorigin="use-credentials" hatana — draft ka "CORS preflight"
   tark galat hai (same-origin par CORS preflight hota hi nahi) aur kal ko
   site auth ke peeche gayi toh credentials wala manifest fetch hi kaam
   karega; koi asal fail sabit nahi tha, isliye barkarar.
   Draft ke NOT VERIFIED yahan sabit: icons maujud, CSS --bg mel,
   _headers MIME. Posting taale band. Network nahi. */
const fs = require("fs"), path = require("path"), assert = require("assert");
const root = path.join(__dirname, "..");
const read = (f) => fs.readFileSync(path.join(root, f), "utf8");
let n = 0; const ok = (c, m) => { assert.ok(c, m); n++; };

for (const f of ["manifest.webmanifest", "deploy/manifest.webmanifest"]) {
  const m = JSON.parse(read(f));
  ok(m.lang === "hi-Latn" && m.dir === "ltr", f + " lang/dir mel");
  ok(Array.isArray(m.related_applications) && m.related_applications.length === 0,
     f + " related_applications khaali");
  ok(m.prefer_related_applications === false, f + " prefer_related false");
  ok(m.id === "/" && m.start_url === "/" && m.scope === "/", f + " id/start/scope barkarar");
  ok(m.background_color === "#faf6f1" && m.theme_color === "#faf6f1", f + " rang barkarar");
  for (const icon of m.icons) {
    const p = icon.src.replace(/^\//, "");
    ok(fs.existsSync(path.join(root, p)), f + " icon maujud: " + p);
    ok(fs.existsSync(path.join(root, "deploy", p)), f + " deploy icon maujud: " + p);
  }
}
ok(read("manifest.webmanifest") === read("deploy/manifest.webmanifest"),
   "manifest root/deploy identical");

for (const f of ["index.html", "deploy/index.html"]) {
  const s = read(f);
  ok(s.includes('<html lang="hi-Latn" dir="ltr">'), f + " html dir=ltr");
  ok(s.includes('<link rel="manifest" href="manifest.webmanifest" crossorigin="use-credentials">'),
     f + " manifest link + crossorigin barkarar (reject wala hissa nahi juda)");
  ok(s.includes('<meta name="theme-color" content="#faf6f1">'), f + " theme-color mel");
}
for (const f of ["styles.css", "deploy/styles.css"])
  ok(read(f).includes("--bg:#faf6f1"), f + " --bg manifest rang se mel");
for (const f of ["_headers", "deploy/_headers"]) {
  const s = read(f);
  ok(s.includes("/manifest.webmanifest") && s.includes("Content-Type: application/manifest+json"),
     f + " manifest MIME sahi");
}
for (const f of [".github/workflows/nightly.yml", ".github/workflows/checklist-ops.yml"]) {
  const s = read(f);
  ok(s.includes('POSTING_ENABLED: "false"'), f + " posting band");
  ok(s.includes('POSTING_NOT_BEFORE: "2026-12-17"'), f + " 17 Dec floor");
}
console.log("batch24-manifest: " + n + "/" + n + " PASS");
