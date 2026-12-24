# Mercury draft — RAMTECH-SCREENREC-INTAKE (15 Dec 2026, output cycle)

> CHETAAVNI: draft hai, apply nahi hua. Apply lane asal code se milakar, invented hissa reject karke, test chalakar hi jode.

# Channel Manager Draft — Gap Report

**Channels:** SnapBakchod | RamTech Labs | FrameWala  
**Status:** Posting band — 17 Dec 2026 final OK tak  
**Draft route:** Photo reel mein band (no draft posts)

---

## 1. Gap Saboot

**Gap:** RamTech `screen_record` format allowed hai, par asal screenshot/screen-record intake, privacy mask, aur demo reel caller wiring mein gap hai.

> ⚠️ **NOTE:** File:line references abhi tak provided nahi hain. Neeche placeholders hain — **invented path NAHI**. Actual file:line milne par fill karna hai.

| # | Kya gap hai | Proof (file:line) |
|---|---|---|
| 1 | `screen_record` format allowed hai par intake pipeline mein screenshot/screen-record capture missing hai | **[FILE:LINE — NEEDED]** |
| 2 | Privacy mask (sensitive data blur/redact) implement nahi hua | **[FILE:LINE — NEEDED]** |
| 3 | Demo reel caller wiring — caller se reel request aane par screen-record trigger nahi hota | **[FILE:LINE — NEEDED]** |

---

## 2. Asal Code Mein Kya Jodna Hai (Function-Level Plan)

### A. Screen-Record Intake

```
Function: ingest_screen_record(user_id, format, source)
- Validate format: allowed = [screen_record, screenshot]
- Capture stream: screen_record → buffer (memory only, NO storage)
- Convert to frame sequence for processing
- Return intake_id
```

**Jodna hai:**
- `capture_screen_stream()` — screen capture start/stop
- `validate_screen_format()` — format check
- `buffer_to_frames()` — buffer → frame pipeline

### B. Privacy Mask

```
Function: apply_privacy_mask(frames, mask_policy)
- Detect sensitive regions (PII, numbers, credentials)
- Apply blur/redact per mask_policy
- Return masked_frames
```

**Jodna hai:**
- `detect_sensitive_regions()` — PII detection
- `blur_region()` / `redact_region()` — masking ops
- `get_mask_policy(user_id)` — per-user mask config

### C. Demo Reel Caller Wiring

```
Function: handle_demo_reel_request(caller_id, request_type)
- Verify caller access (free/no-card only)
- Trigger screen_record capture
- Apply privacy mask
- Generate demo reel output
- Return reel_id
```

**Jodna hai:**
- `verify_caller_access()` — free/no-card check
- `trigger_screen_capture()` — capture kickoff
- `generate_demo_reel()` — final reel assembly
- `wire_caller_event()` — event listener for caller requests

---

## 3. Test Plan

| Test Case | Kya Check Karega | Expected Result |
|---|---|---|
| TC-01 | `screen_record` format intake | Intake successful, buffer filled |
| TC-02 | Invalid format rejection | Reject with error message |
| TC-03 | Privacy mask on screenshot with PII | PII blurred/redacted |
| TC-04 | Privacy mask on screen-record frames | All sensitive regions masked |
| TC-05 | Demo reel caller request (free user) | Reel generated, returned |
| TC-06 | Demo reel caller request (no-card validation) | Access denied, no charge |
| TC-07 | Storage check | No phone/laptop storage used |
| TC-08 | Secret value check | No secret values in logs/output |
| TC-09 | Posting gate | No posting before 17 Dec 2026 final OK |
| TC-10 | Draft route | Photo reel draft route blocked |

**Test env:** Sandbox only. No production data. No real user PII.

---

## 4. NOT VERIFIED (Kya Rahega)

| Item | Status |
|---|---|
| Actual production screen-record hardware/OS compatibility | ❌ NOT VERIFIED |
| Privacy mask accuracy on all edge cases (partial PII, handwritten text) | ❌ NOT VERIFIED |
| Caller wiring under high concurrency | ❌ NOT VERIFIED |
| Cross-channel behavior (SnapBakchod / FrameWala) with same gap | ❌ NOT VERIFIED |
| File:line references (abhi tak provided nahi) | ❌ NOT VERIFIED — **NEEDED** |
| Posting unblock date confirmation | ❌ NOT VERIFIED — 17 Dec 2026 final OK awaited |

---

## 5. Constraints (Niyam)

- ✅ Posting band: 17 Dec 2026 final OK tak
- ✅ Koi secret value nahi
- ✅ Phone/laptop storage nahi
- ✅ Free/no-card only
- ✅ Draft route photo reel mein band
- ❌ No invented file paths — actual file:line chahiye

---

**Next Step:** File:line references provide karo (RamTech `screen_record` intake, privacy mask, caller wiring). Tab yeh draft final karke Channel Manager ko bhej sakte hain.

**Draft length:** ~120 lines (250 se kam ✅)