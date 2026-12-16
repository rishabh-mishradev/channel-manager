# Mercury Phase 4 WP1 Blocked-Path snap_plan Draft — 15 Dec 2026

Gap: `_run_reel` done/quality-fail/probe-fail par snap_plan jaata tha, baaki
blocked/waiting/not-done return par gayab ho jaata tha; retry item ka
snap_plan job dict mein seed hi nahi hota tha. Mercury round 1 (22,271
token) coverage sahi par seed unconditional + probe setup invented
(youtube/short) tha. Round 2 bina code context ke build_plan invent karke
reject hua. Round 3 asal code ke saath (9,503 token) neeche hai.

## Muse verification — /tmp copy splice, offline probe 24/24 PASS

Asal pipeline apply NAHI kiya (Phase 3 apply batch chal raha hai).
`/tmp/wp1copy/pipeline` par splice: helper `_with_snap_plan` (splice par
non-mutating copy rakha, Mercury round 3 mutate karta tha; song not-done
par asal dict surakshit), seed sirf channel=="snap", saare blocked return
wrap. Probe 24/24: script crash/malformed/empty, render crash/non-dict/
no-file, probe crash/non-dict/fail, quality fail, song runner crash/
non-dict/not-done copy/file missing, song_video crash/non-dict/outputs/
gate fail, song empty-lines bina seed absent + seed present, editing seed
absent, non-dict seed absent, helper copy. Zero network.

Seema sach: song kind par lines khaali hon toh script_lines chalta nahi,
plan sirf seed se aayega. `_done` ke andar file-missing blocked par plan
nahi (non-song f missing/empty ho toh reachable, scope se bahar, apply par
chaaho toh _done call ko bhi wrap karna hoga). History append sirf done
par hai, blocked plan se duplicate history nahi hogi.

## Apply-ready hai ya nahi

Draft ke roop mein apply-ready hai, shartein: Phase 3 apply batch ke baad
asal generation_jobs.py dobara padh kar splice (WP2d WAIT helper se
takraav jaancho), helper non-mutating rakho, apply ke baad repo tests +
ye probe test file ke roop mein. Kuch post/deploy/push/network/secrets
nahi, posting taale band.

## Agla gap

Apply plan Step 1 (WP5–8), ya WP2d/WP2e + ye draft ek saath splice lane.

---

# Draft: Channel Manager Phase 4 WP1 blocked-path snap_plan propagation

## (A) Design

**Helper `_with_snap_plan(out, job)`:**

- Input: `out` (any type: dict, None, list, str, etc.), `job` (dict).
- Behavior:
  - If `out` is **not a dict**, return `out` as-is.
  - If `out` is a dict, check `job.get("snap_plan")`.
    - If `job["snap_plan"]` is a dict, do `out["snap_plan"] = dict(job["snap_plan"])` (shallow copy, type-safe).
    - If `job["snap_plan"]` is `None`, not present, or non-dict, leave `out` unchanged.
  - Mutates `out` **in place** (adds key) — this is intentional because all call sites immediately return the mutated dict.
  - If we ever need non-mutating behavior, callers would use `dict(out)` first, but that is not required here.

**Job dict seeding:**

- In `_run_reel`, after `job` dict is built, add:
  ```python
  if channel == "snap":
      _plan = item.get("snap_plan")
      if isinstance(_plan, dict):
          job["snap_plan"] = dict(_plan)
  ```
- **Why only when `channel == "snap"`:** This ensures non-snap channels (ramtech, editing) never carry a `snap_plan` seed into their blocked/waiting returns. Even if an item (retry) has `snap_plan` and the channel is not snap, we must not propagate it — those channels don't use snap plans.

**Scope confirmation (`_done` file-missing path):**

- The `_done` helper's `if not path or not ...` branch returns `_blocked(...)` **without** a plan. This path is only reachable when `_done` is called with a bad path.
- In `_run_reel`, the only `_done` calls are:
  - Song path: `_done(teaser["file"], ...)` — at that point `teaser["file"]` was already validated (`isinstance(path, str) and os.path.isfile(path) and os.path.getsize(path) > 0`).
  - Non-song path: `_done(f, ...)` — `f` was validated (`isinstance(f, str) and f`), but **not** checked with `os.path.isfile`/`os.path.getsize` before `_done` is called.
- **Therefore:** the non-song `_done` call *can* hit the file-missing branch if `f` refers to a nonexistent/empty file. This is an existing gap. However, per instructions, this path is **out of scope** — we do not patch `_done` itself. We note it as a known limitation.

**Song path specifics:**

- If `kind == "song"` and `lines` is empty:
  - `rf.script_lines` is **not** called for snap channel (the `if channel == "snap" and lines:` block requires `lines` truthy).
  - Therefore `job["snap_plan"]` only exists if seeded from `item["snap_plan"]` (retry).
  - If no seed, blocked returns in the song path will have **no** `snap_plan` — this is correct and intended.

## (B) Exact Patches

### Patch 1: Helper definition (place near `_blocked`)

```python
def _with_snap_plan(out, job):
    """Blocked/waiting return par snap_plan (type-safe copy) jodo. 
    out non-dict ho toh waisa hi wapas; job mein snap_plan nahi toh out unchanged."""
    if not isinstance(out, dict):
        return out
    _p = job.get("snap_plan") if isinstance(job, dict) else None
    if isinstance(_p, dict):
        out["snap_plan"] = dict(_p)
    return out
```

### Patch 2: Job dict seed (inside `_run_reel`, after `job` is built)

```python
    job = {"id": job_id, "channel": channel, "kind": kind,
           "lines": lines or None, "topic": topic, "variety_history": vh,
           "snap_history": snap_history}

    # WP4: snap_plan seed sirf snap channel par (retry), non-snap par kabhi nahi
    if channel == "snap":
        _plan = item.get("snap_plan")
        if isinstance(_plan, dict):
            job["snap_plan"] = dict(_plan)
```

### Patch 3: RamTech gate (no plan) — no code change, comment only

The RamTech gate returns (both `_blocked` and `_waiting`) do **not** set `snap_plan`. This is intentional: the ramtech channel has no snap plan. No patch needed.

### Patch 4: All blocked/waiting/not-done returns in `_run_reel`

Each return site below is patched exactly:

**(a) Song runner crash:**
```python
        except Exception as e:
            return _with_snap_plan(_blocked("song runner crash: " + _safe_err(e)), job)
```

**(b) Song runner non-dict / no status:**
```python
        if not isinstance(song, dict) or "generation_status" not in song:
            return _with_snap_plan(_blocked("song runner returned non-dict / no status"), job)
```

**(c) Song not-done (return song as-is, copy):**
```python
        if song["generation_status"] != "done":
            _song_copy = dict(song)
            return _with_snap_plan(_song_copy, job)
```
- Note: `dict(song)` makes a shallow copy — original `song` dict is not mutated.

**(d) Song done par file missing/empty:**
```python
        if not isinstance(f, str) or not os.path.isfile(f) or os.path.getsize(f) == 0:
            return _with_snap_plan(_blocked("song done par file missing/empty"), job)
```

**(e) Song_video render crash:**
```python
        except Exception as e:
            return _with_snap_plan(_blocked("song_video render crash: " + _safe_err(e)), job)
```

**(f) Song_video non-dict:**
```python
        if not isinstance(meta, dict):
            return _with_snap_plan(_blocked("song_video returned non-dict"), job)
```

**(g) Song_video outputs missing/malformed:**
```python
        if not isinstance(outs, dict):
            return _with_snap_plan(_blocked("song_video outputs missing/malformed"), job)
```

**(h) Song_video gate fail (reasons non-empty):**
```python
        if reasons:
            reason = _safe_join(reasons, fallback="gaana video gate fail")
            out = _blocked("gaana video gate fail: " + reason)
            if isinstance(teaser, dict):
                tf = teaser.get("file")
                if isinstance(tf, str) and tf:
                    out["file"] = tf
                    out["artifact"] = os.path.basename(tf)
            out["song_outputs"] = outs
            return _with_snap_plan(out, job)
```

**(i) script_lines crash (non-song path):**
```python
        except Exception as e:
            return _with_snap_plan(_blocked("script_lines crash: " + _safe_err(e)), job)
```

**(j) script_lines malformed (non-song path):**
```python
        if not isinstance(res, (tuple, list)) or len(res) != 2:
            return _with_snap_plan(_blocked("script_lines malformed return"), job)
```

**(k) script_lines empty/invalid lines:**
```python
    if not lines:
        return _with_snap_plan(_blocked("script_lines empty/invalid lines"), job)
```

**(l) render_with_meta crash:**
```python
    except Exception as e:
        return _with_snap_plan(_blocked("render_with_meta crash: " + _safe_err(e)), job)
```

**(m) render_with_meta non-dict:**
```python
    if not isinstance(meta, dict):
        return _with_snap_plan(_blocked("render_with_meta non-dict"), job)
```

**(n) Quality gate fail (already has plan check, unify with helper):**
```python
    if meta.get("status") != "preview-ready":
        reasons = []
        q = meta.get("quality")
        if isinstance(q, dict):
            r = q.get("reasons")
            if isinstance(r, list):
                reasons.extend(str(x) for x in r if x is not None)
            elif r is not None:
                reasons.append(str(r))
        if not reasons:
            reasons.append(str(meta.get("status") or "quality gate fail"))
        reason = _safe_join(reasons, fallback="quality gate fail")
        out = _blocked("reel bani par quality gate par ruki: " + reason)
        f = meta.get("file")
        if isinstance(f, str) and f:
            out["file"] = f
            out["artifact"] = os.path.basename(f)
        return _with_snap_plan(out, job)
```
- The previous explicit `if isinstance(job.get("snap_plan"), dict):` block is **removed** — the helper handles it.

**(o) Render no file:**
```python
    f = meta.get("file")
    if not isinstance(f, str) or not f:
        return _with_snap_plan(_blocked("render no file"), job)
```

**(p) Probe crash:**
```python
    except Exception as e:
        return _with_snap_plan(_blocked("probe crash: " + _safe_err(e)), job)
```

**(q) Probe non-dict:**
```python
    if not isinstance(probe, dict):
        return _with_snap_plan(_blocked("probe non-dict"), job)
```

**(r) Probe ok not True:**
```python
    if probe.get("ok") is not True:
        ptext = _safe_join(probe.get("problems"), fallback="probe ok not True")
        out = _blocked("MP4 ffprobe acceptance fail: " + ptext)
        out["file"] = f
        out["artifact"] = os.path.basename(f)
        out["probe"] = probe
        return _with_snap_plan(out, job)
```
- The previous explicit `if isinstance(job.get("snap_plan"), dict):` block is **removed** — the helper handles it.

### Patch 5: `_done` file-missing path — explicitly NOT patched

- The `_done` helper's file-missing branch returns `_blocked(...)` without a plan.
- **Confirmed reachable** from `_run_reel` non-song path only if `f` (validated as non-empty string) points to a missing/empty file on disk.
- Per scope: we do not patch `_done`. Known limitation.

### Patch 6: Snap channel script_lines crash/malformed (inside `if channel == "snap" and lines:` block)

```python
    if channel == "snap" and lines:
        try:
            res = rf.script_lines(job, history=item.get("_prompt_history"),
                                  hook=hook_text)
        except Exception as e:
            return _with_snap_plan(_blocked("script_lines crash: " + _safe_err(e)), job)
        if not isinstance(res, (tuple, list)) or len(res) != 2:
            return _with_snap_plan(_blocked("script_lines malformed return"), job)
        lines = res[0]
        job["lines"] = lines
```

## (C) Probe List (offline, network zero)

Constants used:
- `supabase_sync.CHANNEL_NAMES == {"snap", "ramtech", "editing"}`
- `_REEL_KINDS == ("song", "shayari", "bakchodi", "ramtech", "editing")`
- `_CHANNEL_KIND == {"snap": "shayari", "ramtech": "ramtech", "editing": "editing"}`

Mock setup:
- `item = {"channel": "snap", "reel_kind": "shayari", "id": "test-id", "topic": "t"}`
- `job` built with `snap_plan` seeded as `{"step": 1}` (dict copy).
- `rf`, `song_video`, `probe_media` mocked per scenario.

| # | Scenario | Expected `generation_status` | `snap_plan` in return |
|---|----------|------------------------------|------------------------|
| 1 | Snap script_lines raises `Exception("boom")` | `blocked` | `{"step": 1}` (dict copy) |
| 2 | Snap script_lines returns `"not-a-tuple"` | `blocked` | `{"step": 1}` |
| 3 | Snap script_lines returns `("ok",)` (len 1) | `blocked` | `{"step": 1}` |
| 4 | Non-song script_lines (editing channel) raises | `blocked` | plan absent (channel != snap, no seed — |
| 5 | Non-song script_lines returns malformed | `blocked` | plan absent |
| 6 | Non-song script_lines returns `[]` (empty list) | `blocked` | plan absent |
| 7 | Non-song script_lines returns `[None, "  "]` | `blocked` | plan absent |
| 8 | Song runner raises | `blocked` | `{"step": 1}` (if snap + seed) |
| 9 | Song runner returns `None` | `blocked` | `{"step": 1}` |
| 10 | Song runner returns `{"foo": "bar"}` (no status) | `blocked` | `{"step": 1}` |
| 11 | Song runner returns `{"generation_status": "blocked", "generation_error": "x"}` (not-done) | `blocked` (returned as-is) | `{"step": 1}` (copy) |
| 12 | Song runner returns `{"generation_status": "waiting", "generation_error": "x"}` | `waiting` (as-is) | `{"step": 1}` (copy) |
| 13 | Song not-done original dict mutated? | (no) | original song dict unchanged (`generation_status` etc. intact) |
| 14 | Song done, file missing (f = `"nonexistent.mp4"`) | `blocked` | `{"step": 1}` |
| 15 | Song done, file empty (size 0) | `blocked` | `{"step": 1}` |
| 16 | Song_video render raises | `blocked` | `{"step": 1}` |
| 17 | Song_video returns `None` | `blocked` | `{"step": 1}` |
| 18 | Song_video returns `{"outputs": "nope"}` | `blocked` | `{"step": 1}` |
| 19 | Song_video returns `{"status": "preview-ready", "outputs": {"teaser": {"file": "a.mp4", "probe": {"ok": True}, "sha256": "x"}, "long": {"file": "b.mp4", "probe": {"ok": True}, "sha256": "y"}}}` (status ok but no "status" key? Actually status missing → gate fail) | `blocked` | `{"step": 1}` |
| 20 | Song_video gate fail: `meta["status"] == "draft"`, teaser/long valid | `blocked` | `{"step": 1}` |
| 21 | Song_video gate fail: teaser file missing | `blocked` | `{"step": 1}` |
| 22 | Song_video gate fail: long probe `{"ok": False}` | `blocked` | `{"step": 1}` |
| 23 | Song_video gate fail: inputs sha256 == long sha256 | `blocked` | `{"step": 1}` |
| 24 | Render (non-song) raises | `blocked` | plan absent (editing) |
| 25 | Render returns `None` | `blocked` | plan absent |
| 26 | Render returns `{"not": "dict"}` (dict, but status != preview-ready) | `blocked` (quality-fail path) | plan absent |
| 27 | Render returns `["not", "dict"]` (real non-dict) | `blocked` | plan absent |
| 28 | Render returns `{"status": "preview-ready", "file": ""}` | `blocked` | plan absent |
| 29 | Render returns `{"status": "preview-ready", "file": "ok.mp4"}` and `probe_media` raises | `blocked` | plan absent |
| 30 | `probe_media` returns `None` | `blocked` | plan absent |
| 31 | `probe_media` returns `{"ok": False, "problems": ["x"]}` | `blocked` | plan absent |
| 32 | Snap quality gate fail (snap + seed) | `blocked` | `{"step": 1}` |
| 33 | Snap probe ok not True (snap + seed) | `blocked` | `{"step": 1}` |
| 34 | Editing probe ok not True (no seed) | `blocked` | plan absent |
| 35 | Retry: item has `"snap_plan": {"step": 2}`, snap channel, song_k-done | `blocked` | `{"step": 2}` (seed copy, not original dict) |
| 36 | Retry: item has `"snap_plan": {"step": 2}`, **editing** channel, render crash | `blocked` | plan absent (non-snap seed not propagated) |
| 37 | Non-snap: item has `"snap_plan": {...}`, ramtech gate blocked | `blocked` | plan absent |
| 38 | RamTech gate `_g["status"] == "hold"` | `waiting` | plan absent (channel ramtech) |
| 39 | RamTech gate `_g` not dict → `_why = "ramtech P0 gate blocked"` | `blocked` | plan absent || 40 | Song path with empty `lines` (no snap script_lines call), snap channel, **no seed** in item, song runner crash | `blocked` | plan absent (no seed, script_lines never ran) |
| 41 | Song path with empty `lines`, snap channel, **seed present** | `blocked` | `{"step": 1}` (from seed) |
| 42 | Non-song, snap channel, lines non-empty (no seed item) — normal flow but force render crash | `blocked` | plan absent (no seed; but wait — snap channel + lines → script_lines runs → if it sets `job["snap_plan"]`, then plan present. We mock script_lines to return lines but not set plan (unless we mock it to set plan). Test both: with plan set by script_lines, and without.) |
| 43 | Snap channel, lines non-empty, script_lines returns `( ["line"] , "src" )` and **also sets** `job["snap_plan"] = {...}` (mock behavior), then render crash | `blocked` | plan present (from job) |
| 44 | Snap history, lines non-empty, script_lines returns `( ["line"] , "src" )` but **does not** set plan, then render crash | `blocked` | plan absent |
| 45 | `_done` file-missing: non-song render returns `{"status": "preview-ready", "file": "nonexistent.mp4", "bg": ..., "duration_sec": ...}` where `probe_media` returns `{"ok": True}` | `blocked` (via `_done`) | plan absent (helper not patched) — **known limitation** |

## (D) Caller Impact / Rollback

**Caller impact:**

- `_run_reel` return dicts may now include an extra `"snap_plan"` key on blocked/waiting/not-done returns (previously only on done + quality-gate + probe-fail).
- This is a **result dict** field — no DB column or schema change is claimed.
- `run_queued_jobs` history append is only on `st == "done"`, so blocked returns carrying `snap_plan` do not affect history.
- The not-done song return now returns a **copy** (`dict(song)`) rather than the original dict. Callers cannot mutate the original `song` dict through the return value.

**Rollback:**

- Revert the changes to `_run_reel` and add `_with_snap_plan` back (or leave it — it's additive and unused if revert roll).
- All changes are local to `_run_reel` / helper.
- Job dict seeding: remove the `if channel == "snap":` block.
- The helper itself is pure and can stay or go.

## (E) NOT VERIFIED

- `_done` file-missing path (non-song `f` points to missing/empty file) is reachable but out of scope; not patched.
- Whether `probe_media` returns dict with `ok` exactly `True` vs truthy — our code checks `is not True` (strict), which is preserved.
- The exact behavior of `rf.script_lines` setting `job["snap_plan"]` internally is not verified; our helper relies on `job.get("snap_plan")` at return time, so if `script_lines` sets it, we propagate; if not, we don't.
- Real network behavior of `rf.render_with_meta`, `song_video.render_song_outputs`, etc. is not verified offline.
- No tests were run; this is a draft.