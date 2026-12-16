"""Cycle82 apply (16 Dec 2026): asset_sha256/media_sha256 jodi.
Dono maujood hon toh barabar+valid zaroori, warna teeno fingerprint
formula (channel_manifest, approval_core, app.js+deploy twin)
fail-closed "". Pehle asset jeet-ta tha — media_sha256 tamper
fingerprint mein dikhta nahi tha; asset garbage + media valid par
approval_core fingerprint bana deta tha, channel_manifest "" deta
tha (twin inconsistency). Ek hi field / barabar jodi barkarar.
Chalao: python3 pipeline/tests/test_cycle82_sha_pair_fingerprint_16dec.py"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import approval_core as ac
import channel_manifest as cm

fails = []


def chk(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


A, B, C = "a" * 64, "b" * 64, "c" * 64
base = {"title": "t", "channel": "snap", "platform": "youtube",
        "destinations": ["youtube"],
        "media_url": "https://example.com/a.mp4"}


def both(post):
    return cm.approval_sha(post), ac.approval_fingerprint(post)


# Barabar jodi: fingerprint banta hai, dono twin barabar
cm_fp, ac_fp = both({**base, "asset_sha256": A, "media_sha256": A})
chk("equal pair fingerprint", bool(cm_fp) and cm_fp == ac_fp)
# Prefix/case farak normalise hokar barabar
cm_fp2, ac_fp2 = both({**base, "asset_sha256": "sha256-" + A.upper(),
                       "media_sha256": A})
chk("prefix/case equal pair same fp", cm_fp2 == cm_fp == ac_fp2)
# Alag valid jodi: dono band
chk("mismatched valid pair blocked", both(
    {**base, "asset_sha256": A, "media_sha256": B}) == ("", ""))
# media tamper (B->C) bhi band, pehle fp same rehta tha
chk("media tamper blocked", both(
    {**base, "asset_sha256": A, "media_sha256": C}) == ("", ""))
# Asset garbage + media valid: pehle ac fp deta tha, ab dono band
chk("garbage asset + valid media blocked", both(
    {**base, "asset_sha256": "garbage", "media_sha256": B}) == ("", ""))
# Media garbage + asset valid: dono band
chk("valid asset + garbage media blocked", both(
    {**base, "asset_sha256": A, "media_sha256": "garbage"}) == ("", ""))
# Non-str field: dono band
chk("non-str sha blocked", both(
    {**base, "asset_sha256": 123, "media_sha256": A}) == ("", ""))
# Sirf ek field: barkarar, dono twin barabar
cm1, ac1 = both({**base, "media_sha256": B})
chk("media only ok", bool(cm1) and cm1 == ac1)
cm2, ac2 = both({**base, "asset_sha256": A})
chk("asset only ok", bool(cm2) and cm2 == ac2)
chk("asset-only fp == equal-pair fp", cm2 == cm_fp)
# Khaali dusra field: ek-field jaisa barkarar
cm3, ac3 = both({**base, "asset_sha256": A, "media_sha256": ""})
chk("empty second field ok", cm3 == cm_fp == ac3)
# Media bytes ke saath bhi mismatch band (approval_valid)
post = {**base, "asset_sha256": A, "media_sha256": B,
        "approval_fingerprint": cm_fp}
chk("bytes path mismatch blocked",
    not cm.approval_valid(post, b"video-bytes")["ok"])
# app.js + deploy twin mein Cycle82 guard maujood, twins identical
root = os.path.join(os.path.dirname(__file__), "..", "..")
app = open(os.path.join(root, "app.js"), encoding="utf-8").read()
dep = open(os.path.join(root, "deploy", "app.js"), encoding="utf-8").read()
chk("app.js cycle82 guard", "Cycle82" in app and "_a===_m" in app)
chk("app twins identical", app == dep)

print(f"\n{14 - len(fails)}/14 PASS" if not fails else f"\nFAIL: {fails}")
sys.exit(1 if fails else 0)
