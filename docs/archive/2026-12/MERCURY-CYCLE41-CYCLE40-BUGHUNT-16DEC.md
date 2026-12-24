# Cycle41 — Mercury bug-hunt of Cycle40, 16 Dec 2026 ~02:43 IST (02:40 progress run ne khaali Mercury ko diya; 8,514 completion token)
# ⚠️ SIRF DRAFT — APPLY NAHI HUA. POSTING_ENABLED=false, 17 Dec + owner final OK se pehle kuch post nahi.
# Muse note: v4 badlav #2 (state generic runner call mein pass) jaisa likha hai waisa NAHI chalega — baaki runners sirf (item,out_dir,env) lete hain; _DEFAULT_RUNNERS mein photo_post register karne par bhi state pahunchane ka raasta (closure/partial ya run_job mein kind-aware call) v4 ko saaf karna hoga. Mercury ka ye hissa adhoora hai.

**0. Verdict: NOT APPLY-READY**  
Draft mein 4 apply-blocking bugs hain — special-case `run_job` runners ko bypass karta hai, test B7 env conversion ki wajah se fail hoga, journal persistence missing hai, aur apply checklist ke file paths galat hain.

---

**1. Bug Table**

| # | Severity | Draft galti | Asal Fact | Sahi Fix |
|---|----------|-------------|-----------|----------|
| 1 | apply-blocking | `run_job` mein `if kind == "photo_post"` special-case (sec 1.3) | Fact 5,6 — runners dict merge hota hai, custom override chahiye | `_run_photo_post` ko `_DEFAULT_RUNNERS` mein register karo, special-case hatao |
| 2 | apply-blocking | Test B7: `assert_called_once_with(item, "/tmp/out", None, state=state)` | Fact 6 — `env=None` → `os.environ` ban jata hai | Test mein `os.environ` expect karo; file existence bhi mock karo |
| 3 | apply-blocking | Journal state update ke baad persistence nahi (sec 1.2) | Fact 9 — `photo_post_seen_hashes` asal code mein nahi, naya design | State ko wapas save karo (e.g., caller ko return karo ya explicit persist) |
| 4 | apply-blocking | Apply checklist: `generation_jobs.py` bina `pipeline/` prefix | User statement — file `pipeline/generation_jobs.py` hai | Har command mein `pipeline/` prefix lagao |
| 5 | major | `_run_photo_post` mein `render_result.get()` try block ke bahar | Fact 8 — `render_photo_post` dict return karta hai, par None bhi ho sakta hai | Result ko try/except mein wrap karo ya `isinstance` check karo |
| 6 | major | Caption type validation nahi — sirf `None` check | Fact 8 — caption str lazmi | `if not isinstance(caption, str): return _blocked("caption must be str")` |
| 7 | major | State type validation nahi — `setdefault` non-dict par crash | Fact 9 — state naya key hai | `if state is not None and not isinstance(state, dict): return _blocked("invalid state")` |
| 8 | minor | Success return mein `generation_error`/`media_url`/`artifact`/`bytes` missing | Fact 3 — `_done` yeh sab deta hai | `_done(output_path, artifact=...)` use karo |
| 9 | minor | UNKNOWN list mein known facts (e.g., `_done` keys, runners default) | Fact 3,6 | Unhe UNKNOWN se hatao |
| 10 | minor | Verdict clear nahi — "tayyar hai" likha, APPLY-READY nahi bola | Output format | Explicit verdict do |
| 11 | minor | Section 1.3 "Before" snippet mein `runners[kind]` dikhaya | Fact 6 — `runners.get(kind)` + callable check | Snippet sahi karo |
| 12 | minor | `test_generation_jobs_does_not_use_sync_state_remote` `inspect.getsource` use karta hai | — | `grep` ya AST-based check better hai |

---

**2. Jo Sahi Hai**

- `_KIND_ALIASES` mein `photo_post` add karna correct hai.
- Lazy import `from channel_formats import render_photo_post` circular import se bachata hai.
- `_blocked` ka use errors ke liye sahi hai (file key nahi hoti).
- Base image ka `generation_status` check karna sahi hai.
- `novelty_hash` sirf success par append karna sahi hai.
- `sync_state_remote` use na karna sahi hai.
- `_run_photo_post` ka overall flow (image pehle, phir render) logical hai.

---

**3. Corrected v4 ke liye Exact Badlav**

1. `_DEFAULT_RUNNERS` mein `"photo_post": _run_photo_post` add karo; `run_job` se special-case hatao.
2. `run_job` mein `state` param add karo, par generic runner call mein pass karo (sirf photo_post ko nahi).
3. Test B7 update karo: `env=os.environ` expect karo, aur `os.path.exists` ko mock karo.
4. `_run_photo_post` mein state persistence add karo — ya to state wapas return karo, ya explicit save function call karo.
5. Apply checklist mein har command mein `pipeline/` prefix lagao.
6. `_run_photo_post` mein caption type check, state type check, aur render_result None check add karo.
7. Success return ke liye `_done()` use karo.
8. UNKNOWN list ko sahi karo — jo facts se clear hai unhe hatao.

---

**4. UNKNOWN List**

- Production mein `out_dir` kaun banata hai (`run_queued_jobs`?).
- `run_job` ka exact allowed status set (kya "done" hi hai?).
- `render_photo_post` kya kabhi `status` ke alawa kuch aur return karta hai.
- State ka exact persistence mechanism (kaise save hota hai).
- Kya `channel_formats` `generation_jobs` ko import karta hai (circular risk) — lazy import se mitigate hota hai, par confirm nahi.
