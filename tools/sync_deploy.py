#!/usr/bin/env python3
"""C43: deploy/ copy root se build par banao — haath parity khatm.
Root app.js badlo, ye chalao (deploy workflow khud chalata hai),
deploy/ wahi ho jayega. Allowlist se bahar kuch copy nahi hota."""
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = ("_headers", "app.js", "boot.js", "icon.svg", "index.html",
         "manifest.webmanifest", "netlify.toml", "styles.css", "sw.js",
         "icons/apple-touch-icon.png", "icons/favicon-32.png",
         "icons/icon-192.png", "icons/icon-512.png",
         "icons/icon-maskable-512.png")


def sync(root=ROOT):
    changed = []
    for rel in FILES:
        src = Path(root) / rel
        dst = Path(root) / "deploy" / rel
        if not src.is_file() or src.is_symlink():
            raise SystemExit(f"root file gayab/symlink: {rel}")
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not dst.is_file() or src.read_bytes() != dst.read_bytes():
            shutil.copyfile(src, dst)
            changed.append(rel)
    return changed


if __name__ == "__main__":
    done = sync()
    print("deploy sync:", ", ".join(done) if done else "pehle se barabar")
