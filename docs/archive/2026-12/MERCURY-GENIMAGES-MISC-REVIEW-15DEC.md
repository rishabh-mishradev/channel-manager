# Mercury bulk review — 15 Dec 2026 00:10 IST (26,829 token)

Files: gen_images, hook_rotation, snap_engine, effect_recipe, growth_pack, channel_formats, pacing, real_photo_rules, safe_zones, checklist_ops, dry_run, nightly_pack, ramtech_p0, remotion_render, make_reel

**Code Review — 12 files, real bugs only.**

---

### 1. `pipeline/gen_images.py` — `cloudflare()`
**Bug:** `except Exception:` silently swallows all errors of primary FLUX.2 klein request, then blindly falls back to schnell (square output). User gets 1024×1024, quality gate may catch — but original error hidden.
**Trigger:** any primary API error (auth, timeout, 4xx/5xx)
**Severity:** High (silent failure + quality downgrade)
**Line:** `except Exception:` (in `cloudflare`)
**Fix:** `except Exception as e: log/raise RuntimeError(f"CF primary fail: {e}") from e` — never mask.

---

### 2. `pipeline/nightly_pack.py` — history without Supabase
**Bug:** When `history`/`hook_history` not provided from Supabase state, dedupe only uses repo-local `prompt_history.json` which is NOT saved back to repo on CI runs — repeated nightly runs reuse same hashes → same topics/prompts.
**Trigger:** CI cron without Supabase secrets
**Severity:** High (quota/credit waste + repeat content)
**Line:** `"historySource": history_source or ("supabase-state" if from_state else "repo-file-local")`
**Fix:** Require Supabase state for production nightly; otherwise **fail loudly** with instructions instead of proceeding with local-only.

---

### 3. `pipeline/gen_images.py` — `pollinations()`
**Bug:** If 402 on attempt 0, `_last_pollinations = 0.0` → but then loops; if 2nd attempt also 402 → `raise` propagates (correct). However `time.sleep(min(float(retry) if retry else 46, 90))` may fail if `Retry-After` is non-numeric (e.g., HTTP date string) → ValueError / crash.
**Trigger:** 402 with non-numeric `Retry-After`
**Severity:** Medium (crash on malformed header)
**Line:** `time.sleep(min(float(retry) if retry else 46, 90))`
**Fix:** Wrap float conversion in try/except, else use default 46.

---

### 4. `pipeline/checklist_ops.py` — `channel_plan()`
**Bug:** `layout = check_layout({"title": (60,280,760,160), "caption": (60,1240,760,140)})` hardcodes same zones regardless of channel — for ramtech/editing different safe zones may be required.
**Trigger:** every `channel_plan` call
**Severity:** Medium (wrong-channel data / layout validation unreliable)
**Line:** `layout = check_layout({"title": (60, 280, 760, 160), "caption": (60, 1240, 760, 140)})`
**Fix:** Pass channel-specific zones (e.g., `check_layout(..., channel=channel)`) or derive from `FORMAT_RULES`.

---

### 5. `pipeline/remotion_render.py` — `render()`
**Bug:** `cmd = ["npx", "remotion", ...]` — if `node_modules` not found, status check handles; but if `npx` missing (node not installed) → `subprocess.run` raises FileNotFoundError, unhandled → crash.
**Trigger:** `node` installed but `npx` unavailable or PATH issues.
**Severity:** Low (crash)
**Line:** `r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=timeout)`
**Fix:** Add `shutil.which("npx")` check in `status()` and fail early.

---

### Top-5 Priority
1. **Cloudflare silent fallback** — masks primary failure, wrong output path.
2. **Nightly dedupe missing without Supabase** — repeated prompts/quota drain.
3. **Pollinations Retry-After parse crash** — robust header handling.
4. **Wrong channel layout zones** — validation lying to user.
5. **Remotion npx missing crash** — early check needed.

Baki files — snap_engine, effect_recipe, pacings, real_photo_rules, safe_zones, dry_run, make_reel, hook_rotation, growth_pack, channel_formats, ramtech_p0 — koi pakka real bug nahi mila. Review complete.
## Muse verification (code grep)
- gen_images.py:54 except Exception -> schnell fallback, error chhupa: VERIFIED
- gen_images.py:103 float(Retry-After) bina try: VERIFIED (non-numeric header = ValueError)
- checklist_ops.py:39 hardcoded layout zones har channel ke liye: VERIFIED
- remotion_render.py:27 sirf node check, 45 npx bina which-check, 62 subprocess.run: VERIFIED
- nightly_pack.py:130-131 repo-file-local historySource: VERIFIED (Supabase bina dedupe local-only)
- Posting-gate bypass: nahi mila. Kuch post nahi hua.
