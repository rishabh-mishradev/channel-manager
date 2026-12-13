The rescope is clean, but a few residual risks remain.

**1. Leftover lead scope risk**  
Old lead data may linger in client-side storage. Add a `migrate:cleanup` step that also purges cached lead fields and confirms zero reads on `/lead` keys. If any legacy API endpoint or db collection still references leads, close it now to avoid drift.

**2. Missing channel-management piece**  
You have cadence and schedule, but no explicit per-channel **account settings** (e.g., notification thresholds, posting time windows, default caption targeting). Also add a **pause/resume** control per channel—this is essential for operational flexibility and is not currently listed.

**3. Migration bug risk**  
Mapping reels→posts by adding `platform` and `description` is straightforward, but `metrics` will be empty for old items. Define a clear default (e.g., `{}` or `{views:null}`) to avoid null-pointer errors on the Analysis tab. Also validate that the `schedule` field uses the existing date format to prevent TZ drift.

**Concrete fixes**:  
- Add explicit cleanup job for legacy lead keys, plus a migration verification checklist.  
- Add per-channel pause/resume and default posting time window.  
- Standardize empty metrics as `{}` and add a timezone-normalized schedule validation.

That covers the highest-value gaps without over-engineering.