"""Batch24 (15 Dec): generated-JSON + legacy-HTML + icon-assets drafts,
asal code se verify karke. Network-zero. Plain python3 chalao."""
import fnmatch
import hashlib
import json
import os
import struct
import subprocess
import sys
import tempfile

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
os.chdir(os.path.join(ROOT, "pipeline"))

import checklist_ops as ops  # noqa: E402
import human_ratio  # noqa: E402
import nightly_run  # noqa: E402

PASS = []


def ok(name, cond):
    assert cond, name
    PASS.append(name)
    print("PASS:", name)


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def readb(rel):
    with open(os.path.join(ROOT, rel), "rb") as f:
        return f.read()


# --- .gitignore: asal git check-ignore, temp repo mein ---
with tempfile.TemporaryDirectory() as td:
    subprocess.run(["git", "init", "-q", td], check=True)
    with open(os.path.join(td, ".gitignore"), "w") as f:
        f.write(read(".gitignore"))

    def ignored(name):
        return subprocess.run(
            ["git", "-C", td, "check-ignore", "-q", name]).returncode == 0

    for name in ("nightly-summary.json", "checklist-report.json",
                 "nightly-pack.json", "pipeline/nightly-summary.json",
                 "channel-manager-live.html", "channel-manager-phone-v2.html",
                 "debug.log", "id_dsa", "credential.json", "credentials.json",
                 "secrets.json", "secret.txt", "app.db", "cache.sqlite3",
                 "token.yaml", "token.toml", "file.swp", "temp.tmp",
                 "old.orig", "config.bak", "auth.json", "auth.json.bak",
                 "client_secret_1.json", "kaggle.json", "cookies.txt"):
        ok(f"ignored {name}", ignored(name))
    for name in ("index.html", "README.md",
                 ".env.example", "auth.example.json",
                 "pipeline/prompt_history.json", "tools/secret_scan.py",
                 "icon.svg", "manifest.webmanifest"):
        ok(f"not ignored {name}", not ignored(name))

# C46 (24 Dec): dead duplicate html (live == phone-v7, 6,796 line)
# hata diya — asal app index.html/app.js hai.
ok("dead html gayab",
   not os.path.exists(os.path.join(ROOT, "channel-manager-live.html"))
   and not os.path.exists(
       os.path.join(ROOT, "channel-manager-phone-v7.html")))

# prompt_history asal format: sirf hash strings (invented timestamps nahi)
ph = json.loads(read("pipeline/prompt_history.json"))
ok("prompt_history hash strings",
   isinstance(ph.get("hashes"), list)
   and all(isinstance(h, str) for h in ph["hashes"]))

# --- generator sudhaar (generated JSON haath se edit nahi) ---
with tempfile.TemporaryDirectory() as td:
    path = os.path.join(td, "s.json")
    nightly_run._write(path, {"a": float("-inf"), "b": "theek"})
    data = json.load(open(path))
    ok("nightly inf null, baaki bacha",
       data["a"] is None and data["b"] == "theek"
       and data["data_scrubbed"] == 1 and "write_error" not in data)

plans = [{"channel": "snap", "hook": {"hook_line": "x"}}]
orig = ops.send_alert
try:
    ops.send_alert = lambda m, kind="approval": {"dry_run": True}
    r = ops.morning_alert(plans)
    ok("morning dry-run jhootha ok/sent nahi",
       r["ok"] is False and r["sent"] is False and r["dry_run"] is True
       and r["status"] == {"ok": False})
    ops.send_alert = lambda m, kind="approval": {"ok": False}
    r = ops.morning_alert(plans)
    ok("morning fail ok=False", r["ok"] is False and r["sent"] is False)
    ops.send_alert = lambda m, kind="approval": {"ok": True}
    r = ops.morning_alert(plans)
    ok("morning asal ok", r["ok"] is True and r["sent"] is True)
    ops.send_alert = lambda m, kind="approval": "malformed"
    r = ops.morning_alert(plans)
    ok("morning malformed fail-closed", r["ok"] is False and r["sent"] is False)
finally:
    ops.send_alert = orig

hr = human_ratio.ratio([], "snap")
ok("human khaali needed=1",
   hr["human_posts_needed"] == 1 and hr["next_slot_must_be_human"] is True)

plan = ops.channel_plan("snap", "shayari intezaar")
ok("guardrail ledger bina fail-closed (null nahi)",
   isinstance(plan["guardrail"], dict) and plan["guardrail"]["ok"] is False)
checks = {c["check"]: c["ok"] for c in plan["dry_run"]["checks"]}
ok("dry-run cap_kill_approval laal", checks.get("cap_kill_approval") is False)
ok("dry-run verdict FAIL", plan["dry_run"]["ok"] is False)

# --- icon assets ---
svg = read("icon.svg")
ok("svg title", "<title>Channel Manager</title>" in svg)
# kaan wale gole safe-zone (10-90) ke andar hi the: 18-7.5=10.5, 82+7.5=89.5
ok("kaan gole safe-zone andar", 'cx="18" cy="57" r="7.5"' in svg
   and 'cx="82" cy="57" r="7.5"' in svg)
manifest = json.loads(read("manifest.webmanifest"))
index = read("index.html")
ok("theme manifest==index meta (app bg)",
   manifest["theme_color"] == "#f7f7f5"  # v7 Freebuff palette 25 Dec
   and 'name="theme-color" content="#f7f7f5"' in index)
ok("favicon+apple-touch index mein hain",
   "icons/favicon-32.png" in index and "icons/apple-touch-icon.png" in index)


def png_size(rel):
    head = readb(rel)[:24]
    assert head[:8] == b"\x89PNG\r\n\x1a\n", rel
    return struct.unpack(">II", head[16:24])


for rel, size in (("icons/icon-192.png", (192, 192)),
                  ("icons/icon-512.png", (512, 512)),
                  ("icons/icon-maskable-512.png", (512, 512)),
                  ("icons/apple-touch-icon.png", (180, 180)),
                  ("icons/favicon-32.png", (32, 32))):
    ok(f"png {rel} {size}", png_size(rel) == size)
ok("manifest icons asal files",
   all(os.path.exists(os.path.join(ROOT, i["src"].lstrip("/")))
       for i in manifest["icons"]))

# mirror parity: root == deploy
for rel in ("icon.svg", "manifest.webmanifest", "index.html",
            "icons/icon-192.png", "icons/icon-512.png",
            "icons/icon-maskable-512.png", "icons/apple-touch-icon.png",
            "icons/favicon-32.png"):
    ok(f"parity deploy/{rel}", readb(rel) == readb("deploy/" + rel))

# posting taale band hi rahe
for wf in (".github/workflows/nightly.yml",
           ".github/workflows/checklist-ops.yml"):
    body = read(wf)
    ok(f"taale {wf}", 'POSTING_ENABLED: "false"' in body
       and 'POSTING_NOT_BEFORE: "2026-12-17"' in body)

print(f"\nbatch24: {len(PASS)} PASS")
