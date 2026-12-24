# Mercury fix drafts batch-4 (15 Dec 2026, 01:40 IST jaanch)

Mercury total 14,253 token. Drafts only — kuch apply/post nahi hua, posting taale band.

## Muse verification (code mein jaancha)
- Teeno defect asal code mein pakke: backgrounds hero/borrowed _hero_variants bina try/except (reel_factory ~1136/1142), script_lines editing fallback history chhodta + topic update nahi (~511), gen_images float(Retry-After) bina guard + cloudflare except Exception chup-chaap schnell fallback.
- Patch disha teeno sahi. B mein hist reuse se fallback pick pehle pick jaisa hi hoga (same seed+hist) — topic/lines mismatch khatm, yahi chahiye.
- Mercury test sketches mein galtiyaan: backgrounds(job, out_dir) signature galat (asal job, n_lines, out_dir), patch path pipeline.reel_factory jabki tests reel_factory import karte hain; B test assert_called_once galat (pick_next do baar chalta hai) aur job mein channel/lines keys gayab; C sleep assert_called_once throttle-sleep se toot sakta hai, cloudflare test mein env keys set nahi.
- Mercury se chooka: corrupt hero har line par dobara try hoga (failure cache nahi), Retry-After negative par wait 0 ho jayega (pacing ke liye default 46 behtar).

---

I reviewed the three reported defects against the provided snippets. All three are confirmed. Below are minimal patches, unit-test sketches, and risk notes. Posting code is not touched.

---

## Defect A — corrupted hero/borrowed cached photo crashes `backgrounds()`

### Confirm
`pipeline/reel_factory.py` lines 1135-1143 call `_hero_variants(hero, ...)` and `_hero_variants(borrowed, ...)` outside any `try/except`. The per-line generated-photo path at lines 1126-1132 already has the proper error/fallback pattern, so a corrupt hero/borrowed image will crash the whole `backgrounds()` render instead of falling back to a drawn scene.

### Patch

```diff
--- a/pipeline/reel_factory.py
+++ b/pipeline/reel_factory.py
@@ -1132,14 +1132,28 @@
         else:
             # aakhiri sahara: hero photo cache -> borrowed photo -> drawn
             if os.path.exists(hero) and os.path.getsize(hero) > 20000:
-                imgs.append(_hero_variants(hero, 1, start=i)[0])
-                src = "hero-photo (cached fallback)"
+                try:
+                    imgs.append(_hero_variants(hero, 1, start=i)[0])
+                    src = "hero-photo (cached fallback)"
+                except Exception as e:
+                    errs.append(f"line{i+1} hero photo khuli nahi: {e}")
+                    imgs.append(_fallback_scene(kind, i, n_lines))
+                    src = "drawn-fallback (photo fail)"
             else:
                 if borrowed is None:
                     borrowed = _borrowed_hero(job, out_dir) or ""
                 if borrowed:
-                    imgs.append(_hero_variants(borrowed, 1, start=i)[0])
-                    src = f"hero-photo (borrowed {os.path.basename(borrowed)} fallback)"
+                    try:
+                        imgs.append(_hero_variants(borrowed, 1, start=i)[0])
+                        src = f"hero-photo (borrowed {os.path.basename(borrowed)} fallback)"
+                    except Exception as e:
+                        errs.append(f"line{i+1} borrowed photo khuli nahi: {e}")
+                        imgs.append(_fallback_scene(kind, i, n_lines))
+                        src = "drawn-fallback (photo fail)"
                 else:
                     imgs.append(_fallback_scene(kind, i, n_lines))
                     src = "drawn-fallback"
```

The existing `counts[src]` and `label` accumulation already handles the new `src` values correctly.

### Unit tests (sketch)

```python
def test_hero_photo_corrupt_uses_drawn_fallback():
    with patch("pipeline.reel_factory._hero_variants", side_effect=RuntimeError("corrupt")), \
         patch("pipeline.reel_factory._fallback_scene", return_value="drawn") as fb, \
         patch("pipeline.reel_factory.os.path.exists", return_value=True), \
         patch("pipeline.reel_factory.os.path.getsize", return_value=50000), \
         patch("pipeline.reel_factory._borrowed_hero", return_value=""):
        imgs, label = backgrounds(job, out_dir)  # mocked dependencies only

    assert imgs == ["drawn"]
    assert "hero photo khuli nahi" in label
    assert "drawn-fallback (photo fail) x1" in label

def test_borrowed_photo_corrupt_uses_drawn_fallback():
    # Same shape, but os.path.exists(hero) returns False and
    # _borrowed_hero returns a fake path; _hero_variants raises.
    ...
```

### Risk
Low. The fallback already exists for the per-line generated path; this only applies the same pattern to cached hero/borrowed paths. Label counts remain truthful because each fallback source gets its own `src` string.

---

## Defect B — editing fallback drops session history and doesn’t update `job["topic"]`

### Confirm
In `pipeline/reel_factory.py` lines 492-497, the first editing branch uses `hist = variety_history + history` and sets both `job["variety"]` and `job["topic"]`. The fallback at lines 511-515 calls `pick_next(job.get("variety_history"), ...)` only — dropping `history` — and never updates `job["topic"]`. That can produce lines/style inconsistent with the stored topic and can repeat items that should be deduplicated by the passed `history`.

### Patch

```diff
--- a/pipeline/reel_factory.py
+++ b/pipeline/reel_factory.py
@@ -511,7 +511,10 @@
     if job["kind"] == "editing":
         import framewala_variety
-        pick = framewala_variety.pick_next(
-            job.get("variety_history"), seed=job.get("id", ""))
+        pick = framewala_variety.pick_next(hist, seed=job.get("id", ""))
+        job["topic"] = (f"FrameWala {pick['label']} editing, "
+                        f"effect {pick['effect']}, reference "
+                        f"{pick['reference']}, song {pick['song_mood']}")
         job["variety"] = pick
         return list(pick["lines"]), f"framewala-variety:{pick['style']}"
```

`hist` is guaranteed to exist here because the fallback is only reached when the earlier `if job["kind"] == "editing":` block executed.

### Unit tests (sketch)

```python
def test_editing_fallback_uses_full_history_and_updates_topic():
    job = {"kind": "editing", "variety_history": ["old"], "id": "abc"}
    fake_pick = {
        "label": "L", "effect": "E", "reference": "R",
        "song_mood": "S", "lines": ["l1", "l2"], "style": "STYLE",
    }
    with patch("dynamic_prompt_engine.generate", side_effect=RuntimeError("boom")), \
         patch("framewala_variety.pick_next", return_value=fake_pick) as pick:
        lines, src = script_lines(job, history=["new"])

    assert lines == ["l1", "l2"]
    assert src == "framewala-variety:STYLE"
    pick.assert_called_once_with(["old", "new"], seed="abc")
    assert job["topic"] == "FrameWala L editing, effect E, reference R, song S"
```

### Risk
Low. The fallback now matches the first branch’s history semantics and topic behavior. No posting code is involved.

---

## Defect C — `pollinations()` unguarded Retry-After; `cloudflare()` hides primary error

### Confirm
- `pipeline/gen_images.py` line 103: `float(retry)` raises `ValueError` on non-numeric `Retry-After`, masking the 402 condition.
- `pipeline/gen_images.py` lines 54-58: `except Exception:` swallows every primary `cloudflare()` failure and silently falls back to FLUX.1-schnell. Auth/quota failures are hidden, and if the fallback also fails, the raised error only reflects the fallback.

### Patch

```diff
--- a/pipeline/gen_images.py
+++ b/pipeline/gen_images.py
@@ -98,9 +98,16 @@
         except urllib.error.HTTPError as e:
             _last_pollinations = time.time()
             if e.code == 402 and attempt == 0:
                 # 402 paisa nahi, pacing hai: Retry-After tak ruko
                 retry = e.headers.get("Retry-After") if e.headers else None
-                time.sleep(min(float(retry) if retry else 46, 90))
+                wait = 46
+                if retry:
+                    try:
+                        parsed = float(retry)
+                        if parsed == parsed:  # not NaN
+                            wait = min(max(parsed, 0), 90)
+                    except (ValueError, TypeError):
+                        pass
+                time.sleep(wait)
                 _last_pollinations = 0.0
                 continue
             raise
```

```diff
--- a/pipeline/gen_images.py
+++ b/pipeline/gen_images.py
@@ -36,16 +36,23 @@
     base = f"https://api.cloudflare.com/client/v4/accounts/{acc}/ai/run/"
+    primary_err = None
     try:
         boundary = "----channelmanagerphoto"
         body = b""
         for k, v in (("prompt", prompt), ("width", str(w)),
                      ("height", str(h)), ("seed", str(seed))):
             body += (f"--{boundary}\r\nContent-Disposition: form-data; "
                      f'name="{k}"\r\n\r\n{v}\r\n').encode()
         body += f"--{boundary}--\r\n".encode()
         req = urllib.request.Request(
             base + "@cf/black-forest-labs/flux-2-klein-4b", data=body,
             headers={"Authorization": f"Bearer {tok}",
                      "Content-Type": f"multipart/form-data; boundary={boundary}"})
         with urllib.request.urlopen(req, timeout=180) as r:
             data = r.read()
         return base64.b64decode(json.loads(data)["result"]["image"])
-    except Exception:
+    except Exception as e:
+        primary_err = e
+    try:
         data, _ = _post(base + "@cf/black-forest-labs/flux-1-schnell",
                         {"prompt": prompt, "steps": 8, "seed": seed},
                         {"Authorization": f"Bearer {tok}"})
         return base64.b64decode(json.loads(data)["result"]["image"])
+    except Exception as fb_err:
+        primary_desc = getattr(primary_err, "code", None)
+        primary_desc = f"HTTP {primary_desc}" if primary_desc else type(primary_err).__name__
+        raise RuntimeError(
+            f"cloudflare primary route failed ({primary_desc}); "
+            f"schnell fallback failed ({type(fb_err).__name__}: {fb_err})"
+        ) from fb_err
```

No token/header material is included in the error message.

### Unit tests (sketch)

```python
def test_pollinations_invalid_retry_after_uses_default_wait():
    with patch("pipeline.gen_images.time.sleep") as sleep, \
         patch("pipeline.gen_images.urllib.request.urlopen",
               side_effect=[httperror_402("not-a-number"), fake_response(b"data")]):
        assert pollinations("x") == b"data"
    sleep.assert_called_once_with(46)

def test_pollinations_numeric_retry_after_is_clamped_to_90():
    with patch("pipeline.gen_images.time.sleep") as sleep, \
         patch("pipeline.gen_images.urllib.request.urlopen",
               side_effect=[httperror_402("300"), fake_response(b"data")]):
        pollinations("x")
    sleep.assert_called_once_with(90)

def test_cloudflare_fallback_failure_preserves_primary_error():
    with patch("pipeline.gen_images.urllib.request.urlopen",
               side_effect=urllib.error.HTTPError(url, 402, "quota", hdrs, None)), \
         patch("pipeline.gen_images._post", side_effect=RuntimeError("fallback fail")):
        with pytest.raises(RuntimeError) as exc:
            cloudflare("prompt")
    assert "HTTP 402" in str(exc.value)
    assert "fallback fail" in str(exc.value)
    assert "Bearer" not in str(exc.value)
```

### Risk
Low. Pollinations behavior is unchanged except safer wait calculation. Cloudflare still falls back to schnell on primary failure; only failure reporting is improved. No new network calls or routes are introduced.

---

No posting locks were opened or modified.