# Mercury draft — audio novelty: gaana/awaaz repeat rok (15 Dec 2026)

## Gap (asal code se verify)
- Media-novelty draft (docs/MERCURY-MEDIA-NOVELTY-15DEC.md) photo/video perceptual gate hai, par usmein saaf likha tha: "Audio perceptual fingerprint is draft mein NAHI hai".
- Wahi gaana/voiceover re-encode (mp3/aac), volume badal, trim, ya teaser-cut karke dobara use ho sakta tha; exact audio_sha nahi pakadta.
- Owner niyam: koi content repeat nahi, photos/videos/audio bhi nahi, teeno channel mein.

## Mercury rounds aur chook
- Round 1 (15,069 token): mana karne par bhi test mein `pipeline.` import; BAND_EDGES 8 edges/8 bands par IndexError — har fingerprint crash (tests 1/11); None path TypeError; silence allowed; shadow env naam AUDIO_NOVELTY_SHADOW invent (asal niyam MEDIA_NOVELTY_SHADOW=1); threshold 0.95 bina naape.
- Round 2 corrected (10,248 token): scope ghata, register par ndarray JSON crash, threshold wahi 0.95 — reject.
- Final neeche wala code Mercury dhaanche par Muse splice-sudhaara hai: 0.5s window/0.25s hop (trim offset sahne), 8 band log-energy volume-invariant token, silence match saboot nahi, chhota fp bade ke andar best alignment (teaser), kind="audio" entries mediaFingerprints mein (photo/video entry poison nahi, malformed audio entry fail-closed), same-job long/teaser allowed par register bhi hota hai, silence/chhota waiting, shadow sirf MEDIA_NOVELTY_SHADOW=1 aur invalid fp par shadow bhi blocked.

## Jaanch (offline asal run, /tmp splice)
- test_audio_novelty.py **21/21 PASS**, exit 0.
- Synthetic: re-encode mp3 sim 1.000, volume -12dB 1.000, trim 2.3s 1.000, teaser-cut aac 1.000, alag audio 0.316.
- Asal Kaggle takes: take1 vs volume-10dB+aac 1.000, take1 vs 30s teaser 1.000. **Dhyaan:** take1/2/3 (wahi gaana, alag take) aapas mein 0.954-0.979 — matlab wahi gaana dusre job mein dusre take se bhi blocked hoga; same-job ke 3 take allowed hain. Ye no-repeat niyam ke hisaab se sahi hai, apply par owner ko batana hai.
- Threshold block >=0.80 / waiting >=0.55 NOT VERIFIED calibration: asal alag-alag gaano/voiceover par distribution naapna baaki hai; borderline waiting mein jata hai, chup-chaap pass nahi.
- Seema: pitch/tempo badla hua audio (speed 1.1x) bach sakta hai; registry badi hone par similarity cost badhegi (numpy vectorized hai, 60s fp = 239 token).

## Integration patch notes (apply nahi hua — Phase 5 batch chal raha hai)
1. Naya `pipeline/audio_novelty.py` + test (neeche poora code); media_novelty apply lane ke saath hi lage (mediaFingerprints seed/supabase union wahi).
2. Song: master audio ready hote hi fingerprint + check_and_register(role song_master); blocked par generation blocked, novelty commit nahi. Long/teaser same job allowed.
3. Voiceover/BGM/final MP4 audio track: render se pehle ya asset_registry.register se pehle wahi gate (role voiceover/bgm/final_audio).
4. Waiting par WAITING_FOR_MEDIA_REVIEW state, reservation niyam maujooda.
5. Apply order: media_novelty module -> ye module -> app seed -> supabase merge -> generation wiring -> offline suite -> laptop copy/test/commit -> Rishabh push -> exact-SHA CI. Rollback: wiring revert, module delete; audio entries harmless rahengi.

## Poora code — pipeline/audio_novelty.py
```python
"""Audio perceptual novelty gate: wahi gaana/awaaz dobara rok.

Exact audio_sha ke upar perceptual parat hai. Re-encode (mp3/aac),
volume badal, sample-rate badal, shuru/ant trim aur teaser-cut ke baad
bhi wahi audio pakda jata hai. Registry state["mediaFingerprints"] mein
kind="audio" entries persist hoti hain (photo/video entries se alag),
cross-channel (snap/editing/ramtech) check hota hai, same-job
long/teaser/voice-retry self-block nahi hota. Fail-closed har jagah;
enforcement default ON, shadow sirf MEDIA_NOVELTY_SHADOW=1 explicit par
(invalid fp par shadow bhi nahi). Thresholds NOT VERIFIED — asal channel
audio par calibration baaki hai, borderline waiting mein jata hai.
"""
import json
import math
import os
import re
import subprocess

import numpy as np

CHANNELS = ("snap", "editing", "ramtech")
ROLES = ("song_master", "song_long", "song_teaser", "voiceover", "bgm",
         "final_audio")
FP_VERSION = "an-v1"
# NOT VERIFIED thresholds (synthetic + 3 Kaggle take par naape, asal
# channel audio calibration baaki)
SIM_BLOCK = 0.80     # >= : duplicate blocked
SIM_WAIT = 0.55      # >= : WAITING_FOR_MEDIA_REVIEW
MIN_MATCH_WINDOWS = 8        # 8 x 0.25s hop = 2s se kam overlap par faisla nahi
SILENCE_WAIT_FRACTION = 0.90  # isse zyada silence -> waiting, pass nahi
SAMPLE_RATE = 8000
WINDOW_SAMPLES = 4000        # 0.5s window
HOP_SAMPLES = 2000           # 0.25s hop (trim offset sahne ke liye)
NUM_BANDS = 8
BAND_EDGES_HZ = [0, 150, 300, 600, 1200, 2000, 3000, 3500, 4000]
QUANT_LEVELS = 8
SILENCE_RMS = 1e-4
MAX_FILE_BYTES = 200 * 1024 * 1024
MAX_DURATION_SEC = 900
MAX_TOKENS = 3600            # 900s / 0.25 hop
FFMPEG_TIMEOUT = 120
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")


def _blocked(wajah, status="blocked"):
    return {"ok": False, "status": status, "wajah": str(wajah)[:300]}


def _token(window):
    if float(np.sqrt(np.mean(window ** 2))) < SILENCE_RMS:
        return -1
    power = np.abs(np.fft.rfft(window * np.hanning(len(window)))) ** 2
    freqs = np.fft.rfftfreq(len(window), 1.0 / SAMPLE_RATE)
    energies = []
    for i in range(NUM_BANDS):
        mask = (freqs >= BAND_EDGES_HZ[i]) & (freqs < BAND_EDGES_HZ[i + 1])
        energies.append(float(np.sum(power[mask])))
    logs = np.log10(np.asarray(energies) + 1e-12)
    centered = logs - np.mean(logs)          # volume-invariant
    std = float(np.std(centered))
    if std > 1e-9:
        centered = centered / std
    q = np.clip(((np.clip(centered, -3, 3) + 3) / 6.0
                 * (QUANT_LEVELS - 1) + 0.5).astype(int), 0, QUANT_LEVELS - 1)
    return [int(x) for x in q]


def fingerprint_audio_path(path):
    """Fingerprint dict ya blocked dict; exception kabhi bahar nahi."""
    if not isinstance(path, (str, os.PathLike)) or not str(path):
        return _blocked("audio path malformed")
    try:
        size = os.path.getsize(path)
    except OSError:
        return _blocked("audio file nahi mili")
    if size <= 0 or size > MAX_FILE_BYTES:
        return _blocked("audio file size cap ke bahar")
    cmd = ["ffmpeg", "-v", "error", "-i", str(path), "-t",
           str(MAX_DURATION_SEC + 1), "-vn", "-acodec", "pcm_s16le",
           "-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "s16le", "pipe:1"]
    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, timeout=FFMPEG_TIMEOUT)
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
        return _blocked("ffmpeg decode fail/timeout")
    if proc.returncode != 0 or not proc.stdout:
        return _blocked("ffmpeg decode fail")
    audio = (np.frombuffer(proc.stdout, dtype=np.int16).astype(np.float32)
             / 32768.0)
    if len(audio) > (MAX_DURATION_SEC + 0.5) * SAMPLE_RATE:
        return _blocked("audio duration cap se zyada")
    if len(audio) < WINDOW_SAMPLES:
        return _blocked("audio ek window se chhota", status="waiting")
    tokens = [_token(audio[s:s + WINDOW_SAMPLES])
              for s in range(0, len(audio) - WINDOW_SAMPLES + 1, HOP_SAMPLES)]
    if not tokens or len(tokens) > MAX_TOKENS:
        return _blocked("audio token cap ke bahar")
    return {"kind": "audio", "version": FP_VERSION,
            "duration_sec": round(len(audio) / SAMPLE_RATE, 3),
            "tokens": tokens}


def _valid_fp(fp):
    if not isinstance(fp, dict) or fp.get("kind") != "audio" \
            or fp.get("version") != FP_VERSION:
        return False
    toks = fp.get("tokens")
    if not isinstance(toks, list) or not toks or len(toks) > MAX_TOKENS:
        return False
    for t in toks:
        if t == -1:
            continue
        if not isinstance(t, list) or len(t) != NUM_BANDS or any(
                not isinstance(x, int) or isinstance(x, bool)
                or x < 0 or x >= QUANT_LEVELS for x in t):
            return False
    try:
        json.dumps(fp)
    except (TypeError, ValueError):
        return False
    return True


def _arr(tokens):
    return np.array([[ -9] * NUM_BANDS if t == -1 else t for t in tokens],
                    dtype=np.int16)


def similarity(fp_a, fp_b):
    """0..1; chhota fp bade ke andar best alignment par (teaser/trim)."""
    if not _valid_fp(fp_a) or not _valid_fp(fp_b):
        return 0.0
    a, b = fp_a["tokens"], fp_b["tokens"]
    query, target = (a, b) if len(a) <= len(b) else (b, a)
    q_live = sum(1 for t in query if t != -1)
    if q_live < MIN_MATCH_WINDOWS:
        return 0.0
    qa, ta = _arr(query), _arr(target)
    q_live_mask = qa[:, 0] != -9
    best = 0
    for start in range(len(target) - len(query) + 1):
        seg = ta[start:start + len(query)]
        band_ok = (np.abs(qa - seg) <= 1).sum(axis=1) >= 6
        m = int((band_ok & q_live_mask & (seg[:, 0] != -9)).sum())
        if m > best:
            best = m
            if best >= q_live:
                break
    return best / q_live


def check_and_register(state, fp, job_id, channel, role):
    if not isinstance(state, dict):
        return _blocked("state malformed")
    reg = state.get("mediaFingerprints")
    if not isinstance(reg, list):
        return _blocked("mediaFingerprints list nahi")
    if not _valid_fp(fp):
        return _blocked("audio fingerprint malformed")
    if not isinstance(job_id, str) or not _ID_RE.match(job_id):
        return _blocked("job_id malformed")
    if channel not in CHANNELS or role not in ROLES:
        return _blocked("channel/role malformed")
    live = [t for t in fp["tokens"] if t != -1]
    if len(live) / len(fp["tokens"]) <= 1 - SILENCE_WAIT_FRACTION \
            or len(live) < MIN_MATCH_WINDOWS:
        return _blocked("audio zyada silent/chhota — review",
                        status="waiting")
    shadow = os.environ.get("MEDIA_NOVELTY_SHADOW") == "1"
    worst, worst_job = 0.0, None
    for entry in reg:
        if not isinstance(entry, dict):
            return _blocked("registry entry malformed")
        if entry.get("kind") != "audio":
            continue            # photo/video entry, is gate ka kaam nahi
        if not _valid_fp(entry.get("fp")) \
                or not isinstance(entry.get("job_id"), str):
            return _blocked("audio registry entry malformed")
        if entry["job_id"] == job_id:
            continue            # same-job long/teaser/retry allowed
        sim = similarity(fp, entry["fp"])
        if sim > worst:
            worst, worst_job = sim, entry["job_id"]
    if not shadow and worst >= SIM_BLOCK:
        return _blocked(f"duplicate audio sim={worst:.3f} job={worst_job}")
    if not shadow and worst >= SIM_WAIT:
        return _blocked(f"borderline audio sim={worst:.3f} job={worst_job}",
                        status="waiting")
    reg.append({"kind": "audio", "channel": channel, "job_id": job_id,
                "role": role, "fp": fp})
    out = {"ok": True, "similarity": round(worst, 3)}
    if shadow and worst >= SIM_WAIT:
        out["shadow_warning"] = f"sim={worst:.3f} job={worst_job}"
    return out
```

## Poora code — pipeline/tests/test_audio_novelty.py
```python
"""Plain runner: python3 pipeline/tests/test_audio_novelty.py (fail exit 1)."""
import os, subprocess, sys, tempfile, wave
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
from audio_novelty import check_and_register, fingerprint_audio_path, similarity

FAIL = []
def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name, extra)
    if not cond: FAIL.append(name)

def write_wav(path, sig, sr=44100):
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((np.clip(sig, -1, 1) * 32767).astype(np.int16).tobytes())

def ff(args, out):
    subprocess.run(["ffmpeg", "-v", "error", "-y"] + args + [out], check=True)

with tempfile.TemporaryDirectory() as d:
    sr = 44100; t = np.arange(20 * sr) / sr
    write_wav(f"{d}/orig.wav", 0.5*np.sin(2*np.pi*(300+40*t)*t)
              + 0.3*np.sin(2*np.pi*900*t)*(np.sin(2*np.pi*0.5*t) > 0))
    write_wav(f"{d}/alag.wav", 0.5*np.sin(2*np.pi*(700-25*t)*t)
              + 0.25*np.sin(2*np.pi*180*t))
    write_wav(f"{d}/silence.wav", np.zeros(10 * sr))
    ff(["-i", f"{d}/orig.wav", "-codec:a", "libmp3lame", "-b:a", "96k"], f"{d}/reenc.mp3")
    ff(["-i", f"{d}/orig.wav", "-af", "volume=-12dB"], f"{d}/quiet.wav")
    ff(["-ss", "2.3", "-i", f"{d}/orig.wav"], f"{d}/trim.wav")
    ff(["-ss", "5", "-t", "8", "-i", f"{d}/orig.wav", "-codec:a", "aac"], f"{d}/teaser.m4a")
    open(f"{d}/corrupt.mp3", "wb").write(b"not audio at all" * 100)

    base = fingerprint_audio_path(f"{d}/orig.wav")
    check("fingerprint banta hai", base.get("kind") == "audio")
    for name in ("reenc.mp3", "quiet.wav", "trim.wav", "teaser.m4a"):
        s = similarity(base, fingerprint_audio_path(f"{d}/{name}"))
        check(f"{name} sim>=0.8", s >= 0.8, f"sim={s:.3f}")
    s = similarity(base, fingerprint_audio_path(f"{d}/alag.wav"))
    check("alag audio sim<0.55", s < 0.55, f"sim={s:.3f}")

    state = {"mediaFingerprints": [{"kind": "photo", "job_id": "purana"}]}
    r = check_and_register(state, base, "job1", "snap", "song_master")
    check("pehla register ok (photo entry poison nahi)", r.get("ok") is True, str(r))
    r = check_and_register(state, fingerprint_audio_path(f"{d}/reenc.mp3"),
                           "job2", "editing", "song_master")
    check("re-encode cross-channel blocked", r.get("status") == "blocked", str(r))
    r = check_and_register(state, fingerprint_audio_path(f"{d}/teaser.m4a"),
                           "job1", "snap", "song_teaser")
    check("same-job teaser allowed", r.get("ok") is True, str(r))
    r = check_and_register(state, fingerprint_audio_path(f"{d}/teaser.m4a"),
                           "job3", "ramtech", "bgm")
    check("teaser dusre job par blocked", r.get("status") == "blocked", str(r))
    r = check_and_register(state, fingerprint_audio_path(f"{d}/alag.wav"),
                           "job4", "editing", "voiceover")
    check("alag audio allowed", r.get("ok") is True, str(r))
    r = check_and_register(state, fingerprint_audio_path(f"{d}/silence.wav"),
                           "job5", "snap", "voiceover")
    check("silence waiting, pass nahi", r.get("status") == "waiting", str(r))
    check("corrupt fail-closed",
          fingerprint_audio_path(f"{d}/corrupt.mp3").get("ok") is False)
    check("missing fail-closed",
          fingerprint_audio_path(f"{d}/nahi.mp3").get("ok") is False)
    check("None path fail-closed", fingerprint_audio_path(None).get("ok") is False)
    check("malformed state fail-closed",
          check_and_register({}, base, "j", "snap", "bgm").get("ok") is False)
    check("malformed fp fail-closed",
          check_and_register({"mediaFingerprints": []}, {"kind": "audio"},
                             "j", "snap", "bgm").get("ok") is False)
    bad = {"mediaFingerprints": [{"kind": "audio", "job_id": "x", "fp": {}}]}
    check("malformed audio registry fail-closed",
          check_and_register(bad, base, "j", "snap", "bgm").get("ok") is False)
    check("bad channel fail-closed",
          check_and_register({"mediaFingerprints": []}, base, "j",
                             "youtube", "bgm").get("ok") is False)
    os.environ["MEDIA_NOVELTY_SHADOW"] = "1"
    r = check_and_register(state, fingerprint_audio_path(f"{d}/reenc.mp3"),
                           "job6", "editing", "song_master")
    check("shadow register+warning", r.get("ok") is True and "shadow_warning" in r, str(r))
    r = check_and_register(state, {"kind": "audio"}, "job7", "snap", "bgm")
    check("shadow invalid fp blocked", r.get("ok") is False)
    del os.environ["MEDIA_NOVELTY_SHADOW"]
    import json; json.dumps(state)
    check("registry JSON serializable", True)

print(f"\n{len(FAIL)} FAIL" if FAIL else "\nSAB PASS")
sys.exit(1 if FAIL else 0)
```
