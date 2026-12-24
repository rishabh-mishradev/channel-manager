# Cycle43 — Mercury bug-hunt on Cycle42 v4 draft, 16 Dec 2026 ~02:52 IST (02:50 progress run ne khaali Mercury ko diya; 7,895 completion token)
# ⚠️ SIRF DRAFT REVIEW — APPLY NAHI HUA. POSTING_ENABLED=false, 17 Dec + owner final OK se pehle kuch post nahi.
# Muse note: Mercury verdict NOT-READY (4 critical). BUG-4 (inspect.getsource module par TypeError) Muse-verify nahi hua — Python mein getsource(module) aam taur par chalta hai, isliye shak ke saath lo.

**Cycle43 BUG-HUNT Report — Cycle42 v4 DRAFT**

---

## 🔴 CRITICAL BUGS

### BUG-1 (CRITICAL): `run_queued_jobs` return-type inconsistency
- **Jagah:** `run_queued_jobs` (patch section 1.5)
- **Kyun fail:** Jab `state` provided ho, function `(result, state)` return karta hai. Jab `state=None`, woh `result` return karta hai (existing behavior). Caller jo `result.get("generation_status")` expect karta hai, agar state provided ho toh tuple milega → `AttributeError: 'tuple' object has no attribute 'get'`. Yeh silent API break hai.
- **Fix:** Hamesha `(result, state)` return karo (state=None ho tab bhi), ya alag function `run_queued_jobs_with_state` banao. Caller ko update karo.

### BUG-2 (CRITICAL): `_run_image` exception unhandled
- **Jagah:** `_run_photo_post` line `base_result = _run_image(item, out_dir, env)`
- **Kyun fail:** Agar `_run_image` koi exception throw kare (e.g., Cloudflare timeout, Zhipu API error), `_run_photo_post` bhi throw karega. `_blocked` return nahi hoga → job crash hoga, state persistence nahi hogi.
- **Fix:** `try/except` wrap karo:
```python
try:
    base_result = _run_image(item, out_dir, env)
except Exception as e:
    return _blocked(f"image runner error: {e}")
```

### BUG-3 (CRITICAL): Test `test_run_job_passes_state_to_default_photo_post` fail hoga
- **Jagah:** `test_cycle42_v4.py` B7
- **Kyun fail:** `patch.object(gj, "_run_photo_post", ...)` sirf `gj._run_photo_post` ko replace karta hai, lekin `_DEFAULT_RUNNERS["photo_post"]` ab bhi **original function** ka reference rakhta hai. `run_job` mein check `runner is _DEFAULT_RUNNERS.get("photo_post")` pass hoga, lekin call **original function** ko jayega, patched mock ko nahi. `mock_pp.assert_called_once_with(...)` fail hoga.
- **Fix:** Test mein `_DEFAULT_RUNNERS["photo_post"]` ko bhi patch karo:
```python
with patch.object(gj._DEFAULT_RUNNERS, "photo_post", mock_pp):
```

### BUG-4 (CRITICAL): Test `test_generation_jobs_does_not_use_sync_state_remote` fail hoga
- **Jagah:** `test_cycle42_v4.py` B8
- **Kyun fail:** `inspect.getsource(gj)` — `gj` ek module hai, `inspect.getsource` module ke liye `TypeError` throw karta hai (sirf functions/classes/files ke liye hota hai). Test collection par hi fail hoga.
- **Fix:** `source = inspect.getsource(gj.generation_jobs)` ya `inspect.getsourcefile(gj)` use karo.

---

## 🟠 HIGH SEVERITY

### BUG-5 (HIGH): `seen_hashes` duplicate append risk
- **Jagah:** `_run_photo_post` lines `seen_hashes = state.setdefault("photo_post_seen_hashes", [])` aur `seen_hashes.append(novelty_hash)`
- **Kyun fail:** `render_photo_post` ko `seen_hashes` list ka **reference** pass hota hai. Agar `render_photo_post` khud list mein append karta hai (internal duplicate tracking), toh `_run_photo_post` mein `novelty_hash` append **duplicate** hoga. State corrupt ho jayegi.
- **Fix:** `render_photo_post` ko list ki **copy** pass karo, ya append se pehle check karo:
```python
if novelty_hash and state is not None and novelty_hash not in seen_hashes:
    seen_hashes.append(novelty_hash)
```

### BUG-6 (HIGH): `_done()` signature assumption
- **Jagah:** `_run_photo_post` line `return _done(output_path, artifact="photo_post")`
- **Kyun fail:** UNKNOWN list mein `_done()` ka exact return schema "confirm nahi" hai. Agar `_done` ka signature `_done(file, artifact=None, media_url="", bytes=0)` ho, toh `_done(output_path, artifact="photo_post")` theek hai. Lekin agar `_done` sirf `file` leta ho (no artifact param), toh `TypeError` hoga.
- **Fix:** `_done` ka source check karo, ya `_done(output_path)` call karke `artifact` ko result dict mein manually add karo.

### BUG-7 (HIGH): `render_photo_post` return schema assumption
- **Jagah:** `_run_photo_post` line `output_path = render_result.get("output_path")`
- **Kyun fail:** UNKNOWN list mein `render_photo_post` ka exact return schema confirm nahi. Agar woh `file` ya `path` key return karta hai, `output_path` None hoga → `_blocked("photo_post returned no output_path")` false rejection.
- **Fix:** Defensive check:
```python
output_path = render_result.get("output_path") or render_result.get("file") or render_result.get("path")
```

---

## 🟡 MEDIUM SEVERITY

### BUG-8 (MEDIUM): `run_job` identity check fragile
- **Jagah:** `run_job` line `runner is _DEFAULT_RUNNERS.get("photo_post")`
- **Kyun fail:** Agar `runners` parameter diya gaya ho jo `_DEFAULT_RUNNERS` ka copy ho, aur `photo_post` key wahi default function ho, toh identity check pass hoga. Lekin agar koi runner factory `_DEFAULT_RUNNERS["photo_post"]` ko wrap karke naya function banaye, state pass nahi hoga. Yeh contract ka hissa hai, lekin fragile hai.
- **Fix:** `runner is _DEFAULT_RUNNERS.get("photo_post")` ki jagah `runner.__name__ == "_run_photo_post"` ya explicit flag use karo.

### BUG-9 (MEDIUM): `run_queued_jobs` state persistence mechanism incomplete
- **Jagah:** Patch section 1.5
- **Kyun fail:** `return result, state` karta hai, lekin caller ko persist karna padta hai. Agar caller state ignore kare, state lost. Yeh design weakness hai, lekin bug nahi. Phir bhi, `run_queued_jobs` ke existing callers jo `result` expect karte hain, unko update karna padega.
- **Fix:** Caller code mein explicit state save add karo, ya `run_queued_jobs` ke andar state ko file/DB mein save karo.

### BUG-10 (MEDIUM): `_run_photo_post` mein `env` param unused
- **Jagah:** `_run_photo_post` signature `(item, out_dir, env, state=None)`
- **Kyun fail:** `env` sirf `_run_image` ko pass hota hai. Agar `render_photo_post` ko bhi `env` ki zaroorat ho (e.g., API keys), toh missing hai. UNKNOWN.
- **Fix:** `render_photo_post` call mein `env=env` add karo (agar schema support karta hai).

---

## 🟢 JO SAHI HAI

- `_KIND_ALIASES` mein `photo_post` alias — sahi.
- `_DEFAULT_RUNNERS` registration — sahi.
- Caption type check (str) — sahi, fail-closed.
- Channel check — sahi.
- State type check — sahi.
- `render_result` None check — sahi.
- `status != "ok"` par `_blocked` — sahi.
- Lazy import — sahi, circular import se bachav.
- `test_journal_appends_only_on_success` — pass hoga.
- `test_journal_not_appended_on_duplicate` — pass hoga.
- `test_run_photo_post_invalid_state` — pass hoga.
- `test_run_photo_post_render_result_none` — pass hoga.
- `test_run_job_custom_photo_post_runner_no_state` — pass hoga.

---

## VERDICT: **NOT-READY**

Cycle44 corrected patch ke liye numbered fix-list:

1. **BUG-1:** `run_queued_jobs` ko hamesha `(result, state)` return karo, ya state=None par bhi tuple return karo. Caller update karo.
2. **BUG-2:** `_run_image` call ko `try/except` mein wrap karo, `_blocked` return karo.
3. **BUG-3:** Test B7 mein `_DEFAULT_RUNNERS["photo_post"]` ko bhi patch karo.
4. **BUG-4:** Test B8 mein `inspect.getsource(gj.generation_jobs)` use karo.
5. **BUG-5:** `seen_hashes.append` se pehle `novelty_hash not in seen_hashes` check karo, ya `render_photo_post` ko list copy pass karo.
6. **BUG-6:** `_done` ka exact signature confirm karo, uske hisab se call karo.
7. **BUG-7:** `render_photo_post` ke return mein `output_path`/`file`/`path` teeno check karo.
8. **BUG-8:** `run_job` identity check ko `__name__` based banao.
9. **BUG-9:** `run_queued_jobs` caller mein explicit state save add karo.
10. **BUG-10:** `render_photo_post` call mein `env=env` add karo (agar schema support karta hai).

**Draft hi rahega. Apply nahi hua. POSTING_ENABLED=false.**