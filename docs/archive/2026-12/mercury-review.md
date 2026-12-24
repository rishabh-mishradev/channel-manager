## Issues

1. **[HIGH] NaN can bypass the 50% advance gate** — `addAdvance` uses `prompt()` and casts with `Number(v||0)` without validation. Non-numeric input (`"abc"`, `""` after trim) yields `NaN`; since `NaN < need` is `false`, `nextLead` allows ADVANCE/LIVE even with `<50%`. Advance also displays as `₹NaN`.  
   **Fix:** Validate as finite number ≥ 0; reject with toast and keep old value. Handle locale formats like `"10,000"` if needed.

2. **[MED] Sync is push-only; no pull or merge** — `syncNow()` only POSTs the local db with `Prefer: resolution=merge-duplicates`; there is no GET on boot or on `online` event. Two devices will silently overwrite each other; the "phone+laptop same data" promise is false.  
   **Fix:** On boot and reconnect, GET the row (`?id=eq.rishabh`), then last-write-wins or field-level merge before re-POST. If merge is out of scope, remove the multi-device claim from UI.

3. **[MED] Import has no schema validation** — `importFile`