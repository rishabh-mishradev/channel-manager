# Cycle39 — Mercury, 16 Dec 2026 ~02:32 IST (is run ne Cycle38 ke baad khaali Mercury ko diya; 21,703 completion token)

# ⚠️ SIRF DRAFT — APPLY NAHI HUA

**Cycle39: Cycle38 corrected v2 patch ka adversarial pre-apply bug-hunt + exact apply checklist**
— Mercury, 16 Dec 2026 ~03:00 IST

**POSTING_ENABLED=false hamesha. 17 Dec 2026 + owner final OK se pehle kuch post nahi.**

---

## 0. VERDICT (ek line mein)

Cycle38 draft ka **root-cause analysis sahi hai** (production caller missing tha, journal source sahi hai), lekin **implementation mein 8 apply-blocking bugs hain** — sabse bada: `item.get("type")` vs `job_kind(item)` mismatch, `_run_image` return shape UNKNOWN, aur `run_job` early return jo post-processing skip karta hai. **Draft as-is apply karne layak NAHI hai.**

---

## 1. BUG LIST

### 🔴 APPLY-BLOCKING (8)

| # | Bug | Saboot | Ilaaj |
|---|-----|--------|-------|
| **B1** | `item.get("type") == "photo_post"` — `job_kind(item)` ke saath mismatch. Existing dispatch `job_kind` use karta hai, `item["type"]` nahi. Agar `job_kind` "photo_post" return nahi karta, branch kabhi fire nahi hoga. Agar karta hai, to `runners.get("photo_post")` probably None hai — pehle hi fail ho sakta hai | Fact F3: `kind=job_kind(item), runner=runners.get(kind)`; Draft C2: `if item.get("type") == "photo_post"` | `job_kind(item)` ka output verify karo. Agar "photo_post" kind exist nahi karta, to `job_kind` mein add karo ya `runners` registry mein photo_post runner register karo. `item.get("type")` par bharosa mat karo |
| **B2** | `_run_image` return shape UNKNOWN — draft assume karta hai `{"generation_status": "ok", "file": ...}`. Facts ye confirm nahi karte (draft "fact 4" ko galat attribute karta hai — fact 4 seen_hashes ke baare mein hai, `_run_image` return ke nahi). Agar shape alag hai, `_run_photo_post` silently no-op ya crash karega | Fact F1: `_run_image` gen_images se image banata hai — return shape spec nahi hai; Draft C2: `image_result.get("generation_status")`, `image_result.get("file")` | Apply se pehle `_run_image` ka source grep karke return keys confirm karo. Confirm hone tak `_run_photo_post` mat likho |
| **B3** | Circular import risk — `from .channel_formats import render_photo_post` top of generation_jobs.py. Agar channel_formats generation_jobs se import karta hai, circular import hoga | Draft C2: top-level import; channel_formats ka import graph check nahi hua | `grep -n "^import\|^from" pipeline/channel_formats.py` — agar generation_jobs reference hai, to lazy import (function ke andar) ya restructure karo |
| **B4** | `run_job` early return post-processing skip karta hai — `return _run_photo_post(...)` se existing post-render logic (upload, logging, completion marking) bypass hota hai | Draft C2: `return _run_photo_post(item, out_dir, state, image_result)` | Photo_post branch ko early return mat banao — render result ko existing flow mein integrate karo, ya post-processing ko `_run_photo_post` ke baad bhi run hone do |
| **B5** | `test_suite_has_at_least_16_tests` broken — `inspect.getmembers(module)` sirf module-level attributes count karta hai, class methods nahi. Count 0 aayega, test fail | Draft D: `count = sum(1 for name, obj in inspect.getmembers(module) if name.startswith("test_") and callable(obj))` | Har class ke test methods count karo: `sum(len([m for m in dir(cls) if m.startswith("test_")]) for cls in [TestB1, TestB2, ...])` |
| **B6** | `image_result` variable name UNKNOWN — draft ka diff `image_result` reference karta hai, lekin khud admit karta hai ki actual naam match karna hoga. Diff as-is applicable nahi hai | Draft E step 5: "match to actual variable name at apply time" | `run_job` body grep karke `_run_image` call ka return variable dhundo. Uske baad hi diff apply karo |
| **B7** | `run_queued_jobs` state param name UNKNOWN — draft `state=state` pass karta hai. Agar param name alag hai (e.g., `app_state`), TypeError aayega | Fact F3: state pehle se hai — naam confirm nahi; Draft C2: `state=state` | `inspect.signature(run_queued_jobs)` se param name confirm karo |
| **B8** | `sync_state_remote` import + signature UNKNOWN — test `from pipeline.asset_registry import sync_state_remote` karta hai aur `(state, env=None)` call karta hai. Agar function exist nahi karta ya signature alag hai, test fail | Draft D: `from pipeline.asset_registry import ... sync_state_remote`; `sync_state_remote(state, env=None)` | Grep karke `sync_state_remote` definition confirm karo. Agar exist nahi karta, test remove karo ya correct signature use karo |

### 🟠 MAJOR (6)

| # | Bug | Saboot | Ilaaj |
|---|-----|--------|-------|
| **M1** | Journal append mein seen_hash hex64 validation NAHI — non-hex64 hash append ho sakta hai, journal corrupt | Draft C1: `seen_hashes_journal_append` mein koi hex64 check nahi | `re.fullmatch(r"[0-9a-f]{64}", seen_hash)` validation add karo |
| **M2** | `_run_photo_post` silently no-op agar `generation_status` key missing — `image_result.get("generation_status") != "ok"` missing key par True return karta hai, render skip | Draft C2: `if image_result.get("generation_status") != "ok": return image_result` | `"generation_status" not in image_result` check add karo, raise karo |
| **M3** | `render_photo_post` hamesha dry_run — journal dry-run hashes track karta hai, actual post nahi. Agar actual posting alag path se hoti hai, dedup galat ho sakta hai | Fact F2: "hamesha dry_run" | Dry-run output ka novelty_hash actual post ka proxy hai ya nahi — owner se confirm karo |
| **M4** | Test file `open("app.js")` CWD se — agar pytest alag directory se chala, test fail | Draft D: `src = open("app.js").read()` | `Path(__file__).resolve().parent.parent / "app.js"` use karo |
| **M5** | `seen_hashes_journal_append` input types validated nahi — seen_hash/channel/event_type/payload kuch bhi ho sakta hai | Draft C1 | Type checks add karo (str for hash/channel/event_type, dict for payload) |
| **M6** | O(n²) claim galat — verify-before-append har append ko O(n) banata hai, total O(n²). Test name "linear" misleading | Draft B9: "O(n²) duplicate check — idempotent early-return + verify se covered"; Test: `test_append_many_entries_linear` | Test rename karo (`test_append_many_entries`), complexity honest raho |

### 🟡 MINOR (5)

| # | Bug | Saboot | Ilaaj |
|---|-----|--------|-------|
| **m1** | Test count discrepancy — draft header "20 tests" kehta hai, summary "23 actually" | Draft D header vs SUMMARY | Count ek jagah likho |
| **m2** | `test_append_after_all_success_logic` ordering verify nahi karta — sirf append hua check karta hai | Draft D | Mock render mein delay/side-effect add karke ordering assert karo |
| **m3** | `_run_photo_post` `image_result` None/non-dict handle nahi karta — AttributeError aayega | Draft C2 | `if not isinstance(image_result, dict): raise RuntimeError(...)` |
| **m4** | `_seen_hashes_journal` seen_hash hex64 format validate nahi karta | Draft C1 | Hex64 check add karo |
| **m5** | `source_prompt` aur `id` item fields UNKNOWN — payload mein `item.get("id")` use hota hai | Draft C2 | Field existence grep se confirm karo, warna payload se hatao |

---

## 2. SPECIAL INVESTIGATION ANSWERS

### 2.1 `_run_photo_post` caller kahan lagega?

Draft ka plan: `run_job` ke andar, `_run_image` ke baad. **Problem:**
- `run_job` ka existing flow `job_kind(item)` → `runners.get(kind)` hai. Photo_post branch is flow ko bypass karta hai (B1).
- Early return existing post-processing skip karta hai (B4).
- `_run_image` ka return variable name UNKNOWN hai (B6).
- `_run_image` ka return shape UNKNOWN hai (B2).

**Sahi approach:** Pehle `run_job` ka poora body samjho — `_run_image` kahan call hota hai, return kahan store hota hai, post-processing kya hai. Phir photo_post branch ko us flow mein integrate karo bina early return ke.

### 2.2 caption/channel/output_dir/seen_hashes kahan se aayenge?

| Field | Source | Status |
|-------|--------|--------|
| `caption` | `item.get("caption", "")` | ⚠️ **UNKNOWN** — item field, producer = job creator |
| `channel` | `item.get("channel", "")` | ⚠️ **UNKNOWN** — item field, producer = job creator |
| `output_dir` | `run_job` ka `out_dir` | ⚠️ **UNKNOWN** — exist karta hai ya nahi confirm nahi; render_photo_post ko existing folder chahiye |
| `seen_hashes` | Journal replay (`seen_hashes_journal_replay`) | ✅ **CONFIRMED** — yahi sahi source hai |

**Critical:** `caption` aur `channel` item fields hain. Agar job creator ye set nahi karta, `caption=""`, `channel=""` jayega. Fact kehta hai `channel=""` par `check_format` reject karega (fail-closed) — ye safe hai. Lekin `caption=""` bhi reject ho sakta hai (caption string zaroori) — ye bhi safe hai. Problem tab hai jab job creator `type="photo_post"` set hi nahi karta — phir branch kabhi fire nahi hoga (B1).

### 2.3 run_job mein state jodne se kaun-kaun caller tootenge?

- `run_job` signature mein `state=None` add hota hai — **existing callers jo state pass nahi karte, unke liye state=None**.
- Non-photo_post jobs: state unused, koi effect nahi.
- Photo_post jobs: state=None → RuntimeError (B3 intentional). **Agar koi existing caller photo_post jobs chala raha hai bina state ke, wo ab toot jayega.**
- `run_queued_jobs` update hota hai (`state=state`), lekin **anye callers (agar hain) update nahi honge** — grep karke sab call sites check karo.

### 2.4 Journal append kab hoga?

- Render success (`status == "ok"`) ke baad hi append.
- Reject (`status == "rejected"`) par NO append — ✅ sahi.
- Render exception par NO append — exception propagate hota hai, job fail.
- **Append ke baad agar `seen_hashes_journal_append` khud fail kare (chain tampered), to render ho chuka hai lekin journal mein entry nahi** — ye inconsistency hai. Fail-closed hai, lekin successful render lost ho jata hai.

### 2.5 novelty_hash return shape

- Draft assume karta hai: `render_photo_post` return `{"status": "ok", "novelty_hash": "..."}`.
- **Facts ye confirm nahi karte.** Fact sirf kehta hai: `seen_hashes` hex64 list, `output_dir` existing folder, `caption` string, hamesha dry_run.
- `novelty_hash` ka exact key name, format, aur return shape — **UNKNOWN**. Apply se pehle `channel_formats.py:455` ka source padho.

---

## 3. EXACT APPLY CHECKLIST

> **Pehle B1–B8 fix karo, phir ye checklist follow karo.**

| # | Step | Verify | Test | Rollback |
|---|------|--------|------|----------|
| 0 | **Pre-flight greps** (koi change nahi) | `grep -n "def _run_image" pipeline/generation_jobs.py` → return shape dekho; `grep -n "def job_kind" pipeline/generation_jobs.py` → "photo_post" kind hai?; `grep -n "_run_image" pipeline/generation_jobs.py` → run_job mein call + variable naam; `python -c "import inspect; from pipeline.generation_jobs import run_queued_jobs; print(inspect.signature(run_queued_jobs))"` → state param name; `grep -rn "def sync_state_remote" pipeline/` → exist karta hai?; `grep -n "^import\|^from" pipeline/channel_formats.py` → circular import? | — | — |
| 1 | **asset_registry.py patch** (C1) — journal functions add | Import check: `python -c "from pipeline.asset_registry import seen_hashes_journal_append, seen_hashes_journal_replay, seen_hashes_journal_verify, _seen_hashes_journal"` | Import test | `git stash` ya file backup |
| 2 | **generation_jobs.py imports** (C2 top) | `python -c "from pipeline.generation_jobs import run_job"` — circular import nahi? | Import test | Backup |
| 3 | **run_job signature** + `_run_photo_post` helper | `python -c "import inspect; from pipeline.generation_jobs import run_job, _run_photo_post; print(inspect.signature(run_job))"` — `state=None` dikhna chahiye | Import + signature test | Backup |
| 4 | **run_job body** — photo_post branch (B1/B4/B6 fixes ke saath) | Manual code review — early return nahi, `job_kind` use hota hai, variable name sahi hai | Unit test: `_run_photo_post` direct call (mock `_run_image` return) | Backup |
| 5 | **run_queued_jobs call** update (B7 fix ke baad) | `grep -rn "run_job(" pipeline/` — saare call sites check karo | Integration test: `run_queued_jobs` with state | Backup |
| 6 | **app.js patch** (C3) | `node --check app.js` — syntax OK | Syntax test | Backup |
| 7 | **Test file** add (B5/M4 fixes ke saath) | `pytest tests/test_cycle38_seen_hashes_journal_v2.py -v` — saare tests pass | New suite | Backup |
| 8 | **Full regression** | Poori existing suite — koi existing test na toote | Full pytest | `git checkout` |
| 9 | **POSTING_ENABLED=false** confirm | `echo $POSTING_ENABLED` → false | — | — |
| 10 | **Owner final OK** | 17 Dec 2026 ke baad, owner approval | — | — |

---

## 4. UNKNOWN LIST (guess mat karo)

| # | UNKNOWN | Kya karna hai |
|---|---------|---------------|
| U1 | `_run_image` return shape (`generation_status`/`file` keys) | Step 0 grep se confirm karo |
| U2 | `job_kind(item)` "photo_post" return karta hai ya nahi | Step 0 grep se confirm karo |
| U3 | `run_job` mein `_run_image` call ka variable naam | Step 0 grep se confirm karo |
| U4 | `run_queued_jobs` ka state param naam | `inspect.signature` se confirm karo |
| U5 | `sync_state_remote` exist karta hai? signature kya hai? | Grep se confirm karo |
| U6 | `item["caption"]`, `item["channel"]`, `item["type"]`, `item["id"]`, `item["source_prompt"]` exist karte hain? | Job enqueue code grep karo |
| U7 | `render_photo_post` ka exact return shape (`status`, `novelty_hash`, `output_path`) | `channel_formats.py:455` source padho |
| U8 | `render_photo_post` reject par raise karta hai ya return? | Source padho — test mock isi par based hai |
| U9 | `out_dir` hamesha exist karta hai? | `run_job` callers check karo |
| U10 | `render_photo_post` dry_run mein `output_path` file banata hai ya sirf plan karta hai? | Source padho |

---

## 5. SUMMARY

| Kya | Status |
|-----|--------|
| Cycle38 ka root-cause analysis | ✅ Sahi — production caller missing tha, journal source sahi hai |
| Cycle38 ka design direction | ✅ Sahi — `_run_photo_post` + journal chain |
| Cycle38 implementation | ❌ **8 apply-blocking bugs** — B1 (job_kind mismatch), B2 (_run_image return shape), B3 (circular import), B4 (early return), B5 (test count broken), B6 (variable name), B7 (state param name), B8 (sync_state_remote) |
| Cycle39 recommendation | **Pehle B1–B8 fix karo, phir apply checklist follow karo. As-is apply mat karo.** |

**Draft complete. Apply nahi hua. Owner final OK ka wait. POSTING_ENABLED=false hamesha.**