import os, sys
ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
wf = open(os.path.join(ROOT, ".github/workflows/deploy-pages.yml"), encoding="utf-8").read()
assert "pages/projects/channel-manager-rishabh" in wf, "token preflight gayab"
assert "Cloudflare Pages > Edit" in wf, "saaf wajah gayab"
# live saboot exact hash se hai (purana grep saboot jhootha hara deta tha)
assert "Live app exact hash saboot jaanch" in wf, "live saboot jaanch gayab"
assert "sha256sum" in wf and "channel-manager-rishabh.pages.dev" in wf
for f in ("app.js", "boot.js", "index.html", "sw.js", "styles.css",
          "_headers", "icon.svg", "manifest.webmanifest", "netlify.toml"):
    a = open(os.path.join(ROOT, f), "rb").read()
    b = open(os.path.join(ROOT, "deploy", f), "rb").read()
    assert a == b, f"deploy/{f} purana hai — sync karo"
print("deploy guard PASS")
