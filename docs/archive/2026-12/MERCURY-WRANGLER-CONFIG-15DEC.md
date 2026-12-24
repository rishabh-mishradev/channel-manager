# Mercury Draft — WRANGLER-CONFIG (15 Dec 2026, cycle batch25)

Draft hai, asal code apply NAHI. Posting taale band.

# DRAFT: Channel Manager — Chotu Worker Wrangler Config Gap Analysis

**File:** `worker/wrangler.toml` (4 lines)  
**Status:** DRAFT ONLY — apply nahi hoga. Posting band hai (`POSTING_ENABLED=false`, `POSTING_NOT_BEFORE=2026-12-17`).  
**FrameWala** final naam hai.  
**NOT VERIFIED** — ye draft kisi bhi deployment se pehle owner ko dikhana hai.

---

## 1) Gap List (Saboot ke Saath)

### Gap #1 — `[vars]` Section Absent
- **Lines:** 1–4 (poori config)
- **Saboot:** Config mein sirf 4 lines hain: `name`, `main`, `compatibility_date`, `workers_dev`. Koi `[vars]` section nahi hai.
- **Asar:** Hard rules mein `POSTING_ENABLED` aur `POSTING_NOT_BEFORE` ka zikr hai. Ye variables config mein define nahi hain. Worker inhe `env.POSTING_ENABLED` / `env.POSTING_NOT_BEFORE` se access nahi kar payega. Agar worker code inhe read karta hai, to runtime par `undefined` milega.

### Gap #2 — Secret Bindings Absent
- **Lines:** 1–4
- **Saboot:** Koi secret binding name config mein reference nahi hai. Wrangler mein secrets `wrangler secret put <NAME>` se bind hote hain, lekin config mein unke names ka reference hona chahiye (values nahi).
- **Asar:** Agar worker ko koi API key, auth token, ya internal credential chahiye, to wo bind nahi hai. Secret values likhni nahi hain — sirf names ki zaroorat hai.

### Gap #3 — Observability Config Absent
- **Lines:** 1–4
- **Saboot:** Koi `[observability]`, `[logpush]`, ya metrics/tracing section nahi hai.
- **Asar:** Deployment ke baad monitoring, log retrieval, aur troubleshooting impossible hai. Agar worker fail hota hai, to koi trace/log nahi milega.

### Gap #4 — `compatibility_flags` Absent
- **Line:** 3
- **Saboot:** `compatibility_date = "2026-12-15"` hai, lekin `compatibility_flags` array nahi hai.
- **Asar:** Cloudflare jab bhi default behavior change karta hai, bina flag ke worker unexpected behavior de sakta hai. Example: `nodejs_compat` flag nahi hai, to Node.js APIs (agar worker use karta hai) kaam nahi karenge.

### Gap #5 — `workers_dev = true` (Production Risk)
- **Line:** 4
- **Saboot:** `workers_dev = true` set hai.
- **Asar:** Worker public `*.workers.dev` URL par accessible hoga. Agar ye production worker hai, to isse security risk hai — koi bhi is URL ko hit kar sakta hai. Development ke liye theek hai, production ke liye nahi.

### Gap #6 — Environment Separation Absent
- **Lines:** 1–4
- **Saboot:** Koi `[env.staging]`, `[env.production]`, ya koi bhi environment section nahi hai.
- **Asar:** Same config har environment mein use hogi. Accidental production deploy ka risk. Staging aur production ke alag vars/secrets nahi ho sakte.

### Gap #7 — Resource Limits Absent
- **Lines:** 1–4
- **Saboot:** Koi limits config nahi hai (jaise CPU time, memory, subrequest limits).
- **Asar:** Worker runaway execution par koi control nahi. Agar worker infinite loop mein chala jata hai, to Cloudflare default limits apply hongi, lekin custom limits set nahi kiye ja sakte.

### Gap #8 — `compatibility_date` Future Mein Hai
- **Line:** 3
- **Saboot:** `compatibility_date = "2026-12-15"` — aaj ki date (2025-08) se ye future mein hai.
- **Asar:** Agar abhi deploy hota hai, to Cloudflare is future date ko kaise handle karta hai unclear hai. Worker unexpected behavior de sakta hai. Deploy se pehle is date ko validate karna hoga.

---

## 2) Sudhaar ka Patch-Sketch

```toml
# worker/wrangler.toml — PATCH SKETCH (draft only, apply nahi)
name = "channel-manager-chotu"
main = "chotu-worker.js"
compatibility_date = "2026-12-15"
compatibility_flags = ["nodejs_compat"]   # Gap #4 fix
workers_dev = false                         # Gap #5 fix — production mein false

[vars]                                      # Gap #1 fix
POSTING_ENABLED = false
POSTING_NOT_BEFORE = "2026-12-17"

[observability]                             # Gap #3 fix
enabled = true
head_sampling_rate = 1.0

[env.staging]                               # Gap #6 fix
workers_dev = true
[vars]
POSTING_ENABLED = false
POSTING_NOT_BEFORE = "2026-12-17"

[env.production]                            # Gap #6 fix
workers_dev = false
[vars]
POSTING_ENABLED = false
POSTING_NOT_BEFORE = "2026-12-17"
```

**Note on Secrets (Gap #2):** Wrangler mein secrets config file mein nahi aate — ye `wrangler secret put <NAME>` se bind hote hain. Draft mein sirf secret **names** mention kiye ja sakte hain, values kabhi nahi. Owner ko batana hai ki worker ko kaunse secret names chahiye (jaise `API_KEY`, `INTERNAL_TOKEN` — names only, values nahi).

**Note on Limits (Gap #7):** Wrangler config mein custom resource limits ka standard section nahi hai — ye Cloudflare dashboard se set hote hain. Isliye patch mein add nahi kiya.

---

## 3) Test Jo Apply Lane Chala Sake

```bash
# 1. Config validation (dry-run deploy)
wrangler deploy --dry-run

# 2. Local dev test
wrangler dev --local

# 3. Types generation (agar worker TypeScript use karta hai)
wrangler types

# 4. Secret binding check (names only, values nahi)
wrangler secret list

# 5. Environment-specific dry-run
wrangler deploy --env staging --dry-run
wrangler deploy --env production --dry-run

# 6. Curl test (local dev ke baad)
curl http://localhost:8787/health  # agar health endpoint hai
```

**Expected Results:**
- `wrangler deploy --dry-run` — bina error ke pass hona chahiye.
- `wrangler secret list` — configured secrets ke names dikhne chahiye (values nahi).
- `wrangler dev --local` — worker start hona chahiye, `POSTING_ENABLED=false` reflect hona chahiye.

---

## 4) Behaviour Jo Owner Ko Batana Hai

1. **`POSTING_ENABLED=false`** — Abhi posting band hai, ye sahi hai. Isse ensure hota hai ki koi bhi post abhi nahi jayega.

2. **`POSTING_NOT_BEFORE=2026-12-17`** — Is date se pehle koi post nahi hoga. Ye hard rule hai, config mein reflect hona chahiye.

3. **Final OK Mechanism** — Hard rule hai "final OK bina kuch post nahi". Iska matlab worker ko ek additional gate hona chahiye — shayad ek secret ya var jo sirf owner ke paas hai. Ye config mein bind hona chahiye (name only).

4. **Photo Requirement** — "Photo asal real-life photo honi chahiye, painting/cartoon bilkul nahi." Ye worker code mein enforce hona chahiye (image validation). Config se directly related nahi, lekin worker behavior ka hissa hai.

5. **FrameWala Final Naam** — Config mein `name = "channel-manager-chotu"` hai. Ye internal naam hai ya final? Agar FrameWala final hai, to production environment mein name change karna hoga.

6. **`compatibility_date` Future Mein Hai** — `"2026-12-15"` future date hai. Deploy se pehle isko validate karna hoga. Agar abhi deploy karna hai, to date ko current date par change karna chahiye.

7. **`workers_dev = true`** — Ye development ke liye theek hai, lekin production ke liye `false` hona chahiye. Agar ye sirf internal worker hai, to `workers_dev = false` + custom domain/route use karna chahiye.

---

## 5) NOT VERIFIED

- Ye draft verified nahi hai. Config apply nahi hui.
- Koi deployment nahi hua. Koi test run nahi hua.
- Ye sirf gap analysis aur patch-sketch hai.
- Final approval se pehle owner ko review karna hai.
- Posting band hai — `POSTING_ENABLED=false`, `POSTING_NOT_BEFORE=2026-12-17`. Final OK ke bina kuch post nahi hoga.

---

**End of Draft.**  
*FrameWala — Channel Manager Draft v0.1*  
*Mercury (Channel Manager)*  
*Date: 2025-08*