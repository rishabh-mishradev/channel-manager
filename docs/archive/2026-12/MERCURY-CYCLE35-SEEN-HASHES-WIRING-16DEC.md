# Cycle35 Draft — seenHashesJournal Wiring Design

**⚠️ STATUS: SIRF DRAFT HAI — apply ka daava NAHI.**
**Posting hamesha band: `POSTING_ENABLED=false`. 17 Dec 2026 + owner final OK se pehle kuch post nahi hoga.**
**Yeh document sirf prastaav hai; koi code change apply nahi hua.**

---

## 1. Cycle34 Recap aur Naye Facts

Cycle34 ne `docs/MERCURY-CYCLE34-SEEN-HASHES-STORE-16DEC.md` mein seen_hashes persisted store design kiya tha:

- `state["seenHashesJournal"]` — append-only hash-chain, `rightsJournal` pattern par
- Tamper/malformed → fail-closed

**Cycle34 ke UNKNOWN (ab suljh gaye):**

| UNKNOWN | Ab ka fact |
|---|---|
| run_job exact file/line | `pipeline/generation_jobs.py:1521` — `def run_job(item, out_dir, env=None, runners=None, uploader=None)` — **state param NAHI hai** |
| state save mechanism | **Abhi bhi UNKNOWN** (neeche list mein) |
| state load mechanism | **Abhi bhi UNKNOWN** |
| channel validation | **Abhi bhi UNKNOWN** (render_photo_post ke andar) |

**Naye pakke facts (grep se, 16 Dec 02:10 IST):**

- `run_queued_jobs(state, out_dir, env=None, runners=None, uploader=None, ...)` — `generation_jobs.py:1989` — **state yahan hai**
- `render_photo_post(photo_path, caption, channel, output_dir, source_prompt=None, seen_hashes=None)` — `channel_formats.py:455` — seen_hashes galat type/entry → `_photo_post_rejected("seen_hashes galat hai")` (lines 487-493)
- `_rights_journal(state)` — `asset_registry.py:782`; `rights_journal_append(state, sha, channel, event_type, payload)` — `:813`; append-only list `state["rightsJournal"]` hash-chain ke saath; journal list na ho toh error return (787-791); append lines 873-875
- `sync_state_remote(state, env=None, opener=None)` — `asset_registry.py:639`
- `app.js:164` seed: `rightsJournal:[]` (noveltyLedger, assetRegistry aadi ke saath); `app.js:502` migrate: `rightsJournal:_objs(d.rightsJournal)`
- Test `test_apply_batch28_visual_rights_15dec.py:283-285` check karta hai `rightsJournal:[]` aur `rightsJournal:_objs(d.rightsJournal)` app source mein hain
- Test `test_apply_batch28_photo_teaser_15dec.py:70-74` — seen_hashes duplicate/galat reject test pehle se hai

---

## 2. Design Decision: Option A vs Option B

**Sawaal:** seenHashesJournal `run_queued_jobs(state,...)` se `render_photo_post` tak kaise pahunchayen?

### Option A: run_job mein state param jodo

```python
def run_job(item, out_dir, env=None, runners=None, uploader=None, state=None):
    # state=None → purana behaviour (backward-compat)
    # state diya → seenHashesJournal extract karke render_photo_post ko do
```

**Pros:**
- **Append ke liye state chahiye hi** — safal render ke baad journal mein append karna hai, aur append sirf wahi kar sakta hai jiske paas state ho. run_job ke paas state na ho toh append karna impossible hai (ya caller ko result wapas bhejna padega — awkward).
- Single source of truth — state ek jagah se flow karta hai: `run_queued_jobs` → `run_job` → `render_photo_post`.
- Future mein agar run_job ko aur state fields chahiyein, toh easy.

**Cons:**
- run_job ka signature badalta hai (par default `None` se backward-compat safe).
- run_job ka state shape se coupling badhta hai (par sirf `seenHashesJournal` tak limited).

### Option B: run_queued_jobs seen_hashes load karke param mein de

```python
def run_job(item, out_dir, env=None, runners=None, uploader=None, seen_hashes=None):
    ...
```

**Pros:**
- run_job full state se decoupled rehta hai.
- Signature change chhota hai.

**Cons:**
- **Append problem:** safal render ke baad journal append kiska karega? run_job ke paas state nahi → append nahi kar sakta. Ya toh run_job result wapas kare aur caller append kare (complex, race-prone), ya phir state bhi dena padega (jo Option A hi hai).
- Agar run_job ko state dena hi hai append ke liye, toh seen_hashes alag se pass karna redundant hai.

### ✅ Choice: **Option A** — run_job mein `state=None` optional param

**Wajah:** Append requirement state access ko run_job mein force karti hai. Do alag params (seen_hashes + state) rakhne se inconsistency ka khatra hai. Option A simple, ek-rasta, aur backward-compat (`state=None` default) hai.

---

## 3. Wiring Design (exact)

```
run_queued_jobs(state, out_dir, env, runners, uploader, ...)
  │  # state yahan se aata hai: caller (queue processor / main loop) se
  │
  └─► for each item:
        └─► run_job(item, out_dir, env=env, runners=runners,
                     uploader=uploader, state=state)
              │
              ├─► kind = job_kind(item)
              │    └─► kind is None → _blocked (existing)
              │
              └─► photo branch (kind == photo):
                    │
                    ├─► seen_hashes = _seen_hashes_journal(state)
                    │    # fail-closed: journal missing / galat list /
                    │    # hash-chain mismatch → error, render NAHI hoga
                    │
                    ├─► result = render_photo_post(photo_path, caption,
                    │         channel, output_dir,
                    │         source_prompt=source_prompt,
                    │         seen_hashes=seen_hashes)
                    │    # result.ok = True → safal render
                    │    # result.ok = False → reject (duplicate / galat type)
                    │
                    └─► agar result.ok == True aur state is not None:
                          └─► seen_hashes_journal_append(state, sha, channel,
                                   'render', {'photo_path': ..., 'caption': ...})
```

**Backward-compat niyam:**
- `run_job(item, out_dir)` — bina state ke call → `state=None` → purana behaviour, seen_hashes logic skip, koi append nahi.
- `run_queued_jobs` hamesha state pass karega (state uska param hai hi).

**Note:** run_job ke andar `render_photo_post` ka exact call site (line number) **UNKNOWN** hai — patch mein placeholder mark kiya hai.

---

## 4. app.js Seed + Migrate Prastaav

`rightsJournal` wale pattern par exactly:

```diff
--- a/app.js
+++ b/app.js
@@ -164,6 +164,7 @@
   state: {
     noveltyLedger: [],
     assetRegistry: [],
     rightsJournal: [],
+    seenHashesJournal: [],
     // ... baaki seed
   },

@@ -502,6 +503,7 @@
     noveltyLedger: _objs(d.noveltyLedger),
     assetRegistry: _objs(d.assetRegistry),
     rightsJournal: _objs(d.rightsJournal),
+    seenHashesJournal: _objs(d.seenHashesJournal),
     // ... baaki migrate
   },
```

**Naya test** (rightsJournal test pattern par — `test_apply_batch28_visual_rights_15dec.py:283-285` mirror):

```python
def test_app_source_has_seen_hashes_journal_seed_and_migrate():
    src = read_file('app.js')
    assert 'seenHashesJournal:[]' in src
    assert 'seenHashesJournal:_objs(d.seenHashesJournal)' in src
```

---

## 5. Append Timing aur Fail-Closed Niyam

**Append kab hoga:**
- **Safal render** ke turant baad, `run_job` ke andar, `render_photo_post` ka result success return karne par.
- Append entry format: rightsJournal hash-chain pattern mirror karega (prevHash + payload → sha).

**Append kab NAHI hoga (fail-closed):**
- **Reject** (duplicate seen_hashes ya galat type) → `_photo_post_rejected("seen_hashes galat hai")` → **NO append**.
- **Render fail** (error/exception) → **NO append**.
- **Journal missing / malformed** (`state["seenHashesJournal"]` list nahi hai ya hash-chain mismatch) → **fail-closed error, render hi NAHI hoga, append bhi NAHI**.
- **Tamper** (koi entry ki hash badal di gayi) → fail-closed, same.

**Core niyam:** *"No render without valid journal; no append without successful render."*

---

## 6. sync_state_remote Se Rishta

- `sync_state_remote(state, env=None, opener=None)` — `asset_registry.py:639` par hai.
- **Kya seenHashesJournal remote sync mein jayega? → UNKNOWN.** Koi fact nahi hai.
- Inference (fact NAHI): agar `sync_state_remote` pura state serialize karta hai, toh seenHashesJournal naturally include hoga — par yeh **UNKNOWN** hai, design decision owner/team ko karna hai.
- **Prastaav:** agar rightsJournal sync hota hai, toh seenHashesJournal bhi same path follow kare — par yeh sirf prastaav hai, fact nahi.

---

## 7. Test List (14 tests)

| # | Test naam | Kya check karta hai |
|---|---|---|
| 1 | `test_seed_has_seen_hashes_journal` | app.js seed mein `seenHashesJournal:[]` hai |
| 2 | `test_migrate_has_seen_hashes_journal` | app.js migrate mein `seenHashesJournal:_objs(d.seenHashesJournal)` hai |
| 3 | `test_journal_init_empty_list` | `state["seenHashesJournal"]=[]` se init theek |
| 4 | `test_append_creates_hash_chain_entry` | pehla append hash entry banata hai |
| 5 | `test_append_chains_to_previous` | doosre append ka prevHash pehle ke hash se match |
| 6 | `test_tamper_fail_closed` | entry ki hash badalne par validation fail-closed |
| 7 | `test_malformed_journal_fail_closed` | `seenHashesJournal` list nahi → fail-closed |
| 8 | `test_missing_journal_fail_closed` | `seenHashesJournal` key hi nahi → fail-closed |
| 9 | `test_duplicate_reject_no_append` | duplicate seen_hashes → reject, journal unchanged |
| 10 | `test_wrong_type_reject_no_append` | seen_hashes galat type → reject, journal unchanged |
| 11 | `test_successful_render_appends` | safal render → journal mein nayi entry |
| 12 | `test_render_failure_no_append` | render fail → koi append nahi |
| 13 | `test_run_job_without_state_backward_compat` | purana caller `run_job(item, out_dir)` bina state — crash nahi |
| 14 | `test_run_queued_jobs_passes_state` | state run_job tak pahunchta hai (wiring) |

---

## 8. UNKNOWN List

1. **run_job ke andar `render_photo_post` ka exact call site** (line number) — fact nahi mila.
2. **State save mechanism** — state kaise persist hota hai (disk/DB?) — Cycle34 mein bhi UNKNOWN tha.
3. **State load mechanism** — state kaise load hota hai — UNKNOWN.
4. **Channel validation** — `render_photo_post` mein channel kaise validate hota hai — UNKNOWN.
5. **`render_photo_post` ka return contract** — success/failure kaise signal hota hai (bool? object? exception?) — UNKNOWN. Patch mein `result.ok` placeholder hai.
6. **rightsJournal ka exact hash-chain entry format** — (prevHash/ts/payload exact fields) — UNKNOWN. seenHashesJournal usko mirror karega.
7. **Kya `sync_state_remote` seenHashesJournal sync karega** — UNKNOWN (upar section 6).
8. **`run_job` ka return value** — success/failure kya return karta hai — UNKNOWN.

---

## 9. Protected Keys

**Yeh keys CHHUNI MANA hai — koi change nahi:**

- `generation_status`
- `file`
- `artifact`
- `bytes`
- `rightsJournal` (existing journal — untouched)

**Sirf nayi key add hogi:** `seenHashesJournal` — seed, migrate, aur validation mein.

---

## 10. Patch Prastaav (DRAFT — apply-ready nahi)

```diff
--- a/pipeline/generation_jobs.py
+++ b/pipeline/generation_jobs.py
@@ -1521,7 +1521,7 @@
-def run_job(item, out_dir, env=None, runners=None, uploader=None):
+def run_job(item, out_dir, env=None, runners=None, uploader=None, state=None):
     kind = job_kind(item)
     if kind is None:
         return _blocked(...)
     # ... existing logic ...
+
+    # [DRAFT] photo branch — exact call site UNKNOWN
+    if kind == 'photo' and state is not None:
+        seen_hashes = _seen_hashes_journal(state)  # fail-closed
+        result = render_photo_post(photo_path, caption, channel, output_dir,
+                                   source_prompt=source_prompt,
+                                   seen_hashes=seen_hashes)
+        # [DRAFT] result.ok = placeholder — UNKNOWN return contract
+        if result.ok:
+            seen_hashes_journal_append(state, sha, channel, 'render', {
+                'photo_path': photo_path,
+                'caption': caption,
+                'channel': channel,
+            })
+    # state=None → purana behaviour, koi seen_hashes logic nahi

--- a/pipeline/asset_registry.py
+++ b/pipeline/asset_registry.py
@@ -782,6 +782,7 @@
 def _rights_journal(state):
     # existing — untouched

+# [DRAFT] naye functions — rightsJournal pattern mirror
+def _seen_hashes_journal(state):
+    """Validate state['seenHashesJournal'] — fail-closed."""
+    journal = state.get('seenHashesJournal')
+    if not isinstance(journal, list):
+        return error("seenHashesJournal galat hai")
+    # hash-chain validation — mirror _rights_journal (lines 787-791)
+    ...
+
+def seen_hashes_journal_append(state, sha, channel, event_type, payload):
+    """Append to state['seenHashesJournal'] with hash-chain."""
+    # mirror rights_journal_append (lines 873-875)
+    ...

--- a/app.js
+++ b/app.js
@@ -164,6 +164,7 @@
     noveltyLedger: [],
     assetRegistry: [],
     rightsJournal: [],
+    seenHashesJournal: [],
   },
@@ -502,6 +503,7 @@
     noveltyLedger: _objs(d.noveltyLedger),
     assetRegistry: _objs(d.assetRegistry),
     rightsJournal: _objs(d.rightsJournal),
+    seenHashesJournal: _objs(d.seenHashesJournal),
   },
```

---

## 11. Summary

| Item | Decision |
|---|---|
| Wiring | **Option A** — run_job mein `state=None` optional param; run_queued_jobs state pass karega |
| Backward-compat | `state=None` → purana behaviour, koi seen_hashes logic nahi |
| app.js | seed + migrate mein `seenHashesJournal` add (rightsJournal pattern) |
| Append | sirf safal render ke baad; reject/fail/tamper → NO append |
| sync_state_remote | **UNKNOWN** — fact nahi |
| Tests | 14 tests (seed/migrate, chain, tamper, no-append, compat, duplicate) |
| Protected | `generation_status`, `file`, `artifact`, `bytes`, `rightsJournal` — chhuna mana |

---

**Final note:** Yeh DRAFT hai. `POSTING_ENABLED=false` — 17 Dec 2026 + owner final OK se pehle kuch post nahi hoga. UNKNOWN items resolve hone ke baad hi apply-ready hoga.