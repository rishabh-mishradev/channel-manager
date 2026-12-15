#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
DRAFT module — Song Factory Phase 5, Pkg 13
pipeline/song_asset_linkage.py

- Validates first, then registers (all-or-nothing).
- Returns report with status ACCEPTED / BLOCKED.
- Registration uses pipeline.asset_registry (injected for testability).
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


def _asset_errors(asset: dict, role: str, keyword: str = "asset") -> list[str]:
    problems = []
    if not isinstance(asset, dict):
        return [f"{role}: {keyword} not an object"]
    p = asset.get("path")
    if not p:
        problems.append(f"{role}: {keyword} missing path")
    elif os.path.islink(p):
        problems.append(f"{role}: {keyword} symlink rejected")
    elif not os.path.isfile(p):
        problems.append(f"{role}: {keyword} not a regular file ({p})")
    elif os.path.getsize(p) < EMPTY_FILE_BYTES:
        problems.append(f"{role}: {keyword} empty/too small")

    sha = asset.get("sha256")
    if not sha:
        problems.append(f"{role}: {keyword} missing sha256")
    elif not SHA256_RE.match(sha):
        problems.append(f"{role}: {keyword} malformed sha256 ({sha})")

    if p and os.path.isfile(p) and sha and SHA256_RE.match(sha):
        try:
            asal = _sha256_file(p)
        except Exception as e:
            problems.append(f"{role}: sha compute fail: {e}")
        else:
            if asal != sha:
                problems.append(f"{role}: diya sha file bytes se nahi milta")
    for k in ("source", "rights"):
        if not asset.get(k):
            problems.append(f"{role}: {keyword} missing '{k}'")
    return problems


def _registry_available(state, sha: str, job_id: str,
                        channel: str, role: str) -> list[str]:
    """Check we may register sha for this job/channel.
    NOT VERIFIED: actual asset_registry.check() return semantics may differ.
    """
    try:
        res = _reg_check(state, sha, job_id=job_id, channel=channel)
    except Exception as e:  # conservative fail-closed
        return [f"{role}: registry check raised: {e}"]
    if not isinstance(res, dict) or res.get("ok") is not True:
        wajah = res.get("wajah") if isinstance(res, dict) else "registry blocked"
        return [f"{role}: {wajah}"]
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

    if song_master_id is None or not str(song_master_id).strip():
        problems.append("song_master_id required")
    if job_id is None or not str(job_id).strip():
        problems.append("job_id required")
    if channel not in CHANNELS:
        problems.append(f"channel '{channel}' not in {CHANNELS}")

    # 1) Validate all five roles
    visuals = visual_assets or []
    roles = [
        ("master_audio", master_audio),
        ("long_video", long_video),
        ("teaser_video", teaser_video),
    ]
    for i, v in enumerate(visuals):
        roles.append((f"visual_{i}", v))

    for role, asset in roles:
        problems.extend(_asset_errors(asset, role))

    # 2) same-sha long==teaser reject
    if isinstance(long_video, dict) and isinstance(teaser_video, dict):
        lhs, rhs = long_video.get("sha256"), teaser_video.get("sha256")
        if lhs and rhs and lhs == rhs:
            problems.append("long_video and teaser_video share same sha256")

    # 3) duplicate path across roles simple check
    seen_paths = {}
    for role, asset in roles:
        p = asset.get("path") if isinstance(asset, dict) else None
        if p:
            if p in seen_paths:
                problems.append(f"same path used for {seen_paths[p]} and {role}")
            seen_paths[p] = role

    if problems:
        return {"ok": False, "status": "BLOCKED",
                "problems": problems, "registered": registered,
                "song_master_id": song_master_id, "channel": channel}

    # 4) Pre-verify registry availability for each sha (no partial registrations)
    for role, asset in roles:
        problems.extend(_registry_available(
            state, asset["sha256"], job_id, channel, role))

    if problems:
        return {"ok": False, "status": "BLOCKED",
                "problems": problems, "registered": registered,
                "song_master_id": song_master_id, "channel": channel}

    # 5) Register — all validated; if a late exception occurs, rollback.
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
            registered.append(res["entry"])
    except Exception as e:
        # rollback appended entries to keep all-or-nothing semantics.
        reg = state.get("assetRegistry", [])
        for ent in registered:
            if ent in reg:
                reg.remove(ent)
        return {
            "ok": False, "status": "BLOCKED",
            "problems": [f"registration failed: {e}"],
            "registered": [], "song_master_id": song_master_id,
            "channel": channel,
        }

    return {"ok": True, "status": "ACCEPTED", "problems": [],
            "registered": registered, "song_master_id": song_master_id,
            "channel": channel}
