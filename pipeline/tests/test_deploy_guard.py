import os, sys
ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
wf = open(os.path.join(ROOT, ".github/workflows/deploy-pages.yml")).read()
assert "pages/projects/channel-manager-rishabh" in wf, "token preflight gayab"
assert "Cloudflare Pages > Edit" in wf, "saaf wajah gayab"
assert "mediaPlayerHTML" in wf, "live saboot jaanch gayab"
for f in ("app.js", "index.html", "sw.js", "styles.css"):
    a = open(os.path.join(ROOT, f), "rb").read()
    b = open(os.path.join(ROOT, "deploy", f), "rb").read()
    assert a == b, f"deploy/{f} purana hai — sync karo"
print("deploy guard PASS")
