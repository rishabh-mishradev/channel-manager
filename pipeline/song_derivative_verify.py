"""Package 11: verify derivative song videos before owner review.

This is explicitly NOT publishing permission.  All checks are offline.
"""
from __future__ import annotations

import hashlib
import math
import os
from typing import Any, Dict, List, Optional

def _vocal_accepted(report):
    try:
        from song_permanent import vocal_report_accepted
        return vocal_report_accepted(report)
    except Exception:
        return isinstance(report, dict) and report.get("status") == "VOCAL_OK"

_LONG_W = 1920
_LONG_H = 1080
_TEASER_W = 1080
_TEASER_H = 1920
_TEASER_MAX_SEC = 30.5
_DURATION_TOLERANCE_SEC = 1.5
_MAX_PEAK_DB = 0.0
_MIN_PEAK_DB = -40.0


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
        return None


def _is_valid_sha(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    s = value.strip()
    if s.lower().startswith("sha256-"):
        s = s[7:]
    return len(s) == 64 and all(c in "0123456789abcdefABCDEF" for c in s)


def _is_finite_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _is_positive_number(value: Any) -> bool:
    return _is_finite_number(value) and value > 0


def _is_int_not_bool(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def verify_song_derivatives(
    render_result: Dict[str, Any],
    *,
    audio_path: str,
    song_master_id: str,
    alignment: Optional[Dict[str, Any]] = None,
    photo_report: Optional[Dict[str, Any]] = None,
    vocal_report: Optional[Dict[str, Any]] = None,
    mp3: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    if not isinstance(render_result, dict):
        return _bad("render_result must be a dict")
    if not isinstance(audio_path, str) or not os.path.isfile(audio_path):
        return _bad("audio_path is not a file")
    if os.path.getsize(audio_path) == 0:
        return _bad("audio_path is empty")
    if not isinstance(song_master_id, str) or not song_master_id.strip():
        return _bad("song_master_id must be a non-empty string")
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

    audio_sha = "sha256-" + _sha256_file(audio_path)
    expected_audio = render_result.get("audio_sha256")
    if not _is_valid_sha(expected_audio) or "sha256-" + expected_audio.strip().lower().removeprefix("sha256-") != audio_sha:
        problems.append("audio_sha256 mismatch")

    # Validate audio_duration_sec if present
    ref_dur = render_result.get("audio_duration_sec")
    if ref_dur is not None:
        if not _is_positive_number(ref_dur):
            problems.append("audio_duration_sec invalid")
            ref_dur = None
    else:
        # missing reference duration is a problem
        problems.append("audio_duration_sec missing")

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
        if not isinstance(entry, dict) or not isinstance(entry.get("file"), str) or not entry["file"].strip():
            problems.append(f"{key} output missing file")
            continue
        path = entry["file"]
        if not os.path.isfile(path):
            problems.append(f"{key} output file missing")
            continue
        if os.path.getsize(path) == 0:
            problems.append(f"{key} output file empty")
            continue

        sha = "sha256-" + _sha256_file(path)
        if key == "long":
            long_sha = sha
        else:
            teaser_sha = sha

        # Validate entry sha field if present
        entry_sha = entry.get("sha256")
        if entry_sha is not None:
            if not _is_valid_sha(entry_sha) or "sha256-" + entry_sha.strip().lower().removeprefix("sha256-") != sha:
                problems.append(f"{key} sha256 mismatch")

        try:
            p = probe(path, width=want_w, height=want_h,
                      min_duration=1, max_duration=300.5)
        except Exception as exc:  # noqa: BLE001
            problems.append(f"{key} re-probe raised: {exc}")
            continue

        if not isinstance(p, dict):
            problems.append(f"{key} re-probe returned non-dict")
            continue
        if p.get("ok") is not True:
            detail = ""
            if isinstance(p.get("problems"), list):
                detail = ": " + "; ".join(str(x) for x in p["problems"])
            problems.append(f"{key} re-probe failed{detail}")
            continue

        # Validate probe fields
        if not isinstance(p.get("width"), int) or isinstance(p.get("width"), bool) or p.get("width") != want_w:
            problems.append(f"{key} wrong dimensions")
        if not isinstance(p.get("height"), int) or isinstance(p.get("height"), bool) or p.get("height") != want_h:
            problems.append(f"{key} wrong dimensions")

        audio_streams = p.get("audio_streams")
        if not _is_int_not_bool(audio_streams) or audio_streams < 1:
            problems.append(f"{key} missing audio stream")

        peak = p.get("max_volume_db")
        if not _is_finite_number(peak) or peak < _MIN_PEAK_DB or peak > _MAX_PEAK_DB:
            problems.append(f"{key} loudness out of range")

        duration = p.get("duration")
        if not _is_positive_number(duration):
            problems.append(f"{key} duration invalid")
        else:
            if key == "long":
                if ref_dur is not None and abs(duration - ref_dur) > _DURATION_TOLERANCE_SEC:
                    problems.append("long duration differs from audio duration")
            else:
                if duration > _TEASER_MAX_SEC:
                    problems.append("teaser exceeds 30.5s")

        # If we reached here, probe ok and all checks passed for this entry
        enriched = dict(entry)
        enriched.update({"probe": p, "sha256": sha})
        if key == "long":
            enriched_long = enriched
        else:
            enriched_teaser = enriched

    if long_sha and teaser_sha and long_sha == teaser_sha:
        problems.append("long and teaser share sha256")
    if audio_sha and (audio_sha == long_sha or audio_sha == teaser_sha):
        problems.append("audio file shares sha256 with a video")

    # C13: vocal/alignment report isi audio ke sha se bandha ho —
    # doosre gaane ki report yahan pass nahi hogi.
    for _rep, _name in ((vocal_report, "vocal"), (alignment, "alignment")):
        if isinstance(_rep, dict):
            _rsha = _rep.get("audio_sha256")
            if not _is_valid_sha(_rsha):
                problems.append(
                    f"{_name} report audio_sha256 se bandha nahi")
            elif ("sha256-" + _rsha.strip().lower()
                    .removeprefix("sha256-")) != audio_sha:
                problems.append(
                    f"{_name} report sha-milan fail — report "
                    "doosre audio ki hai")
    # C28: MP3 master se bandha — source sha + apna sha dono milen.
    if mp3 is not None:
        if not isinstance(mp3, dict) or not isinstance(
                mp3.get("file"), str) or not os.path.isfile(
                mp3.get("file") or ""):
            problems.append("mp3 file missing")
        else:
            _msha = "sha256-" + _sha256_file(mp3["file"])
            _declared = mp3.get("sha256")
            if not _is_valid_sha(_declared) or (
                    "sha256-" + _declared.strip().lower()
                    .removeprefix("sha256-")) != _msha:
                problems.append("mp3 sha256 mismatch")
            _src = mp3.get("source_audio_sha256")
            if not _is_valid_sha(_src) or (
                    "sha256-" + _src.strip().lower()
                    .removeprefix("sha256-")) != audio_sha:
                problems.append(
                    "mp3 source sha-milan fail — mp3 doosre "
                    "gaane ka hai")

    # Evidence reports
    if vocal_report is None:
        warnings.append("vocal_report missing")
        problems.append("vocal evidence missing")
    elif not isinstance(vocal_report, dict):
        problems.append("vocal report malformed")
    elif not _vocal_accepted(vocal_report):
        problems.append("vocal report not VOCAL_OK/deterministic-proof")

    if photo_report is None:
        warnings.append("photo_report missing")
        problems.append("photo evidence missing")
    elif not isinstance(photo_report, dict):
        problems.append("photo report malformed")
    elif photo_report.get("status") != "PASS":
        problems.append("photo report not PASS")

    if alignment is None:
        warnings.append("alignment missing")
        problems.append("alignment evidence missing")
    elif not isinstance(alignment, dict):
        problems.append("alignment malformed")
    elif alignment.get("status") != "ALIGNED":
        problems.append("alignment not ALIGNED")

    # Final status
    if problems:
        if vocal_report is not None and not _vocal_accepted(vocal_report):
            final_status = "BLOCKED"
        else:
            final_status = "HOLD"
    else:
        final_status = "READY_FOR_OWNER_REVIEW"

    return {
        "status": final_status,
        "problems": sorted(set(problems)),
        "warnings": warnings,
        "long": enriched_long,
        "teaser": enriched_teaser,
        "audio_sha256": audio_sha,
        "song_master_id": song_master_id.strip(),
        "publishing_permission": False,
    }
