# pipeline/song_derivative_verify.py
"""Package 11: verify derivative song videos before owner review.

This is explicitly NOT publishing permission.  All checks are offline.
"""
from __future__ import annotations

import hashlib
import os
from typing import Any, Dict, List, Optional

_LONG_W = 1920
_LONG_H = 1080
_TEASER_W = 1080
_TEASER_H = 1920
_TEASER_MAX_SEC = 30.5
_DURATION_TOLERANCE_SEC = 1.5


def _bad(reason: str) -> Dict[str, Any]:
    return {
        "status": "HOLD",
        "problems": [reason],
        "warnings": [],
        "long": None,
        "teaser": None,
        "audio_sha256": None,
        "song_master_id": None,
        "publishing_permission": False,
    }


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_probe() -> Optional[Any]:
    try:
        from media_probe import probe_media  # type: ignore

        return probe_media
    except Exception:  # noqa: BLE001
        try:
            from media_probe import probe_media  # type: ignore

            return probe_media
        except Exception:  # noqa: BLE001
            return None


def verify_song_derivatives(
    render_result: Dict[str, Any],
    *,
    audio_path: str,
    song_master_id: str,
    alignment: Optional[Dict[str, Any]] = None,
    photo_report: Optional[Dict[str, Any]] = None,
    vocal_report: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    if not isinstance(render_result, dict):
        return _bad("render_result must be a dict")
    if not isinstance(audio_path, str) or not os.path.isfile(audio_path):
        return _bad("audio_path is not a file")
    if not isinstance(song_master_id, str):
        return _bad("song_master_id must be a string")
    probe = _load_probe()
    if probe is None:
        return _bad("media_probe unavailable")

    problems: List[str] = []
    warnings: List[str] = []
    outputs = render_result.get("outputs")
    if not isinstance(outputs, dict) or "long" not in outputs or "teaser" not in outputs:
        return _bad("render_result outputs missing")

    status = render_result.get("status")
    if status != "preview-ready":
        problems.append("render status not preview-ready")

    audio_sha = "sha256-" + _sha256_file(audio_path).removeprefix("sha256-")
    expected_audio = render_result.get("audio_sha256")
    if not isinstance(expected_audio, str) or \
            "sha256-" + expected_audio.lower().removeprefix("sha256-") != audio_sha:
        problems.append("audio_sha256 mismatch")

    if not isinstance(song_master_id, str) or not song_master_id:
        problems.append("song_master_id missing")

    long_out = outputs["long"]
    teaser_out = outputs["teaser"]
    enriched_long = None
    enriched_teaser = None
    long_sha = None
    teaser_sha = None
    for entry, key, want_w, want_h in (
        (long_out, "long", _LONG_W, _LONG_H),
        (teaser_out, "teaser", _TEASER_W, _TEASER_H),
    ):
        if not isinstance(entry, dict) or not isinstance(entry.get("file"), str):
            problems.append(f"{key} output missing file")
            continue
        path = entry["file"]
        if not os.path.isfile(path):
            problems.append(f"{key} output file missing")
            continue
        sha = "sha256-" + _sha256_file(path).removeprefix("sha256-")
        if key == "long":
            long_sha = sha
        else:
            teaser_sha = sha
        p = probe(path, width=want_w, height=want_h,
                  min_duration=1, max_duration=900)
        if not isinstance(p, dict) or not p.get("ok"):
            detail = ""
            if isinstance(p, dict) and isinstance(p.get("problems"), list):
                detail = ": " + "; ".join(str(x) for x in p["problems"])
            problems.append(f"{key} re-probe failed{detail}")
            continue
        if "sha256-" + str(entry.get("sha256") or "").lower().removeprefix("sha256-") != sha:
            problems.append(f"{key} sha256 mismatch")
        if p.get("width") != want_w or p.get("height") != want_h:
            problems.append(f"{key} wrong dimensions")
        if p.get("audio_streams", 0) < 1:
            problems.append(f"{key} missing audio stream")
        peak = p.get("max_volume_db")
        if peak is None or peak < -40.0:
            problems.append(f"{key} loudness too low")
        if p.get("duration") is None:
            problems.append(f"{key} duration unknown")
        enriched = dict(entry)
        enriched.update({"probe": p, "sha256": sha})
        if key == "long":
            enriched_long = enriched
            dur = p.get("duration")
            if dur is not None:
                ref_dur = render_result.get("audio_duration_sec")
                if isinstance(ref_dur, (int, float)) and abs(dur - ref_dur) > _DURATION_TOLERANCE_SEC:
                    problems.append("long duration differs from audio duration")
        else:
            enriched_teaser = enriched
            dur = p.get("duration")
            if dur is not None and dur > _TEASER_MAX_SEC:
                problems.append("teaser exceeds 30.5s")

    if long_sha and teaser_sha and long_sha == teaser_sha:
        problems.append("long and teaser share sha256")

    if vocal_report is None:
        warnings.append("vocal_report missing")
        problems.append("vocal evidence missing")
    elif vocal_report.get("status") != "VOCAL_OK":
        problems.append("vocal report not VOCAL_OK")
    if photo_report is None:
        warnings.append("photo_report missing")
        problems.append("photo evidence missing")
    elif photo_report.get("status") != "PASS":
        problems.append("photo report not PASS")
    if alignment is None:
        warnings.append("alignment missing")
        problems.append("alignment evidence missing")
    elif alignment.get("status") != "ALIGNED":
        problems.append("alignment not ALIGNED")

    if problems:
        final_status = "BLOCKED" if (vocal_report and vocal_report.get("status") not in (None, "VOCAL_OK")) else "HOLD"
    else:
        final_status = "READY_FOR_OWNER_REVIEW"
    return {
        "status": final_status,
        "problems": sorted(set(problems)),
        "warnings": warnings,
        "long": enriched_long,
        "teaser": enriched_teaser,
        "audio_sha256": audio_sha,
        "song_master_id": song_master_id,
        "publishing_permission": False,
    }

