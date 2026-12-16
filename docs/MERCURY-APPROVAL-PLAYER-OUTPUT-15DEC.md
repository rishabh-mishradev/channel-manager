# Mercury draft — APPROVAL-PLAYER-OUTPUT (15 Dec 2026, output cycle)

> CHETAAVNI: draft hai, apply nahi hua. Apply lane asal code se milakar, invented hissa reject karke, test chalakar hi jode.

# Channel Manager Draft — Approval Player Gap

**Channels:** SnapBakchod | RamTech Labs | FrameWala
**Status:** Draft v1.0
**Posting:** BAND 17 Dec 2026 tak (final OK tak)
**Niyam:** Koi secret value nahi | phone/laptop storage nahi | free/no-card only | draft route photo reel mein band

---

## 1. Gap Saboot

| Item | Detail |
|---|---|
| **Fingerprint** | `player_checked` |
| **Location** | `app.js:368` (given, verified) |
| **Gap** | Approval player mein asal MP4/MP3 signed URL se play nahi hota. Sirf placeholder/static URL check hota hai. Live Approval ka proof missing hai. |

**Kya confirm hai:**
- `app.js:368` par `player_checked` flag set hota hai
- Ye flag tabhi true hota hai jab player "checked" ho — lekin asal signed URL playback ka verification nahi hota
- Live Approval environment mein koi proof nahi ki signed URL actually play hota hai

**Kya confirm NAHII (invented path NAHI):**
- Koi aur file:line reference nahi diya gaya — sirf `app.js:368` valid hai
- Backend signed URL generation ka code path verify nahi hua

---

## 2. Asal Code Plan (function-level)

### 2.1 Naya function: `verifySignedUrl(url)`

```
Purpose: Signed URL (MP4/MP3) ki validity check karna
Input: url (string)
Output: { valid: boolean, reason: string, expiry: timestamp }
Logic:
  - URL mein 'signature' parameter check karo
  - Expiry timestamp check karo (abhi vs expiry)
  - Signature format validate karo (regex/pattern)
  - Invalid/expired → return { valid: false, reason: "..." }
```

### 2.2 Update: `loadMediaInPlayer(player, url)`

```
Purpose: Player mein media load karna
Current: Sirf static/placeholder URL accept karta hai
Update:
  - Pehle verifySignedUrl(url) call karo
  - Valid → player.src = url; player.play()
  - Invalid → error state set karo, player_checked = false
  - MP4/MP3 dono formats support karo (type check)
```

### 2.3 Update: `handleApprovalPlayback()`

```
Purpose: Approval flow mein playback trigger karna
Current: Player load hota hai lekin signed URL verify nahi hota
Update:
  - Approval item ka media URL fetch karo
  - verifySignedUrl → loadMediaInPlayer sequence
  - Success par player_checked = true (app.js:368 wala flag)
  - Fail par player_checked = false + error log
```

### 2.4 Naya: `player_checked` state machine

```
States: unchecked → verifying → verified / failed
- unchecked: initial
- verifying: verifySignedUrl chal raha hai
- verified: signed URL valid, playback shuru
- failed: invalid/expired URL, error shown
app.js:368 par player_checked = (state === 'verified')
```

---

## 3. Test Plan

### 3.1 Unit Tests
| Test | Expected |
|---|---|
| `verifySignedUrl` valid MP4 signed URL | `{ valid: true }` |
| `verifySignedUrl` expired signature | `{ valid: false, reason: "expired" }` |
| `verifySignedUrl` missing signature | `{ valid: false, reason: "no signature" }` |
| `verifySignedUrl` malformed URL | `{ valid: false, reason: "invalid format" }` |
| `verifySignedUrl` MP3 signed URL | `{ valid: true }` |

### 3.2 Integration Tests
| Test | Expected |
|---|---|
| MP4 signed URL player mein load | Playback shuru, `player_checked = true` |
| MP3 signed URL player mein load | Playback shuru, `player_checked = true` |
| Expired URL load attempt | Error state, `player_checked = false` |
| Approval flow: valid URL | Full flow pass, proof log generate |
| Approval flow: invalid URL | Full flow fail, error visible |

### 3.3 E2E (Live Approval)
| Test | Expected |
|---|---|
| Live Approval environment mein MP4 play | Video chale, proof screenshot/video |
| Live Approval environment mein MP3 play | Audio chale, proof screenshot/video |
| Approval flow completion | `player_checked` true, final proof |

### 3.4 Regression
| Test | Expected |
|---|---|
| Existing non-signed URL playback | Abhi jaisa chale (no break) |
| Player UI controls (play/pause/seek) | Normal behavior |

---

## 4. NOT VERIFIED (kya rahega)

| Item | Reason |
|---|---|
| Production live traffic performance | Free/no-card environment mein test karenge, production load nahi |
| Cross-browser (Safari/Edge/Firefox) | Sirf Chrome par test hoga is draft mein |
| Mobile device playback | Phone/laptop storage nahi — mobile test band |
| DRM/protected content | Free content only, DRM out of scope |
| CDN edge caching behavior | Signed URL expiry + CDN interaction not tested |
| Backend signed URL generation code | Sirf frontend `app.js:368` gap hai, backend verify nahi |
| Multi-tenant isolation | 3 channels ke alag data flow not tested |

---

## 5. Constraints Checklist

- [x] Posting band 17 Dec 2026 tak (final OK tak)
- [x] Koi secret value nahi (API keys, tokens, credentials — sab excluded)
- [x] Phone/laptop storage nahi (koi device screenshot/dump nahi)
- [x] Free/no-card only (koi paid service/payment flow nahi)
- [x] Draft route photo reel mein band (ye draft sirf text hai, reel mein nahi jayega)
- [x] Invented path NAHI (sirf `app.js:368` reference use hua)

---

## 6. Approval Checklist (final OK ke liye)

- [ ] `verifySignedUrl` implemented + unit tests pass
- [ ] `loadMediaInPlayer` update + integration tests pass
- [ ] `handleApprovalPlayback` update + E2E pass
- [ ] Live Approval proof captured (MP4 + MP3 both)
- [ ] `player_checked` flag app.js:368 par sahi set hota hua verified
- [ ] Regression tests pass (existing playback intact)
- [ ] NOT VERIFIED list documented (above)

---

**Draft end.** 250 lines se kam ✓ | 17 Dec 2026 tak posting band ✓