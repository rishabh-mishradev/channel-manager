# Mercury Defect4 reel_factory loud-block — 15 Dec 2026 04:20 IST jaanch

ChatGPT Phase 3 novelty-ledger abhi bhi atka (logged-out, koi active browser/subagent task nahi, duplicate prompt nahi bheja); VM par 04:15 ke baad koi naya Channel Manager file nahi (sirf ye draft).

Mercury ko Defect4 ka agla bacha caller diya — reel_factory.render_with_meta mein audio_path diya ho par file missing/corrupt/silent ho toh chup-chaap music-bed par girna band (5,781 token). Kuch apply/post nahi hua, posting taale band.

## Muse jaanch (asal run)
- Draft block asal exec se 13/13 PASS: audio_path na ho toh None (bed raasta barkarar); missing file, probe exception (ValueError chain), None result, ok=False silent (problems message mein), problems non-list, duration 0/"x"/True/NaN/inf — sab ValueError, koi fallback nahi; valid 12.5 aur numeric-string "7.5" sahi float.
- Mercury ke apne test mein chook: probe wale case /tmp/dummy.wav par the jo asal mein hai hi nahi, isliye woh missing-file wajah se pass hote, probe wajah se nahi. Muse ne asal temp file se dobara chalaya — tab bhi sab pass, isliye block sahi, test kamzor.
- Baad wala `if audio_path and os.path.exists` wav/bed block is early loud-block ke baad surakshit hai (missing pehle hi raise).
- Draft apply-ready hai; asal pipeline/reel_factory.py mein apply abhi nahi hua.

## Mercury draft (jaisa aaya)
```python
# --- drop-in replacement for audio_dur probe block ---
audio_dur = None
if audio_path:
    if not os.path.isfile(audio_path):
        raise ValueError(f"audio file not found: {audio_path}")
    try:
        from media_probe import probe_audio
        _pr = probe_audio(audio_path)
    except Exception as e:
        raise ValueError(f"probe_audio failed for {audio_path}: {e}") from e
    if not isinstance(_pr, dict) or _pr.get("ok") is not True:
        problems = _pr.get("problems") if isinstance(_pr, dict) else None
        prob_str = ""
        if isinstance(problems, list):
            prob_str = "; ".join(str(p) for p in problems)
        raise ValueError(f"invalid probe result for {audio_path}" + (": " + prob_str if prob_str else ""))
    duration = _pr.get("duration")
    if duration is None or isinstance(duration, bool):
        raise ValueError(f"invalid duration for {audio_path}")
    try:
        audio_dur = float(duration)
    except (TypeError, ValueError):
        raise ValueError(f"invalid duration for {audio_path}")
    if audio_dur != audio_dur or audio_dur in (float('inf'), float('-inf')) or audio_dur <= 0:
        raise ValueError(f"invalid duration for {audio_path}")
```

```python
# --- plain-assert stub tests ---
import sys, os, tempfile, types

BLOCK = """
audio_dur = None
if audio_path:
    if not os.path.isfile(audio_path):
        raise ValueError(f"audio file not found: {audio_path}")
    try:
        from media_probe import probe_audio
        _pr = probe_audio(audio_path)
    except Exception as e:
        raise ValueError(f"probe_audio failed for {audio_path}: {e}") from e
    if not isinstance(_pr, dict) or _pr.get("ok") is not True:
        problems = _pr.get("problems") if isinstance(_pr, dict) else None
        prob_str = ""
        if isinstance(problems, list):
            prob_str = "; ".join(str(p) for p in problems)
        raise ValueError(f"invalid probe result for {audio_path}" + (": " + prob_str if prob_str else ""))
    duration = _pr.get("duration")
    if duration is None or isinstance(duration, bool):
        raise ValueError(f"invalid duration for {audio_path}")
    try:
        audio_dur = float(duration)
    except (TypeError, ValueError):
        raise ValueError(f"invalid duration for {audio_path}")
    if audio_dur != audio_dur or audio_dur in (float('inf'), float('-inf')) or audio_dur <= 0:
        raise ValueError(f"invalid duration for {audio_path}")
"""

def run_block(audio_path, probe_func):
    mod = types.ModuleType("media_probe")
    mod.probe_audio = probe_func
    sys.modules["media_probe"] = mod
    ns = {"audio_path": audio_path, "os": os}
    exec(BLOCK, ns)
    return ns.get("audio_dur")

def expect_raise(audio_path, probe_func):
    try:
        run_block(audio_path, probe_func)
    except ValueError:
        return
    raise AssertionError("ValueError not raised")

# 1. no audio_path
assert run_block(None, lambda p: None) is None

# 2. missing file
expect_raise("/nonexistent/file.wav", lambda p: None)

# 3. probe raises
def raise_probe(path):
    raise RuntimeError("boom")
expect_raise("/tmp/dummy.wav", raise_probe)

# 4. probe returns None
expect_raise("/tmp/dummy.wav", lambda p: None)

# 5. ok=False with problems list
def silent_probe(path):
    return {"ok": False, "duration": None, "problems": ["silence", "quiet"]}
try:
    run_block("/tmp/dummy.wav", silent_probe)
except ValueError as e:
    assert "silence" in str(e) and "quiet" in str(e)
else:
    raise AssertionError("ValueError not raised")

# 6. problems non-list (should not crash)
def bad_problems_probe(path):
    return {"ok": False, "problems": "oops"}
expect_raise("/tmp/dummy.wav", bad_problems_probe)

# 7. duration 0
zero_probe = lambda p: {"ok": True, "duration": 0}
expect_raise("/tmp/dummy.wav", zero_probe)

# 8. duration "x"
str_probe = lambda p: {"ok": True, "duration": "x"}
expect_raise("/tmp/dummy.wav", str_probe)

# 9. duration True
bool_probe = lambda p: {"ok": True, "duration": True}
expect_raise("/tmp/dummy.wav", bool_probe)

# 10. duration nan
nan_probe = lambda p: {"ok": True, "duration": float('nan')}
expect_raise("/tmp/dummy.wav", nan_probe)

# 11. valid duration
with tempfile.NamedTemporaryFile(delete=False) as f:
    tmp = f.name
valid_probe = lambda p: {"ok": True, "duration": 12.5}
assert run_block(tmp, valid_probe) == 12.5

os.unlink(tmp)
```