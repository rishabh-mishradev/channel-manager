# Mercury Phase 5 Bulk 3 — 15 Dec 2026 (DRAFT, NOT APPLIED)
Source assignment: docs/CHATGPT-PHASE5-BULK-15DEC.md ([PHASE5 BULK COMPLETE]).
Scope: work packages 12-17 — song_media_acceptance (strict independent acceptance), song_asset_linkage (master/derivative registry linkage) + supabase_sync lifecycle notes, p0_amal two-output contract, app.js Approval presentation notes, schema lifecycle additive migration draft, full offline suite plan. No pipeline apply, no live HF/Kaggle/network/post/deploy/push/secrets, migration NOT executed. Posting locks band; nothing before 17 Dec 2026 IST + Rishabh final OK. Rs.0 only.

## Muse verification (separate from Mercury output)
- Mercury round1: 19,749 tokens, 2 modules + patches + SQL + tests. Chook pakdi asal code par chalakar: `pipeline.` imports (repo plain imports), pytest (repo mein nahi), asset_registry.check() dict {"ok":...} ko `res is not None` se hamesha blocked, step-4 mein _reg_check ko role= kwarg (TypeError), register() {ok,entry} ko poora dict registered mein + rollback sha256 key se jo match kabhi nahi karta, asset sha file bytes se verify nahi (jhootha sha register ho jata), thumbnail_sha=None meta mein "None" string, long cap 180s, luma fail = pass, aur luma asal mein hamesha None tha kyunki ffmpeg `-v error` metadata=print band kar deta hai; black frame YAVG asal naapa 16.0, threshold <16 use pass kar raha tha.
- Mercury corrected round: 16,976 tokens, REJECTED scope regression — register_song_package gayab karke SongAssetLinkage class, sha format 64-hex bina "sha256-" prefix (registry reject karega), accept_media rename + probe dict mein average_luma invent (probe_media deta hi nahi, har video reject), supabase/p0 patches mein invented statuses (WAITING_FOR_FREE_TEASER, LINKAGE_COMPLETE...) aur state.job()/update_job invent, SQL mein invented legacy statuses. Uska code istemal nahi hua.
- Muse splice fixes isolated /tmp/p5b3final mein round1 code par: plain imports; check() ok/wajah; wrapper call sahi; register entry nikala + ok False par BLOCKED + rollback asal entry object se; sha file bytes se verify lazmi; thumbnail_sha sirf ho tab bhejo; long max_duration parameter default 600; teaser min 1s; luma fail-closed + ffmpeg -v info; black threshold 20 (uncalibrated, ek fixture par naapa).
- Isolated probe (socket guard, ffmpeg lavfi fixtures): 14/14 PASS — long/teaser/master accepted, black long reject, silent teaser reject, wrong dims reject, missing BLOCKED, package 4 asset register + audio_sha linkage + "None" thumbnail nahi, same-job idempotent, dusra job same file blocked bina aadha register, jhootha sha blocked kuch register nahi, same-sha pair blocked. Network zero.
- p0 validate_song_output_pair probe: sahi pair ok, same sha reject; par asal song_outputs() teaser mein derivative flag hai hi nahi — apply par _SONG_TEASER mein "derivative": True jodna hoga warna apna hi contract fail.
- Schema SQL round1 wala sahi hai: purane 10 status + WAITING_FOR_LYRICS/WAITING_FOR_VOCAL_REVIEW/WAITING_FOR_LYRIC_ALIGNMENT/QA_FAILED, constraint naam asal. Rollback se pehle naye status wali row blocked mein badalni hongi (warning jodna apply par). Migration Rishabh ka SQL-editor kadam, execute nahi hui.
- app.js patch round1 sirf sketch hai: genLifecycle switch nahi if-chain hai (app.js:165), portrait() invented hai. Asal apply design: genLifecycle mein 4 naye label if-chain mein, renderApproval mein songPackage dono derivative alag card + lyrics/pronunciation/vocal-alignment-audio report + hash, approve sirf dono READY + fingerprint + rights ok par, esc() har jagah, deploy/app.js same. Implemented nahi.
- supabase_sync design (asal anchors): lifecycle_of (supabase_sync.py:1294) mein 4 naye status uppercase passthrough WAITING_FOR_FREE_* ke saath; resume_waiting inhe resume na kare (sirf quota/GPU wait resume hota hai, ye owner/review wait hain).
- NOT apply-ready as-is: modules naye hain caller integration (generation_jobs._run_song acceptance+linkage order) implemented nahi; app.js/supabase patch design hai code nahi; schema migration owner kadam; luma threshold uncalibrated; bulk1+2 apply decision ke baad hi lagega. REAL ACE GENERATION: NOT EXECUTED. REAL VOCAL ACCEPTANCE: NOT VERIFIED.
- Full offline suite plan (package 17): bulk1 test_song_factory (lyrics/weekly/provider/Kaggle jobs extraction, push_kernel_calls=0), bulk2 vocal/audio/alignment/photo/derivative tests, bulk3 ye probe test_song_factory_bulk3.py naam se pipeline/tests/ mein; sab plain python3 script, socket guard, lavfi fixtures, commands `python3 pipeline/tests/test_*.py`; network-zero proof socket connect patch + provider call counters; posting-zero POSTING_ENABLED=false assert.
- Next slice: bulk1+2+3 apply batch (modules pipeline mein, caller wiring, app/supabase patch asal code par, schema SQL Rishabh ko), phir laptop test + push bolna + exact-SHA CI.

---

## Final spliced draft code (Mercury round1 + Muse splice fixes; NOT in pipeline)


### pipeline/song_media_acceptance.py

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
DRAFT module — Song Factory Phase 5, Pkg 12
pipeline/song_media_acceptance.py

Strict, independent media acceptance built above media_probe.
No network, no heavy deps (stdlib + subprocess ffmpeg/ffprobe).

Report shape:
    {"ok": bool,
     "status": "ACCEPTED"|"QA_FAILED"|"BLOCKED",
     "problems": [str, ...],
     "sha256": "sha256-<64hex>"|None,
     "probe": <probe dict>}

Fail-closed rules applied:
  - symlink -> BLOCKED
  - missing/non-file or zero file -> BLOCKED/QA_FAILED
  - silent media (max_volume_db ≈ -inf) -> QA_FAILED
  - black frame sample (avg luma < threshold) -> QA_FAILED
  - probe problems are expanded into human-readable prefix strings
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from pathlib import Path

_PKG_ROOT = Path(__file__).resolve().parent.parent
if str(_PKG_ROOT) not in sys.path:
    sys.path.insert(0, str(_PKG_ROOT))

from media_probe import probe_media, probe_audio

# ----------------------------------------------------------------------------
# Tunables (draft guesses, safe defaults)
# ----------------------------------------------------------------------------
MIN_FILE_BYTES = 1024
SILENT_MAX_VOLUME_DB = -55.0              # max_volume_db at/below ⇒ silent
BLACK_LUMA_THRESHOLD = 20.0  # black YAVG=16 asal naapa; uncalibrated
LUMA_SAMPLE_FRAMES = 10
LUMA_FRAME_STEP = 30

SHA256_RE_PREFIX = "sha256-"


# ----------------------------------------------------------------------------
# small public helpers
# ----------------------------------------------------------------------------
def _sha256_file(path: str, chunk: int = 1 << 20) -> str:
    """sha256 of file contents, returned as sha256-<64hex>."""
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return SHA256_RE_PREFIX + h.hexdigest()


def _probe_problems_human(probe: dict, label: str) -> list[str]:
    """Turn opaque probe['problems'] into readable entries."""
    if not probe.get("ok"):
        raw = probe.get("problems") or ["probe returned ok=False"]
        return [f"{label}: probe failed -> {raw}"]
    return []


def _pull_float(probe: dict, key: str):
    v = probe.get(key)
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _symlink_or_missing(path: str) -> list[str]:
    if not isinstance(path, str) or not path:
        return ["path is empty/missing"]
    if os.path.islink(path):
        return ["symlink rejected"]
    if not os.path.exists(path):
        return ["file does not exist"]
    if not os.path.isfile(path):
        return ["not a regular file"]
    return []


# ----------------------------------------------------------------------------
# black / luma sample (subprocess ffmpeg signalstats)
# ----------------------------------------------------------------------------
def _average_luma(path: str, samples: int = LUMA_SAMPLE_FRAMES,
                  step: int = LUMA_FRAME_STEP):
    """
    Sample avg luma across file using signalstats metadata print.
    Returns float average, or None if not obtainable.
    Offline only.  NOT VERIFIED on every ffmpeg flavour.
    """
    filt = (
        f"select='mod(n\\,{step})',"
        "signalstats,metadata=print:key=lavfi.signalstats.YAVG"
    )
    cmd = [
        "ffmpeg", "-hide_banner", "-v", "info",  # metadata=print info par aata hai, error par band
        "-i", path,
        "-vf", filt,
        "-frames:v", str(samples),
        "-an", "-f", "null", "-",
    ]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    except Exception:
        return None
    vals: list[float] = []
    for line in p.stderr.splitlines():
        if "lavfi.signalstats.YAVG=" not in line:
            continue
        try:
            vals.append(float(line.rsplit("=", 1)[1].strip()))
        except (ValueError, IndexError):
            continue
    if not vals:
        return None
    return sum(vals) / len(vals)


# ----------------------------------------------------------------------------
# acceptance implementations
# ----------------------------------------------------------------------------
def _base_report(problems, sha, probe, status=None, ok=False):
    if not status:
        status = "BLOCKED" if not ok and not probe.get("ok", True) else \
                 ("ACCEPTED" if ok else "QA_FAILED")
    return {
        "ok": bool(ok),
        "status": status,
        "problems": list(problems),
        "sha256": sha,
        "probe": probe,
    }


def accept_song_long(path: str, max_duration=600):
    """Accept a Song Factory LONG video: 1920x1080, ≥3s, ≤180s, audio present,
    not silent, not black, not empty, not symlink."""
    early = _symlink_or_missing(path)
    if early:
        return _base_report(early, None, {}, status="BLOCKED")

    probe = probe_media(path, width=1920, height=1080,
                        min_duration=3, max_duration=max_duration)
    problems = _probe_problems_human(probe, "long")

    # Strict independent dimension check (defence-in-depth)
    w, h = probe.get("width"), probe.get("height")
    if w != 1920 or h != 1080:
        problems.append(f"long: expected 1920x1080 got {w}x{h}")

    dur = _pull_float(probe, "duration")
    if dur is None or not (3 <= dur <= max_duration):
        problems.append(f"long: duration {dur} outside 3..{max_duration} s")

    if not probe.get("video_streams"):
        problems.append("long: no video stream")
    if not probe.get("audio_streams"):
        problems.append("long: no audio stream")

    nbytes = probe.get("bytes") or 0
    if nbytes < MIN_FILE_BYTES:
        problems.append(f"long: file too small ({nbytes} bytes)")

    maxdb = _pull_float(probe, "max_volume_db")
    if maxdb is not None and maxdb < SILENT_MAX_VOLUME_DB:
        problems.append(f"long: silent (max_volume_db={maxdb})")

    if not problems and probe.get("video_streams"):
        luma = _average_luma(path)
        if luma is None:
            problems.append("luma naap nahi paya — black jaanch adhoori, fail-closed")
        elif luma < BLACK_LUMA_THRESHOLD:
            problems.append(f"long: black video (avg luma {luma:.1f})")

    try:
        sha = _sha256_file(path)
    except Exception as e:
        problems.append(f"long: sha256 error {e}")
        sha = None

    return _base_report(problems, sha, probe, ok=not problems)


def accept_song_teaser(path: str):
    """Accept TEASER video: 1080x1920 (9:16), ≤30 s, audio present,
    not silent/black/empty/symlink."""
    early = _symlink_or_missing(path)
    if early:
        return _base_report(early, None, {}, status="BLOCKED")

    probe = probe_media(path, width=1080, height=1920,
                        min_duration=1, max_duration=30)
    problems = _probe_problems_human(probe, "teaser")

    w, h = probe.get("width"), probe.get("height")
    if w != 1080 or h != 1920:
        problems.append(f"teaser: expected 1080x1920 got {w}x{h}")

    dur = _pull_float(probe, "duration")
    if dur is None or not (1 <= dur <= 30):
        problems.append(f"teaser: duration {dur} outside 1..30 s")

    if not probe.get("video_streams"):
        problems.append("teaser: no video stream")
    if not probe.get("audio_streams"):
        problems.append("teaser: no audio stream")

    if (probe.get("bytes") or 0) < MIN_FILE_BYTES:
        problems.append("teaser: file too small")

    maxdb = _pull_float(probe, "max_volume_db")
    if maxdb is not None and maxdb < SILENT_MAX_VOLUME_DB:
        problems.append(f"teaser: silent (max_volume_db={maxdb})")

    if not problems and probe.get("video_streams"):
        luma = _average_luma(path)
        if luma is None:
            problems.append("luma naap nahi paya — black jaanch adhoori, fail-closed")
        elif luma < BLACK_LUMA_THRESHOLD:
            problems.append(f"teaser: black video (avg luma {luma:.1f})")

    try:
        sha = _sha256_file(path)
    except Exception as e:
        problems.append(f"teaser: sha256 error {e}")
        sha = None

    return _base_report(problems, sha, probe, ok=not problems)


def accept_song_master_audio(path: str):
    """Accept MASTER AUDIO: probe_audio bounds 5..600 s, sample_rate>0,
    not silent, not empty, not symlink."""
    early = _symlink_or_missing(path)
    if early:
        return _base_report(early, None, {}, status="BLOCKED")

    probe = probe_audio(path, min_duration=5, max_duration=600)
    problems = _probe_problems_human(probe, "master_audio")

    if not probe.get("audio_codec"):
        problems.append("master_audio: no audio codec")

    sr = probe.get("sample_rate")
    if sr is None or int(sr or 0) <= 0:
        problems.append(f"master_audio: bad sample_rate {sr}")

    dur = _pull_float(probe, "duration")
    if dur is None or not (5 <= dur <= 600):
        problems.append(f"master_audio: duration {dur} outside 5..600 s")

    if (probe.get("bytes") or 0) < MIN_FILE_BYTES:
        problems.append("master_audio: file too small")

    maxdb = _pull_float(probe, "max_volume_db")
    if maxdb is not None and maxdb < SILENT_MAX_VOLUME_DB:
        problems.append(f"master_audio: silent (max_volume_db={maxdb})")

    try:
        sha = _sha256_file(path)
    except Exception as e:
        problems.append(f"master_audio: sha256 error {e}")
        sha = None

    return _base_report(problems, sha, probe, ok=not problems)
```

### pipeline/song_asset_linkage.py

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
DRAFT module — Song Factory Phase 5, Pkg 13
pipeline/song_asset_linkage.py

- Validates first, then registers (all-or-nothing).
- Returns report with status ACCEPTED / BLOCKED.
- Registration uses pipeline.asset_registry (injected for testability).
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

_PKG_ROOT = Path(__file__).resolve().parent.parent
if str(_PKG_ROOT) not in sys.path:
    sys.path.insert(0, str(_PKG_ROOT))

from asset_registry import CHANNELS, check as _reg_check, \
    register as _reg_register
from song_media_acceptance import _sha256_file

SHA256_RE = re.compile(r"^sha256-[0-9a-f]{64}$")
EMPTY_FILE_BYTES = 1024
CONTENT_TYPES = {"song_master_audio", "song_long", "song_teaser", "song_visual"}


def _asset_errors(asset: dict, role: str, keyword: str = "asset") -> list[str]:
    problems = []
    if not isinstance(asset, dict):
        return [f"{role}: {keyword} not an object"]
    p = asset.get("path")
    if not p:
        problems.append(f"{role}: {keyword} missing path")
    elif os.path.islink(p):
        problems.append(f"{role}: {keyword} symlink rejected")
    elif not os.path.isfile(p):
        problems.append(f"{role}: {keyword} not a regular file ({p})")
    elif os.path.getsize(p) < EMPTY_FILE_BYTES:
        problems.append(f"{role}: {keyword} empty/too small")

    sha = asset.get("sha256")
    if not sha:
        problems.append(f"{role}: {keyword} missing sha256")
    elif not SHA256_RE.match(sha):
        problems.append(f"{role}: {keyword} malformed sha256 ({sha})")

    if p and os.path.isfile(p) and sha and SHA256_RE.match(sha):
        try:
            asal = _sha256_file(p)
        except Exception as e:
            problems.append(f"{role}: sha compute fail: {e}")
        else:
            if asal != sha:
                problems.append(f"{role}: diya sha file bytes se nahi milta")
    for k in ("source", "rights"):
        if not asset.get(k):
            problems.append(f"{role}: {keyword} missing '{k}'")
    return problems


def _registry_available(state, sha: str, job_id: str,
                        channel: str, role: str) -> list[str]:
    """Check we may register sha for this job/channel.
    NOT VERIFIED: actual asset_registry.check() return semantics may differ.
    """
    try:
        res = _reg_check(state, sha, job_id=job_id, channel=channel)
    except Exception as e:  # conservative fail-closed
        return [f"{role}: registry check raised: {e}"]
    if not isinstance(res, dict) or res.get("ok") is not True:
        wajah = res.get("wajah") if isinstance(res, dict) else "registry blocked"
        return [f"{role}: {wajah}"]
    return []


def register_song_package(state, *, song_master_id, job_id,
                          channel="snap",
                          master_audio, long_video, teaser_video,
                          visual_assets, _registry_register=None,
                          _registry_check=None):
    """
    Register full song package.

    Each of master_audio / long_video / teaser_video / each visual_assets item
    must be dict: {path, sha256, source, rights}.

    Returns report:
        {"ok": bool, "status": "ACCEPTED"|"BLOCKED", "problems": [...],
         "registered": [entry, ...], "song_master_id": ..., "channel": ...}
    """
    if _registry_register is None:
        _registry_register = _reg_register
    if _registry_check is None:
        _registry_check = _reg_check

    problems = []
    registered = []

    if song_master_id is None or not str(song_master_id).strip():
        problems.append("song_master_id required")
    if job_id is None or not str(job_id).strip():
        problems.append("job_id required")
    if channel not in CHANNELS:
        problems.append(f"channel '{channel}' not in {CHANNELS}")

    # 1) Validate all five roles
    visuals = visual_assets or []
    roles = [
        ("master_audio", master_audio),
        ("long_video", long_video),
        ("teaser_video", teaser_video),
    ]
    for i, v in enumerate(visuals):
        roles.append((f"visual_{i}", v))

    for role, asset in roles:
        problems.extend(_asset_errors(asset, role))

    # 2) same-sha long==teaser reject
    if isinstance(long_video, dict) and isinstance(teaser_video, dict):
        lhs, rhs = long_video.get("sha256"), teaser_video.get("sha256")
        if lhs and rhs and lhs == rhs:
            problems.append("long_video and teaser_video share same sha256")

    # 3) duplicate path across roles simple check
    seen_paths = {}
    for role, asset in roles:
        p = asset.get("path") if isinstance(asset, dict) else None
        if p:
            if p in seen_paths:
                problems.append(f"same path used for {seen_paths[p]} and {role}")
            seen_paths[p] = role

    if problems:
        return {"ok": False, "status": "BLOCKED",
                "problems": problems, "registered": registered,
                "song_master_id": song_master_id, "channel": channel}

    # 4) Pre-verify registry availability for each sha (no partial registrations)
    for role, asset in roles:
        problems.extend(_registry_available(
            state, asset["sha256"], job_id, channel, role))

    if problems:
        return {"ok": False, "status": "BLOCKED",
                "problems": problems, "registered": registered,
                "song_master_id": song_master_id, "channel": channel}

    # 5) Register — all validated; if a late exception occurs, rollback.
    master_sha = master_audio["sha256"]
    try:
        for role, asset in roles:
            content_type = {
                "master_audio": "song_master_audio",
                "long_video": "song_long",
                "teaser_video": "song_teaser",
            }.get(role, "song_visual")

            meta = dict(content_type=content_type,
                        source=asset.get("source", ""),
                        rights=asset.get("rights", ""),
                        media_ref=f"package:{song_master_id}:{role}",
                        audio_sha=master_sha)
            if asset.get("thumbnail_sha"):
                meta["thumbnail_sha"] = asset["thumbnail_sha"]
            res = _registry_register(state, asset["sha256"],
                                     channel=channel, job_id=job_id, **meta)
            if not isinstance(res, dict) or res.get("ok") is not True:
                raise RuntimeError(
                    (res or {}).get("wajah", "register blocked"))
            registered.append(res["entry"])
    except Exception as e:
        # rollback appended entries to keep all-or-nothing semantics.
        reg = state.get("assetRegistry", [])
        for ent in registered:
            if ent in reg:
                reg.remove(ent)
        return {
            "ok": False, "status": "BLOCKED",
            "problems": [f"registration failed: {e}"],
            "registered": [], "song_master_id": song_master_id,
            "channel": channel,
        }

    return {"ok": True, "status": "ACCEPTED", "problems": [],
            "registered": registered, "song_master_id": song_master_id,
            "channel": channel}
```

### pipeline/tests/test_song_factory_bulk3.py (probe)

```python
import os, socket, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
# network guard
_orig = socket.socket.connect
def _blocked(self, *a, **k): raise AssertionError("network call!")
socket.socket.connect = _blocked

from song_media_acceptance import accept_song_long, accept_song_teaser, accept_song_master_audio, _sha256_file
from song_asset_linkage import register_song_package

tmp = tempfile.mkdtemp()
def ff(args, out):
    subprocess.run(["ffmpeg","-v","error","-y"]+args+[out], check=True)
    return out

# fixtures: long 1920x1080 6s tone+testsrc, teaser 1080x1920 5s, master mp3 6s, black long, silent teaser
long_p = ff(["-f","lavfi","-i","testsrc2=size=1920x1080:rate=24:duration=6",
             "-f","lavfi","-i","sine=frequency=440:duration=6",
             "-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac","-shortest"], tmp+"/long.mp4")
teaser_p = ff(["-f","lavfi","-i","testsrc2=size=1080x1920:rate=24:duration=5",
               "-f","lavfi","-i","sine=frequency=550:duration=5",
               "-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac","-shortest"], tmp+"/teaser.mp4")
master_p = ff(["-f","lavfi","-i","sine=frequency=660:duration=6","-c:a","libmp3lame"], tmp+"/master.mp3")
black_p = ff(["-f","lavfi","-i","color=black:size=1920x1080:rate=24:duration=6",
              "-f","lavfi","-i","sine=frequency=440:duration=6",
              "-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac","-shortest"], tmp+"/black.mp4")
silent_p = ff(["-f","lavfi","-i","testsrc2=size=1080x1920:rate=24:duration=5",
               "-f","lavfi","-i","anullsrc=r=44100:cl=stereo",
               "-t","5","-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac"], tmp+"/silent.mp4")
visual_p = ff(["-f","lavfi","-i","testsrc2=size=1080x1920:rate=24:duration=2",
               "-frames:v","1"], tmp+"/visual.png")

n = 0
def check(name, cond):
    global n; n += 1
    print(("PASS" if cond else "FAIL"), name)
    assert cond, name

r = accept_song_long(long_p); check("long accepted", r["ok"] and r["status"]=="ACCEPTED" and r["sha256"]==_sha256_file(long_p))
r = accept_song_teaser(teaser_p); check("teaser accepted", r["ok"])
r = accept_song_master_audio(master_p); check("master accepted", r["ok"])
r = accept_song_long(black_p); check("black long rejected", not r["ok"] and any("black" in p or "luma" in p for p in r["problems"]))
r = accept_song_teaser(silent_p); check("silent teaser rejected", not r["ok"])
r = accept_song_long(teaser_p); check("wrong dims rejected", not r["ok"])
r = accept_song_master_audio(tmp+"/nope.mp3"); check("missing blocked", not r["ok"] and r["status"]=="BLOCKED")

def asset(p): return {"path":p,"sha256":_sha256_file(p),"source":"test","rights":"owner"}
state = {"assetRegistry": []}
r = register_song_package(state, song_master_id="snap-song-2026-W51", job_id="job1",
    master_audio=asset(master_p), long_video=asset(long_p), teaser_video=asset(teaser_p),
    visual_assets=[asset(visual_p)])
check("package registered", r["ok"] and len(r["registered"])==4 and len(state["assetRegistry"])==4)
check("linkage audio_sha", all(e.get("audio_sha")==_sha256_file(master_p) for e in state["assetRegistry"]))
check("no None thumbnail", all(e.get("thumbnail_sha")!="None" for e in state["assetRegistry"]))

# idempotent same job
r = register_song_package(state, song_master_id="snap-song-2026-W51", job_id="job1",
    master_audio=asset(master_p), long_video=asset(long_p), teaser_video=asset(teaser_p),
    visual_assets=[asset(visual_p)])
check("same job idempotent", r["ok"] and len(state["assetRegistry"])==4)

# dusra job same file = blocked, aadha register nahi
state2 = {"assetRegistry": list(state["assetRegistry"])}
r = register_song_package(state2, song_master_id="snap-song-2026-W52", job_id="job2",
    master_audio=asset(master_p), long_video=asset(long_p), teaser_video=asset(teaser_p),
    visual_assets=[])
check("dusra job blocked", not r["ok"] and len(state2["assetRegistry"])==4)

# jhootha sha
bad = asset(long_p); bad["sha256"] = "sha256-" + "0"*64
state3 = {"assetRegistry": []}
r = register_song_package(state3, song_master_id="m", job_id="j",
    master_audio=asset(master_p), long_video=bad, teaser_video=asset(teaser_p), visual_assets=[])
check("jhootha sha blocked, kuch register nahi", not r["ok"] and state3["assetRegistry"]==[])

# same sha long==teaser
state4 = {"assetRegistry": []}
r = register_song_package(state4, song_master_id="m", job_id="j",
    master_audio=asset(master_p), long_video=asset(long_p), teaser_video=asset(long_p), visual_assets=[])
check("same sha pair blocked", not r["ok"] and state4["assetRegistry"]==[])

print(f"ALL {n}/{n} PASS")
```

### p0_amal patch draft (apply par _SONG_TEASER mein derivative:True bhi)

```python
# PATCH-BULK3-START  (p0_amal.py)

def validate_song_output_pair(long_meta: dict, teaser_meta: dict) -> dict:
    """
    Strict contract check for p0 song_outputs() pair.

    Long:  platform=youtube, w=1920, h=1080, aspect=16:9, kind=song_long
    Teaser: platform=instagram, w=1080, h=1920, aspect=9:16,
            kind=song_teaser, max_sec=30, derivative=True
    Same sha across both => reject.
    Returns {"ok": bool, "problems": [str, ...]}
    """
    problems = []

    if not isinstance(long_meta, dict) or not isinstance(teaser_meta, dict):
        return {"ok": False, "problems": ["metas must be dicts"]}

    L = long_meta
    T = teaser_meta

    # --- L (long)
    if L.get("platform") != "youtube":
        problems.append("long: platform must be youtube")
    if L.get("w") != 1920 or L.get("h") != 1080:
        problems.append(f"long: dims must be 1920x1080 got {L.get('w')}x{L.get('h')}")
    if L.get("aspect") != "16:9":
        problems.append(f"long: aspect must be 16:9 got {L.get('aspect')}")
    if L.get("kind") != "song_long":
        problems.append(f"long: kind must be song_long got {L.get('kind')}")

    # --- T (teaser)
    if T.get("platform") != "instagram":
        problems.append("teaser: platform must be instagram")
    if T.get("w") != 1080 or T.get("h") != 1920:
        problems.append(f"teaser: dims must be 1080x1920 got {T.get('w')}x{T.get('h')}")
    if T.get("aspect") != "9:16":
        problems.append(f"teaser: aspect must be 9:16 got {T.get('aspect')}")
    if T.get("kind") != "song_teaser":
        problems.append(f"teaser: kind must be song_teaser got {T.get('kind')}")
    if int(T.get("max_sec") or 0) > 30:
        problems.append(f"teaser: max_sec >30 got {T.get('max_sec')}")
    if T.get("derivative") is not True:
        problems.append("teaser: derivative flag must be True")

    # --- same sha reject
    sha_keys = ("sha256", "sha", "media_sha")
    lhs = next((L.get(k) for k in sha_keys if L.get(k)), None)
    rhs = next((T.get(k) for k in sha_keys if T.get(k)), None)
    if lhs and rhs and lhs == rhs:
        problems.append("long and teaser share same sha")

    return {"ok": not problems, "problems": problems}

# PATCH-BULK3-END
```

### schema lifecycle migration DRAFT (NOT executed, Rishabh SQL-editor)

```sql
-- ============================================================
-- Migration DRAFT (NOT executed yet) — additive to generation_status
-- Existing statuses kept.  Idempotent drop/add pattern per schema.sql.
-- ============================================================

ALTER TABLE generation_jobs DROP CONSTRAINT IF EXISTS generation_jobs_generation_status_check;

ALTER TABLE generation_jobs ADD CONSTRAINT generation_jobs_generation_status_check CHECK (
  generation_status IN (
    'queued',
    'running',
    'rendered',
    'uploaded',
    'done',
    'blocked',
    'WAITING_FOR_FREE_QUOTA',
    'WAITING_FOR_FREE_GPU',
    'waiting_for_free_quota',
    'waiting_for_free_gpu',
    'WAITING_FOR_LYRICS',
    'WAITING_FOR_VOCAL_REVIEW',
    'WAITING_FOR_LYRIC_ALIGNMENT',
    'QA_FAILED'
  )
);

-- ------------------------------------------------------------
-- ROLLBACK
-- ------------------------------------------------------------
-- ALTER TABLE generation_jobs DROP CONSTRAINT IF EXISTS generation_jobs_generation_status_check;
-- ALTER TABLE generation_jobs ADD CONSTRAINT generation_jobs_generation_status_check CHECK (
--   generation_status IN (
--     'queued','running','rendered','uploaded','done','blocked',
--     'WAITING_FOR_FREE_QUOTA','WAITING_FOR_FREE_GPU',
--     'waiting_for_free_quota','waiting_for_free_gpu'
--   )
-- );
```
