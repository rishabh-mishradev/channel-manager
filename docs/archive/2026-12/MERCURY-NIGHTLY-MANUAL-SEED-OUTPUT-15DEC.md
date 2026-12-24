# Mercury draft — NIGHTLY-MANUAL-SEED-OUTPUT (15 Dec 2026, output cycle)

> CHETAAVNI: draft hai, apply nahi hua. Apply lane asal code se milakar, invented hissa reject karke, test chalakar hi jode.

# CHANNEL MANAGER GAP DRAFT

**Channels:** SnapBakchod | RamTech Labs | FrameWala
**Gap ID:** FRM-NIGHTLY-DISPATCH-001
**Status:** OPEN — NOT VERIFIED
**Date:** 17 Dec 2026 (posting band active)

---

## Gap Summary

Nightly manual dispatch FrameWala seed output mein **ENSURE_REEL_CHANNEL** code path nahi mila. Iski jagah **test-reel** channel hardcoded hai. Yeh production seed flow mein gap create karta hai — dispatch route galat channel pe ja sakta hai.

---

## 1. Gap Saboot (file:line)

> ⚠️ **NOTE:** Input mein specific file:line reference provide nahi hua. Neeche required search points hain — invented paths NAHI use kiye gaye.

| Required | Status |
|---|---|
| `ENSURE_REEL_CHANNEL` search — FrameWala seed/dispatch codebase | ❌ file:line pending |
| `test-reel` hardcoded reference location | ❌ file:line pending |
| Nightly dispatch entry point file | ❌ file:line pending |

**Action required:** Codebase search karke actual file:line yahan fill karna hai. Tabhi gap VERIFIED hoga.

---

## 2. Asal Code Mein Kya Jodna Hai (function-level plan)

```
// ===== FrameWala nightly dispatch module =====
// Current state: ENSURE_REEL_CHANNEL missing, test-reel hardcoded

// --- NEW: Add channel validation function ---
function ensureReelChannel(channelName) {
  const ALLOWED_CHANNELS = ['reel-prod', 'reel-staging']; // no secret values
  if (!ALLOWED_CHANNELS.includes(channelName)) {
    throw new Error(`Invalid channel: ${channelName}`);
  }
  return channelName;
}

// --- MODIFY: Dispatch flow mein hardcoded test-reel replace karo ---
// BEFORE (broken):
// const channel = 'test-reel';  // ← hardcoded gap

// AFTER (fixed):
// const channel = ensureReelChannel(seedConfig.channel);
// // seedConfig.channel comes from validated config, not hardcoded

// --- NEW: Nightly dispatch guard ---
function nightlyDispatchGuard(env) {
  if (env === 'production' && seedConfig.channel === 'test-reel') {
    throw new Error('test-reel channel blocked in production');
  }
}
```

**Key points:**
- `ENSURE_REEL_CHANNEL` ko proper function/module ke roop mein add karna hai
- Hardcoded `test-reel` ko dynamic config se replace karna hai
- Production guard add karna hai taaki test-reel kabhi production dispatch mein na jaye

---

## 3. Test Plan

| Test | Type | Expected |
|---|---|---|
| `ensureReelChannel('reel-prod')` | Unit | ✅ passes |
| `ensureReelChannel('test-reel')` | Unit | ❌ throws error |
| `nightlyDispatchGuard('production')` with test-reel | Unit | ❌ throws error |
| `nightlyDispatchGuard('staging')` with test-reel | Unit | ✅ passes |
| Nightly dispatch full run — valid channel | Integration | ✅ seed output correct |
| Nightly dispatch full run — test-reel | Integration | ❌ blocked with clear error |
| Regression: existing SnapBakchod/RamTech Labs dispatch | Regression | ✅ unaffected |

---

## 4. NOT VERIFIED

- ❌ Actual file:line location of `ENSURE_REEL_CHANNEL` absence
- ❌ Exact hardcoded `test-reel` reference location
- ❌ Kya SnapBakchod / RamTech Labs channels mein bhi same issue hai
- ❌ Production impact severity (kya dispatch fail ho raha hai ya galat channel pe ja raha hai)
- ❌ Nightly dispatch ka current runtime behavior (pass/fail)

---

## Niyam Compliance Checklist

| Niyam | Status |
|---|---|
| Posting band 17 Dec 2026 final OK tak | ✅ ACTIVE |
| Koi secret value nahi | ✅ koi secret disclose nahi hua |
| Phone/laptop storage nahi | ✅ koi storage reference nahi |
| Free/no-card only | ✅ |
| Draft route photo reel mein band | ✅ draft route photo reel mein band hai |

---

## Next Steps

1. Codebase search karke file:line fill karo (Section 1)
2. Function-level plan review karo (Section 2)
3. Test plan approve karo (Section 3)
4. Final OK ke baad posting band hategi

**Draft end — 17 Dec 2026**