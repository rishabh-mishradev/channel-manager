Review of `pipeline/reel_factory.py` only.  
No direct posting path was found: the file writes local renders, manifests, and optionally calls `storage_archive.archive_file`. The `posting` entry in the manifest is informational; nothing in this file calls `posting.py` or unlocks a posting gate.

---

## Proven bugs (ranked)

### 1. `render_with_meta`: ACE song is truncated when crossfade overlap is subtracted
This is the most concrete functional bug.

When an ACE audio file is present, line durations are derived from the full audio duration:

```python
each = audio_dur / len(lines)
durations = [round(each + (0.30 if i else 0), 3)
             for i in range(len(lines))]
```

Then the final timeline length is:

```python
total = sum(durations) - xfade * (len(durations) - 1)
```

And the final ffmpeg command uses:

```python
"-t", f"{total:.2f}", ...
```

With `xfade = 0.30` and, for example, 4 lines of a 60s song:

- durations ≈ `15.3, 15, 15, 15`
- sum = 60.3
- total = 60.3 − 0.9 = 59.4

So the final video is 0.6s shorter than the actual ACE audio. The `-t total` flag then cuts off the end of the song. For longer reels the loss grows: 5 lines loses 0.9s, etc.

This contradicts the file’s own comment: `"Poora gaana video mein — 60s gaana 15s par kaatna nahi"`.

Fix direction: either add `xfade` back into each line duration after the first, or use a separate audio/` duration that ignores the visual crossfade overlap.

---

### 2. `backgrounds`: corrupt cached hero/borrowed images can crash the whole render
The per-line cache path has a `try/except` fallback when opening the image fails:

```python
try:
    imgs.append(_hero_variants(line_path, 1, start=i)[0])
except Exception as e:
    imgs.append(_fallback_scene(kind, i, n_lines))
    src = "drawn-fallback (photo fail)"
```

But the hero and borrowed fallbacks do not have that protection:

```python
if os.path.exists(hero) and os.path.getsize(hero) > 20000:
    imgs.append(_hero_variants(hero, 1, start=i)[0])
    src = "hero-photo (cached fallback)"
...
if borrowed:
    imgs.append(_hero_variants(borrowed, 1, start=i)[0])
    src = f"hero-photo (borrowed ...)"
```

If either file is truncated/corrupt but larger than 20 KB, `Image.open()` raises and the exception propagates out of `backgrounds`, aborting the entire render instead of falling back to `_fallback_scene`. Given the fallback chain is supposed to be safe, this is a robustness bug.

---

### 3. `script_lines`: FrameWala fallback can pick a second variety but keep the first topic
For `kind == "editing"`, the first pick is made and stored:

```python
pick = framewala_variety.pick_next(hist, seed=job.get("id", ""))
job["variety"] = pick
job["topic"] = (f"FrameWala {pick['label']} editing, ...")
```

Then the dynamic prompt engine is attempted. If it fails, the `except Exception: pass` block is followed by a second, independent pick:

```python
if job["kind"] == "editing":
    import framewala_variety
    pick = framewala_variety.pick_next(
        job.get("variety_history"), seed=job.get("id", ""))
    job["variety"] = pick
    return list(pick["lines"]), ...
```

`hist` was local and is not written back to `job["variety_history"]`, so this second call may return a different pick. `job["topic"]` still describes the first pick, so the final manifest can claim one style/effect while the rendered lines and `job["variety"]` belong to another.

---

## Design questions / lower-confidence issues

### 4. TTS failure is not always treated as a quality failure
In `render_with_meta`, if `synth_voice` fails, the code continues with a music bed only:

```python
except Exception as e:
    voice_err = str(e)
```

Then `quality_gate` only hard-blocks missing voice for `kind == "shayari"`:

```python
if kind == "shayari":
    if not audio_meta or not audio_meta.get("voice"):
        reasons.append(...)
```

But `VOICE_PROFILES` also includes `"bakchodi"`. If bakchodi is expected to have a voiceover (as the presence in `VOICE_PROFILES` implies), a TTS failure will still allow a bakchodi reel to become `preview-ready` with only a music bed. This may be intended, but it looks like an inconsistency with the shayari rule.

---

### 5. Silent swallowing of configuration/API errors
Several `try/except Exception: pass` paths hide real faults:

- `_ace_fn_index` swallows all config errors and silently falls back to `77`.
- `script_lines` swallows all dynamic-engine exceptions and falls back to local scripts, so engine failures are invisible unless the fallback lines are inspected.
- `render_with_meta` swallows `probe_audio` failures and falls back to line-based durations, which can silently lose audio/video sync for ACE songs.

These are mostly intentional resiliency fallbacks, but they make failures hard to diagnose when the quality gate still passes.

---

### 6. `__main__` argument parsing can raise a raw `IndexError`
```python
if flag == "--only":
    only = args[i + 1]
else:
    out_name = args[i + 1]
```

If `--only` or `--out-name` is the last argument with no value, this raises an unhelpful `IndexError`. Low severity, but easy to fix with an explicit missing-value error.

---

## Summary

The most important real bug is the ACE audio truncation in `render_with_meta`. The second most important is the unprotected corrupt-hero fallback in `backgrounds`. The FrameWala double-pick inconsistency is a real correctness issue but lower severity. The rest are design/robustness concerns rather than clear defects.