# Mercury Draft — RENDER-DEPS-PIN (15 Dec 2026, cycle batch25)

Draft hai, asal code apply NAHI. Posting taale band.

# DRAFT — Render Deps Reproducibility Report

**File:** `requirements-render.txt` (6 lines)  
**Draft by:** Mercury (Channel Manager — SnapBakchod/RamTech Labs/FrameWala)  
**Status:** DRAFT ONLY — POSTING_ENABLED=false, no posting before 2026-12-17  
**Final naam:** FrameWala  

---

## 1) Gap List (saboot ke saath)

| # | Gap | Saboot (line) | Impact |
|---|-----|---------------|--------|
| **A** | **Python version unspecified** | Lines 1–6: koi Python version constraint nahi. Sirf pip package pins hain. | `numpy==1.26.4` (line 4) Python 3.12+ par warnings deta hai, 3.13 par compile fail kar sakta hai. Alag Python versions → alag behavior. |
| **B** | **ffmpeg system dep missing** | `edge-tts==7.4.2` (line 5) audio synthesis ke liye ffmpeg par depend karta hai (format conversion). File mein koi system dependency mention nahi. | Runner par ffmpeg installed nahi → edge-tts runtime par fail karega (silently ya cryptic error). |
| **C** | **No hash/lock file** | Lines 3–6: sirf version pins, koi SHA256 hash nahi. | Transitive dependencies resolve hote waqt future mein break kar sakti hain. Supply chain risk. |
| **D** | **Silent fail documented but unsolved** | Line 2 comment: *"awaaz chup-chaap fail hoti thi"* — lekin file mein koi mechanism nahi isko rokne ka. | Same issue repeat ho sakta hai agar deps sahi install na hon. |
| **E** | **No verification/test step** | File mein sirf requirements hain, koi import test / smoke test nahi. | Install ke baad pata nahi chalta ki sab sahi hai ya nahi. |

---

## 2) Sudhaar ka Patch-Sketch

### 2a. Improved `requirements-render.txt`

```txt
# Render deps pin (ChatGPT P0, 14 Dec 2026) — bina pin runner par
# edge-tts/websockets tha hi nahi, awaaz chup-chaap fail hoti thi.
# REQUIREMENTS: Python 3.11.x (3.12+ numpy 1.26 issues), ffmpeg >= 4.4
pillow==10.2.0 --hash=sha256:<compute_sha>
numpy==1.26.4 --hash=sha256:<compute_sha>
edge-tts==7.4.2 --hash=sha256:<compute_sha>
websockets==17.4 --hash=sha256:<compute_sha>
```

> `--hash` values `pip hash` command se compute karni hain. Ye patch-sketch hai, final values abhi nahi.

### 2b. Verification script (shell)

```bash
#!/bin/bash
# verify_render_deps.sh
set -euo pipefail

echo "[1/3] Import check..."
python -c "import PIL, numpy, edge_tts, websockets; print('DEPS OK')"

echo "[2/3] ffmpeg check..."
ffmpeg -version | head -1

echo "[3/3] edge-tts smoke test (network required)..."
python -c "
import asyncio, edge_tts
asyncio.run(edge_tts.Communicate('test').save('/tmp/test.mp3'))
print('TTS OK')
"

echo "ALL CHECKS PASSED"
```

---

## 3) Test jo apply lane chala sake

```bash
# Step 1: Fresh venv
python3.11 -m venv .venv
source .venv/bin/activate

# Step 2: Install pinned deps
pip install -r requirements-render.txt

# Step 3: Verification script
bash verify_render_deps.sh

# Expected output:
# [1/3] DEPS OK
# [2/3] ffmpeg version 4.4.x ...
# [3/3] TTS OK
# ALL CHECKS PASSED
```

---

## 4) Behaviour jo owner ko batana hai

1. **Python version pin karo** — `requirements-render.txt` mein Python version nahi hai. Yeh reproducibility ka sabse bada gap hai. **Recommendation:** Python 3.11.x (numpy 1.26.4 ke saath compatible).
2. **ffmpeg add karo** — edge-tts ko ffmpeg chahiye. System dependency ke roop mein document karo (install instructions mein).
3. **Hash pin karo** — `pip hash` se SHA256 hashes compute karke `--hash` flags add karo. Supply chain security aur reproducibility dono improve honge.
4. **Silent fail ka mechanism** — Line 2 comment mein problem noted hai, lekin solution nahi. Verification step (Section 3) ko CI/CD mein add karo taaki silent fail na ho.
5. **Comment update** — Line 1–2 comments mein "ChatGPT P0" reference hai — yeh internal context hai, public repo mein hata sakte ho.

---

## 5) NOT VERIFIED

| Item | Status |
|------|--------|
| Workflows mein is file ka istemal kaise hota hai | **NOT VERIFIED** (file sirf 6 lines hai, workflow info nahi diya gaya) |
| Runner par kaunsi Python version hai | **NOT VERIFIED** |
| ffmpeg runner par installed hai ya nahi | **NOT VERIFIED** |
| edge-tts ka exact production behavior | **NOT VERIFIED** |
| Transitive dependencies ka current state | **NOT VERIFIED** |
| CI/CD pipeline mein yeh file use hoti hai | **NOT VERIFIED** |
| `pip` version runner par | **NOT VERIFIED** |
| OS (Linux/macOS/Windows) | **NOT VERIFIED** |

---

## Summary

`requirements-render.txt` ek simple 6-line file hai jo 4 packages pin karti hai. Lekin **reproducibility ke 5 major gaps** hain: Python version missing, ffmpeg system dep missing, hashes missing, silent fail unsolved, aur verification step missing. Patch-sketch aur test script upar diya gaya hai. Owner ko batana hai ki Python 3.11.x pin kare, ffmpeg document kare, hashes add kare, aur verification script CI mein lagaye.

**Draft end. Koi posting nahi hui. POSTING_ENABLED=false.**