# Mercury review — legacy make_* scripts (15 Dec 2026, 00:35 IST jaanch)

Muse verification: shell=True/os.system kahin nahi; bahari URL sirf translate.google.com (4) + images.pexels.com (2); repo mein in scripts ka koi code reference nahi (sirf docs/report mention). Posting bypass nahi mila.

# Review of legacy Channel Manager scripts

Scope note: I could only inspect the 21 files you pasted; I cannot verify repository-wide references (workflows, tests, cron, manifests) from this text. Where I cannot confirm "unreferenced", I say so.

---

## 1. `pipeline/make_batch_week1_snap.py`
**(1)** No posting. Renders local MP4s via `render()` → `ffmpeg` → `out=os.path.join(BASE, outname)`, under `~/workspace/management_app/output/batch_week1`. Only outbound call is TTS subprocess → `edge_tts_tunnel.py`.
**(2)** No secrets. Hardcoded absolute paths: `PY="/tmp/ttsvenv/bin/python"`, font paths `/usr/share/fonts/...` (SERIF_B, SANS_B, LAT_B).
**(3)** No shell injection: all `subprocess.check_call/Popen` use argv lists (no `shell=True`). No `rm`. ffmpeg `-y` overwrites its own cached wav/mp4 assets — benign.
**(4)** Standalone generator, no integration hooks. Likely safe to archive; confirm no workflow references it before deleting.

## 2. `pipeline/make_editing_reel_week1.py`
**(1)** No posting. `OUT = ~/workspace/management_app/output/batch_week1/editing_reel.mp4`; only network = TTS subprocess.
**(2)** No secrets. Absolute machine paths: `TUNNEL`, `PY="/tmp/ttsvenv/bin/python"`, `STOCK`, fonts.
**(3)** No shell injection (argv lists). `os.remove(mp3)` occurs only on TTS failure to delete a partial cache file — benign. `-y` overwrites outputs.
**(4)** Same verdict: dead-code archive candidate, but cannot confirm absence of references myself.

## 3. `pipeline/make_lyrics_v8.py`
**(1)** No posting. Output `output/system_v8/snapbakchod_lyrics_reel.mp4`. TTS via edge tunnel.
**(2)** No secrets. Absolute paths: `PY="/tmp/ttsvenv/bin/python"`, fonts, `BASE`/`V5A` expanduser.
**(3)** No injection. No `rm`. `-y` overwrite of own cached files.
**(4)** Note: substantial module-level code (synth/phrases loop) runs even if imported; it is a script, not a library. Archive candidate if unreferenced.

## 4. `pipeline/make_ramtech_week1.py`
**(1)** No posting. Outputs `ramtech_tech.mp4`, `ramtech_demo.mp4` under `batch_week1`. TTS via edge tunnel.
**(2)** No secrets. Absolute font + `PY` paths.
**(3)** No injection (argv lists). No rm. Overwrites own assets.
**(4)** Standalone; archive candidate.

## 5. `pipeline/make_shayari_v5.py`
**(1)** No posting. Output `output/system_v5/snapbakchod_shayari_v5.mp4`. Reads cached mp3s from `V3A`; no network.
**(2)** No secrets. Absolute font `BASE`/`V3A` paths.
**(3)** No shell injection. `ffprobe` output parsed via `float()` only. No rm; `-y` overwrites own outputs.
**(4)** Standalone; archive candidate.

## 6 & 7. `pipeline/make_shayari_v7.py` / `make_shayari_v8.py`
**(1)** No posting. Local outputs under `system_v7`/`system_v8`; TTS via edge tunnel.
**(2)** No secrets. Same absolute paths pattern (`PY`, fonts).
**(3)** No injection; no rm; self-overwrites.
**(4)** Near-duplicates (v8 only changes voice to `hi-IN-SwaraNeural` and Devanagari TTS text). Both standalone; archive candidates.

## 8. `pipeline/make_snapbakchod_comedy_sample.py`
**(1)** No posting, **but** it performs unauthenticated third-party downloads at runtime: `tts_hi()` hits `https://translate.google.com/translate_tts?...` and `bg_photo()` hits `https://images.pexels.com/photos/{pid}/...`. These are asset fetches (not publishing), but produce external network egress and side effects in any environment that runs them.
**(2)** No secrets. Absolute font paths; default `--out` uses `~`.
**(3)** No shell injection (lists). `open(path,"wb")` in `fetch()` overwrites its cache — benign. No rm.
**(4)** Standalone; archive candidate, but note the external egress if retained.

## 9. `pipeline/make_snapbakchod_sample.py`
Identical risk profile to #8 (same `fetch`/`tts_hi`/`bg_photo` helpers, different copy). No posting; no secrets; no injection; self-overwrite cache. Archive candidate.

## 10. `pipeline/make_snapbakchod_v2.py`
**(1)** No posting. Local outputs under `system_v2` (comedy/shayari). Uses gTTS `fetch` network call (same Google endpoint as #8/9).
**(2)** No secrets. Absolute font paths, `PY`-less but uses `ffmpeg` argv.
**(3)** No shell injection. `sting()`/`comedy_music()` write own files; no rm. Self-overwrites.
**(4)** Standalone; archive candidate (retains external TTS egress).

## 11. `pipeline/make_snapbakchod_v3.py`
**(1)** No posting. Local outputs under `system_v3`. TTS via `edge_tts_tunnel.py` subprocess; background images read locally from `system_v2/assets` — no network.
**(2)** No secrets. Absolute paths incl. `TUNNEL`, `BG_ASSETS`, fonts.
**(3)** No injection (argv lists); no rm; self-overwrites.
**(4)** Standalone; archive candidate.

## 12. `pipeline/make_tirchi_reel.py`
**(1)** No posting. Local output `system_v3/tirchi_tirchi_anime_reel.mp4`; audio from local `assets/tirchi_tirchi.mp3`. No network.
**(2)** No secrets. Absolute font paths and `BASE`/`ASSETS`.
**(3)** No injection; no rm; `-y` overwrite of own out.
**(4)** Standalone; archive candidate.

## 13. `pipeline/make_tirchi_v5.py`
**(1)** No posting. Local output `system_v5/tirchi_tirchi_real_reel.mp4`; audio + stock photos from local cache. No network.
**(2)** No secrets. Absolute `AUDIO` path and fonts.
**(3)** No injection; no rm; self-overwrites.
**(4)** Standalone; archive candidate.

## 14. `pipeline/make_v4.py`
**(1)** No posting. Local outputs `system_v4/snapbakchod_shayari_v4.mp4` and `tirchi_tirchi_anime_reel_v2.mp4`; reads cached V3 audio/audio parts. No network.
**(2)** No secrets. Absolute fonts, `V3A`, `OUT` expanduser.
**(3)** No injection (argv lists); `encode()` builds filter_complex from numeric/known values. No rm.
**(4)** Standalone; archive candidate.

## 15. `pipeline/make_v6.py`
**(1)** No posting. Local outputs `system_v6/snapbakchod_shayari_v6.mp4` and `editing_channel_sample_v6.mp4`.
**(2)** No secrets, **but** hardcoded personal/video paths: `R1/R5/R6 = os.path.join(HOME, "workspace/your_files/...HD.mp4")` and `MUSIC = ...output/batch2/assets/music_beat.wav`. Machine-specific; breaks on other hosts.
**(3)** No shell injection (argv lists; `ffmpeg` filter strings are internally built from fixed labels). No rm; `-y` self-overwrites.
**(4)** Standalone; archive candidate, but ensure the referenced video assets are not needed by any QA/production process.

## 16–18. `pipeline/make_voice_song_v10.py`, `v11.py`, `v12.py`
**(1)** No posting. Each renders a local MP4 under `system_v10/11/12`; audio source is local `~/workspace/user/files/upload-8a92f3b5.ogg`. No network.
**(2)** No secrets. Hardcoded absolute `VOICE_SRC` (user file) and font paths. v12 additionally imports `scipy.signal` — extra dependency.
**(3)** No shell injection (argv lists); `os.remove` only on temp wav files in v12 (cleanup). `-y` overwrites own products.
**(4)** Three near-duplicate versions of the same pipeline (v10/v11/v12). All standalone; archive candidates — likely only the newest one (v12) is worth keeping if any.

## 19. `pipeline/make_voice_song_v9.py`
**(1)** No posting. Local output `system_v9/snapbakchod_apni_awaaz_song.mp4`; reads local `upload-472ee7f3.ogg`.
**(2)** No secrets. Absolute `VOICE_SRC` and font paths.
**(3)** No injection; no rm; self-overwrites.
**(4)** Standalone; archive candidate.

## 20. `pipeline/make_voice_song_v9_dusra.py`
**(1)** No posting. Local output `system_v9/snapbakchod_tenu_yaad_dusri_awaaz.mp4`; reads local `upload-8a92f3b5.ogg`.
**(2)** No secrets. Same absolute-path pattern.
**(3)** No injection; no rm; self-overwrites.
**(4)** Standalone; archive candidate.

## 21. `pipeline/polish_voice_song_v9.py`
**(1)** No posting. Briefly `ffmpeg` re-encoders of the local v9 video with a polished mix; writes two local MP4s.
**(2)** No secrets. Absolute `SRC` and `BASE`/`ASSETS` paths.
**(3)** No shell injection; no rm; `-y` overwrites output files.
**(4)** Standalone post-processor; archive candidate.

---

# Top risks (ranked)

1. **External network egress without credentials** – `make_snapbakchod_sample.py`, `make_snapbakchod_comedy_sample.py`, and `make_snapbakchod_v2.py` call `translate.google.com/translate_tts` and `images.pexels.com` at runtime via `fetch()`/`tts_hi()`/`bg_photo()`. If any pipeline job ever executes these, they will send text to third parties and depend on external availability — a compliance/availability hazard even though they do not publish.
2. **Machine-specific absolute paths** – Almost every file hardcodes `/tmp/ttsvenv/bin/python`, `/usr/share/fonts/...`, `~/workspace/...`. Worst offenders: `make_v6.py` (`~/workspace/your_files/...`), `make_voice_song_v9/v10/v11/v12.py` (`~/workspace/user/files/upload-8a92f3b5.ogg`). Any move to another host/CI breaks them.
3. **Silent self-overwrite of cached assets** – All scripts use ffmpeg `-y` and write into shared `output/.../assets` dirs. Concurrent runs can corrupt each other’s caches. Low severity, but real in a job runner.
4. **Dead-code sprawl / version duplication** – The voice-song files (v9, v9_dusra, v10, v11, v12, polish) and shayari files (v5, v7, v8, V4 pieces) are overlapping experiments. Archiving without a grep for references risks deleting the one artifact a downstream human QA step relies on by filename (e.g., `snapbakchod_shayari_v8.mp4`).
5. **No posting/upload code found** – I saw no social API, webhook, or scheduler calls in any file. All artefacts stay local. The gating requirement (posting locked until 16 Dec 2026 + owner OK) is not bypassed by these scripts; but nothing here *enforces* the gates either — they are simply independent renderers.

---

# Verdict

- **Posting bypass:** none found; all scripts render local MP4 files.
- **Secrets:** none found (no tokens, keys, passwords).
- **Shell injection:** none found; all subprocess calls use argument lists without `shell=True`.
- **Destructive ops:** no `rm -rf` or destructive deletes; only cache/partial-file cleanup and `-y` overwrites of the scripts’ own outputs.
- **Need / archive:** based on the provided context, all 21 scripts are unpublished standalone generators and are candidates for archiving. I could not independently verify absence of references in workflows/tests/manifests, so recommend `grep -rn "make_"` (and a filename scan) across the repo *before* archiving. If you must keep anything, keep the newest variant per purpose (e.g., `make_voice_song_v12.py` over v9–v11; `make_editing_reel_week1.py`/`make_ramtech_week1.py` if batch-week1 outputs are still in use).