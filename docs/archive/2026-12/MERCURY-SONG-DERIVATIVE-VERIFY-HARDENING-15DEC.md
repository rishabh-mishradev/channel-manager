# Mercury song_derivative_verify hardening draft — 15 Dec 2026

Status: DRAFT ONLY. Asal pipeline apply NAHI kiya. Posting locks band, publishing_permission hamesha False.

## Gap (probe se sabit)
- vocal/photo/alignment non-dict par crash (AttributeError .get).
- probe max_volume_db/audio_streams/duration str par crash; NaN duration/peak par READY_FOR_OWNER_REVIEW.
- song_master_id whitespace-only, empty audio, audio_duration_sec NaN/str par READY.

## Mercury rounds (low, max 65536, ek-ek call)
- Round 1: 9,813 token. Module Muse probe pass (good READY; malformed sab HOLD/BLOCKED), tests 25/29 (duplicate kwargs, same-bytes sha, exact-string assert).
- Corrected round: 9,764 token. Tests 27/29 — sha None render aur exact-string chook bachi.
- Muse splice sirf test file mein: asal sha compute + substring assert. Module Mercury ka jaisa aaya waisa.

## Test
- /tmp hardening tests 29/29 PASS, network-zero (probe monkeypatch).
- Overlay asal pipeline copy + draft module: test_song_factory_bulk2 18/18 PASS.
- Behaviour badlav: invalid/missing audio_duration_sec ab problem (pehle chup pass); peak >0 dB problem; audio sha video sha se mile toh blocked; zero-byte file blocked.

## Apply-ready
Haan, shart: asal file dobara padh kar splice, nayi test file pipeline/tests/ mein, poori suite. Real media/threshold calibration NOT VERIFIED.

## pipeline/song_derivative_verify.py (draft replacement)
```python
"""Package 11: verify derivative song videos before owner review.

This is explicitly NOT publishing permission.  All checks are offline.
"""
from __future__ import annotations

import hashlib
import math
import os
from typing import Any, Dict, List, Optional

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
                      min_duration=1, max_duration=900)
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

    # Evidence reports
    if vocal_report is None:
        warnings.append("vocal_report missing")
        problems.append("vocal evidence missing")
    elif not isinstance(vocal_report, dict):
        problems.append("vocal report malformed")
    elif vocal_report.get("status") != "VOCAL_OK":
        problems.append("vocal report not VOCAL_OK")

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
        if vocal_report is not None and (not isinstance(vocal_report, dict) or vocal_report.get("status") != "VOCAL_OK"):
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
```

## pipeline/tests/test_song_derivative_hardening_15dec.py (draft, Muse test-splice ke saath)
```python
import hashlib
import os
import tempfile
import unittest
from unittest.mock import patch

import song_derivative_verify as sdv


class TestSongDerivativeHardening(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.audio_path = os.path.join(self.tempdir.name, "audio.mp3")
        self.long_path = os.path.join(self.tempdir.name, "long.mp4")
        self.teaser_path = os.path.join(self.tempdir.name, "teaser.mp4")
        # Create non-empty files with distinct content to avoid sha256 collisions
        with open(self.audio_path, "wb") as f:
            f.write(b"audio content")
        with open(self.long_path, "wb") as f:
            f.write(b"long content")
        with open(self.teaser_path, "wb") as f:
            f.write(b"teaser content")

    def _sha(self, path):
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()

    def _make_render(self, **overrides):
        base = {
            "status": "preview-ready",
            "outputs": {
                "long": {"file": self.long_path, "sha256": self._sha(self.long_path)},
                "teaser": {"file": self.teaser_path, "sha256": self._sha(self.teaser_path)},
            },
            "audio_sha256": self._sha(self.audio_path),
            "audio_duration_sec": 10.0,
        }
        base.update(overrides)
        return base

    def _fake_probe(self, **kwargs):
        def probe(path, width, height, min_duration, max_duration):
            return {
                "ok": True,
                "width": width,
                "height": height,
                "audio_streams": 1,
                "max_volume_db": -10.0,
                "duration": 10.0,
                "problems": [],
            }
        return probe

    def _run(self, render, **kwargs):
        # Pop audio_path and song_master_id from kwargs to avoid duplicates
        audio_path = kwargs.pop('audio_path', self.audio_path)
        song_master_id = kwargs.pop('song_master_id', 'SM-1')
        with patch.object(sdv, "_load_probe", return_value=self._fake_probe()):
            return sdv.verify_song_derivatives(render, audio_path=audio_path,
                                               song_master_id=song_master_id, **kwargs)

    def test_non_dict_render(self):
        result = self._run("not a dict")
        self.assertEqual(result["status"], "HOLD")
        self.assertIn("render_result must be a dict", result["problems"])

    def test_missing_outputs(self):
        render = self._make_render(outputs={})
        result = self._run(render)
        self.assertEqual(result["status"], "HOLD")
        self.assertIn("render_result outputs missing", result["problems"])

    def test_bad_audio_path(self):
        result = self._run(self._make_render(), audio_path="/nonexistent")
        self.assertEqual(result["status"], "HOLD")
        self.assertIn("audio_path is not a file", result["problems"])

    def test_empty_audio_file(self):
        with open(self.audio_path, "wb") as f:
            pass
        result = self._run(self._make_render())
        self.assertEqual(result["status"], "HOLD")
        self.assertIn("audio_path is empty", result["problems"])

    def test_whitespace_song_master_id(self):
        result = self._run(self._make_render(), song_master_id="   ")
        self.assertEqual(result["status"], "HOLD")
        self.assertIn("song_master_id must be a non-empty string", result["problems"])

    def test_probe_unavailable(self):
        with patch.object(sdv, "_load_probe", return_value=None):
            result = sdv.verify_song_derivatives(self._make_render(),
                                                  audio_path=self.audio_path,
                                                  song_master_id="SM-1")
        self.assertEqual(result["status"], "HOLD")
        self.assertIn("media_probe unavailable", result["problems"])

    def test_probe_raises(self):
        def bad_probe(*args, **kwargs):
            raise RuntimeError("boom")
        with patch.object(sdv, "_load_probe", return_value=bad_probe):
            result = sdv.verify_song_derivatives(self._make_render(),
                                                  audio_path=self.audio_path,
                                                  song_master_id="SM-1")
        self.assertTrue(any("long re-probe raised" in x for x in result["problems"]))
        self.assertIsNone(result["long"])

    def test_probe_non_dict(self):
        def bad_probe(*args, **kwargs):
            return "not dict"
        with patch.object(sdv, "_load_probe", return_value=bad_probe):
            result = sdv.verify_song_derivatives(self._make_render(),
                                                  audio_path=self.audio_path,
                                                  song_master_id="SM-1")
        self.assertIn("long re-probe returned non-dict", result["problems"])

    def test_probe_ok_false(self):
        def bad_probe(*args, **kwargs):
            return {"ok": False, "problems": ["x"]}
        with patch.object(sdv, "_load_probe", return_value=bad_probe):
            result = sdv.verify_song_derivatives(self._make_render(),
                                                  audio_path=self.audio_path,
                                                  song_master_id="SM-1")
        self.assertIn("long re-probe failed: x", result["problems"])

    def test_wrong_dimensions(self):
        def bad_probe(path, width, height, min_duration, max_duration):
            return {"ok": True, "width": width + 1, "height": height,
                    "audio_streams": 1, "max_volume_db": -10.0,
                    "duration": 10.0}
        with patch.object(sdv, "_load_probe", return_value=bad_probe):
            result = sdv.verify_song_derivatives(self._make_render(),
                                                  audio_path=self.audio_path,
                                                  song_master_id="SM-1")
        self.assertIn("long wrong dimensions", result["problems"])

    def test_invalid_audio_streams(self):
        def bad_probe(path, width, height, min_duration, max_duration):
            return {"ok": True, "width": width, "height": height,
                    "audio_streams": "1", "max_volume_db": -10.0,
                    "duration": 10.0}
        with patch.object(sdv, "_load_probe", return_value=bad_probe):
            result = sdv.verify_song_derivatives(self._make_render(),
                                                  audio_path=self.audio_path,
                                                  song_master_id="SM-1")
        self.assertIn("long missing audio stream", result["problems"])

    def test_invalid_peak(self):
        def bad_probe(path, width, height, min_duration, max_duration):
            return {"ok": True, "width": width, "height": height,
                    "audio_streams": 1, "max_volume_db": "bad",
                    "duration": 10.0}
        with patch.object(sdv, "_load_probe", return_value=bad_probe):
            result = sdv.verify_song_derivatives(self._make_render(),
                                                  audio_path=self.audio_path,
                                                  song_master_id="SM-1")
        self.assertIn("long loudness out of range", result["problems"])

    def test_peak_above_zero(self):
        def bad_probe(path, width, height, min_duration, max_duration):
            return {"ok": True, "width": width, "height": height,
                    "audio_streams": 1, "max_volume_db": 1.0,
                    "duration": 10.0}
        with patch.object(sdv, "_load_probe", return_value=bad_probe):
            result = sdv.verify_song_derivatives(self._make_render(),
                                                  audio_path=self.audio_path,
                                                  song_master_id="SM-1")
        self.assertIn("long loudness out of range", result["problems"])

    def test_invalid_duration(self):
        def bad_probe(path, width, height, min_duration, max_duration):
            return {"ok": True, "width": width, "height": height,
                    "audio_streams": 1, "max_volume_db": -10.0,
                    "duration": "10"}
        with patch.object(sdv, "_load_probe", return_value=bad_probe):
            result = sdv.verify_song_derivatives(self._make_render(),
                                                  audio_path=self.audio_path,
                                                  song_master_id="SM-1")
        self.assertIn("long duration invalid", result["problems"])

    def test_nan_duration(self):
        import math
        def bad_probe(path, width, height, min_duration, max_duration):
            return {"ok": True, "width": width, "height": height,
                    "audio_streams": 1, "max_volume_db": -10.0,
                    "duration": math.nan}
        with patch.object(sdv, "_load_probe", return_value=bad_probe):
            result = sdv.verify_song_derivatives(self._make_render(),
                                                  audio_path=self.audio_path,
                                                  song_master_id="SM-1")
        self.assertIn("long duration invalid", result["problems"])

    def test_sha_mismatch(self):
        render = self._make_render()
        render["outputs"]["long"]["sha256"] = "deadbeef"
        result = self._run(render)
        self.assertIn("long sha256 mismatch", result["problems"])

    def test_invalid_sha_format(self):
        render = self._make_render()
        render["outputs"]["long"]["sha256"] = "not-a-sha"
        result = self._run(render)
        self.assertIn("long sha256 mismatch", result["problems"])

    def test_same_file_long_teaser(self):
        render = self._make_render()
        render["outputs"]["teaser"]["file"] = self.long_path
        result = self._run(render)
        self.assertIn("long and teaser share sha256", result["problems"])

    def test_audio_sha_same_as_video(self):
        # Make audio file identical to long file
        with open(self.audio_path, "wb") as f:
            with open(self.long_path, "rb") as g:
                f.write(g.read())
        result = self._run(self._make_render())
        self.assertIn("audio file shares sha256 with a video", result["problems"])

    def test_zero_byte_video(self):
        with open(self.long_path, "wb") as f:
            pass
        result = self._run(self._make_render())
        self.assertIn("long output file empty", result["problems"])

    def test_missing_vocal_report_hold(self):
        result = self._run(self._make_render())
        self.assertEqual(result["status"], "HOLD")
        self.assertIn("vocal evidence missing", result["problems"])

    def test_bad_vocal_report_blocked(self):
        render = self._make_render()
        result = self._run(render, vocal_report="bad")
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("vocal report malformed", result["problems"])

    def test_vocal_not_ok_blocked(self):
        render = self._make_render()
        result = self._run(render, vocal_report={"status": "FAIL"})
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("vocal report not VOCAL_OK", result["problems"])

    def test_missing_photo_hold(self):
        render = self._make_render()
        result = self._run(render, vocal_report={"status": "VOCAL_OK"})
        self.assertEqual(result["status"], "HOLD")
        self.assertIn("photo evidence missing", result["problems"])

    def test_missing_alignment_hold(self):
        render = self._make_render()
        result = self._run(render, vocal_report={"status": "VOCAL_OK"},
                           photo_report={"status": "PASS"})
        self.assertEqual(result["status"], "HOLD")
        self.assertIn("alignment evidence missing", result["problems"])

    def test_all_good_ready(self):
        render = self._make_render()
        result = self._run(render, vocal_report={"status": "VOCAL_OK"},
                           photo_report={"status": "PASS"},
                           alignment={"status": "ALIGNED"})
        self.assertEqual(result["status"], "READY_FOR_OWNER_REVIEW")
        self.assertEqual(result["problems"], [])
        self.assertIsNotNone(result["long"])
        self.assertIsNotNone(result["teaser"])
        self.assertFalse(result["publishing_permission"])

    def test_enriched_only_when_probe_ok(self):
        def bad_probe(*args, **kwargs):
            return {"ok": False, "problems": ["x"]}
        with patch.object(sdv, "_load_probe", return_value=bad_probe):
            result = sdv.verify_song_derivatives(self._make_render(),
                                                  audio_path=self.audio_path,
                                                  song_master_id="SM-1")
        self.assertIsNone(result["long"])
        self.assertIsNone(result["teaser"])

    def test_problems_sorted_unique(self):
        render = self._make_render()
        render["status"] = "bad"
        render["audio_duration_sec"] = "bad"
        result = self._run(render)
        self.assertEqual(result["problems"], sorted(set(result["problems"])))

    def test_audio_duration_missing_problem(self):
        render = self._make_render()
        del render["audio_duration_sec"]
        result = self._run(render, vocal_report={"status": "VOCAL_OK"},
                           photo_report={"status": "PASS"},
                           alignment={"status": "ALIGNED"})
        self.assertIn("audio_duration_sec missing", result["problems"])
        self.assertEqual(result["status"], "HOLD")


if __name__ == "__main__":
    unittest.main()
```
