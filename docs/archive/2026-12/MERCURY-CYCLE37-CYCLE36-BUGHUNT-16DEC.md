# ⚠️ SIRF DRAFT — APPLY NAHI HUA

Cycle37: Cycle36 patch draft ki adversarial pre-apply bug-hunt (Mercury, 16 Dec 2026 ~02:23 IST). Apply lane asal code se verify karke hi istemal kare. POSTING_ENABLED=false, 17 Dec + owner final OK se pehle kuch post nahi.

---

# CYCLE36 ADVERSARIAL BUG-HUNT — FINAL REPORT

**Baseline:** 16 Dec 02:22 IST grep facts. Har bug ka severity, exact wajah, aur corrected snippet neeche.

---

## 1. APPLY-BLOCKING BUGS

### B1. `item.get("seen_hashes")` — UNSUPPORTED ASSUMPTION (CRITICAL)

**Wajah:** Fact 1: `seen_hashes` sirf `render_photo_post(..., seen_hashes=None)` (line 456) ka parameter hai. Item dict mein `seen_hashes` field ka KOI saboot nahi. Draft ka helper `item.get("seen_hashes")` karega — agar field nahi hai, `if not seen_hashes: return` silently no-op. **Poora feature chup-chaap band ho jayega, koi error nahi.**

**Corrected snippet** — helper ko `seen_hashes` explicit param lo, aur `_run_image` result se lo (kyunki render_photo_post ko wahi value milti hai):

```python
def _append_seen_hashes_to_journal(state, item, seen_hashes):
    """Append seen hashes to state['seenHashesJournal'] after successful render.

    Fail-closed: raises if journal missing/malformed. Never called on reject paths.
    """
    from .asset_registry import seen_hashes_journal_append

    if not seen_hashes:
        return  # nothing to track (non-photo job)

    channel = item.get("channel", "")
    for seen_hash in seen_hashes:
        seen_hashes_journal_append(
            state,
            seen_hash,
            channel,
            "photo_post",
            {"job_id": item.get("id"), "out_dir": str(item.get("out_dir", ""))},
        )
```

**run_job mein call** — `_run_image` result se seen_hashes lo (dekh B2):

```python
result = _run_image(item, out_dir, env)
# ... existing post-render logic ...
# After ALL success-critical logic completes:
if result.get("generation_status") == "ok":
    if state is None:
        raise RuntimeError("state required for photo_post (seenHashesJournal)")
    _append_seen_hashes_to_journal(state, item, result.get("seen_hashes"))
```

**⚠️ `_run_image` ko result mein `seen_hashes` return karna hoga** — ye ek additive change hai `_run_image` ke contract mein. Agar `_run_image` already `seen_hashes` pass karta hai render_photo_post ko, to wahi value result mein daalo. **UNKNOWN:** `_run_image` ka internal flow — apply se pehle trace karo ki `seen_hashes` kahan se aata hai.

---

### B2. APPEND TIMING — POST-RENDER LOGIC FAIL HONE PAR BHI APPEND (CRITICAL)

**Wajah:** Draft ka diff append ko **render success ke turant baad, post-render logic se pehle** rakhta hai. Agar post-render logic (artifact handling, etc.) fail ho, to journal mein entry likh chuki hai — **fail path par append ho gaya**. Draft khud kehta hai "Append kabhi nahi hota: reject, fail, tamper, ya kisi bhi exception path par" — ye contradiction hai.

**Corrected placement:**

```python
result = _run_image(item, out_dir, env)
# ... existing post-render logic (jo bhi fail ho sakta hai) ...
# YAHAN — sab success-critical logic complete hone ke baad:
if result.get("generation_status") == "ok":
    if state is None:
        raise RuntimeError("state required for photo_post (seenHashesJournal)")
    _append_seen_hashes_to_journal(state, item, result.get("seen_hashes"))
```

---

### B3. `state=None` → NOVELTY PROTECTION SILENTLY DISABLED (FAIL-OPEN) (CRITICAL)

**Wajah:** `if state is not None:` silently skip karta hai. Agar koi caller `state` pass karna bhool jaye (existing callers jo `run_job(item, out_dir)` call karte hain), to photo_post jobs ka novelty protection **bina kisi warning ke band** ho jata hai. Security feature ke liye ye fail-open dangerous hai.

**Corrected approach** — photo_post jobs ke liye fail-closed, non-photo ke liye backward-compat:

```python
# run_job mein, render success ke baad:
if result.get("generation_status") == "ok":
    if state is None:
        # Fail-closed: photo_post without state is a programming error
        raise RuntimeError("state is required for photo_post jobs (seenHashesJournal)")
    _append_seen_hashes_to_journal(state, item, result.get("seen_hashes"))
```

**Backward-compat note:** Existing non-photo callers (`state=None`) unaffected — helper `seen_hashes` empty hone par return karta hai. Sirf photo_post jobs jo state nahi dete, woh ab raise karenge. Ye intentional hai — silent disable se better.

---

### B4. DUPLICATE APPEND → RETRY PAR CRASH (CRITICAL)

**Wajah:** `seen_hashes_journal_append` duplicate seen_hash par `ValueError` raise karta hai. Agar koi job retry ho (run_queued_jobs failed job re-run karta hai, ya same job do baar process ho), to same seen_hash do baar append hoga → **pipeline crash**. Retry normal operational scenario hai — duplicate fatal nahi hona chahiye.

**Corrected snippet** — idempotent:

```python
def seen_hashes_journal_append(state, seen_hash, channel, event_type, payload):
    """Append an entry to seenHashesJournal (append-only hash-chain).

    Idempotent: if seen_hash already present, returns existing entry (no-op).
    """
    journal = _seen_hashes_journal(state)
    seen_hashes_journal_verify(state)  # B5: chain verify before append

    # Idempotent duplicate check
    for entry in journal:
        if entry.get("seen_hash") == seen_hash:
            return entry  # already tracked — no-op

    prev_sha = journal[-1]["sha"] if journal else None
    entry = {
        "prev": prev_sha,
        "seen_hash": seen_hash,
        "channel": channel,
        "event_type": event_type,
        "payload": payload,
    }
    canonical = json.dumps(entry, sort_keys=True, separators=(",", ":")).encode()
    entry["sha"] = hashlib.sha256(canonical).hexdigest()
    journal.append(entry)
    return entry
```

---

## 2. IMPORTANT BUGS

### B5. `seen_hashes_journal_verify` PIPELINE MEIN KABHI CALL NAHI HOTA

**Wajah:** Verify function define hai, par append ya run flow mein kabhi call nahi hota. Tampered journal par append extend karta rahega broken chain ko — tamper detection sirf manual verify/replay par hota hai. Security feature ke liye gap.

**Fix:** Append ke andar `seen_hashes_journal_verify(state)` call karo (upar B4 snippet mein already included). Isse malformed/tampered journal par append fail-closed ho jayega.

---

### B6. `_seen_hashes_journal` SIRF `isinstance(list)` CHECK KARTA HAI

**Wajah:** `state.get("seenHashesJournal")` list hai, par individual entries validate nahi hoti. Ek entry missing `sha` ya `prev` ke saath list mein ho sakti hai — `_seen_hashes_journal` pass ho jayega, par `verify` baad mein fail hoga. Append se pehle fail-closed hona chahiye.

**Fix:** `_seen_hashes_journal` mein entry-level validation add karo:

```python
def _seen_hashes_journal(state):
    """Get seenHashesJournal from state. Fail-closed: raises if missing/malformed."""
    journal = state.get("seenHashesJournal")
    if not isinstance(journal, list):
        raise ValueError("seenHashesJournal missing or malformed in state")
    for i, entry in enumerate(journal):
        if not isinstance(entry, dict) or "seen_hash" not in entry or "sha" not in entry:
            raise ValueError(f"seenHashesJournal malformed entry at index {i}")
    return journal
```

---

### B7. app.js MIGRATE — OLD STATE PAR `d.seenHashesJournal` UNDEFINED

**Wajah:** Migrate function `_objs(d.seenHashesJournal)` karta hai. Agar existing persisted state (migration se pehle) mein `seenHashesJournal` nahi hai, to `d.seenHashesJournal` undefined hoga → `_objs(undefined)` fail ho sakta hai.

**Corrected snippet:**

```javascript
seenHashesJournal: _objs(d.seenHashesJournal || []),
```

---

### B8. TEST FILE — 14 NAHI, 16 TESTS HAIN

**Wajah:** Draft kehta hai "saare 14 tests pass" — actual count: TestSeedMigrate (2) + TestJournalChain (6) + TestFailClosed (5) + TestBackwardCompat (2) + TestSyncStateRemote (1) = **16**. Checklist mein count galat hai.

---

## 3. MINOR BUGS

### B9. O(n²) DUPLICATE CHECK
Har append par poori journal scan hoti hai. Large journal par quadratic. Blocking nahi, par `set` cache maintain karke O(1) kiya ja sakta hai.

### B10. PAYLOAD MEIN `item.get("out_dir")` — SPECULATIVE
Item dict mein `out_dir` field ka koi saboot nahi. Agar nahi hai, `str(None)` = `"None"` payload mein jayega. Harmless par ugly. `item.get("out_dir", "")` use karo (draft mein already hai — minor).

### B11. LAZY IMPORT INSIDE FUNCTION
`from .asset_registry import seen_hashes_journal_append` function ke andar — kaam karta hai, par module-level import cleaner hai. Minor.

### B12. `test_reject_path_no_append` — UNVERIFIED BEHAVIOR
Test expects `run_job(item, "/tmp/out", state=state)` BadChannel par `ValueError` raise kare. Par `run_job` ka reject behavior (raise vs return error dict) UNKNOWN hai. Test mock ke bina asal `_run_image` chalayega — flaky.

---

## 4. TEST GAPS (Naye Tests Chahiye)

| # | Test naam | Assert kya kare |
|---|-----------|-----------------|
| G1 | `test_append_uses_render_seen_hashes_not_item` | `_run_image` mock karo jo result mein `seen_hashes` return kare; item mein `seen_hashes` field NAHI ho; assert journal mein hashes hain (proves B1 fix) |
| G2 | `test_retry_duplicate_is_idempotent` | Same job do baar run karo; assert journal mein 1 entry, koi raise nahi (proves B4) |
| G3 | `test_append_after_post_render_failure` | Post-render logic fail hone par mock karo; assert journal EMPTY hai (proves B2) |
| G4 | `test_photo_post_without_state_raises` | Photo_post job `state=None` ke saath; assert `RuntimeError` (proves B3) |
| G5 | `test_append_verifies_chain_first` | Journal tamper karo (chain break), phir append; assert `ValueError` (proves B5) |
| G6 | `test_migrate_missing_field_defaults` | app.js migrate `d` bina `seenHashesJournal` ke; assert `[]` default (proves B7) |
| G7 | `test_run_queued_jobs_signature` | Introspection: `inspect.signature(run_queued_jobs)` — assert pehla param `state` hai |
| G8 | `test_journal_persists_via_app_state` | `merge_pack_into_state` round-trip: journal ke saath state pack/merge karo; assert journal intact hai |

---

## 5. APPLY CHECKLIST — ADDITIONS

Draft ke 10 items ke alawa, ye verify karo:

1. **[ ] `_run_image` result mein `seen_hashes` return karta hai** — agar nahi, `_run_image` ka contract additively extend karo (B1 fix ka hissa).
2. **[ ] `seen_hashes` ka origin trace karo** — `render_photo_post` ko kaun call karta hai, `seen_hashes` kahan se aata hai. Item se? Environment se? Ye confirm kiye bina B1 fix apply mat karo.
3. **[ ] `run_job` ke saare call sites grep karo** — `grep -rn "run_job(" .` — koi caller `state` pass nahi karta, to photo_post jobs ab raise karenge (B3). Existing callers ko update karna hoga ya intentional break accept karna hoga.
4. **[ ] `run_queued_jobs` mein saare `run_job` call sites check karo** — draft sirf ek dikhata hai. Agar multiple hain, sab par `state=state` chahiye.
5. **[ ] app.js migrate ka `d.seenHashesJournal || []` fix apply karo** — B7.
6. **[ ] Full test suite run karo** — sirf naye tests nahi, poori existing suite (regression check).
7. **[ ] `_run_image` ke return keys verify karo** — `generation_status`/`file` correct hain (fact 4), par `seen_hashes` add karte waqt existing keys mat todo.

---

## 6. JO HISSA BILKUL SAHI HAI (APPLY LANE INHE NA CHHEDE)

| Item | Wajah |
|------|--------|
| `run_queued_jobs` state passing | Fact 2: state pehle se pehla param hai — draft ka `state=state` pass sahi hai |
| `asset_registry.py` imports | Fact 3: `import datetime, hashlib, json, os` line 21 par pehle se hai — "UNKNOWN: imports verify karo" galat hai, imports confirmed hain |
| `channel_formats.py` NO CHANGE | Sahi decision — render_photo_post already fail-closed hai, journal bookkeeping render ka kaam nahi |
| `sync_state_remote` NO CHANGE | Sahi — state app_state mein full persist hota hai, alag sync logic redundant hai |
| `generation_status`/`file` protected | Fact 4: ye correct return keys hain — protected list sahi hai |
| `POSTING_ENABLED=false` hamesha | Fact 4: gate kabhi dheela nahi — draft ka "owner final OK" gate sahi hai |
| Fail-closed philosophy | Direction sahi hai — bas implementation gaps hain (B3, B5, B6) |
| `rightsJournal` pattern reference | Sahi approach — par byte-identical verify abhi baaki hai (checklist item 2) |

---

## SUMMARY

| Severity | Count | Key items |
|----------|-------|-----------|
| Apply-blocking | 4 | B1 (item.get unsupported), B2 (timing), B3 (silent disable), B4 (retry crash) |
| Important | 4 | B5 (verify never called), B6 (entry validation), B7 (migrate undefined), B8 (test count) |
| Minor | 4 | B9-B12 |

**Final verdict: Draft apply-ready NAHI hai.** B1-B4 fix kiye bina apply karna = feature silent no-op + fail-path corruption + retry crash. B1 ka root cause (`seen_hashes` origin) trace karna sabse pehla kaam hai — uske bina koi bhi fix complete nahi.