# Mercury Phase 4 WP2d + WP2e Draft — 15 Dec 2026

Design-only lane (`docs/MERCURY-PHASE4-APPLY-PLAN-15DEC.md` Step 0 ke bahar):
WP2d `backgrounds()` snap missing-photo par `SnapPhotoUnavailable` raise + WAIT
mapping, WP2e cache provenance sidecar. Mercury round 1 (35,082 token) mein
chook pakdi: song_video caller chain galat (WAIT sirf render_with_meta par),
snap success par label counts khaali, quality_gate mein "snap" kind invent,
generated sidecar verify nahi, bool dims, sha exception crash. Corrected
round asal code ke saath (33,686 token), poora draft neeche.

## Muse verification — /tmp copy par splice, offline probe 17/17 PASS

Asal pipeline apply NAHI kiya (Phase 3 apply batch chal raha hai). Draft ko
`/tmp/wp2de_copy/pipeline` par splice karke probe chalaya, zero network:
generate sidecar (poora sha256, model unknown, source generated), sidecar
write fail par image+route+sidecar teeno rollback, missing saari lines
[1,2,3] quota_like ke saath, cached prov label counts x2, legacy backfill
(source legacy-route-file), draft-route/route-unknown raise, sidecar
symlink/malformed/bool-dims/sha-mismatch reject, generated sidecar verify
fail = missing, ramtech/editing mockup branch barkarar, WAIT helper +
snap_plan, dono call site (song_video + render_with_meta), force=1 par
generate fail = raise purani cache istemal nahi. Sab PASS.

Splice par ek sudhaar: Mercury ke SNAP_KINDS mein "snap" gayab tha, wapas
joda (KNOWN_KINDS mein hai). Dhyaan: kind "snap" par `line_prompt` asal code
mein pehle se "unknown line scene kind" deta hai — draft mein woh exception
missing-photo WAIT ban jata hai, crash nahi; apply par snap kind ka scene
mapping alag se tay karna hoga.

## Apply-ready hai ya nahi

Draft ke roop mein apply-ready hai, shartein: (1) Phase 3 apply batch khatm
hone ke baad asal file dobara padh kar splice, andha copy nahi; (2) apply ke
baad repo tests + naya probe test file; (3) pehli asal run par legacy cache
backfill hoga, label mein "(legacy prov)" dikhega — P4-D provenance tabhi
poora jab saari photo generated sidecar wali hon. Live provider jaanch NOT
VERIFIED. Kuch post/deploy/push/network/secrets nahi, posting taale band.

## Agla gap

WP1 blocked-path snap_plan propagation, phir apply plan Step 1 (WP5–8).

---

# WP2d/WP2e — Corrected Full Draft (Round 2)

## Corrections from Round 1

| # | Round-1 mistake | Fix |
|---|---|---|
| 1 | WAIT mapping only at `rf.render_with_meta`; song chain misread | `song_video.render_song_outputs` **and** `rf.render_with_meta` both get shared `_snap_wait_response` helper in `_run_reel` |
| 2 | `if snap_mode: continue` before `counts[src]` → empty label | count increment moved before snap continue |
| 3 | `quality_gate` modified to accept `"snap"` | `quality_gate` untouched — render kind always one of 5 existing; probe 9 removed |
| 4 | `os.path.exists` gate → broken symlink backfill confusion | `_verify_cached_line_photo` returns explicit `"sidecar missing"` vs `"sidecar is symlink"` vs `"sidecar malformed/invalid"`; backgrounds backfills **only** when reason == `"sidecar missing"` |
| 5 | generated photo sidecar not verified | after `gen_images.generate()` returns, snap mode verifies sidecar sha/route/dims/source; failure → missing line |
| 6 | bool width/height not rejected (`isinstance(True,int)` is True) | explicit bool rejection for width, height, version, bytes |
| 7 | `_file_sha256_hex` can raise; `_image_portrait_dims` no decompression-bomb guard | wrap with try/except → False + reason; set `Image.MAX_IMAGE_PIXELS = 90_000_000` |
| 8 | legacy sidecar missing `"source"` | `"source": "legacy-route-file"` in backfill, `"source": "generated"` in generate; verification requires source ∈ {generated, legacy-route-file} |
| 9 | exception reasons no line numbers | formatted `f"line{i+1}: {reason}"` |
| 10 | probe list missing critical cases | expanded to 17 probes (below) |

---

## (A) Design decisions

### WP2d — no hero/borrowed/drawn fallback for snap content

1. **`SnapPhotoUnavailable` is a dedicated exception** raised by `backgrounds()` for snap kinds (`song`, `shayari`, `bakchodi`). RamTech/editing keep existing screenshots/mockup fallbacks untouched.
2. **All lines are checked before raising.** Missing line numbers are collected in one pass. The exception carries `kind`, sorted `missing`, scrubbed `reasons` (each prefixed `lineN: …`), and `quota_like`.
3. **No pointless network calls when a route is known invalid.** Cached files whose `.route` is `pollinations`, `ovh-sdxl`, or `route-unknown` are rejected immediately without regeneration attempts.
4. **`quality_gate()` is NOT modified.** It remains exact as in the current codebase — accepted kinds are only `song`, `shayari`, `bakchodi`, `editing`, `ramtech`. The render kind in `backgrounds()` is always one of those five; `snap` never reaches `quality_gate` as a kind.
5. **WAIT mapping lives in `_run_reel()` at BOTH call sites**, via shared helper `_snap_wait_response(e, job)`:
   - `song_video.render_song_outputs(job, lines, out_dir, audio_path)` — song branch (line ~874)
   - `rf.render_with_meta(job, lines, out_dir)` — shayari/bakchodi/editing/ramtech branch
   The helper preserves `snap_plan` when present.
6. **`song_video.render_song_outputs` and `rf.render_with_meta` do NOT catch `SnapPhotoUnavailable`.** They let it propagate naturally to `_run_reel()`. No changes inside `song_video.py` needed.
7. **Per-line src counts accumulate in snap mode too.** The label always shows `per-line photo: <src> x<count>, …`.

### WP2e — provenance sidecar

1. `gen_images.generate()` writes `.json` sidecar next to every successful image.
   Schema:
   ```json
   {
     "version": 1,
     "route": "cloudflare",
     "model": "unknown",
     "width": 768,
     "height": 1344,
     "sha256": "<full 64-hex sha256 of image bytes>",
     "bytes": 123456,
     "prompt_sha256": "<sha256 of final prompt string>",
     "seed": 42,
     "created_at": "2026-01-01T00:00:00+00:00",
     "source": "generated"
   }
   ```
2. **Model is never hardcoded.** A route function can expose `_provenance_model` or `_MODEL`; otherwise `"unknown"`.
3. **Sidecar write participates in existing backup/rollback.** Image, route, sidecar written via `_replace_with_backup`; any failure triggers `_rollback_backups` restoring all three.
4. **Cached photo verification requires:**
   - sidecar exists, is a regular file, not a symlink, ≤128 KB, valid JSON
   - sidecar route == `.route`
   - `.route` ∈ `PHOTO_QUALITY_ROUTES`
   - `sha256` matches actual file bytes
   - `width`/`height` are non-bool ints; `width < height`; match actual image dimensions
   - version is non-bool int == 1
   - source ∈ {`"generated"`, `"legacy-route-file"`}
5. **Legacy caches:** if `.route` ∈ {cloudflare, zhipu} and sidecar is truly ` (not symlink, not malformed), we accept and backfill with `"source": "legacy-route-file"`, `prompt_sha256: null`, `seed: null`. If sidecar exists but is invalid → hard fail, no overwrite.
6. **Generated photos:** after `gen_images.generate()` returns, snap mode verifies the new sidecar (same `_verify_cached_line_photo` function). Failure → that line is treated as missing.
7. ImagesDraft routes** (`pollinations`, `ovh-sdxl`, `route-unknown`, `hero-photo`, `borrowed`, `drawn`) are always hard fails for snap kinds.

---

## (B) Exact patches

### 1. `pipeline/reel_factory.py`

#### Add helpers + exception before `backgrounds()`

```python
SNAP_KINDS = ("song", "shayari", "bakchodi")
_PHOTO_SIDECAR_MAX_BYTES = 128 * 1024
_MAX_IMAGE_PIXELS = 90_000_000


class SnapPhotoUnavailable(Exception):
    def __init__(self, kind, missing, reasons, quota_like=False):
        self.kind = kind
        self.missing = sorted(set(missing))
        self.reasons = list(reasons)
        self.quota_like = bool(quota_like)
        super().__init__(
            f"SnapPhotoUnavailable(kind={kind!r}, missing={self.missing})"
        )


def _looks_like_quota(text):
    low = str(text).lower()
    return any(
        token in low
        for token in (
            "429", "quota", "rate limit", "too many requests",
            "capacity", "busy", "overloaded", "try again later",
        )
    )


def _read_provenance_sidecar(sidecar_path):
    import json

    if not os.path.isfile(sidecar_path) or os.path.islink(sidecar_path):
        return None
    try:
        if os.path.getsize(sidecar_path) > _PHOTO_SIDECAR_MAX_BYTES:
            return None
        with open(sidecar_path, "r", encoding="utf-8") as f:
            obj = json.load(f)
    except Exception:
        return None
    return obj if isinstance(obj, dict) else None


def _file_sha256_hex(path):
    import hashlib

    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _image_portrait_dims(path):
    from PIL import Image

    old = Image.MAX_IMAGE_PIXELS
    Image.MAX_IMAGE_PIXELS = _MAX_IMAGE_PIXELS
    try:
        with Image.open(path) as im:
            return im.size
    finally:
        Image.MAX_IMAGE_PIXELS = old


def _verify_cached_line_photo(line_path, route, allowed_routes):
    sidecar_path = line_path + ".json"

    if not os.path.lexists(sidecar_path):
        return False, "sidecar missing"
    if os.path.islink(sidecar_path):
        return False, "sidecar is symlink"

    obj = _read_provenance_sidecar(sidecar_path)
    if obj is None:
        return False, "sidecar malformed/invalid"

    if route not in allowed_routes:
        return False, "route not photo-quality"

    ver = obj.get("version")
    if isinstance(ver, bool) or ver != 1:
        return False, "sidecar version unsupported"

    if obj.get("route") != route:
        return False, "sidecar route mismatch"

    if obj.get("source") not in ("generated", "legacy-route-file"):
        return False, "sidecar source unknown"

    expected_sha = obj.get("sha256")
    try:
        actual_sha = _file_sha256_hex(line_path)
    except Exception:
        return False, "photo unreadable"
    if not isinstance(expected_sha, str) or expected_sha.lower() != actual_sha.lower():
        return False, "sha256 mismatch"

    w = obj.get("width")
    h = obj.get("height")
    if isinstance(w, bool) or isinstance(h, bool):
        return False, "sidecar dims invalid"
    if not isinstance(w, int) or not isinstance(h, int):
        return False, "sidecar dims invalid"
    if w <= 0 or h <= 0 or not (w < h):
        return False, "sidecar not portrait"

    try:
        iw, ih = _image_portrait_dims(line_path)
    except Exception:
        return False, "photo khuli nahi"

    if iw != w or ih != h:
        return False, "dims mismatch"
    if iw >= ih:
        return False, "actual image not portrait"

    b = obj.get("bytes")
    if isinstance(b, bool) or not isinstance(b, int) or b <= 0:
        return False, "sidecar bytes invalid"
    try:
        actual_size = os.path.getsize(line_path)
    except OSError:
        return False, "photo size unreadable"
    if b != actual_size:
        return False, "bytes mismatch"

    return True, ""


def _backfill_cached_line_photo(line_path, route, allowed_routes):
    import json
    import time
    from datetime import datetime, timezone

    if route not in allowed_routes:
        return False, "route not photo-quality"

    sidecar_path = line_path + ".json"
    if os.path.lexists(sidecar_path):
        return False, "sidecar already exists"
    if os.path.islink(sidecar_path):
        return False, "sidecar symlink exists"

    try:
        digest = _file_sha256_hex(line_path)
        size = os.path.getsize(line_path)
        iw, ih = _image_portrait_dims(line_path)
    except Exception:
        return False, "photo unreadable"

    if not (iw < ih):
        return False, "not portrait"

    payload = {
        "version": 1,
        "route": route,
        "model": "unknown",
        "width": iw,
        "height": ih,
        "sha256": digest,
        "bytes": size,
        "prompt_sha256": None,
        "seed": None,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": "legacy-route-file",
    }

    tmp = sidecar_path + f".tmp.{os.getpid()}.{time.time_ns()}"
    try:
        with open(tmp, "x", encoding="utf-8") as f:
            json.dump(payload, f, sort_keys=True, separators=(",", ":"))
        os.replace(tmp, sidecar_path)
    except Exception as exc:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        return False, f"sidecar backfill write fail: {_scrub_secrets(str(exc))[:200]}"
    return True, ""
```

#### Replace snap-relevant part of `backgrounds()`

Keep `ramtech` and `editing` branches exactly as they are now. Replace from `safe_job_id = ...` through the final `return imgs, label` with:

```python
    safe_job_id = _safe_id(job)
    assets = os.path.join(out_dir, "assets")
    os.makedirs(assets, exist_ok=True)
    force = os.environ.get("REEL_FACTORY_FORCE_IMAGE") == "1"
    no_net = os.environ.get("REEL_FACTORY_NO_NET") == "1"
    hero = os.path.join(assets, f"{safe_job_id}-photo-hero.jpg")
    borrowed = None

    imgs, counts, errs = [], {}, []

    snap_mode = kind in SNAP_KINDS
    missing_lines = []
    missing_reasons = []
    allowed_routes = set()

    if snap_mode:
        import gen_images as _gen_images
        allowed_routes = set(_gen_images.PHOTO_QUALITY_ROUTES)

    for i in range(n_lines):
        line_path = os.path.join(
            assets, f"{safe_job_id}-photo-line{i + 1}.jpg")
        have = (_safe_image_file(line_path)
                and os.path.getsize(line_path) > 20000)
        src = None
        missing_for_line = None

        if have and not force:
            route_file = line_path + ".route"
            route = _read_route_safe(route_file) or "route-unknown"

            if not snap_mode:
                src = f"cached-line-photo via {route}"
            elif route in allowed_routes:
                ok, why = _verify_cached_line_photo(
                    line_path, route, allowed_routes)
                if ok:
                    src = f"cached-line-photo via {route} (prov)"
                elif why == "sidecar missing":
                    ok_back, why_back = _backfill_cached_line_photo(
                        line_path, route, allowed_routes)
                    if ok_back:
                        src = (
                            f"cached-line-photo via {route} "
                            "(legacy prov)"
                        )
                    else:
                        missing_for_line = (
                            f"cached photo backfill fail via {route}: "
                            f"{why_back}"
                        )
                else:
                    missing_for_line = (
                        f"cached photo verify fail via {route}: {why}"
                    )
            else:
                if route in ("pollinations", "ovh-sdxl"):
                    missing_for_line = f"cached draft route {route}"
                elif route == "route-unknown":
                    missing_for_line = "cached line-photo route-unknown"
                else:
                    missing_for_line = f"cached route {route} not photo-quality"

        elif not no_net:
            try:
                import gen_images
                route = gen_images.generate(
                    line_prompt(kind, i), line_path,
                    seed=200 + i * 17 + len(safe_job_id))
                if route in ("pollinations", "ovh-sdxl"):
                    raise RuntimeError(f"draft route {route} used")
                if snap_mode:
                    ok_gen, why_gen = _verify_cached_line_photo(
                        line_path, route, allowed_routes)
                    if not ok_gen:
                        raise RuntimeError(
                            f"generated sidecar verify fail: {why_gen}")
                src = f"generated-line-photo via {route} (prov)"
            except Exception as e:
                errs.append(_scrub_secrets(
                    f"line{i + 1}: {type(e).__name__}: {e}")[:300])
                if snap_mode:
                    missing_for_line = _scrub_secrets(
                        f"generation fail: {type(e).__name__}: {e}"
                    )[:300]

        if snap_mode and missing_for_line is None and src is None:
            missing_for_line = "photo unavailable"

        if snap_mode and missing_for_line is not None:
            missing_lines.append(i + 1)
            missing_reasons.append(f"line{i + 1}: {missing_for_line}")
            continue

        if src is not None:
            try:
                imgs.append(_hero_variants(line_path, 1, start=i)[0])
            except Exception as e:
                errs.append(_scrub_secrets(
                    f"line{i + 1} photo khuli nahi: "
                    f"{type(e).__name__}: {e}")[:300])
                if snap_mode:
                    missing_lines.append(i + 1)
                    missing_reasons.append(
                        f"line{i + 1}: photo khuli nahi: "
                        f"{type(e).__name__}: {e}"
                    )
                    continue
                imgs.append(_fallback_scene(kind, i, n_lines))
                src = "drawn-fallback (photo fail)"

        elif not snap_mode:
            if _safe_image_file(hero) and os.path.getsize(hero) > 20000:
                imgs.append(_hero_variants(hero, 1, start=i)[0])
                src = "hero-photo (cached fallback)"
            else:
                if borrowed is None:
                    borrowed = _borrowed_hero(job, out_dir) or ""
                if borrowed:
                    imgs.append(_hero_variants(borrowed, 1, start=i)[0])
                    basename = os.path.basename(borrowed)
                    src = f"hero-photo (borrowed {basename} fallback)"
                else:
                    imgs.append(_fallback_scene(kind, i, n_lines))
                    src = "drawn-fallback"

        if src is not None:
            counts[src] = counts.get(src, 0) + 1

        if snap_mode:
            continue

    if missing_lines:
        unique = sorted(set(missing_lines))
        reasons = []
        seen = set()
        for idx, ln in enumerate(missing_lines):
            if ln not in seen:
                seen.add(ln)
                reasons.append(missing_reasons[idx])
        quota_like = any(_looks_like_quota(r) for r in reasons)
        raise SnapPhotoUnavailable(kind, unique, reasons, quota_like=quota_like)

    label = "per-line photo: " + ", ".join(
        f"{key} x{count}" for key, count in sorted(counts.items()))
    if errs:
        label += " | router errors: " + " ; ".join(errs)[:300]
    return imgs, label
```

**`quality_gate()` is NOT modified.** No kind list, no `bg_source` branch changes.

---

### 2. `pipeline/gen_images.py`

#### Add helper above `generate()`

```python
def _route_provenance_model(name, fn):
    model = getattr(fn, "_provenance_model", None)
    if model is None:
        model = getattr(fn, "_MODEL", None)
    if isinstance(model, str) and model.strip():
        return model.strip()
    return "unknown"
```

#### Replace `generate()`

```python
def generate(prompt, out_path, seed=42):
    """Try each free route in order; save first success. Returns route name."""
    if isinstance(prompt, bool) or not isinstance(prompt, str):
        raise TypeError("prompt must be str")
    if not prompt.strip():
        raise ValueError("prompt must not be blank")
    _reject_control(prompt)
    if isinstance(out_path, bool) or not isinstance(out_path, str):
        raise TypeError("out_path must be str")
    if not out_path.strip():
        raise ValueError("out_path must not be blank")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise TypeError("seed must be int")

    prompt = ensure_real_photo_prompt(prompt)
    _reject_control(prompt)

    errors = []
    backups = {}
    route_path = out_path + ".route"
    sidecar_path = out_path + ".json"

    for name, fn in ROUTES:
        if name in ("pollinations", "ovh-sdxl") and \
                os.environ.get("REEL_FACTORY_DRAFT_ROUTES") != "1":
            errors.append(f"{name}: draft route band "
                          "(REEL_FACTORY_DRAFT_ROUTES=1 bina nahi)")
            continue
        if name in _dead_routes:
            errors.append(f"{name}: skipped (permanent failure this run)")
            continue

        try:
            data = fn(prompt, seed=seed)
            _check_image(data)

            try:
                from PIL import Image
                import io as _io
                with Image.open(_io.BytesIO(data)) as im:
                    width, height = im.size
            except Exception as exc:
                raise ValueError("image dimension read fail") from exc

            import hashlib
            import json
            from datetime import datetime, timezone

            payload = {
                "version": 1,
                "route": name,
                "model": _route_provenance_model(name, fn),
                "width": width,
                "height": height,
                "sha256": hashlib.sha256(data).hexdigest(),
                "bytes": len(data),
                "prompt_sha256": hashlib.sha256(
                    prompt.encode("utf-8")
                ).hexdigest(),
                "seed": seed,
                "created_at": datetime.now(timezone.utc).isoformat(
                    timespec="seconds"
                ),
                "source": "generated",
            }
            encoded = json.dumps(
                payload, sort_keys=True, separators=(",", ":")
            ).encode("utf-8")

            _replace_with_backup(out_path, data, backups)
            _replace_with_backup(route_path, name.encode("utf-8"), backups)
            _replace_with_backup(sidecar_path, encoded, backups)

        except Exception as exc:
            _rollback_backups(backups)
            errors.append(f"{name}: {_redact_exc(exc)}")
            if _is_permanent(exc):
                _dead_routes.add(name)
            continue

        for bak in backups.values():
            if bak is not None:
                try:
                    os.unlink(bak)
                except OSError:
                    pass
        return name

    raise RuntimeError("all routes failed: " + " | ".join(errors))
```

---

### 3. `pipeline/generation_jobs.py`

#### Add shared WAIT helper (near `_waiting` / `_blocked` helpers)

```python
def _snap_wait_response(e, job):
    """SnapPhotoUnavailable -> WAITING_FOR_FREE_QUOTA with snap_plan."""
    line_part = "lines " + ", ".join(str(x) for x in e.missing)
    reason_part = "; ".join(str(x) for x in e.reasons)
    if not reason_part:
        reason_part = "photo unavailable"
    wajah = f"snap photo unavailable: {line_part} | {reason_part}"[:500]
    out = _waiting("WAITING_FOR_FREE_QUOTA", wajah)
    if isinstance(job.get("snap_plan"), dict):
        out["snap_plan"] = job["snap_plan"]
    return out
```

#### Song call site (`kind == "song"`, line ~874)

Replace:

```python
        try:
            meta = song_video.render_song_outputs(job, lines, out_dir, audio_path)
        except Exception as e:
            return _blocked("song_video render crash: " + _safe_err(e))
```

with:

```python
        try:
            meta = song_video.render_song_outputs(job, lines, out_dir, audio_path)
        except rf.SnapPhotoUnavailable as e:
            return _snap_wait_response(e, job)
        except Exception as e:
            return _blocked("song_video render crash: " + _safe_err(e))
```

#### Non-song call site (`rf.render_with_meta`)

Replace:

```python
        try:
            meta = rf.render_with_meta(job, lines, out_dir)
        except Exception as e:
            return _blocked("render_with_meta crash: " + _safe_err(e))
```

with:

```python
        try:
            meta = rf.render_with_meta(job, lines, out_dir)
        except rf.SnapPhotoUnavailable as e:
            return _snap_wait_response(e, job)
        except Exception as e:
            return _blocked("render_with_meta crash: " + _safe_err(e))
```

(If the non-song call site passes additional kwargs — e.g. `audio_path=...` — keep them unchanged.)

---

### 4. `pipeline/song_video.py`

**No code change.** `render_song_outputs` calls `rf.backgrounds()`; `SnapPhotoUnavailable` propagates naturally to `_run_reel()` where the WAIT mapping handles it.

---

## (C) Offline probe list

All probes use fake `gen_images.generate` or fake routes, temp dirs, and real small PIL JPEGs. No network. **Probe 9 from round 1 (quality_gate snap) is removed.**

1. `test_generate_writes_sidecar`
   - Fake route returns a valid portrait JPEG.
   - Assert `out_path`, `.route`, `.json` exist.
   - Assert sidecar has matching `sha256`, `width`, `height`, `seed`, `prompt_sha256`, `created_at`, and `"source": "generated"`.

2. `test_generate_rollback_when_sidecar_write_fails`
   - Pre-create old image, old route, old sidecar.
   - Monkeypatch `_replace_with_backup` to raise only when destination ends with `.json`.
   - Assert `generate()` raises; old image, route, sidecar unchanged.

3. `test_generate_model_is_not_hardcoded`
   - Route without `_provenance_model` → `"unknown"`.
   - Route with `_provenance_model = "known-model"` → `"known-model"`.

4. `test_backgrounds_snap_missing_collects_all_lines`
   - Fake `gen_images.generate` always raises; kind `"song"`, `n_lines=3`.
   - Assert `SnapPhotoUnavailable.missing == [1, 2, 3]`, reasons are `line1: …`, `line2: …`, `line3: …`.

5. `test_backgrounds_snap_cached_sidecar_ok`
   - Pre-create portrait JPEG + valid sidecar (source=generated) + `.route` = cloudflare.
   - Assert returns normally; label contains `cached-line-photo via cloudflare (prov)` and a count ≥ 1.

6. `test_backgrounds_snap_cached_legacy_backfill`
   - Portrait JPEG + `.route` cloudflare, **no sidecar**.
   - Assert sidecar created; `"source" == "legacy-route-file"`; `prompt_sha256 is None`; `seed is None`; label contains `(legacy prov)`.

7. `test_backgrounds_snap_cached_draft_route_raises`
   - JPEG + `.route` = `pollinations` → `SnapPhotoUnavailable` raised, reason mentions `cached draft route`.

8. `test_sidecar_read_rejects_symlink_malformed_oversize`
   - Symlink sidecar → verify False, reason `sidecar is symlink`.
   - Malformed JSON sidecar → verify False, reason `sidecar malformed/invalid`.
   - Sidecar >128 KB → verify False, reason `sidecar malformed/invalid`.

9. `test_verify_rejects_bool_dims_and_version`
   - Sidecar `width: True`, `height: 1344` → False, `sidecar dims invalid`.
   - Sidecar `version: True` → False, `sidecar version unsupported`.
   - Sidecar `bytes: True` → False, `sidecar bytes invalid`.

10. `test_verify_sha_mismatch`
    - Sidecar with wrong `sha256` → False, `sha256 mismatch`.

11. `test_verify_sidecar_source_unknown`
    - Sidecar with `source: "unknown"` → False, `sidecar source unknown`.

12. `test_backgrounds_snap_label_counts`
    - Two cached lines + one generated line (fake generate writes valid sidecar) → label contains `per-line photo: cached-line-photo via cloudflare (prov) x2, generated-line-photo via cloudflare (prov) x1` (or equivalent count).

13. `test_generated_photo_sidecar_verify_fail_treated_missing`
    - Fake `gen_images.generate` writes photo and `.route` but malformed sidecar.
    - Assert `SnapPhotoUnavailable` raised with reason `generation fail: RuntimeError: generated sidecar verify fail: …`.

14. `test_ramtech_editing_branch_unchanged`
    - kind=`editing`, fake generate raises → label contains `drawn-fallback` (or `mockup` path per existing behavior); no `SnapPhotoUnavailable` raised.
    - Also assert error string `router errors:` appears in label when errs present.

15. `test_force_one_generate_fail_raises_old_cache_not_used`
    - Pre-create valid cached photo with sidecar; set `REEL_FACTORY_FORCE_IMAGE=1`; fake generate raises.
    - Assert `SnapPhotoUnavailable` raised (missing line), proving cache bypassed.

16. `test_generation_jobs_maps_snap_exception_to_wait_song`
    - Monkeypatch `song_video.render_song_outputs` to raise `SnapPhotoUnavailable(kind="song", missing=[2,3], reasons=["line2: photo unavailable","line3: generation fail: OOM"], quota_like=True)`.
    - Run `_run_reel` with job containing `snap_plan`.
    - Assert status `WAITING_FOR_FREE_QUOTA`; `snap_plan` preserved; wajah contains `lines 2, 3`.

17. `test_generation_jobs_maps_snap_exception_to_wait_render_with_meta`
    - Same as 16 but monkeypatch `rf.render_with_meta` to raise.
    - Assert same WAIT behavior.

---

## (D) Caller impact and rollback

- **`backgrounds()` non-snap callers** — RamTech/editing branches unchanged. Fallbacks (hero/borrowed/drawn) remain for non-snap kinds.
- **`backgrounds()` snap callers** — `render_song_outputs` and `render_with_meta` let `SnapPhotoUnavailable` propagate; `_run_reel()` maps both to `WAITING_FOR_FREE_QUOTA` via shared `_snap_wait_response`. `snap_plan` preserved in both paths.
- **`gen_images.generate()` rollback** — image, route, sidecar written through same `_replace_with_backup`/`_rollback_backups`; failure at any point restores all three as a unit.
- **Legacy backfill rollback** — if sidecar write fails, original photo and `.route` untouched; no partial sidecar remains (temp file unlinked).
- **boostquality_gate()`** — untouched; no behavior change.

---

## (E) Not verified

- Exact internals of `_replace_with_backup()` / `_rollback_backups()` / `_backup_file()` are not shown; atomicity is verified by inspection/assumption.
- Full source of `render_song_outputs` and `render_with_meta` is not shown; the design assumes neither has a broad `except Exception` that swallows `SnapPhotoUnavailable`. If either does, a targeted re-raise or WAIT mapping inside that function would be needed.
- No live provider calls, deployments, or pushes were made.
- Cloudflare model identity is intentionally `"unknown"` unless a route function exposes a model constant.