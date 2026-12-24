# Gate 6 Review — Channel Manager Phase 1.3R

## (1) Verdict: Gate 6 is PROVABLE — with 2 mandatory fixes

The design is sound: two separate `subprocess.run` ffmpeg invocations produce independent bytes, distinct `-filter_complex` xfade chains, independent `sha256` computation, and strict `probe_media` on each file. The `same` SHA-256 guard is a hard fail-closed. The test asserts `preview-ready`, distinct hashes, per-platform dimensions/codecs/stream counts, and the queue-wiring path registers both assets.

**However**, the gate is not *reliably* provable in production until two bugs are fixed (they can corrupt the long video or silently swap audio), plus two probe gaps that could let a faulty artifact pass.

---

## (2) Bugs / Edge Cases

### BUG 1 — Audio mapping index hardcoded to `len(seg_files):a` — WRONG when inputs ≠ seg count
**File/Function:** `pipeline/song_video.py` → `_render_one` → final ffmpeg run
**Severity: HIGH** — can silently attach the wrong audio or fail the render.

The final command is:

```python
subprocess.run([..., *inputs, "-i", audio_path, ...])
```

where `inputs` = one `-i segN.mp4` per segment. If `len(seg_files) == 2`, the input index order is:

```
0: seg0.mp4
1: seg1.mp4
2: audio_path
```

but the code maps `-map f"{len(seg_files)}:a"` → `-map "2:a"`. That's correct *only when seg count == audio index* (i.e., `audio - = len(seg_files)`). For 1 segment, audio is input 1 → `-map 1:a` ✓. For 2 segments, audio is input 2 → `-map 2:a` ✓. For 3+ segments, audio is input 3+ → `-map 3:a` fails (no input 3). For 0 segments this never runs (guard exists).

**Wait** — with `segs` from `_segments_for`, the teaser on 32s audio yields [(0, 30)] (1 seg) → index 1 ✓. The long on 32s audio with `lines=2` yields 2 segments → index 2 ✓. So test passes. But with 3+ lines and a 60s+ song, long produces 3+ segments → `-map 3:a` → **ffmpeg error: "Stream map '3:a' matches no streams"** → render fails.

**Also, when the ratio of `durations` to `seg_files` mismatches — `total` second parameter doesn't include the final segment's audio `-t` clamp.**

**Exact Fix:**

```python
audio_idx = len(seg_files)   # inputs are *inputs then audio
...
"-map", f"{audio_idx}:a",
```

Verify with `assert audio_idx == len(seg_files)`. Add a test with 3+ segments (e.g., 4 lines, 60s audio, long spec).

---

### BUG 2 — `_ff_path` escaping of quotes is wrong for `-filter_complex` — `drawtext` textfile path leaks
**File/Function:** `pipeline/song_video.py` → `_ff_path` → `_drawtext_chain`
**Severity: MEDIUM** — path chars can break filter parsing on Windows/Ubuntu.

```python
return rel.replace("\\", "/").replace("'", "\\'")
```

In `-filter_complex`, the filter string is parsed by ffmpeg's own parser; a `'` in a path inside a single-quoted filter value becomes `\'` — which ffmpeg interprets as an escaped quote but the trailing filter may then break. Also `[` `]` `,` `:` `;` in a path (common with weird job IDs) break filter parsing.

**Exact Fix:** Avoid textfiles entirely — use `text=` with a safe label, or use `drawtext=textfile=` but pass the file via `-filter_script` (ffmpeg reads filters from a file, no shell parser):

```python
# In _render_one, instead of -vf string, write filter script:
filter_script = os.path.join(tmp, f"filt{n}.txt")
with open(filter_script, "w", encoding="utf-8") as f:
    f.write(vf)
subprocess.run(["ffmpeg", ..., "-filter_script:v", filter_script, ...])
```

This sidesteps all path/quote/escape issues. If you must keep `-vf`, strip non-safe chars:

```python
def _ff_path(path, base):
    rel = os.path.relpath(path, base)
    rel = rel.replace("\\", "/").replace("'", "").replace(":", "")
    rel = rel.replace("[", "").replace("]", "").replace(",", "")
    rel = rel.replace(";", "").replace("=", "")
    return rel
```

---

### BUG 3 — `_pill` uses `rf._rr` (private) and hardcodes label pill — potential crash
**File/Function:** `pipeline/song_video.py` → `_pill`
**Severity: LOW-MEDIUM** — if `reel_factory.SANS` is missing, crash. Also uses private `_rr`.

**Fix:** Use `ImageDraw.rounded_rectangle` (Pillow ≥ 8.2):

```python
d.rounded_rectangle([x0, y0, x0 + tw + 96, y0 + size + 32],
                    radius=36, fill=(8, 10, 24, 165),
                    outline=(255, 196, 96, 200), width=2)
```

Replace `rf._rr` with this.

---

### BUG 4 — `_frame` scrim math: values can exceed 255
**File/Function:** `pipeline/song_video.py` → `_frame`
**Severity: LOW** — `int(215 * max(0.0, (t - 0.45) / 0.55) ** 1.3 + 70 * max(0.0, (0.18 - t) / 0.18))` at t=0 gives `70 * (0.18/0.18) = 70` ✓; at t=1 gives `215 * (0.55/0.55)^1.3 + 0 = 215` ✓. Max ok. But `overlay = overlay.resize((w, h))` from `(1, h)` — nearest-neighbor gives banding but acceptable.

**Fix:** None needed. Note in docs that the vertical gradient implies the lyric zone is 45–100% height.

---

### BUG 5 — `_word_layout` may overflow the frame: `y` can be negative for long lines
**File/Function:** `pipeline/song_video.py` → `_word_layout`
**Severity: LOW** — `y = int(h * 0.76) - line_h * len(rows) // 2` — if a line wraps to 2 rows, `line_h` is ~87 (size 66), so y = 0.76h - 87. For h=1080: y=733. OK. For h=1920: y=1345. OK. For single-row, fine. But if a line is very long and 2 rows still fit, fine. If 3 rows (won't due to `<= 2` break) — actually if no size fits 2 rows, the loop ends at `size=44` with possibly >2 rows, but `rows` may have 3+ rows, and then `y` is `0.76h - line_h * 3 // 2` → still positive for h≥1080. For h=1080: y=0.76*1080 - 87*1.5 = 820-130=690 ✓. OK, no bug.

---

### BUG 6 — `_segments_for`: line boundaries vs audio truncation can misalign lyrics with audio
**File/Function:** `pipeline/song_video.py` → `_segments_for`
**Severity: MEDIUM** — for the teaser, if audio_dur is 90s and lines=2, each=45s. Window=30 → only line 0 renders (0→30). But line 0 should conceptually span 0–45; the teaser shows only the first 30s of line 0 — that's fine per requirements ("jo line us hisse mein aati hai wahi dikhegi"). But if audio = 20s, lines=4, each=5 → window = 20 → segs = lines 0–3 (all 5s each, total 20s). So teaser could be 20s, not 30. That's acceptable ("zyada se zyada 30s"). **Edge:** If audio < 0.4s or 1 line with duration < 3s → `raise ValueError` → fails closed. Good.

**No fix needed, but note:** `segs` may have a final duration shorter than 0.4 → skipped → gap in audio? No — segments are only video; audio runs the full `total` (sum of durations). If a segment is skipped, the audio still plays the full duration, meaning lyrics cycle won't match audio for the last line. E.g., audio=10s, lines=3, each=3.33 → segs = [(0,3.33),(1,3.33),(2,3.33)] — all > 0.4. Fine. But audio=8.5s, lines=3 → each=2.83 → segs = [(0,2.83),(1,2.83)]; total=5.66 → audio 8.5s covers 5.66s video → the `-t total` trims audio to 5.66s, so the final line disappears. **This is a real bug: video truncated but audio stream length is cut to `total`, so the last line's audio is cut off.**

**Exact Fix:** For each segment, compute `dur` based on the *line's* start/end, not on window clipping; clip only the last segment's dur to `window - acc` but keep all lines that start before window. Also ensure the audio `-t` covers the *sum of durations*, which it does, but the last segment's duration must cover the song's end. Better:

```python
for i in range(len(lines)):
    start, end = i * each, (i + 1) * each
    if start >= window_sec:
        break
    dur = min(end, window_sec) - start
    if dur > 0.4:
        segs.append((i, round(dur, 3)))
        acc += dur
# If we cut a line, make the last segment extend to the song end:
if segs and segs[-1][0] == len(lines) - 1 and audio_dur > window:
    segs[-1] = (segs[-1][0], round(window_sec - acc + segs[-1][1], 3))
```

Actually simpler: just don't skip segments; if `dur <= 0.4`, set it to 0.4 and accept the tiny overshoot:

```python
dur = min(end, window_sec) - start
if dur <= 0.4:
    dur = 0.4
segs.append((i, round(dur, 3)))
```

---

### BUG 7 — `probe_media` fps check accepts 24 for 24.00, but `-r 24` output may probe as 24.0 ✓; yet `-r 24` with `-framerate 24` input is fine. OK.

---

### BUG 8 — `probe_media` returns `duration` from `format` but doesn't validate `duration` ≥ 3 for each output — it does: `min_duration=3` default. For the long render with 32s audio, `total` = 30s (xfade) → `duration` ≈ 30 ✓. But if `xfade` chain produces fewer frames than expected, `duration` could be 29.7 → fails `min_duration=3`? No, 29.7 ≥ 3 ✓. Fine.

---

### BUG 9 — `render_song_outputs` deletes `long`/`teaser` MP4s on any exception — this is correct (fail-closed) but **the PNG background files in out_dir are NOT cleaned up** → disk leak on reruns.
**Severity: LOW** — add cleanup of `stem-{key}-{idx}.png` and tmp dir via `shutil.rmtree(tmp, ignore_errors=True)`.

---

### BUG 10 — `_render_one` single-segment case: no xfade, `filt = "[0:v]format=yuv420p[vout]"` — correct. But `-t total` for single segment: `total` = `durations[0]` = 30 → audio cut to 30s ✓.

---

### BUG 11 — Probe `fps` check: `-r 24` final render; `avg_frame_rate` may probe as 24.0 ✓; if ffmpeg writes 24.0 → passes. If it writes "24000/1001" → 23.98 → fails (too strict). The `-r 24` flag forces CFR 24, so probe shows 24/1. OK.

---

### BUG 12 — `test` uses `meta = sv.render_song_outputs(...)` then `_sv.render_song_outputs = lambda ...` — the mock lambda signature `(job_, lines_, out_dir, audio_path)` vs real `(job, lines, out_dir, audio_path, bgs=None, bg_source="")` — but `gj.run_queued_jobs` may call with 6 args → TypeError. In the test, `gj._run_song` returns a dict, and `gj.run_queued_jobs` calls `render_song_outputs` from the module — the lambda will be called with what `gj` passes. If `gj` passes `bgs`/`bg_source`, crash. **In the test it passes because `gj` likely calls 4 args; but this is fragile.** Add `*args, **kwargs` to the lambda.

---

## (3) Missing Tests

1. **3+ segments** (4 lines, 60s audio, long) — would catch BUG 1. Assert audio index mapping.
2. **Path with spaces/quotes** in `tmp`/`out_dir` — validate `_ff_path`/`drawtext` survives (e.g., `out_dir = "/tmp/song out/quotes'"`).
3. **Teaser exactly at 30s boundary** — audio = 30.0s → teaser total = 30.0 → `TEASER_PROBE_MAX_SEC = 30.5` ✓. Test `probe_media(..., max_duration=30.5)`.
4. **Background foreground missing** (bgs=None path / `rf.backgrounds` call) — mocked `rf.backgrounds`.
5. **Audio probe failure** — pass a fake non-audio file → expect `ValueError`.
6. **Same-file guard** — monkeypatch `_sha256_file` to return same for both → expect status `preview-blocked-quality`.
7. **Quality gate fail** — `rf.quality_gate` returns ok=False → status blocked.
8. **Probe fail in one output** — cause long probe to fail → status blocked + reasons.
9. **Cleanup** — ensure PNG/tmp removed.

---

## (4) Accidental Post/Publish / Spend Risks

1. **No publish in this code** — `render_song_outputs` returns status; op only sets post to `READY`. Cost exposure is ffmpeg compute only. OK.
2. **`-crf 17 -preset superfast`** — high bitrate, CPU-heavy. Two parallel `ffmpeg` render 4K frames at 24fps. If song is 900s (LONG_MAX_SEC), long render is 21,600 frames, 1920×1080, each frame is a 1.1× upscaled PNG — memory blowup per process: each `big` PNG (2112×1188) ~2MB → ffmpeg holds ~1 frame at a time but still a long process. **No cost risk** beyond compute time.
3. **`ThreadPoolExecutor(max_workers=2)`** — two ffmpeg processes in parallel; if host has 1–2 vCPU, this can starve production. Monitor.
4. **No S3/upload cost** — upload is in `gj.run_queued_jobs` test (mock). Actual uploader not in this PR.
5. **`subprocess.run` without timeout** — an ffmpeg hang (e.g., on a corrupt `png`) blocks forever → job stuck, retries could rack up compute. **Add `timeout=600` to both `subprocess.run` calls.**

### Final answer: Gate 6 is provable if BUG 1 and BUG 2 are fixed before relying on it; BUG 6 (last-line audio cut) should be fixed for correctness; add test 1 and timeout.