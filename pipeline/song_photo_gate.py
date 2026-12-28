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

MAX_MANIFEST_LINES = 200
MAX_PROMPT_LENGTH = 4000
MIN_DIMENSION = 512
MAX_ASPECT_RATIO = 2.5
MAX_PIXELS = 40_000_000
MAX_DIMENSION = 20_000
# Run #89 jad: ek kasauti matlab ek hash bhi. Pehle yahan
# aHash par dHash wala threshold 10 lag raha tha — alag scene
# ki portrait photo (bright upar, dark neeche) aHash mein
# near-duplicate ban jati thi, jabki intra-reel dHash use
# pass kar chuka tha. Ab wahi dHash jo baaki system use
# karta hai; threshold 10 barkarar, kasauti dheeli nahi.
try:
    from media_novelty import IMAGE_DUP_DIST as \
        NEAR_DUPLICATE_HAMMING_THRESHOLD  # B21 ek kasauti
except Exception:  # package import
    from pipeline.media_novelty import IMAGE_DUP_DIST as \
        NEAR_DUPLICATE_HAMMING_THRESHOLD
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
OK_STATUSES = {"ready", "ok", "done"}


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


def prompt_sha256(prompt: Any) -> str:
    """Canonical prompt ka SHA-256 — wahi roop jo generate() sidecar
    mein likhta hai (Run #81 jad: sanitize + subject-lock).

    Song photo gate yahi hash maangta hai; alag roop se hash kabhi
    match nahi karega (regen suffix ka trailing '.' sanitize strip
    kar deta hai). canonical_prompt real-photo validate karta hai —
    ghair-real prompt par sanitize fallback, taaki gate ka existing
    real-photo problem hi asal wajah rahe.
    """
    text = prompt if isinstance(prompt, str) else ""
    canonical = None
    try:
        from gen_images import canonical_prompt  # type: ignore
        canonical = canonical_prompt(text)
    except Exception:  # noqa: BLE001
        try:
            from real_photo_rules import sanitize_banned_style  # type: ignore
            canonical = sanitize_banned_style(text)
        except Exception:  # noqa: BLE001
            canonical = text
    return hashlib.sha256(str(canonical).encode("utf-8")).hexdigest()


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _dhash_file(path: str) -> Optional[int]:
    """media_novelty wala hi 64-bit dHash (int), solid par None.

    Solid photo perceptual dup se bahar hai (media_novelty /
    intra-reel wahi niyam) — use real-photo/visual gate rokega,
    near-duplicate ka jhootha ilzaam nahi lagega (run #89:
    solid laal vs neela aHash distance 0 aata tha)."""
    try:
        from PIL import Image  # type: ignore
        try:
            import media_novelty as _mn  # type: ignore
        except Exception:  # noqa: BLE001
            from pipeline import media_novelty as _mn  # type: ignore
    except Exception:  # noqa: BLE001
        return None
    try:
        with Image.open(path) as im:
            if _mn._is_solid(im):
                return None
            return int(_mn._dhash(im), 16)
    except Exception:  # noqa: BLE001
        return None


def _hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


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
    if len(manifest) > MAX_MANIFEST_LINES or len(lines) > MAX_MANIFEST_LINES:
        return _bad("too many entries")
    if len(manifest) == 0 or len(lines) == 0:
        return _bad("no photos provided")
    if any(not line.strip() for line in lines):
        return _bad("blank line found")
    if len(manifest) != len(lines):
        return _bad("manifest size does not match number of lines")

    # Validate line_ids strictly
    try:
        ids = []
        for m in manifest:
            lid = m.get("line_id")
            if not isinstance(lid, int) or isinstance(lid, bool):
                raise ValueError
            ids.append(lid)
    except Exception:  # noqa: BLE001
        return _bad("line_id must be an integer")
    if len(set(ids)) != len(ids) or set(ids) != set(range(len(ids))):
        return _bad("line_ids must uniquely cover 0..n-1")

    problems: List[str] = []
    warnings: List[str] = []
    occurrences = []
    hashes_seen = {}
    hashes = []
    quota_requested = False

    banned, validator = _load_real_photo_check()

    for entry in manifest:
        lid = entry["line_id"]
        line = lines[lid]
        occ = {"line_id": lid, "ok": True, "problems": []}

        # route
        route = entry.get("route")
        if not isinstance(route, str):
            occ["problems"].append("route missing")
        elif route not in allowed_routes:
            occ["problems"].append(f"route not allowed: {route}")

        # status
        status_val = entry.get("status")
        if status_val is not None:
            if status_val == "quota":
                quota_requested = True
                occ["problems"].append("quota")
            elif status_val not in OK_STATUSES:
                occ["problems"].append(f"invalid status: {status_val}")

        # prompt
        prompt = entry.get("prompt", "")
        if not isinstance(prompt, str) or not prompt.strip():
            occ["problems"].append("prompt missing")
        elif len(prompt) > MAX_PROMPT_LENGTH:
            occ["problems"].append("prompt too long")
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

        # prompt SHA proof (Run #81: canonical prompt hash lazmi —
        # sidecar/generate jis roop ka hash banate hain, wahi).
        if isinstance(prompt, str) and prompt.strip():
            _psha = entry.get("prompt_sha256")
            if (not isinstance(_psha, str)
                    or len(_psha) != 64
                    or any(c not in "0123456789abcdefABCDEF"
                           for c in _psha)):
                occ["problems"].append("prompt SHA-256 proof missing")
            elif _psha.lower() != prompt_sha256(prompt):
                occ["problems"].append("prompt SHA-256 mismatch")

        # path handling
        path = entry.get("path")
        width = height = None
        if not isinstance(path, str) or not os.path.exists(path):
            occ["problems"].append("file missing")
        else:
            if os.path.islink(path):
                occ["problems"].append("symlink not allowed")
            elif os.path.isdir(path):
                occ["problems"].append("path is a directory")
            else:
                try:
                    if os.path.getsize(path) == 0:
                        occ["problems"].append("file is empty")
                except OSError:
                    occ["problems"].append("cannot stat file")

                try:
                    from PIL import Image  # type: ignore
                except Exception:  # noqa: BLE001
                    occ["problems"].append("PIL unavailable")
                    Image = None

                if Image is not None:
                    try:
                        with Image.open(path) as im:
                            width, height = im.size
                            fmt = im.format
                            if fmt not in ALLOWED_IMAGE_FORMATS:
                                occ["problems"].append(f"unsupported image format: {fmt}")
                            n_frames = getattr(im, "n_frames", 1)
                            if n_frames > 1:
                                occ["problems"].append("animated image not allowed")
                            if width * height > MAX_PIXELS:
                                occ["problems"].append("image exceeds pixel limit")
                            if width > MAX_DIMENSION or height > MAX_DIMENSION:
                                occ["problems"].append("image dimension exceeds limit")
                            if width < MIN_DIMENSION or height < MIN_DIMENSION:
                                occ["problems"].append("dimensions below 512x512")
                            if width > height:
                                occ["problems"].append("not portrait/square (song visuals vertical)")
                            if height / width > MAX_ASPECT_RATIO:
                                occ["problems"].append("aspect ratio too tall")
                            occ["width"] = width
                            occ["height"] = height
                            if width * height <= MAX_PIXELS and width <= MAX_DIMENSION and height <= MAX_DIMENSION:
                                im.load()
                    except Exception:  # noqa: BLE001
                        occ["problems"].append("image decode failed")

                # Hash file (skip symlinks/directories)
                if not os.path.islink(path) and not os.path.isdir(path):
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

                    # Compute average hash only if image dimensions are sane
                    if (
                        width is not None
                        and height is not None
                        and width * height <= MAX_PIXELS
                        and width <= MAX_DIMENSION
                        and height <= MAX_DIMENSION
                    ):
                        h_avg = _dhash_file(path)
                        if h_avg is not None:
                            occ["avg_hash"] = h_avg

        occ["ok"] = not occ["problems"]
        occurrences.append(occ)

    # Near-duplicate detection using average hashes
    for i in range(len(occurrences)):
        for j in range(i):
            if occurrences[i].get("sha256") and occurrences[i]["sha256"] == occurrences[j].get("sha256"):
                continue
            ha = occurrences[i].get("avg_hash")
            hb = occurrences[j].get("avg_hash")
            if ha is not None and hb is not None:
                _dist = _hamming(ha, hb)
                if _dist <= NEAR_DUPLICATE_HAMMING_THRESHOLD:
                    # Pair + distance saboot mein — regen kis line
                    # ka ho, ye bina andaza lagta tha (run #89).
                    for _a, _b in ((i, j), (j, i)):
                        occurrences[_a]["problems"].append(
                            "near-duplicate photo")
                        occurrences[_a].setdefault(
                            "near_dup", []).append({
                                "line_id": occurrences[_a]["line_id"],
                                "other_line_id":
                                    occurrences[_b]["line_id"],
                                "distance": _dist,
                                "hash": "dhash"})

    # Finalize problems and ok flags
    all_problems = set()
    for occ in occurrences:
        occ["ok"] = not occ["problems"]
        all_problems.update(occ["problems"])

    # Sort by line_id
    occurrences.sort(key=lambda o: o["line_id"])

    if quota_requested:
        status = "WAITING_FOR_FREE_QUOTA"
    elif all_problems:
        status = "HOLD"
    else:
        status = "PASS"

    return {
        "status": status,
        "problems": sorted(all_problems),
        "warnings": warnings,
        "occurrences": occurrences,
    }
