# pipeline/song_photo_gate.py
"""Package 10: song photo gate (vertical real-photo posters).

Only routes in gen_images.PHOTO_QUALITY_ROUTES are acceptable.  Everything else
is a HOLD.  This module deliberately never calls a network.
"""
from __future__ import annotations

import hashlib
import os
from typing import Any, Dict, List, Optional, Tuple

PHOTO_QUALITY_ROUTES: frozenset[str] = frozenset()
_REAL_PHOTO_CHECK = None


def _load_routes() -> frozenset[str]:
    global PHOTO_QUALITY_ROUTES
    if PHOTO_QUALITY_ROUTES:
        return PHOTO_QUALITY_ROUTES
    try:
        from gen_images import PHOTO_QUALITY_ROUTES as _R  # type: ignore

        PHOTO_QUALITY_ROUTES = frozenset(_R)
    except Exception:  # noqa: BLE001
        try:
            from gen_images import PHOTO_QUALITY_ROUTES as _R  # type: ignore

            PHOTO_QUALITY_ROUTES = frozenset(_R)
        except Exception:  # noqa: BLE001
            PHOTO_QUALITY_ROUTES = frozenset()
    return PHOTO_QUALITY_ROUTES


def _load_real_photo_check() -> Optional[Tuple[Any, Any]]:
    global _REAL_PHOTO_CHECK
    if _REAL_PHOTO_CHECK is not None:
        return _REAL_PHOTO_CHECK
    try:
        from real_photo_rules import banned_style_in, validate_real_photo_prompt  # type: ignore

        _REAL_PHOTO_CHECK = (banned_style_in, validate_real_photo_prompt)
    except Exception:  # noqa: BLE001
        try:
            from real_photo_rules import banned_style_in, validate_real_photo_prompt  # type: ignore

            _REAL_PHOTO_CHECK = (banned_style_in, validate_real_photo_prompt)
        except Exception:  # noqa: BLE001
            _REAL_PHOTO_CHECK = (None, None)
    return _REAL_PHOTO_CHECK


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _avg_hash(path: str) -> Optional[bytes]:
    try:
        from PIL import Image  # type: ignore
    except Exception:  # noqa: BLE001
        return None
    try:
        with Image.open(path) as im:
            im = im.convert("L").resize((8, 8), Image.BILINEAR)
            return im.tobytes()
    except Exception:  # noqa: BLE001
        return None


def _hamming(a: bytes, b: bytes) -> int:
    if len(a) != len(b):
        return 99
    return sum(bin(x ^ y).count("1") for x, y in zip(a, b))


def _bad(reason: str) -> Dict[str, Any]:
    return {
        "status": "HOLD",
        "problems": [reason],
        "warnings": [],
        "occurrences": [],
    }


def validate_song_photos(manifest: List[Dict[str, Any]], lines: List[str]) -> Dict[str, Any]:
    allowed_routes = _load_routes()
    if not isinstance(manifest, list):
        return _bad("manifest must be a list")
    if not isinstance(lines, list) or not all(isinstance(l, str) for l in lines):
        return _bad("lines must be a list of strings")
    n = len(lines)
    if len(manifest) != n:
        return _bad("manifest size does not match number of lines")
    try:
        ids = [int(m.get("line_id")) for m in manifest]
    except Exception:  # noqa: BLE001
        return _bad("line_id must be an integer")
    if len(set(ids)) != n or set(ids) != set(range(n)):
        return _bad("line_ids must uniquely cover 0..n-1")

    problems: List[str] = []
    warnings: List[str] = []
    occurrences = []
    hashes_seen = {}
    hashes = []
    quota_requested = False

    banned, validator = _load_real_photo_check()

    for entry, line in zip(manifest, lines):
        occ = {"line_id": int(entry.get("line_id")), "ok": True, "problems": []}
        route = entry.get("route")
        if not isinstance(route, str):
            occ["problems"].append("route missing")
        elif route not in allowed_routes:
            occ["problems"].append(f"route not allowed: {route}")

        if entry.get("status") == "quota":
            quota_requested = True
            occ["problems"].append("quota")

        prompt = entry.get("prompt", "")
        if not isinstance(prompt, str) or not prompt.strip():
            occ["problems"].append("prompt missing")
        elif banned is None or validator is None:
            occ["problems"].append("real-photo prompt validator unavailable")
        else:
            try:
                if not validator(prompt):
                    occ["problems"].append("prompt failed real-photo validation")
                if banned(prompt):
                    occ["problems"].append("banned style in prompt")
            except Exception:  # noqa: BLE001
                occ["problems"].append("real-photo prompt validator error")

        path = entry.get("path")
        if not isinstance(path, str) or not os.path.exists(path):
            occ["problems"].append("file missing")
        else:
            if os.path.islink(path):
                occ["problems"].append("symlink not allowed")
            try:
                from PIL import Image  # type: ignore
            except Exception:  # noqa: BLE001
                occ["problems"].append("PIL unavailable")
                Image = None  # type: ignore[assignment]
            if Image is not None:
                try:
                    with Image.open(path) as im:
                        width, height = im.size
                        im.load()
                    if width < 512 or height < 512:
                        occ["problems"].append("dimensions below 512x512")
                    if width > height:
                        occ["problems"].append("not portrait/square (song visuals vertical)")
                    occ["width"] = width
                    occ["height"] = height
                except Exception:  # noqa: BLE001
                    occ["problems"].append("image decode failed")
            try:
                sha = _sha256_file(path)
            except Exception:  # noqa: BLE001
                occ["problems"].append("cannot hash file")
                sha = None
            occ["sha256"] = sha
            if sha:
                hashes.append(sha)
                if sha in hashes_seen:
                    occ["problems"].append("duplicate photo sha256")
                hashes_seen[sha] = True
            supplied = entry.get("sha256")
            if supplied is not None:
                if not isinstance(supplied, str):
                    occ["problems"].append("sha256 must be string")
                elif sha != supplied.lower():
                    occ["problems"].append("sha256 mismatch")
            near_hashes = [h for h in hashes if h != sha]
            h1 = _avg_hash(path)
            if h1 is not None:
                for h0 in near_hashes:
                    # approximate: get other path hash from previous entries
                    pass
        occ["ok"] = not occ["problems"]
        if occ["problems"]:
            problems.extend(occ["problems"])
        occurrences.append(occ)

    # near-duplicate check among all occurrences (same file or average hash)
    for i in range(len(occurrences)):
        for j in range(i):
            if occurrences[i].get("sha256") and occurrences[i]["sha256"] == occurrences[j].get("sha256"):
                continue
            p_i = manifest[i].get("path")
            p_j = manifest[j].get("path")
            if isinstance(p_i, str) and isinstance(p_j, str):
                ha = _avg_hash(p_i)
                hb = _avg_hash(p_j)
                if ha is not None and hb is not None and _hamming(ha, hb) <= 4:
                    occurrences[i]["problems"].append("near-duplicate photo")
                    occurrences[i]["ok"] = False
                    problems.append("near-duplicate photo")

    if quota_requested:
        status = "WAITING_FOR_FREE_QUOTA"
    elif problems:
        status = "HOLD"
    else:
        status = "PASS"
    return {
        "status": status,
        "problems": sorted(set(problems)),
        "warnings": warnings,
        "occurrences": occurrences,
    }

