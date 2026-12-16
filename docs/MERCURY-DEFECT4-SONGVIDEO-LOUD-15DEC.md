```python
    if not audio_path or not os.path.isfile(audio_path):
        raise ValueError("audio file does not exist")
    try:
        apr = probe_audio(audio_path)
    except Exception as e:
        raise ValueError("probe_audio failed") from e
    if not isinstance(apr, dict):
        raise ValueError("probe_audio returned non-dict")
    if apr.get("ok") is not True:
        problems = apr.get("problems")
        msg = "gaana audio ffprobe fail"
        if isinstance(problems, list):
            msg += ": " + "; ".join(problems)
        raise ValueError(msg)
    dur = apr.get("duration")
    if dur is None or isinstance(dur, bool):
        raise ValueError("invalid duration")
    try:
        audio_dur = float(dur)
    except (TypeError, ValueError):
        raise ValueError("invalid duration")
    if not (audio_dur > 0 and audio_dur < float("inf")):
        raise ValueError("invalid duration")
```

```python
import os, tempfile, textwrap

_BLOCK = """\
    if not audio_path or not os.path.isfile(audio_path):
        raise ValueError("audio file does not exist")
    try:
        apr = probe_audio(audio_path)
    except Exception as e:
        raise ValueError("probe_audio failed") from e
    if not isinstance(apr, dict):
        raise ValueError("probe_audio returned non-dict")
    if apr.get("ok") is not True:
        problems = apr.get("problems")
        msg = "gaana audio ffprobe fail"
        if isinstance(problems, list):
            msg += ": " + "; ".join(problems)
        raise ValueError(msg)
    dur = apr.get("duration")
    if dur is None or isinstance(dur, bool):
        raise ValueError("invalid duration")
    try:
        audio_dur = float(dur)
    except (TypeError, ValueError):
        raise ValueError("invalid duration")
    if not (audio_dur > 0 and audio_dur < float("inf")):
        raise ValueError("invalid duration")
"""

fd, REAL = tempfile.mkstemp()
os.close(fd)
MISSING = os.path.join(tempfile.gettempdir(), "does_not_exist.mp3")

def run(path_val, probe_impl):
    ns = {"os": os, "audio_path": path_val, "probe_audio": probe_impl}
    exec(textwrap.dedent(_BLOCK), ns)
    return ns

# --- case 1: None/empty/nonexistent path ---
for val in (None, "", MISSING):
    try:
        run(val, lambda p: None)
        raise AssertionError(f"case1 {val!r}: no ValueError")
    except ValueError as e:
        assert "audio file does not exist" in str(e), e

# --- case 2: probe_audio raises ---
def boom(p):
    raise RuntimeError("boom")
try:
    run(REAL, boom)
    raise AssertionError("case2: no ValueError")
except ValueError as e:
    assert "probe_audio failed" in str(e), e
    assert isinstance(e.__cause__, RuntimeError)

# --- case 3: probe_audio returns non-dict ---
for impl in (lambda p: None, lambda p: [1], lambda p: "x"):
    try:
        run(REAL, impl)
        raise AssertionError("case3: no ValueError")
    except ValueError as e:
        assert "non-dict" in str(e), e

# --- case 4: ok is not True ---
try:
    run(REAL, lambda p: {"ok": False, "problems": ["a", "b"]})
    raise AssertionError("case4a: no ValueError")
except ValueError as e:
    assert "gaana audio ffprobe fail: a; b" in str(e), e

try:
    run(REAL, lambda p: {"ok": False, "problems": "oops"})
    raise AssertionError("case4b: no ValueError")
except ValueError as e:
    assert "gaana audio ffprobe fail" in str(e), e
    assert "oops" not in str(e)

try:
    run(REAL, lambda p: {"ok": 0})
    raise AssertionError("case4c: no ValueError")
except ValueError as e:
    assert "gaana audio ffprobe fail" in str(e), e

# --- case 5: invalid durations ---
for d in (None, True, False, "abc", 0, -5.5,
          float("nan"), float("inf"), float("-inf")):
    try:
        run(REAL, lambda p, d=d: {"ok": True, "duration": d})
        raise AssertionError(f"case5 {d!r}: no ValueError")
    except ValueError as e:
        assert "invalid duration" in str(e), e

try:
    run(REAL, lambda p: {"ok": True})
    raise AssertionError("case5 missing-duration: no ValueError")
except ValueError as e:
    assert "invalid duration" in str(e), e

# --- case 6: valid durations ---
ns = run(REAL, lambda p: {"ok": True, "duration": 42.5})
assert abs(ns["audio_dur"] - 42.5) < 1e-9

ns = run(REAL, lambda p: {"ok": True, "duration": "10.25"})
assert abs(ns["audio_dur"] - 10.25) < 1e-9

os.unlink(REAL)
print("ALL TESTS PASSED")
```