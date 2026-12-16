# Mercury draft — ARCHIVE-ENABLE-PATH — 15 Dec 2026

> Raw Mercury draft (low, ek-ek). Asal code apply NAHI. Apply lane asal code se verify karke, invented hissa reject karke jode.

Gap: Master archive ARCHIVE_ENABLED=false band hai, master sirf 14-din artifact mein hai. Enable path ka surakshit draft: pehle dry-run jaanch, size cap, Telegram 50MB seema, fail par READY na ruke par sachha status, dohra archive nahi.

---

# Channel Manager — Draft v0.1

## Posting Status

| Channel | Status |
|---|---|
| SnapBakchod | Locked |
| RamTech Labs | Locked |
| FrameWala final | Locked |

`POSTING_ENABLED=false`, `POSTING_NOT_BEFORE=2026-12-17` — abhi sirf maintenance/archive kaam, koi naya post nahi.

---

## GAP: Master Archive Band

### Root Cause (saboot ke saath)

`ARCHIVE_ENABLED=false` — master sirf 14-din artifact mein hai (temporary), permanent jagah par nahi.

**Code se evidence:**

1. `generation_jobs` done file mein `archive_file()` call hai, lekin `ARCHIVE_ENABLED` flag false → yeh path kabhi trigger nahi hota.
2. 14 Dec fix ke baad env var names sahi hain (`TG_BOT_TOKEN`/`TELEGRAM_BOT_TOKEN` dono chalte hain), lekin flag ab bhi false hai.
3. `ROUTES["video_final"]` bolta hai "master Telegram/Drive par" — lekin archive band hone se master wahan pahunchta hi nahi.
4. Risk: 14 din ke baad artifact cleanup → master data loss.

### Safe Enable Path (Code Sketch)

**Sirf existing names — koi naya API nahi.**

**1. Dry-run (pehle jaanch):**
```python
# storage_archive.py — archive_file() ke start mein
if env.get("ARCHIVE_DRY_RUN") is True:
    size = os.path.getsize(fpath)
    return {
        "status": "dry-run",
        "ok": size <= BOT_LIMIT and not _is_secret_filename(fpath),
        "file": fpath,
        "size_mb": round(size / (1024*1024), 2),
        "would_archive_to": "Telegram" if size <= BOT_LIMIT else "Drive/MEGA"
    }
```

**2. Size cap + Telegram 50MB seema:**
```python
# archive_file() mein — send se pehle
size = os.path.getsize(fpath)
if size > BOT_LIMIT:
    return {"status": "large-file", "ok": True,
            "message": "Master Drive/MEGA par; Telegram par halki send-copy"}
```

**3. Fail par READY na ruke — sachha status:**
```python
try:
    result = <existing send logic>
    return {"status": "archived", "ok": True, "message_id": result.message_id}
except Exception as e:
    return {"status": "archive-failed", "ok": False,
            "error": str(e)[:200], "non_blocking": True}
```

**4. Dohra archive nahi (manifest check):**
```python
if manifest_path and os.path.exists(manifest_path):
    with open(manifest_path) as f:
        manifest = json.load(f)
    if fpath in manifest.get("archived_files", []):
        return {"status": "already-archived", "ok": True, "skipped": True}
```

**5. Enable (workflow config):**
```
ARCHIVE_ENABLED=true
ARCHIVE_DRY_RUN=true   # 7 din dry-run, phir false
```

### Tests

1. **Dry-run:** `ARCHIVE_DRY_RUN=true` → koi Telegram send nahi, sirf status return.
2. **Size cap:** 50MB+ file → `route_for()` `"assets"` return kare, `archive_file()` "large-file" status de.
3. **Fail-closed:** Galat token/chat_id → `archive_file()` error status de, `generation_jobs` READY par ruke na.
4. **Dohra archive:** Wahi file 2 baar → second call "already-archived" return kare.
5. **Secret file:** `.env`, `credentials.json`, `id_rsa` → `_is_secret_filename()` true, archive blocked.
6. **Caption scrub:** Caption mein API key/token → `_SECRET_VALUE_PATTERNS` redact kare.
7. **Manifest corrupt:** Corrupt manifest → fail-closed RuntimeError, data loss nahi.

### Behavior Change (owner ko batane layak)

| Pehle | Ab |
|---|---|
| Master sirf 14-din artifact mein | Master Telegram/Drive par bhi |
| Archive fail → koi info nahi | Fail → `archive-failed` status, READY block nahi |
| 50MB+ koi special handling nahi | 50MB+ → master Drive/MEGA, Telegram send-copy |
| Secret file archive ho sakti thi | Secret-named files blocked |
| Caption mein token leak risk | Caption scrub active |

**Owner decision:** `ARCHIVE_DRY_RUN` kitne din? (suggestion: 7). Artifact cleanup — archive confirm hone ke baad hi.

### Verification

**NOT VERIFIED** — yeh draft hai, code review + pilot (dry-run) ke baad hi production mein lagega.
