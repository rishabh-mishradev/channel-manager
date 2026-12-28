#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""21 Dec: ACE _is_song NameError, approval shape, preflight
deadline/json-finally. Network band -- deadline 0 par koi call
nahi chalni chahiye."""
import json
import os
import re
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
ROOT = os.path.join(os.path.dirname(__file__), "..", "..")

# 1) nightly.yml ACE step: def _is_song(j) hai, NameError nahi.
_text = open(os.path.join(
    ROOT, ".github", "workflows", "nightly.yml"),
    encoding="utf-8").read().replace("\r\n", "\n")
assert "def _is_song(j):" in _text
assert "songs = [j for j in jobs if _is_song(j)]" in _text
_m = re.search(r"(          def _is_song\(j\):\n(?:.*\n)*?)"
               r"          songs = ", _text)
assert _m, "ACE _is_song block nahi mila"
_block = "\n".join(
    line[10:] if line.startswith(" " * 10) else line
    for line in _m.group(1).splitlines())
_ns = {}
exec(_block, _ns)  # noqa: S102 - apna workflow code, test ke liye
_is_song = _ns["_is_song"]
assert _is_song({"kind": "song"}) is True
assert _is_song({"kind": "reel", "route": "ace-kaggle"}) is True
assert _is_song({"kind": "reel",
                 "song_outputs": {"mp3": {"artifact": "a.mp3"}}})
assert _is_song({"kind": "reel", "id": "snap-reel-1"}) is False
assert _is_song(None) is False
assert _is_song("song") is False
_jobs = [{"kind": "song", "id": "s1"}, {"kind": "reel", "id": "r1"}]
assert [j["id"] for j in _jobs if _is_song(j)] == ["s1"]

# 2) approval shape: har raaste par ek hi 6-key shape.
from approval_core import (  # noqa: E402
    _approval_shape, approval_fingerprint, per_destination_approval)
_KEYS = {"ok", "wajah", "destination", "fingerprint",
         "approved", "approval_state"}
# helper fail-closed: ok False par approved True kabhi nahi.
assert _approval_shape(False, "x", approved=True)["approved"] is False
assert set(_approval_shape(True, "x")) == _KEYS

_post = {
    "id": "p1", "channel": "snap", "title": "t", "script": "s",
    "media_sha256": "a" * 64,
    "destinations": [{"channel": "c", "platform": "p"}],
}
_fp = approval_fingerprint(_post)
_cases = [
    per_destination_approval("post", {"channel": "c",
                                      "platform": "p"}),
    per_destination_approval(_post, "str"),
    per_destination_approval(_post, ("ch",)),
    per_destination_approval(_post, {"channel": "  ",
                                     "platform": "p"}),
    per_destination_approval(dict(_post, approval_records="bad"),
                             {"channel": "c", "platform": "p"}),
    per_destination_approval(
        dict(_post, approval_records={"c:p": "bad"}),
        {"channel": "c", "platform": "p"}),
    per_destination_approval(_post, {"channel": "c",
                                     "platform": "p"}),
    per_destination_approval(
        dict(_post, approval_records={
            "c:p": {"approved": True,
                    "fingerprint": "sha256-" + "0" * 64}}),
        {"channel": "c", "platform": "p"}),
]
if _fp:
    _fresh = per_destination_approval(
        dict(_post, approval_records={
            "c:p": {"approved": True, "fingerprint": _fp}}),
        {"channel": "c", "platform": "p"})
    _cases.append(_fresh)
    assert _fresh["approved"] is True and _fresh["ok"] is True
    assert _fresh["approval_state"]["c:p"]["approved"] is True
for _r in _cases:
    assert set(_r) == _KEYS, _r
    assert isinstance(_r["approval_state"], dict), _r
    if not _r["ok"]:
        assert _r["approved"] is False, _r

# 3) vision preflight deadline + json finally.
import model_preflight as mp  # noqa: E402

# Past deadline: opener bulaya hi nahi jayega.
_calls = []
_out = mp.live_probe_result(
    "gemini", "m", {"GEMINI_API_KEY": "x"},
    opener=lambda *a, **k: _calls.append(1),
    deadline=time.monotonic() - 1)
assert _out is None and _calls == []

# Deadline 0: saare check deadline-wajah ke saath, network nahi,
# turant khatm (keys hone par bhi koi call nahi).
_env = {"VISION_PREFLIGHT_DEADLINE_SECONDS": "0",
        "GEMINI_API_KEY": "x", "NVIDIA_API_KEY": "nvapi-x",
        "GROQ_API_KEY": "x", "CLOUDFLARE_ACCOUNT_ID": "a",
        "CLOUDFLARE_API_TOKEN": "x", "ZHIPU_API_KEY": "x",
        "AGNES_API_KEY": "x", "OPENROUTER_API_KEY": "x"}
_t0 = time.monotonic()
_rows = mp.run(_env)
assert time.monotonic() - _t0 < 5
assert _rows and all("deadline" in str(r.get("wajah") or "")
                     for r in _rows), _rows
assert not any(r.get("status") == "alive" for r in _rows)

# Galat deadline env: default par girta hai, crash nahi.
assert mp._deadline_seconds(
    {"VISION_PREFLIGHT_DEADLINE_SECONDS": "kachra"}) == 480
assert mp._deadline_seconds(
    {"VISION_PREFLIGHT_DEADLINE_SECONDS": "-5"}) == 0

# main(): run() raise kare tab bhi dono json finally mein banein.
_orig_run = mp.run
_old_cwd = os.getcwd()
try:
    with tempfile.TemporaryDirectory() as _td:
        os.chdir(_td)
        mp.run = lambda env=None: (_ for _ in ()).throw(
            RuntimeError("boom"))
        assert mp.main() == 0
        for _name in ("model-preflight.json", "model-health.json"):
            with open(os.path.join(_td, _name)) as _fh:
                _data = json.load(_fh)
            # B17: preflight_calls kharch ginati bhi json mein hai
            # Guarantee2-C: generated_at stale-jaanch ke liye.
            assert _data["results"] == [] and \
                _data["preflight_calls"] == 0 and \
                _data["vision_alive"] is False and \
                _data.get("generated_at"), _data
        # Alive row: vision_alive True json mein.
        mp.run = lambda env=None: [{
            "provider": "gemini", "model": "m", "status": "alive"}]
        assert mp.main() == 0
        with open(os.path.join(_td, "model-preflight.json")) as _fh:
            _data = json.load(_fh)
        assert _data["vision_alive"] is True, _data
        assert _data["preflight_calls"] == 1, _data
        # Windows par cwd temp folder ke andar ho toh cleanup
        # PermissionError deta hai -- bahar niklo pehle.
        os.chdir(_old_cwd)
finally:
    mp.run = _orig_run
    os.chdir(_old_cwd)

print("ace-nameerror + approval-shape + preflight-deadline: sab pass")
