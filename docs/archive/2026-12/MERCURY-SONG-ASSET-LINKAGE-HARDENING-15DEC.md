# Mercury draft — song_asset_linkage hardening (15 Dec 2026)

Status: DRAFT, asal pipeline apply NAHI. Posting taale band.

## Gap (probe se sabit, asal code)
- Injected `_registry_check` ignore hota tha (global use) — block karne wala check kabhi chala hi nahi, package ACCEPTED.
- Rollback pre-existing registry entries mita deta tha: retry par late-fail se registry 5 -> 3 (append-only toota).
- Duplicate sha256 kisi bhi role mein accept (visual==master bytes, sirf 3 entry, phir bhi ACCEPTED).
- Path alias (`dir/./f` vs `dir/f`) se wahi file do baar accept.
- `path=123` par TypeError crash. source/rights/thumbnail_sha type jaanch nahi (`source=['x']` register ho gaya).
- `visual_assets=[]` ACCEPTED — photo_manifest gayab ho toh bina visual package pass.

## Mercury rounds (low, ek-ek call)
- Round 1 (11,531 token): code saaf, saare probe fix, par test file output hi nahi.
- Corrected round (9,146 token): append-then-raise rollback (registry identity snapshot) + problem dedupe fix; test file phir gayab — Muse test splice likha.

## Test (offline /tmp overlay, network-zero)
- Naya hardening test 18/18 PASS; maujooda test_song_factory_bulk3 overlay 14/14 PASS.

## Behaviour badlav (owner ko batana)
- Bina visual song package ab BLOCKED (pehle ACCEPTED). Caller generation_jobs photo_manifest se visuals deta hai; manifest khaali ho toh linkage fail hoga — yahi sahi hai, par asal run mein dikhega.

## Apply-ready
Haan draft ke roop mein: poori file replacement + naya test file + poori suite. Live song package run NOT VERIFIED.

## Poori file (pipeline/song_asset_linkage.py)
```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
DRAFT module — Song Factory Phase 5, Pkg 13
pipeline/song_asset_linkage.py

- Validates first, then registers (all-or-nothing).
- Returns report with status ACCEPTED / BLOCKED.
- Registration uses pipeline.asset_registry (injected for testability).

Hardening changes:
- Injected _registry_check is now used (fallback to global).
- Rollback uses identity snapshot of registry entries; removes any entry whose
  id() was not present before registration started (covers append-then-raise
  and missing-entry cases). Pre-existing entries are never removed.
- Duplicate sha256 across any roles is blocked.
- Path aliases (realpath) and hardlinks (inode) detected as duplicates,
  with deduplicated problem messages (preserving order).
- Malformed types are blocked, never crash.
- At least one visual asset is required.
- Registry register missing "entry" handled gracefully.
- State/assetRegistry validation added.
- Error messages are capped to avoid unbounded input leakage.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

_PKG_ROOT = Path(__file__).resolve().parent.parent
if str(_PKG_ROOT) not in sys.path:
    sys.path.insert(0, str(_PKG_ROOT))

from asset_registry import CHANNELS, check as _reg_check, \
    register as _reg_register
from song_media_acceptance import _sha256_file

SHA256_RE = re.compile(r"^sha256-[0-9a-f]{64}$")
EMPTY_FILE_BYTES = 1024
CONTENT_TYPES = {"song_master_audio", "song_long", "song_teaser", "song_visual"}
MAX_PROBLEM_LEN = 200


def _safe_str(value, limit=MAX_PROBLEM_LEN):
    """Truncate a value for safe inclusion in error messages."""
    s = str(value)
    if len(s) > limit:
        return s[:limit] + "..."
    return s


def _dedupe(seq):
    """Remove duplicates while preserving order."""
    seen = set()
    result = []
    for item in seq:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def _asset_problems(asset: dict, role: str) -> tuple[list[str], object]:
    """
    Validate a single asset dict.
    Returns (problems, identity) where identity is (realpath, inode) or None.
    """
    problems = []
    if not isinstance(asset, dict):
        return [f"{role}: asset not an object"], None

    p = asset.get("path")
    if not isinstance(p, str) or not p:
        problems.append(f"{role}: path must be a non-empty string")
    else:
        # File checks
        if os.path.islink(p):
            problems.append(f"{role}: symlink rejected")
        elif not os.path.isfile(p):
            problems.append(f"{role}: not a regular file ({_safe_str(p)})")
        elif os.path.getsize(p) < EMPTY_FILE_BYTES:
            problems.append(f"{role}: empty/too small")

    sha = asset.get("sha256")
    if not isinstance(sha, str) or not sha:
        problems.append(f"{role}: sha256 must be a non-empty string")
    elif not SHA256_RE.match(sha):
        problems.append(f"{role}: malformed sha256 ({_safe_str(sha)})")

    for k in ("source", "rights"):
        val = asset.get(k)
        if not isinstance(val, str) or not val.strip():
            problems.append(f"{role}: {k} must be a non-empty string")

    thumb = asset.get("thumbnail_sha")
    if thumb is not None:
        if not isinstance(thumb, str) or not SHA256_RE.match(thumb):
            problems.append(f"{role}: thumbnail_sha must match sha256 format")

    # Recompute sha if possible
    if (isinstance(p, str) and os.path.isfile(p) and
            isinstance(sha, str) and SHA256_RE.match(sha)):
        try:
            actual = _sha256_file(p)
        except Exception as e:
            problems.append(f"{role}: sha compute fail: {_safe_str(str(e))}")
        else:
            if actual != sha:
                problems.append(f"{role}: sha mismatch with file bytes")

    # Compute identity for duplicate detection
    identity = None
    if isinstance(p, str) and os.path.isfile(p):
        real = os.path.realpath(p)
        try:
            st = os.stat(p)
            identity = (real, (st.st_dev, st.st_ino))
        except OSError:
            identity = (real, None)
    return problems, identity


def _registry_available(state, sha: str, job_id: str,
                        channel: str, role: str, check_func) -> list[str]:
    """Check we may register sha for this job/channel using injected check."""
    try:
        res = check_func(state, sha, job_id=job_id, channel=channel)
    except Exception as e:
        return [f"{role}: registry check raised: {_safe_str(str(e))}"]
    if not isinstance(res, dict) or res.get("ok") is not True:
        wajah = res.get("wajah") if isinstance(res, dict) else "registry blocked"
        return [f"{role}: {_safe_str(wajah)}"]
    return []


def register_song_package(state, *, song_master_id, job_id,
                          channel="snap",
                          master_audio, long_video, teaser_video,
                          visual_assets, _registry_register=None,
                          _registry_check=None):
    """
    Register full song package.

    Each of master_audio / long_video / teaser_video / each visual_assets item
    must be dict: {path, sha256, source, rights}.

    Returns report:
        {"ok": bool, "status": "ACCEPTED"|"BLOCKED", "problems": [...],
         "registered": [entry, ...], "song_master_id": ..., "channel": ...}
    """
    if _registry_register is None:
        _registry_register = _reg_register
    if _registry_check is None:
        _registry_check = _reg_check

    problems = []
    registered = []

    # --- Top-level type and state validation ---
    if not isinstance(state, dict):
        problems.append("state must be a dict")
        return {"ok": False, "status": "BLOCKED",
                "problems": problems, "registered": [],
                "song_master_id": song_master_id, "channel": channel}

    reg = state.get("assetRegistry")
    if reg is not None and not isinstance(reg, list):
        problems.append("assetRegistry must be a list")
        return {"ok": False, "status": "BLOCKED",
                "problems": problems, "registered": [],
                "song_master_id": song_master_id, "channel": channel}

    if not isinstance(song_master_id, str) or not song_master_id.strip():
        problems.append("song_master_id must be a non-empty string")
    if not isinstance(job_id, str) or not job_id.strip():
        problems.append("job_id must be a non-empty string")
    if channel not in CHANNELS:
        problems.append(f"channel '{_safe_str(channel)}' not in {CHANNELS}")

    if not isinstance(visual_assets, list):
        problems.append("visual_assets must be a list")
    elif len(visual_assets) == 0:
        problems.append("at least one visual asset required")

    # --- Build roles list (visuals only if valid list) ---
    visuals = visual_assets if isinstance(visual_assets, list) else []
    roles = [
        ("master_audio", master_audio),
        ("long_video", long_video),
        ("teaser_video", teaser_video),
    ]
    for i, v in enumerate(visuals):
        roles.append((f"visual_{i}", v))

    # --- Validate each asset and collect identities ---
    identities = {}  # identity -> role
    sha_map = {}     # sha256 -> role
    seen_pairs = set()  # to dedupe duplicate-file problems
    for role, asset in roles:
        asset_problems, identity = _asset_problems(asset, role)
        problems.extend(asset_problems)
        if identity is not None:
            real, inode = identity
            # Check realpath and inode separately, but only report each pair once
            for key in (real, inode):
                if key is not None:
                    if key in identities:
                        other_role = identities[key]
                        pair = frozenset({other_role, role})
                        if pair not in seen_pairs:
                            problems.append(
                                f"same file used for {other_role} and {role}")
                            seen_pairs.add(pair)
                    else:
                        identities[key] = role
        # Duplicate sha detection
        if isinstance(asset, dict):
            sha = asset.get("sha256")
            if isinstance(sha, str) and SHA256_RE.match(sha):
                if sha in sha_map:
                    problems.append(
                        f"duplicate sha256 across roles: {sha_map[sha]} and {role}")
                else:
                    sha_map[sha] = role

    problems = _dedupe(problems)
    if problems:
        return {"ok": False, "status": "BLOCKED",
                "problems": problems, "registered": registered,
                "song_master_id": song_master_id, "channel": channel}

    # --- Pre-verify registry availability for each sha ---
    for role, asset in roles:
        problems.extend(_registry_available(
            state, asset["sha256"], job_id, channel, role, _registry_check))

    problems = _dedupe(problems)
    if problems:
        return {"ok": False, "status": "BLOCKED",
                "problems": problems, "registered": registered,
                "song_master_id": song_master_id, "channel": channel}

    # --- Register all assets (all-or-nothing with rollback) ---
    # Snapshot identity set of registry entries before any registration.
    reg_before = state.get("assetRegistry", [])
    before_ids = {id(entry) for entry in reg_before}

    master_sha = master_audio["sha256"]
    try:
        for role, asset in roles:
            content_type = {
                "master_audio": "song_master_audio",
                "long_video": "song_long",
                "teaser_video": "song_teaser",
            }.get(role, "song_visual")

            meta = dict(content_type=content_type,
                        source=asset.get("source", ""),
                        rights=asset.get("rights", ""),
                        media_ref=f"package:{song_master_id}:{role}",
                        audio_sha=master_sha)
            if asset.get("thumbnail_sha"):
                meta["thumbnail_sha"] = asset["thumbnail_sha"]

            res = _registry_register(state, asset["sha256"],
                                     channel=channel, job_id=job_id, **meta)
            if not isinstance(res, dict) or res.get("ok") is not True:
                raise RuntimeError(
                    (res or {}).get("wajah", "register blocked"))

            entry = res.get("entry")
            if entry is None:
                raise RuntimeError("register result missing entry")

            registered.append(entry)

    except Exception as e:
        # Rollback: remove every entry whose id() was not present before.
        reg = state.get("assetRegistry", [])
        for entry in list(reg):
            if id(entry) not in before_ids:
                reg.remove(entry)
        return {
            "ok": False, "status": "BLOCKED",
            "problems": [f"registration failed: {_safe_str(str(e))}"],
            "registered": [], "song_master_id": song_master_id,
            "channel": channel,
        }

    return {"ok": True, "status": "ACCEPTED", "problems": [],
            "registered": registered, "song_master_id": song_master_id,
            "channel": channel}
```

## Test file (pipeline/tests/test_song_asset_linkage_hardening.py)
```python
import os,socket,sys,tempfile,hashlib
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),".."))
socket.socket.connect=lambda s,*a,**k:(_ for _ in ()).throw(AssertionError("network"))
from song_asset_linkage import register_song_package
from asset_registry import register as R
d=tempfile.mkdtemp(); n=0
def ck(name,c):
 global n;n+=1;print("PASS" if c else "FAIL",name);assert c,name
def asset(name,data):
 p=os.path.join(d,name);open(p,'wb').write(data)
 return {"path":p,"sha256":"sha256-"+hashlib.sha256(data).hexdigest(),"source":"own","rights":"own"}
a=[asset(f"f{i}",bytes([i])*3000) for i in range(5)]
def call(s=None,**kw):
 s={"assetRegistry":[]} if s is None else s
 b=dict(song_master_id="m1",job_id="j1",master_audio=a[0],long_video=a[1],teaser_video=a[2],visual_assets=[a[3],a[4]]);b.update(kw)
 return s,register_song_package(s,**b)
s,r=call();ck("happy",r["ok"] and len(s["assetRegistry"])==5)
s,r=call(s);ck("idempotent",r["ok"] and len(s["assetRegistry"])==5)
s2={"assetRegistry":list(s["assetRegistry"])};s2,r=call(s2,job_id="j2");ck("dusra job blocked",not r["ok"] and len(s2["assetRegistry"])==5)
dup=asset("dup",bytes([0])*3000);s,r=call(visual_assets=[dup]);ck("dup sha any role",not r["ok"] and not s["assetRegistry"])
al=dict(a[3]);al["path"]=d+"/./f3";s,r=call(visual_assets=[al,a[3]]);ck("path alias",not r["ok"])
os.link(a[3]["path"],d+"/hard");h=dict(a[3]);h["path"]=d+"/hard";s,r=call(visual_assets=[a[3],h]);ck("hardlink",not r["ok"])
bad=dict(a[0]);bad["path"]=123;ck("path int no crash",not call(master_audio=bad)[1]["ok"])
calls=[];s,r=call(_registry_check=lambda st,sha,job_id=None,channel=None:(calls.append(sha),{"ok":False,"wajah":"x"})[1])
ck("injected check used",len(calls)==5 and not r["ok"] and not s["assetRegistry"])
s,r=call();cnt=[0]
def late(st,sha,channel=None,job_id=None,**m):
 cnt[0]+=1
 return {"ok":False,"wajah":"late"} if cnt[0]==3 else R(st,sha,channel=channel,job_id=job_id,**m)
s,r=call(s,_registry_register=late);ck("retry rollback keeps pre-existing",not r["ok"] and len(s["assetRegistry"])==5)
cnt=[0]
def boom(st,sha,channel=None,job_id=None,**m):
 cnt[0]+=1;res=R(st,sha,channel=channel,job_id=job_id,**m)
 if cnt[0]==2:raise RuntimeError("boom")
 return res
s,r=call(_registry_register=boom);ck("append-then-raise rollback",not r["ok"] and not s["assetRegistry"])
s,r=call(_registry_register=lambda *x,**k:{"ok":True});ck("missing entry",not r["ok"] and not s["assetRegistry"])
b=dict(a[0]);b["source"]=["x"];ck("meta type",not call(master_audio=b)[1]["ok"])
b=dict(a[1]);b["thumbnail_sha"]="x"*5000;s,r=call(long_video=b);ck("thumbnail garbage capped",not r["ok"] and max(len(p) for p in r["problems"])<300)
ck("state list",not register_song_package([],song_master_id="m",job_id="j",master_audio=a[0],long_video=a[1],teaser_video=a[2],visual_assets=[a[3]])["ok"])
s={"assetRegistry":"junk"};s,r=call(s);ck("registry non-list no mutation",not r["ok"] and s=={"assetRegistry":"junk"})
ck("empty visuals blocked",not call(visual_assets=[])[1]["ok"])
ck("visual str blocked",not call(visual_assets="abc")[1]["ok"])
ck("bool/list ids",not call(song_master_id=True)[1]["ok"] and not call(channel=["snap"])[1]["ok"])
print(f"ALL {n}/{n} PASS")
```
