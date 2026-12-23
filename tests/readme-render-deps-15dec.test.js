/* README sachchai + render deps pin (15 Dec 2026, Mercury drafts
   MERCURY-README-OWNER-ACCURACY / MERCURY-RENDER-DEPS-PIN apply).
   README complete/live-posting ka jhootha daava na kare, FrameWala
   final naam rahe, posting taale band rahen, deps pin + Python 3.12
   + ffmpeg system dep sach ke saath likhe hon. Network nahi. */
const fs = require("fs"), path = require("path"), assert = require("assert");
const root = path.join(__dirname, "..");
const read = (f) => fs.readFileSync(path.join(root, f), "utf8");
let n = 0; const ok = (c, m) => { assert.ok(c, m); n++; };

const readme = read("README.md");
ok(readme.includes("**SnapBakchod, RamTech Labs, FrameWala.**"),
   "README FrameWala final naam");
ok(readme.includes("@framewala.editing"), "README FrameWala handle");
ok(readme.includes("POSTING_ENABLED=false"), "README posting taala 1");
ok(readme.includes("POSTING_NOT_BEFORE=2026-12-17"), "README posting taala 2");
ok(readme.includes("complete-working ghoshit NAHI"),
   "README complete ka daava nahi");
ok(readme.includes("20 short master + 1 long gaana"),
   "README hafte ka lakshya manifest wala");
for (const jhooth of ["hafte ka lakshya 24 post", "ek click mein reel",
                      "kisi ek AI par dependency nahi",
                      "naya data jeetega", "Raat ka kaam",
                      "bakwaas thi", "Netlify Drop"]) {
  ok(!readme.includes(jhooth), "README purana/jhootha daava nahi: " + jhooth);
}
for (const f of ["index.html", "styles.css", "app.js", "boot.js",
                 "manifest.webmanifest", "sw.js", "schema.sql",
                 "docs/MASTER-CHECKLIST-STATUS.md",
                 "pipeline/channel_manifest.py"]) {
  ok(fs.existsSync(path.join(root, f)), "README wala path asal hai: " + f);
}
// output/ generated + gitignored hai — fresh clone/CI mein hota hi
// nahi, isliye wahan sirf README ka ullekh jaancho, maujoodgi nahi.
for (const f of ["output/system_v1", "output/system_v3",
                 "output/batch1/BATCH1-PACK.md"]) {
  ok(readme.includes(f), "README generated path ka ullekh: " + f);
}

const req = read("requirements-render.txt");
for (const pin of ["pillow==10.2.0", "numpy==1.26.4",
                   "edge-tts==7.4.2", "websockets==17.4"]) {
  ok(new RegExp("^" + pin.replace(".", "\\.") + "$", "m").test(req),
     "pin barkarar: " + pin);
}
ok(!req.includes("--hash") && !req.includes("<compute_sha>"),
   "placeholder hash nahi (pip install tootta)");
ok(req.includes("Python: 3.12"), "Python version likha hai");
ok(req.includes("ffmpeg + ffprobe"), "ffmpeg system dep likha hai");

const nightly = read(".github/workflows/nightly.yml");
ok(nightly.includes('python-version: "3.12"'), "nightly Python 3.12 pin");
// Run #73 (22 Dec): render-deps split + check-first — andha
// install timeout par atka tha. Ab pip alag step, apt sirf
// kami par, timeout+retry ke saath.
ok(nightly.includes("pip install --quiet --timeout 30 --retries 5"),
   "nightly render deps install karta hai");
ok(nightly.includes("command -v ffmpeg")
   && nightly.includes("apt-get install -y -qq"),
   "nightly ffmpeg check-first install karta hai");
ok(nightly.includes("import edge_tts, websockets"),
   "nightly import jaanch (chup-chaap fail nahi)");
ok(nightly.includes('POSTING_ENABLED: "false"'), "nightly posting band");
ok(nightly.includes('POSTING_NOT_BEFORE: "2026-12-17"'),
   "nightly 17 Dec floor");

console.log("readme-render-deps-15dec: " + n + "/" + n + " PASS");
