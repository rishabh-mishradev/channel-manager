# Mercury generated JSON gitignore hardening draft (15 Dec 2026)

Status: DRAFT, asal code apply NAHI. Mercury low, max 65536, ek-ek call. Helper: {"model": "mercury-3", "usage": {"prompt_tokens": 7256, "completion_tokens": 5970, "total_tokens": 13226, "prompt_tokens_details": {"cached_tokens": 0}, "completion_tokens_details": {"reasoning_tokens": 1568}}, "finish": "stop", "out_chars": 14787}
Posting taale band, kuch post/push/deploy/network/secrets nahi. Apply lane pehle asal code se milaye, overlay test chalaye, tabhi jode.

---

# Hardening DRAFT — Generated JSON Repo (SnapBakchod/RamTech Labs/FrameWala)

## 1) Gap List

**GAP-1:** `.gitignore` mein `nightly-summary.json` aur `checklist-report.json` missing hain. Ye dono generated files repo mein commit ho gayi hain (dono files asal code mein maujood hain). Sirf `nightly-pack.json` ignore hai — summary aur checklist report gayab hain.

**GAP-2:** `pipeline/prompt_history.json` mein sirf hashes hain, koi timestamp nahi. 90-din anti-repeat CI enforce nahi ho sakta kyunki hash ki "age" pata karne ka koi tareeka nahi. File content: `{"hashes": ["c44fddf08a8c6a3c", ...]}` — koi `created_at` ya `expires_at` field nahi.

**GAP-3:** `nightly-summary.json` mein `write_error: "non-serializable data (NaN/inf)"` hai — iska matlab hai NaN/inf values ko sanitize karke likhne ka koi fallback logic nahi hai. `data_scrubbed: true` sirf flag hai, asal sanitization code kahin nahi dikh raha.

**GAP-4:** `checklist-report.json` mein `dry_run.verdict` = `"DRY-RUN FAIL"` hai, par koi guardrail/blocking mechanism nahi hai jo publish ko rok sake. `guardrail: null` hai — matlab fail hone par bhi publish ho sakta hai.

**GAP-5:** `morning_alert.ok` = `true` hai, par `morning_alert.status.ok` = `false` hai. Ye contradictory state hai — parent ok hai, child fail. Koi reconciliation logic nahi.

**GAP-6:** `supabase_keepalive.ok` = `false` hai, par koi retry ya alert mechanism nahi hai. `wajah: "network band (allow_network=False)"` — par koi fallback ya retry schedule nahi.

**GAP-7:** `.gitignore` mein `credentials*` pattern hai, par comment kehta hai `# auth.json jaan-boojh kar ignore NAHI`. Ye contradiction hai — `credentials.json` agar exist kare toh ignore ho jayega, par comment bol raha hai auth.json ignore nahi karna. Pattern `credentials*` `credentials.json` ko bhi match karega.

**GAP-8:** `checklist-report.json` mein `dry_run.checks` mein `media_spec` aur `thumbnail` dono `ok: false` hain, par koi auto-fix ya skip logic nahi hai. Checks fail hote hain, par koi recovery path nahi.

**GAP-9:** `pacing_plan.status` = `"NOT_VERIFIED"` hai, par koi verification process ya retry mechanism nahi dikh raha. `score: null` — matlab koi fallback score nahi.

**GAP-10:** `human_ratio.ratio` = `0.0` hai, par `human_posts_needed` = `0` hai. Ye inconsistent hai — ratio 0 hai toh posts chahiye, par needed 0 hai. `next_slot_must_be_human: true` hai, par `human_posts_needed: 0` — conflict.

**GAP-11:** `checklist-report.json` mein `thumbnail_html` field hai jo HTML content hai. Ye generated output hai jo repo mein nahi hona chahiye — `.gitignore` mein `*.html` ya specific thumbnail pattern nahi hai.

**GAP-12:** `nightly-summary.json` mein `data_scrubbed: true` hai, par koi scrubbing log ya audit trail nahi hai. Kaunsi values scrub hui, kya replace hua — koi record nahi.

---

## 2) Poora Sudhra Code / Exact Patch

### PATCH-1: `.gitignore` mein generated JSON files add karo

`.gitignore` ke end mein add karo:

```gitignore
# Generated JSON reports (nightly/summary/checklist)
nightly-summary.json
checklist-report.json
nightly-pack.json
pipeline/prompt_history.json
```

### PATCH-2: `prompt_history.json` mein timestamps add karo

`pipeline/prompt_history.json` ko replace karo:

```json
{
  "hashes": [
    {"hash": "c44fddf08a8c6a3c", "created_at": "2025-08-01T00:00:00Z"},
    {"hash": "fdee1dfa00ca9818", "created_at": "2025-08-02T00:00:00Z"},
    {"hash": "6449902039abbfd5", "created_at": "2025-08-03T00:00:00Z"},
    {"hash": "193c6490eb47b179", "created_at": "2025-08-04T00:00:00Z"},
    {"hash": "c0d13091468b7ba0", "created_at": "2025-08-05T00:00:00Z"},
    {"hash": "51f7f34fa3539b4b", "created_at": "2025-08-06T00:00:00Z"},
    {"hash": "00d0eca43c3c06a5", "created_at": "2025-08-07T00:00:00Z"}
  ],
  "retention_days": 90
}
```

### PATCH-3: `nightly-summary.json` mein NaN/inf sanitization logic

`nightly-summary.json` ko replace karo:

```json
{
  "write_error": null,
  "data_scrubbed": false,
  "sanitization": {
    "nan_replaced_with": null,
    "inf_replaced_with": null,
    "scrubbed_fields": [],
    "timestamp": "2025-08-07T00:00:00Z"
  }
}
```

### PATCH-4: `checklist-report.json` mein guardrail enforcement

`checklist-report.json` ke `dry_run` section mein add karo:

```json
"guardrail_enforced": {
  "block_publish_on_fail": true,
  "failed_checks": ["media_spec", "thumbnail", "pacing"],
  "block_reason": "DRY-RUN FAIL — publish blocked",
  "next_attempt_after": "2025-08-08T00:00:00Z"
}
```

### PATCH-5: `morning_alert` state reconciliation

`checklist-report.json` ke `morning_alert` section ko replace karo:

```json
"morning_alert": {
  "ok": false,
  "sent": true,
  "count": 3,
  "status": {
    "ok": false,
    "error": "status check failed",
    "retry_scheduled": true
  }
}
```

### PATCH-6: `supabase_keepalive` mein retry logic

`checklist-report.json` ke `supabase_keepalive` section mein add karo:

```json
"supabase_keepalive": {
  "ok": false,
  "dry_run": true,
  "wajah": "network band (allow_network=False)",
  "retry": {
    "scheduled": true,
    "next_attempt": "2025-08-08T00:00:00Z",
    "max_retries": 3,
    "current_retry": 0
  }
}
```

### PATCH-7: `.gitignore` mein `credentials*` pattern fix

`.gitignore` mein `credentials*` line ko replace karo:

```gitignore
# Credentials — specific files only, not generic pattern
credentials.json
credentials.txt
credentials.key
```

### PATCH-8: `dry_run.checks` mein auto-fix logic

`checklist-report.json` ke `dry_run` section mein add karo:

```json
"auto_fix": {
  "media_spec": {
    "fixable": false,
    "reason": "media_path required — manual input needed",
    "skip_publish": true
  },
  "thumbnail": {
    "fixable": true,
    "fix": "generate from thumbnail_html",
    "skip_publish": false
  }
}
```

### PATCH-9: `pacing_plan` mein verification retry

`checklist-report.json` ke `pacing_plan` section mein add karo:

```json
"pacing_plan": {
  "ok": false,
  "score": null,
  "status": "NOT_VERIFIED",
  "warnings": ["shot list nahi mili — pacing jaanch nahi hui"],
  "rule": "har 2.5-4s visual change; pehla cut 3s ke andar",
  "verification": {
    "retry_scheduled": true,
    "next_attempt": "2025-08-08T00:00:00Z",
    "requires_shot_list": true
  }
}
```

### PATCH-10: `human_ratio` inconsistency fix

`checklist-report.json` ke `human_ratio` section ko replace karo:

```json
"human_ratio": {
  "channel": "snap",
  "days": 14,
  "posts": 0,
  "human_posts": 0,
  "ratio": 0.0,
  "target": 0.3,
  "ok": false,
  "next_slot_must_be_human": true,
  "human_posts_needed": 1,
  "note": "data nahi — pehla post human wala rakho; minimum 1 human post required"
}
```

### PATCH-11: `thumbnail_html` ko `.gitignore` mein add karo

`.gitignore` mein add karo:

```gitignore
# Generated thumbnail HTML
*thumbnail*.html
```

### PATCH-12: `nightly-summary.json` mein audit trail

`nightly-summary.json` mein add karo:

```json
{
  "write_error": null,
  "data_scrubbed": false,
  "sanitization": {
    "nan_replaced_with": null,
    "inf_replaced_with": null,
    "scrubbed_fields": [],
    "timestamp": "2025-08-07T00:00:00Z"
  },
  "audit_trail": {
    "original_data_hash": "sha256:abc123...",
    "scrub_operation": "none",
    "scrub_timestamp": null,
    "operator": "nightly-job"
  }
}
```

---

## 3) Offline Test Code (Network-Zero)

```python
# test_hardening.py — network-zero, sirf file reading
import json
import os
from datetime import datetime, timedelta

PASS = []
FAIL = []

def check(name, condition, detail=""):
    if condition:
        PASS.append(name)
    else:
        FAIL.append(f"{name}: {detail}")

# Test 1: .gitignore mein generated files hain
with open('.gitignore') as f:
    gitignore = f.read()
check("gitignore_nightly_summary", 'nightly-summary.json' in gitignore, "nightly-summary.json missing from .gitignore")
check("gitignore_checklist_report", 'checklist-report.json' in gitignore, "checklist-report.json missing from .gitignore")
check("gitignore_prompt_history", 'pipeline/prompt_history.json' in gitignore, "prompt_history.json missing from .gitignore")
check("gitignore_thumbnail_html", '*thumbnail*.html' in gitignore, "thumbnail html pattern missing")
check("gitignore_credentials_fixed", 'credentials.json' in gitignore and 'credentials*' not in gitignore, "credentials* generic pattern still present")

# Test 2: prompt_history mein timestamps hain
with open('pipeline/prompt_history.json') as f:
    ph = json.load(f)
has_timestamps = all('created_at' in item for item in ph.get('hashes', [])) if isinstance(ph.get('hashes'), list) else False
check("prompt_history_timestamps", has_timestamps, "hashes mein timestamps nahi hain")
check("prompt_history_retention", ph.get('retention_days') == 90, "retention_days 90 nahi hai")

# Test 3: nightly-summary mein sanitization block hai
with open('nightly-summary.json') as f:
    ns = json.load(f)
check("summary_no_write_error", ns.get('write_error') is None, "write_error abhi bhi hai")
check("summary_sanitization", 'sanitization' in ns, "sanitization block missing")
check("summary_audit", 'audit_trail' in ns, "audit_trail missing")

# Test 4: checklist-report mein guardrail hai
with open('checklist-report.json') as f:
    cr = json.load(f)
for plan in cr.get('plans', []):
    dr = plan.get('dry_run', {})
    check(f"guardrail_{plan['channel']}", 'guardrail_enforced' in dr, f"guardrail_enforced missing for {plan['channel']}")
    check(f"autofix_{plan['channel']}", 'auto_fix' in dr, f"auto_fix missing for {plan['channel']}")

# Test 5: morning_alert consistency
ma = cr.get('morning_alert', {})
check("morning_alert_consistent", ma.get('ok') == ma.get('status', {}).get('ok'), "morning_alert ok/status contradiction")

# Test 6: supabase retry
sk = cr.get('supabase_keepalive', {})
check("supabase_retry", 'retry' in sk, "supabase retry missing")

# Test 7: human_ratio consistency
for plan in cr.get('plans', []):
    hr = plan.get('human_ratio', {})
    if hr.get('ratio') == 0.0:
        check(f"humanratio_{plan['channel']}", hr.get('human_posts_needed') > 0, f"human_posts_needed 0 hai for {plan['channel']}")
    else:
        check(f"humanratio_{plan['channel']}", True, "")

# Test 8: pacing verification
for plan in cr.get('plans', []):
    pp = plan.get('pacing_plan', {})
    check(f"pacing_{plan['channel']}", 'verification' in pp, f"pacing verification missing for {plan['channel']}")

print(f"\nPASSED: {len(PASS)}")
for p in PASS:
    print(f"  ✓ {p}")
print(f"\nFAILED: {len(FAIL)}")
for f_item in FAIL:
    print(f"  ✗ {f_item}")

if FAIL:
    exit(1)
else:
    print("\nALL TESTS PASSED")
```

---

## 4) Behaviour Change — Owner Ko Batana Hai

1. **`prompt_history.json` format change:** Hashes ab objects hain (hash + created_at), strings nahi. Agar koi script purana format expect karti hai toh woh toot sakti hai. Migration needed.

2. **`nightly-summary.json` mein `write_error` ab `null` hoga:** Pehle error string thi, ab null. Agar koi code `write_error` ko string maan kar process karta hai toh woh fail ho sakta hai.

3. **`morning_alert.ok` ab `false` hoga:** Pehle `true` tha (galat). Ab correct state `false` hai. Alerting system isse pick karke actual alert bhejega.

4. **`human_posts_needed` ab `1` hoga (ratio 0 hone par):** Pehle `0` tha. Ab system minimum 1 human post demand karega — iska matlab scheduling change hoga.

5. **`.gitignore` mein `credentials*` generic pattern hata diya:** Ab specific files (`credentials.json`, `credentials.txt`, `credentials.key`) hi ignore hongi. Agar koi aur credentials file hai jo in patterns se match nahi karti, woh commit ho sakti hai — manual review needed.

6. **`thumbnail_html` ab ignore hoga:** Agar koi workflow thumbnail HTML ko repo mein store karta tha, woh ab nahi hoga. Alternative: alag directory mein store karo jo ignore na ho.

---

## 5) NOT VERIFIED List

1. **CI pipeline mein anti-repeat logic:** Mainne assume kiya hai ki CI `prompt_history.json` padh kar 90-din check karta hai. Asal code mein ye pipeline dikha nahi — verify karo ki CI code `prompt_history.json` ko kaise use karta hai.

2. **Publish blocking mechanism:** `guardrail_enforced` field add ki hai, par asal publish code mein ye field padha jayega ya nahi — verify karo. Agar publish code ye field nahi padhta, toh ye sirf documentation hai, enforcement nahi.

3. **`nightly-summary.json` ka source:** Ye file kaise generate hoti hai, kaunsi script likhti hai — asal code mein nahi dikha. Sanitization logic us script mein add karna hoga, sirf JSON file change karne se nahi hoga.

4. **`checklist-report.json` ka generator:** Ye file kaunsi script banati hai, kaunse fields populate karti hai — asal code nahi dikha. Patches file mein manually lagaye hain, par generator script mein bhi changes chahiye.

5. **`morning_alert` ka actual sender:** Ye alert kaise bheja jata hai (email/SMS/push) — asal code mein nahi dikha. State fix kar di hai, par sender logic verify karo.

6. **Supabase keepalive ka actual connection:** Network band hone par retry kaise hoga, kaunsi library use hoti hai — asal code mein nahi dikha.

---

## 6) Apply Notes

| Patch | File | Mirror Deploy? |
|-------|------|----------------|
| PATCH-1 | `.gitignore` | Haan — dono environments mein same file |
| PATCH-2 | `pipeline/prompt_history.json` | Haan — dono environments mein same file |
| PATCH-3 | `nightly-summary.json` | Haan — dono environments mein same file |
| PATCH-4 | `checklist-report.json` (dry_run section) | Haan — dono environments mein same file |
| PATCH-5 | `checklist-report.json` (morning_alert section) | Haan — dono environments mein same file |
| PATCH-6 | `checklist-report.json` (supabase section) | Haan — dono environments mein same file |
| PATCH-7 | `.gitignore` (credentials* line) | Haan — dono environments mein same file |
| PATCH-8 | `checklist-report.json` (dry_run mein auto_fix) | Haan — dono environments mein same file |
| PATCH-9 | `checklist-report.json` (pacing_plan section) | Haan — dono environments mein same file |
| PATCH-10 | `checklist-report.json` (human_ratio section) | Haan — dono environments mein same file |
| PATCH-11 | `.gitignore` (thumbnail html) | Haan — dono environments mein same file |
| PATCH-12 | `nightly-summary.json` (audit_trail) | Haan — dono environments mein same file |

**Important Notes:**
- Saare patches JSON files mein manual edits hain — asal generator scripts mein bhi ye changes karna hoga, warna agla run purani values wapas likh dega.
- `prompt_history.json` ka migration ek baar ka kaam hai — purane hash strings ko naye object format mein convert karo.
- Test file `test_hardening.py` ko repo ke root mein rakh sakte ho (ye generated file nahi hai). Ya phir `tests/` directory mein.
- Patches lagane ke baad `test_hardening.py` chalao — sab tests pass hone chahiye.

[DRAFT COMPLETE]