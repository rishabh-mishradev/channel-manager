"""Freebuff audit 20 Dec 2026 — 3 generation blocker, asal code se
parkhe gaye. Network bilkul nahi.
Chalao: python3 pipeline/tests/test_freebuff_audit_20dec.py"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import reel_factory as rf
from real_photo_rules import banned_style_in, ensure_real_photo_prompt

fails = []
def chk(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)

_HERE = os.path.dirname(os.path.abspath(__file__))
def _src(name):
    with open(os.path.join(_HERE, "..", name), encoding="utf-8") as fh:
        return fh.read()

# 1) Regen suffix mein banned shabd nahi; ensure prompt pass kare.
chk("regen suffix banned nahi",
    banned_style_in(rf._REGEN_PHOTO_SUFFIX) is None)
try:
    ensure_real_photo_prompt(
        "a young man at a tea stall" + rf._REGEN_PHOTO_SUFFIX)
    _ok = True
except ValueError:
    _ok = False
chk("regen prompt ensure pass", _ok)
_rf_src = _src("reel_factory.py")
chk("strictly photorealistic gayab",
    "strictly photorealistic" not in _rf_src)
chk("suffix dono jagah istemal",
    _rf_src.count("prompt += _REGEN_PHOTO_SUFFIX") == 2)
# Purana shabd asal mein banned tha (jad ka saboot).
chk("purana shabd banned tha",
    banned_style_in("strictly photorealistic, no text") == "3d render")

# 2) Song ke teeno exit (package gate, MP3 fail, done) par
#    visual_reviews result mein jaye -- summary/gate wahi padhte hain.
_gj_src = _src("generation_jobs.py")
_song_seg = _gj_src.split("song package gate fail", 1)[1] \
    .split("# non-song", 1)[0]
chk("song teeno exit visual_reviews",
    _song_seg.count('"visual_reviews"') >= 3)

# 3) Nightly doosra pass: sirf test-reel- filter band, saare
#    pass-2 row merge (same-id par naya jeete).
_nr_src = _src("nightly_run.py")
chk("pass-2 test-reel filter band",
    'startswith("test-reel-")]' not in _nr_src)
chk("pass-2 merge maujood", "_extra_by_id" in _nr_src)

print("SAB PASS" if not fails else f"FAILURES: {fails}")
sys.exit(1 if fails else 0)
