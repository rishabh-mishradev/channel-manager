# pipeline/song_vocal_quality.py
"""Package 7: vocal/singing-quality gate for song masters.

This module is intentionally honest.  It does not claim true source
separation: the v2 analyzer (26 Dec 2026) does a lightweight
center-channel vocal extraction (vocals are usually center-panned)
plus a 180-4000 Hz bandpass, then an autocorrelation pitch tracker
on active frames only.  ``singing_confidence`` thresholds are
calibrated on real songs (see _CALIBRATION_26DEC below), not guessed.
"""
from __future__ import annotations

import array
import difflib
import math
import os
import re
import subprocess
import unicodedata
from typing import Any, Callable, Dict, List, Optional

from song_audio_quality import inspect_song_audio

_PCM_RATE = 16000
_FRAME_SEC = 0.040
_HOP_SEC = 0.040
_FRAME_N = int(_PCM_RATE * _FRAME_SEC)          # 640
_HOP_N = int(_PCM_RATE * _HOP_SEC)              # 640
_MIN_F0 = 70.0
_MAX_F0 = 500.0
_MIN_LAG = int(_PCM_RATE / _MAX_F0)
_MAX_LAG = int(_PCM_RATE / _MIN_F0)
_VOICING_CORR = 0.62
_RMS_GATE_DBFS = -40.0
_ANALYZE_MAX_SEC = 300.0  # C9/C26: poora gaana (300s seema), sirf pehle 90s nahi
_ANALYZE_MAX_FRAMES = 8000
_SUSTAIN_MIN_SEC = 0.25
_SUSTAIN_THRESHOLD_FRAMES = int(_SUSTAIN_MIN_SEC * _PCM_RATE / _HOP_N)
# Calibration 26 Dec 2026 (asal gaano par naapa gaya, andaza nahi):
# purana full-mix tarazu asal Bollywood gaano (9 clip) ko 0.31-0.49,
# ACE gaano ko 0.43-0.48 deta tha — 0.75 threshold kabhi asal gaano
# par calibrate hi nahi hua tha, isliye lyric 0.85 pass wala run #85
# gaana confidence 0.43 par ruk gaya. Naya center-vocal naap:
# asal gaane 0.385-0.586, ACE gaane 0.572-0.624, speech 0.35-0.51,
# noise 0.00. Isi saboot par HIGH=0.55 (ACE/achha gaana pass,
# speech neeche), LOW=0.30, aur lyric-mazboot raaste ka floor 0.35
# (sabse kam asal gaana 0.385). Bina lyric pass ke gaana ab bhi
# Approval mein nahi jayega — kasauti dheeli nahi, asal se mili hai.
# Saboot test: tests/test_song_vocal_calibration_26dec.py
_MEDIAN_CONFIDENCE_LOW = 0.30
_MEDIAN_CONFIDENCE_HIGH = 0.55
_LYRIC_EVIDENCE_CONF_FLOOR = 0.35
_CALIBRATION_26DEC = {
    "purana_tarazu_asal_gaane": (0.31, 0.49),
    "naya_naap_asal_gaane": (0.385, 0.586),
    "naya_naap_ace_gaane": (0.572, 0.624),
    "naya_naap_speech": (0.35, 0.51),
    "naya_naap_noise": 0.0,
}
_LYRIC_MATCH_PASS = 0.85
_LYRIC_MATCH_WAIT = 0.60
_ALLOWED_NONE = None  # sentinel


def _is_number(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _bad(reason: str) -> Dict[str, Any]:
    return {
        "status": "BLOCKED",
        "vocal_present": None,
        "singing_confidence": None,
        "tts_risk": "unknown",
        "vocal_activity_ratio": None,
        "pitch": {
            "voiced_ratio": None,
            "median_f0_hz": None,
            "f0_std_semitones": None,
            "sustained_note_ratio": None,
        },
        "lyric_match": None,
        "reasons": [reason],
        "warnings": ["no stem separation was performed"],
    }


def _center_extract(np, x):
    """Center-panned vocal extraction (STFT spectral mask).

    Vocal aam taur par center-panned hota hai; side (L-R) mein saaz
    zyada hota hai. Sirf center-dominant bin rakho. Mono-identical
    stereo par seedha mono. Ye asal Demucs separation nahi hai —
    halka, bina bhaari dependency wala andaaz hai (26 Dec calibration
    mein yahi naapa gaya tha)."""
    left, right = x[:, 0], x[:, 1]
    if float(np.max(np.abs(left - right))) < 1e-4:
        return (left + right) / 2.0
    n_fft, hop = 1024, 256
    win = np.hanning(n_fft)

    def stft(sig):
        frames = [sig[i:i + n_fft] * win
                  for i in range(0, max(1, len(sig) - n_fft), hop)]
        return np.array([np.fft.rfft(f) for f in frames])

    mid = stft((left + right) / 2.0)
    side = stft((left - right) / 2.0)
    mask = np.abs(mid) / (np.abs(mid) + np.abs(side) + 1e-9)
    mask = np.clip((mask - 0.5) * 2.0, 0, 1) ** 1.5
    masked = mid * mask
    out = np.zeros(len(left))
    norm = np.zeros(len(left))
    for i, row in enumerate(masked):
        seg = np.fft.irfft(row, n_fft) * win
        out[i * hop:i * hop + n_fft] += seg
        norm[i * hop:i * hop + n_fft] += win ** 2
    norm[norm < 1e-6] = 1.0
    return out / norm


def _bandpass(np, sig, lo=180.0, hi=4000.0):
    spec = np.fft.rfft(sig)
    freqs = np.fft.rfftfreq(len(sig), 1.0 / _PCM_RATE)
    spec[(freqs < lo) | (freqs > hi)] = 0
    return np.fft.irfft(spec, len(sig))


def _analyze_pitch_v2(np, samples: array.array,
                      channels: int) -> Dict[str, Any]:
    """Naya naap (26 Dec 2026): center-vocal + bandpass + active-frame
    denominator + median smoothing + contiguous sustained runs.

    Purana naap poore mix ke saare frame denominator mein ginta tha
    (intro/outro/saaz score kheench dete the) aur saaz pitch ko
    dhakta tha. Calibration saboot upar _CALIBRATION_26DEC mein hai.
    """
    # STFT memory seema: 120s kaafi hai (gaana ~76s tak), purana
    # raasta 300s tak jaata tha par woh halka pure-Python tha.
    max_n = int(120 * _PCM_RATE) * max(1, channels)
    raw = np.frombuffer(bytes(samples[:max_n]), dtype=np.int16)
    raw = raw.astype(np.float64) / 32768.0
    if channels >= 2:
        if len(raw) % 2:
            raw = raw[:-1]
        stereo = raw.reshape(-1, 2)
        sig = _bandpass(np, _center_extract(np, stereo))
    else:
        sig = _bandpass(np, raw)
    n = len(sig)
    total = max(0, 1 + (n - _FRAME_N) // _HOP_N)
    empty = {
        "voiced_ratio": 0.0, "voiced_active_ratio": 0.0,
        "median_f0_hz": None, "f0_std_semitones": None,
        "sustained_note_ratio": 0.0, "frame_count": total,
        "avg_jitter_st": 0.0, "movement_ratio": 0.0,
        "confidence": 0.0, "analyzer": "v2-center",
    }
    if total <= 0:
        return empty
    rms_gate = 10.0 ** (_RMS_GATE_DBFS / 20.0)
    f0s: List[Optional[float]] = [None] * total
    active = 0
    for fi in range(total):
        frame = sig[fi * _HOP_N:fi * _HOP_N + _FRAME_N]
        if float(np.sqrt(np.mean(frame ** 2))) < rms_gate:
            continue
        active += 1
        f = frame - frame.mean()
        corr = np.correlate(f, f, "full")[len(f) - 1:]
        if corr[0] <= 0:
            continue
        seg = corr[_MIN_LAG:_MAX_LAG + 1] / corr[0]
        lag = _MIN_LAG + int(np.argmax(seg))
        # Subharmonic guard: aadha lag bhi utna hi achha ho toh woh
        # lo (octave-upar ki galti roko).
        while lag // 2 >= _MIN_LAG and \
                corr[lag // 2] / corr[0] >= 0.9 * (corr[lag] / corr[0]):
            lag //= 2
        if corr[lag] / corr[0] >= 0.45:
            f0 = _PCM_RATE / lag
            if _MIN_F0 <= f0 <= _MAX_F0:
                f0s[fi] = f0
    voiced_idx = [i for i, v in enumerate(f0s) if v]
    if not voiced_idx or active == 0:
        return empty
    # Median smoothing (semitone, window 5 voiced padosi) + outlier
    # hatao — ek galat frame poora sustained/jitter na bigaade.
    sts = {i: 12.0 * math.log2(f0s[i] / 440.0) for i in voiced_idx}
    smooth: Dict[int, float] = {}
    for k, i in enumerate(voiced_idx):
        neigh = [sts[voiced_idx[j]]
                 for j in range(max(0, k - 2),
                                min(len(voiced_idx), k + 3))]
        med = float(np.median(neigh))
        if abs(sts[i] - med) <= 4.0:
            smooth[i] = med
    idx = sorted(smooth)
    if not idx:
        return empty
    voiced_active = len(idx) / active
    # Sustained: sirf contiguous frame, pitch stable (purana naap
    # gap ke paar bhi run jod deta tha).
    sust_frames = 0
    run = [idx[0]]

    def flush(r):
        nonlocal sust_frames
        if len(r) >= 7:  # 0.28s
            vals = [smooth[i] for i in r]
            if max(vals) - min(vals) <= 2.0:
                sust_frames += len(r)

    for prev, cur in zip(idx, idx[1:]):
        if cur == prev + 1 and abs(smooth[cur] - smooth[prev]) <= 1.5:
            run.append(cur)
        else:
            flush(run)
            run = [cur]
    flush(run)
    sust = sust_frames / max(1, len(idx))
    diffs = [abs(smooth[b] - smooth[a])
             for a, b in zip(idx, idx[1:]) if b == a + 1]
    jitter = float(np.mean(diffs)) if diffs else 0.0
    move = sum(1 for d in diffs if d > 1.0) / max(1, len(diffs))
    confidence = (0.30 * min(1.0, voiced_active / 0.85)
                  + 0.35 * sust
                  + 0.20 * min(1.0, move / 0.35)
                  + 0.15 * (1.0 - min(1.0, jitter / 1.5)))
    vals = [smooth[i] for i in idx]
    mean_st = sum(vals) / len(vals)
    f0_std = math.sqrt(sum((v - mean_st) ** 2 for v in vals) / len(vals))
    median_f0 = 440.0 * (2.0 ** (float(np.median(vals)) / 12.0))
    return {
        "voiced_ratio": len(idx) / total,
        "voiced_active_ratio": voiced_active,
        "median_f0_hz": median_f0,
        "f0_std_semitones": f0_std,
        "sustained_note_ratio": sust,
        "frame_count": total,
        "avg_jitter_st": jitter,
        "movement_ratio": move,
        "confidence": max(0.0, min(1.0, confidence)),
        "analyzer": "v2-center",
    }


def _analyze_pitch(samples: array.array,
                   channels: int = 1) -> Dict[str, Any]:
    """Pitch naap: numpy mile toh naya v2 center-vocal naap, warna
    purana pure-Python full-mix raasta (fail-closed fallback)."""
    try:
        import numpy as np
    except Exception:  # noqa: BLE001
        np = None
    if np is not None:
        v2_result = None
        try:
            v2_result = _analyze_pitch_v2(np, samples, channels)
        except Exception:  # noqa: BLE001
            v2_result = None  # purane raaste par giro, gate band nahi
        if v2_result is not None:
            return v2_result
    if channels >= 2:
        mono = array.array(
            "h", [int((int(samples[i]) + int(samples[i + 1])) / 2)
                  for i in range(0, len(samples) - 1, 2)])
        return _analyze_pitch_legacy(mono)
    return _analyze_pitch_legacy(samples)


def _analyze_pitch_legacy(samples: array.array) -> Dict[str, Any]:
    """Median autocorrelation pitch tracking.  Returns summary metrics."""
    n = len(samples)
    if n < _FRAME_N:
        return {
            "voiced_ratio": 0.0,
            "median_f0_hz": None,
            "f0_std_semitones": None,
            "sustained_note_ratio": 0.0,
            "frame_count": 0,
            "avg_jitter_st": 0.0,
            "movement_ratio": 0.0,
        }
    max_frames = _ANALYZE_MAX_FRAMES
    total_frames = 1 + (n - _FRAME_N) // _HOP_N
    total_frames = min(total_frames, max_frames)
    if total_frames <= 0:
        return {
            "voiced_ratio": 0.0,
            "median_f0_hz": None,
            "f0_std_semitones": None,
            "sustained_note_ratio": 0.0,
            "frame_count": 0,
            "avg_jitter_st": 0.0,
            "movement_ratio": 0.0,
        }
    voiced = []
    rms_gate_amp = 10.0 ** (_RMS_GATE_DBFS / 20.0) * 32767.0
    for fi in range(total_frames):
        start = fi * _HOP_N
        end = min(n, start + _FRAME_N)
        frame = samples[start:end]
        # RMS gate
        acc = 0.0
        for v in frame:
            acc += float(v) * float(v)
        rms = math.sqrt(acc / len(frame))
        if rms < rms_gate_amp:
            continue
        # normalized autocorrelation over f0 range, frame decimated x2
        # for speed (pure-Python CPython budget)
        frame = frame[::2]
        best_lag = 0
        best_corr = -1.0
        frame_len = len(frame)
        acc = sum(float(v) * float(v) for v in frame)
        e_root = math.sqrt(acc)
        if e_root <= 0.0:
            continue
        for lag in range(max(2, _MIN_LAG // 2), _MAX_LAG // 2 + 1):
            if lag >= frame_len:
                break
            s = 0.0
            e2 = 0.0
            for i in range(frame_len - lag):
                a = float(frame[i])
                b = float(frame[i + lag])
                s += a * b
                e2 += b * b
            denom = e_root * math.sqrt(max(e2, 1e-12))
            corr = s / denom if denom > 0 else 0.0
            if corr > best_corr:
                best_corr = corr
                best_lag = lag
        if best_corr >= _VOICING_CORR:
            f0 = _PCM_RATE / (2 * best_lag)
            if _MIN_F0 <= f0 <= _MAX_F0:
                voiced.append(f0)
    if not voiced:
        return {
            "voiced_ratio": 0.0,
            "median_f0_hz": None,
            "f0_std_semitones": None,
            "sustained_note_ratio": 0.0,
            "frame_count": total_frames,
            "avg_jitter_st": 0.0,
            "movement_ratio": 0.0,
        }
    voiced_ratio = len(voiced) / total_frames
    voiced_sorted = sorted(voiced)
    median_f0 = voiced_sorted[len(voiced_sorted) // 2]

    def st(f):
        return 12.0 * math.log2(max(f, 1.0) / 440.0)

    sts = [st(f) for f in voiced]
    mean_st = sum(sts) / len(sts)
    f0_std_st = math.sqrt(sum((x - mean_st) ** 2 for x in sts) / len(sts))

    # sustained runs with stable pitch
    sustained_runs = 0.0
    run_len = 0
    run_st = []
    for i, f0v in enumerate(voiced):
        if i == 0 or abs(st(f0v) - st(voiced[i - 1])) <= 1.5:
            run_len += 1
            run_st.append(st(f0v))
        else:
            if run_len >= _SUSTAIN_THRESHOLD_FRAMES:
                if max(run_st) - min(run_st) <= 2.0:
                    sustained_runs += run_len
            run_len = 1
            run_st = [st(f0v)]
    if run_len >= _SUSTAIN_THRESHOLD_FRAMES and max(run_st) - min(run_st) <= 2.0:
        sustained_runs += run_len
    sustained_ratio = sustained_runs / len(voiced)

    jitters = []
    movements = 0.0
    for i in range(1, len(voiced)):
        j = abs(sts[i] - sts[i - 1])
        jitters.append(j)
        if j > 1.0:
            movements += 1.0
    avg_jitter = sum(jitters) / len(jitters) if jitters else 0.0
    movement_ratio = movements / len(jitters) if jitters else 0.0
    return {
        "voiced_ratio": voiced_ratio,
        "median_f0_hz": median_f0,
        "f0_std_semitones": f0_std_st,
        "sustained_note_ratio": sustained_ratio,
        "frame_count": total_frames,
        "avg_jitter_st": avg_jitter,
        "movement_ratio": movement_ratio,
    }


_DEV_CONS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "ng",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "ny",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "f", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "व": "w", "श": "sh",
    "ष": "sh", "स": "s", "ह": "h", "ड़": "d", "ढ़": "dh",
    "क़": "q", "ख़": "kh", "ग़": "g", "ज़": "j", "फ़": "f",
}
_DEV_VOWEL = {
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u",
    "ऊ": "oo", "ऋ": "ri", "ए": "e", "ऐ": "ai", "ओ": "o",
    "औ": "au",
}
_DEV_MATRA = {
    "ा": "aa", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo",
    "ृ": "ri", "े": "e", "ै": "ai", "ो": "o", "ौ": "au",
    "ं": "n", "ँ": "n", "ः": "h",
}
_VIRAMA = "्"
_NUKTA = "़"
# Guarantee2-A: Devanagari ank (१२३) bhi roman ank banein — Whisper
# hi transcript mein ank Devanagari mein aata hai, lyrics mein
# shabd/roman ank hota hai; bina iske sahi shabd kabhi milta nahi.
_DEV_DIGITS = {chr(0x966 + i): str(i) for i in range(10)}


def devanagari_to_roman(text: str) -> str:
    """Devanagari transcript -> roman, sirf milan ke liye.
    Whisper language=hi par transcript Devanagari aata hai aur
    lyrics roman Hinglish hain — bina iske sahi gaana bhi 0/21
    score lata tha (17 Dec live jad). Schwa niyam: consonant ke
    baad matra na ho toh 'a', shabd ke aakhir wala schwa girta
    hai (likhta -> likhtaa nahi, mohabbat -> mohabbat)."""
    text = unicodedata.normalize("NFC", str(text))
    if not any("\u0900" <= c <= "\u097f" for c in text):
        return text
    # Guarantee3: ॐ/ओं ka roman "om" hai — pehle ॐ waisa hi
    # reh jata tha aur roman "om" se kabhi milta nahi tha.
    text = text.replace("ॐ", "om").replace("ओं", "om")
    out = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        pair = text[i:i + 2]
        if pair in _DEV_CONS and len(pair) == 2 and pair[1] == _NUKTA:
            cons, i = _DEV_CONS[pair], i + 2
        elif ch in _DEV_CONS:
            cons, i = _DEV_CONS[ch], i + 1
            if i < n and text[i] == _NUKTA:
                i += 1
        else:
            cons = None
        if cons is not None:
            if i < n and text[i] == _VIRAMA:
                out.append(cons)
                i += 1
            elif i < n and text[i] in ("ं", "ँ", "ः"):
                # Guarantee3: bare consonant par anusvara/visarga
                # ho toh schwa bacha rehta hai (यंत्र=yantr,
                # जंग=jang, संबंध=sanbandh) — pehle "yntr/jng"
                # ban kar roman roop se kabhi milta nahi tha.
                out.append(cons + "a" + _DEV_MATRA[text[i]])
                i += 1
                while i < n and text[i] in ("ं", "ँ", "ः"):
                    out.append(_DEV_MATRA[text[i]])
                    i += 1
            elif i < n and text[i] in _DEV_MATRA:
                out.append(cons + _DEV_MATRA[text[i]])
                i += 1
                while i < n and text[i] in ("ं", "ँ", "ः"):
                    out.append(_DEV_MATRA[text[i]])
                    i += 1
            else:
                # schwa: aage consonant/vowel ho toh 'a', shabd
                # khatm ho raha ho toh gira do
                nxt = text[i] if i < n else ""
                if nxt and not nxt.isspace():
                    out.append(cons + "a")
                else:
                    out.append(cons)
            continue
        if ch in _DEV_VOWEL:
            out.append(_DEV_VOWEL[ch])
            i += 1
            while i < n and text[i] in ("ं", "ँ", "ः"):
                out.append(_DEV_MATRA[text[i]])
                i += 1
            continue
        if ch in _DEV_MATRA:
            out.append(_DEV_MATRA[ch])
            i += 1
            continue
        if ch in _DEV_DIGITS:
            out.append(_DEV_DIGITS[ch])
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _normalize_word(w: str) -> str:
    w = devanagari_to_roman(str(w))
    w = unicodedata.normalize("NFKC", w).lower()
    return "".join(ch for ch in w if ch.isalnum() or ch.isspace()).strip()


def _phonetic_fold(w: str) -> str:
    """Hinglish awaaz-milan: Whisper transcript ki har aam
    spelling-badal ek roop mein — aaj jayegi, kal koi aur
    shabd, isliye niyam poora hai, ek-shabd wala fix nahi
    (17 Dec Rishabh aadesh). Sirf milan ke liye, asal shabd
    kabhi nahi badalta. C30: yahi ek canonical fold hai,
    song_lyric_alignment isi ko alias karta hai."""
    w = _normalize_word(w)
    # Guarantee2-A: ank wala transcript shabd se mile — ASR "do"
    # ko "2", "sau" ko "100" likh deta hai. Sirf jaane-pehchane
    # ank Hindi shabd bante hain; anjaan ank (42) waisa hi rehta
    # hai, galat ank (2 vs 3) ab bhi nahi milta.
    _NUM_WORDS = {"0": "shunya", "1": "ek", "2": "do", "3": "teen",
                  "4": "chaar", "5": "paanch", "6": "chhah",
                  "7": "saat", "8": "aath", "9": "nau", "10": "das",
                  "11": "gyarah", "12": "baarah", "20": "bees",
                  "100": "sau", "1000": "hazaar", "100000": "lakh"}
    if w in _NUM_WORDS:
        w = _NUM_WORDS[w]
    # Chhote shabd ke pakke roop: wah/woh ek hi hai
    if w == "wah":
        return "wo"
    if w == "doo":
        return "do"
    if w == "jung":
        w = "jang"  # जंग ka roman aksar jung likha jata hai
    # Guarantee3: aakhir wala -aya Devanagari mein -ay banta
    # hai (समय=samay, विजय=wijay, हृदय=hriday) — roman
    # samaya/vijaya/hridaya kabhi milte nahi the. Chhota
    # maya/aaya is seema se bahar hai.
    w = re.sub(r"aa+", "a", w)  # bhulaayaa/bhulaya ek roop pehle
    if len(w) >= 5 and w.endswith("aya"):
        w = w[:-1]
    # Aakhir wala ey/ay ek roop: kartey/karte, mujhey/mujhe,
    # sitaray/sitare — roman mein ye aam spelling hai
    if len(w) > 3 and (w.endswith("ey") or w.endswith("ay")):
        w = w[:-2] + "e"
    w = w.replace("oye", "oi")  # koye/koi ek roop
    if len(w) >= 6 and w.endswith("iye"):
        w = w[:-3] + "i"  # chahiye/chahi ek roop
    elif len(w) >= 6 and w.endswith("ie"):
        w = w[:-1]  # chahie/chahi ek roop
    if w == "ham" or w.startswith("ham"):
        w = "hum" + w[3:]  # hum/ham, humne/hamne ek roop
    # Awaaz ke aam badal: ph/f, z/j, v/w, q/k, ck/k
    w = w.replace("ph", "f").replace("z", "j").replace("v", "w")
    w = w.replace("q", "k").replace("ck", "k")
    w = w.replace("zya", "ja").replace("jya", "ja")  # zyada/jada
    # Gyaan wala jny (Devanagari conjunct) aur gy ek roop
    w = w.replace("jny", "gy")
    # Mahapran (aspirate) ek roop: kh/k, gh/g, bh/b, dh/d,
    # th/t, jh/j, chh/ch, sh/s — Whisper kabhi h gira deta
    # hai, kabhi jod deta hai (gham/gam, khushi/kusi)
    # Visarga h aspirate se pehle girta hai (दुःख=duhkh->dukh);
    # asal h (rehna, shahr) nahi girta.
    w = re.sub(r"(?<=[aeiou])h(?=[kgcjtdpb]h)", "", w)
    w = w.replace("chch", "ch")  # achchhaa/achha ek roop
    w = w.replace("chh", "ch").replace("sh", "s")
    for _asp, _plain in (("kh", "k"), ("gh", "g"), ("bh", "b"),
                         ("dh", "d"), ("th", "t"), ("jh", "j")):
        w = w.replace(_asp, _plain)
    # Urdu wala eh/ah ek roop: mehfil/mahfil, sheher/shahar
    w = w.replace("eh", "ah")
    # bahut/bohot ek roop
    w = w.replace("oho", "ahu")
    # Gaanw/gaon ek roop
    w = w.replace("anw", "ao")
    # Glide y ke saare roop: jayegi/jaaegee, gayi/gai,
    # kya/kia, pyaar/pyar, yehi/yahi — ye->ya ke baad
    # ya->ia, warna ek shabd kabhi milta hi nahi tha
    # Guarantee2-A: kyun/kyoon (क्यूँ) ek roop — yo->yu se pehle
    # yoo->yu, warna kyoon "kyuo" ban kar kabhi milta nahi tha.
    w = w.replace("yoo", "yu")
    # Guarantee2-A: shuru wala sw+a mein w aksar girta hai
    # (swapna/sapna, swagat/sagat) — dono taraf yahi fold hai.
    if w.startswith("swa"):
        w = "sa" + w[3:]
    w = w.replace("aye", "ae").replace("aae", "ae")
    w = w.replace("iye", "ie").replace("yi", "i")
    w = w.replace("ye", "ya")
    w = w.replace("yo", "yu")  # kyun/kyon ek roop
    w = w.replace("ayn", "en")  # chain/chayn ek roop
    # Lambi awaaz ek roop pehle: aa/a, ee/i, oo/u, dohra
    # akshar ek — warna tanhaai/tanhai kabhi nahi milta
    w = re.sub(r"aa+", "a", w)
    w = re.sub(r"ee+", "i", w)
    w = re.sub(r"oo+", "u", w)
    w = re.sub(r"(.)\1+", r"\1", w)
    # Diphthong ek roop: shauk/shok, aur/or, kaisa/kesa,
    # main/mein, hai/hain — ya->ia se pehle, warna
    # aaya/gaya ka aia ae ban kar bigad jata hai
    w = w.replace("ein", "en")
    w = w.replace("au", "o").replace("ou", "o")  # shouk/shok
    w = w.replace("ai", "e").replace("ea", "e")
    w = w.replace("ya", "ia")  # kya/kia, pyaar/pyar
    w = re.sub(r"(.)\1+", r"\1", w)  # kiya/kiia -> kia
    # Anusvara wala n labial se pehle m banta hai:
    # संबंध=sanbandh, roman sambandh — ek roop.
    w = re.sub(r"n(?=[bpm])", "m", w)
    # Anusvara wala n s se pehle girao: hasta/hansataa
    w = re.sub(r"n(?=s)", "", w)
    w = re.sub(r"(?<=[aeiou])n(?=h)", "", w)  # baanhon/baahon, nhi bacha rahe
    if w.endswith("y"):
        w = w[:-1] + "i"  # meri/mery ek roop
    # Beech wala schwa girao (do baar: samajh/samjh,
    # karata/karta ek roop; Devanagari mein schwa zyada)
    for _ in range(2):
        w = re.sub(r"([bcdfghjklmnpqrstvwxz])a(?=[bcdfghjklmnpqrstvwxz])",
                   r"\1", w)
    # Dohra akshar phir ek: usase/usse, sunanaa/sunna —
    # Devanagari schwa girne ke baad dohra banta hai
    w = re.sub(r"(.)\1+", r"\1", w)
    # Aakhir wala h pehle girao: hoonh/hoon, haih/hai,
    # kyunh/kyun — warna n wala niyam lagta hi nahi
    if len(w) > 2 and w.endswith("h"):
        w = w[:-1]
    # Aakhir wala n girao: hoon/hu, mein/men, nahin/nahi
    if len(w) > 2 and w.endswith("n"):
        w = w[:-1]
    # Beech wala e girao: uper/upar, kesa/kaisa, mera/meraa
    for _ in range(2):
        w = re.sub(r"([bcdfghjklmnpqrstvwxz])e(?=[bcdfghjklmnpqrstvwxz])",
                   r"\1", w)
    # Aakhir wala a girao: krishna/krishn, subha/subah,
    # mera/meraa ek roop (chhota shabd dua/wafa bacha rahe
    # isliye lambai ki shart)
    if len(w) >= 4 and w.endswith("a") and w[-2] not in "aeiou":
        w = w[:-1]
    # Aakhir wala e girao: karke/kark, mujhe/mujh,
    # chahiye/chahi ek roop
    if len(w) >= 3 and w.endswith("e") and w[-2] not in "aeiou":
        w = w[:-1]
    # Aakhir wala h girao: woh/wo, toh/to, yeh/ye
    if len(w) > 2 and w.endswith("h"):
        w = w[:-1]
    # Guarantee2-A: aakhir wala a girne ke baad n phir girao —
    # sapna (spn) vs swapn/sapn (sp) ek roop, warna Devanagari
    # roop kabhi roman se milta nahi tha.
    if len(w) > 2 and w.endswith("pn"):
        w = w[:-1]
    return w


def _edit_dist(a: str, b: str) -> int:
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1,
                           prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _token_match(a: str, b: str) -> bool:
    fa, fb = _phonetic_fold(a), _phonetic_fold(b)
    if fa == fb:
        return True
    # Ank wala shabd (word0/word1) sirf exact — edit-distance
    # se sab ek jaise ho jate hain. Pehla akshar bhi wahi ho.
    if any(c.isdigit() for c in fa) or any(c.isdigit() for c in fb):
        return False
    if len(fa) >= 4 and len(fb) >= 4 and fa[0] == fb[0]:
        allowed = 2 if min(len(fa), len(fb)) >= 10 else 1
        if abs(len(fa) - len(fb)) <= allowed and \
                _edit_dist(fa, fb) <= allowed:
            return True
    return False


# Extra-gate filler (28 Dec guarantee chunk A): humming/alap ke
# dohraaye roop — lalala, hmmmmm, aah, oho, na-na, ha-ha, heyy.
# Sirf poora shabd inhi tukdon se bana ho tabhi filler hai;
# hawa/mama/jana jaise asal shabd is pattern mein nahi aate.
_FILLER_RE = re.compile(
    r"^(?:(?:la+|na+|ha+|ho+|oh+|ah+|eh+|hey+|yeah+|oho+|aha+)+"
    r"|h+m+|m+|a+h*|o+h*|e+h*)$")


def _is_filler_word(w: str) -> bool:
    return bool(_FILLER_RE.match(str(w or "")))


def _lyric_match(expected_lines: List[str], words: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Sequence-aware lyric matching.

    Returns the same token assignment and per-line coverage used by timed
    lyric alignment. Malformed input fails closed with score=None.
    """
    if not isinstance(expected_lines, list) or not isinstance(words, list):
        return {"score": None, "matched_words": None, "expected_words": None,
                "missing_lines": [], "line_matches": []}

    if not all(isinstance(line, str) for line in expected_lines):
        return {"score": None, "matched_words": None, "expected_words": None,
                "missing_lines": [], "line_matches": []}

    for w in words:
        if not isinstance(w, dict) or not isinstance(w.get("word"), str):
            return {"score": None, "matched_words": None,
                    "expected_words": None, "missing_lines": [],
                    "line_matches": []}

    expected_words: List[str] = []
    line_word_counts: List[int] = []
    for line in expected_lines:
        # Guarantee2-A + guarantee3: section header gaya nahi
        # jata — canonical wala hi niyam, poori bracket line
        # ([Verse 1]/[Chorus x2] bhi), warna "verse 1" missing
        # shabd ban kar score girata tha. Alignment bhi yahi.
        _ls = line.strip()
        if len(_ls) >= 2 and _ls.startswith("[") \
                and _ls.endswith("]"):
            line_word_counts.append(0)
            continue
        line_words = _normalize_word(line).split()
        expected_words.extend(line_words)
        line_word_counts.append(len(line_words))

    # Guarantee2-A: ek ASR entry mein do shabd ("dil se") aa sakte
    # hain — entry ko shabd-shabd todo, warna "dil se" ek token
    # ban kar dono expected shabd missing ginata tha (score 0.8
    # par sahi gaana rukta tha).
    observed_words = []
    for w in words:
        observed_words.extend(_normalize_word(w["word"]).split())

    if not expected_words:
        return {"score": 0.0, "matched_words": 0, "expected_words": 0,
                "missing_lines": list(expected_lines), "line_matches": []}

    if len(expected_words) * max(1, len(observed_words)) > 4_000_000:
        return {"score": None, "matched_words": None,
                "expected_words": len(expected_words), "missing_lines": [],
                "line_matches": [], "error": "lyric input too large"}

    # One assignment is the source of truth for both global score and the
    # timestamped alignment gate; do not let separate DP tie-breaks disagree.
    from song_lyric_alignment import (
        _dp_assign, line_is_sung, short_line_exempt)
    matched_expected_indices = set()
    _assignments = _dp_assign(expected_words, observed_words)
    for expected_index, consumed_expected, _, _ in _assignments:
        matched_expected_indices.update(
            range(expected_index, expected_index + consumed_expected))

    matched_total = len(matched_expected_indices)
    # C6: extra (bina-bulaye) shabd muft the — galat extra line
    # bhi pass ho jati thi. Faisla: score purana (matched/expected,
    # threshold sach barkarar), par ajnabee extra shabd alag gate
    # hai — extra_ratio > 0.4 par vocal pass nahi. Humming filler
    # (la/na/ho...) aur expected shabdkosh ke shabd (kram ulta ho
    # toh bhi) extra nahi; chorus repeat expected mein dugna aata
    # hai (C11) isliye pass rehta hai.
    _consumed_observed = set()
    for _ei, _ce, _oj, _co in _assignments:
        _consumed_observed.update(range(_oj, _oj + _co))
    _expected_set = set(expected_words)
    # Guarantee2-A: apni hi line ka dohra chorus alag spelling
    # (mohabat vs mohabbat) mein aaye toh woh ajnabee extra nahi
    # hai — exact-spelling chhoot pehle se thi, folded chhoot
    # usi ka saaf roop hai. Bahar ki line ke shabd shabdkosh se
    # bahar hain, woh ab bhi extra gine jayenge.
    _expected_folded = {_phonetic_fold(_w) for _w in _expected_set}
    extra_words = sum(
        1 for _j, _w in enumerate(observed_words)
        if _j not in _consumed_observed
        and _w not in _expected_set
        and _phonetic_fold(_w) not in _expected_folded
        and not _is_filler_word(_w))
    extra_ratio = extra_words / max(1, len(expected_words))
    score = matched_total / len(expected_words)

    missing_lines = []
    short_line_exempt_lines = []
    _exempt_words = 0
    line_matches = []
    idx = 0
    for line, count in zip(expected_lines, line_word_counts):
        if count == 0:
            continue
        line_matched = sum(1 for i in range(idx, idx + count) if i in matched_expected_indices)
        line_matches.append({
            "line": line,
            "matched_words": line_matched,
            "expected_words": count,
        })
        # Shared line_is_sung (alignment gate wala hi niyam,
        # run #86 calibration) — copy wala 2/3 yahan tha, wahi
        # partein kholta tha. 1-2 shabd line global >=0.85 par
        # missing nahi (shared short_line_exempt, chhota gaana
        # savdhaan) — alignment gate bhi yahi maanta hai.
        if not line_is_sung(line_matched, count):
            if short_line_exempt(count, score,
                                 len(expected_words), _exempt_words):
                _exempt_words += count
                short_line_exempt_lines.append(line)
            else:
                missing_lines.append(line)
        idx += count

    return {
        "score": score,
        "matched_words": matched_total,
        "extra_words": extra_words,
        "extra_ratio": round(extra_ratio, 4),
        "extra_gate_pass": extra_ratio <= 0.4,
        "expected_words": len(expected_words),
        "missing_lines": missing_lines,
        "short_line_exempt_lines": short_line_exempt_lines,
        "line_matches": line_matches,
    }


def validate_song_vocals(
    path: Any,
    *,
    expected_lines: Optional[List[str]] = None,
    transcriber: Optional[Callable[[str], Dict[str, Any]]] = None,
    audio_report: Optional[Dict[str, Any]] = None,
    allow_unverified_lyrics: bool = False,
) -> Dict[str, Any]:
    """Validate that a song master contains real singing.

    ``transcriber`` is an injected callable: path -> {words:[...]} or {error}.
    This function never guesses lyric content.
    """
    if expected_lines is not None:
        if not isinstance(expected_lines, list):
            return _bad("expected_lines must be a list or None")
        if not all(isinstance(line, str) for line in expected_lines):
            return _bad("expected_lines must contain only strings")
    if transcriber is not None and not callable(transcriber):
        return _bad("transcriber must be callable")
    if audio_report is not None and not isinstance(audio_report, dict):
        return _bad("audio_report must be a dict or None")
    try:
        path = os.fspath(path)
    except Exception:  # noqa: BLE001
        return _bad("path must be a file path")
    if not isinstance(path, str) or not os.path.isfile(path):
        return _bad("audio file does not exist")

    if audio_report is None:
        audio_report = inspect_song_audio(path)

    # Validate audio_report structure (fail-closed on malformed reports).
    if not isinstance(audio_report, dict):
        return _bad("audio_report must be a dict")

    status = audio_report.get("status")
    if status not in ("PASS", "QA_FAILED", "BLOCKED"):
        return _bad("audio_report status must be PASS, QA_FAILED, or BLOCKED")

    rms = audio_report.get("rms_dbfs")
    if rms is not None:
        if not _is_number(rms) or not math.isfinite(rms):
            return _bad("audio_report rms_dbfs must be a finite number")

    problems = audio_report.get("problems")
    if problems is not None:
        if not isinstance(problems, list) or not all(isinstance(p, str) for p in problems):
            return _bad("audio blocked by audio quality gate")

    if status in ("BLOCKED", "QA_FAILED"):
        probs = " ".join(problems or [])
        if "silent" in probs or "loudness" in probs or "max_volume" in probs:
            return {
                "status": "REJECT", "vocal_present": False,
                "singing_confidence": 0.0, "tts_risk": "unknown",
                "vocal_activity_ratio": 0.0,
                "pitch": {"voiced_ratio": 0.0, "median_f0_hz": None,
                          "f0_std_semitones": None,
                          "sustained_note_ratio": 0.0},
                "lyric_match": None,
                "reasons": ["silent or near-silent audio — no vocals"],
                "warnings": ["no stem separation was performed"],
            }
        return _bad("audio blocked by audio quality gate")

    if rms is not None and rms < -45.0:
        return {
            "status": "REJECT", "vocal_present": False,
            "singing_confidence": 0.0, "tts_risk": "unknown",
            "vocal_activity_ratio": 0.0,
            "pitch": {"voiced_ratio": 0.0, "median_f0_hz": None,
                      "f0_std_semitones": None,
                      "sustained_note_ratio": 0.0},
            "lyric_match": None,
            "reasons": ["near-silent audio — no vocals"],
            "warnings": ["no stem separation was performed"],
        }

    # Decode again for pitch analysis (cap analysis duration).
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-i",
        path,
        "-t",
        str(_ANALYZE_MAX_SEC),
        "-f",
        "s16le",
        "-acodec",
        "pcm_s16le",
        # Stereo: center-vocal extraction ke liye dono channel
        # chahiye (26 Dec naya naap). Mono file par ffmpeg dono
        # channel ek jaise dega, analyzer use mono maan lega.
        "-ac",
        "2",
        "-ar",
        "16000",
        "-",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=120)
    except Exception:  # noqa: BLE001
        return _bad("PCM decode failed")
    if proc.returncode != 0 or not proc.stdout:
        return _bad("PCM decode failed")
    try:
        samples = array.array("h", proc.stdout)
    except Exception:  # noqa: BLE001
        return _bad("PCM decode produced invalid data")
    if not len(samples):
        return _bad("PCM decode produced no samples")

    max_samples = int(_ANALYZE_MAX_SEC * _PCM_RATE) * 2
    if len(samples) > max_samples:
        samples = samples[:max_samples]

    pitch = _analyze_pitch(samples, channels=2)
    reasons: List[str] = []
    warnings = [
        "center-channel vocal extraction (approx), "
        "no true stem separation was performed"]

    if pitch["voiced_ratio"] == 0.0:
        reasons.append("no voiced frames found (instrumental or silent)")
        return {
            "status": "REJECT",
            "vocal_present": False,
            "singing_confidence": 0.0,
            "tts_risk": "unknown",
            "vocal_activity_ratio": pitch["voiced_ratio"],
            "pitch": pitch,
            "lyric_match": None,
            "reasons": reasons,
            "warnings": warnings,
        }

    voiced_ratio = pitch["voiced_ratio"]
    sustained = pitch["sustained_note_ratio"]
    jitter = pitch["avg_jitter_st"]
    movement = pitch["movement_ratio"]
    f0_std = pitch["f0_std_semitones"] or 0.0

    # singing confidence: v2 analyzer apna calibrated confidence
    # deta hai; purana fallback raasta purane weights se ginata hai.
    if _is_number(pitch.get("confidence")):
        confidence = float(pitch["confidence"])
    else:
        # Output-pipe jaanch: legacy fallback v2-calibrated
        # threshold par parkha jata hai — ye saboot mein saaf
        # dikhe, chhupa na rahe (numpy pinned hai, ye sirf
        # crash-fallback par aayega).
        warnings.append(
            "legacy pitch analyzer (v2 nahi) — confidence "
            "v2-calibrated threshold par parkha gaya")
        pitch = dict(pitch)
        pitch["analyzer"] = "legacy-fullmix"
        voice_score = voiced_ratio
        sustain_score = sustained
        movement_score = min(1.0, movement / 0.5) if movement >= 0 else 0.0
        jitter_penalty = min(1.0, jitter / 3.0)
        confidence = 0.25 * voice_score + 0.35 * sustain_score + 0.25 * movement_score + 0.15 * (1.0 - jitter_penalty)
    confidence = max(0.0, min(1.0, confidence))

    # pure-tone / sustained single note
    pure_tone = False
    if voiced_ratio > 0.95 and f0_std < 0.2 and sustained > 0.7:
        pure_tone = True
        reasons.append("near-constant pitch / pure tone detected")

    # tts risk heuristic
    if voiced_ratio < 0.25 and jitter < 1.0 and f0_std < 2.0:
        tts_risk = "high"
    elif confidence >= _MEDIAN_CONFIDENCE_HIGH:
        tts_risk = "low"
    elif f0_std < 1.5 and voiced_ratio < 0.5:
        tts_risk = "high"
    else:
        tts_risk = "unknown"

    lyric_result = None
    lyric_injected = transcriber is not None
    if transcriber is not None:
        try:
            tr = transcriber(path)
        except Exception:  # noqa: BLE001
            tr = {"error": "transcriber raised"}
        if not isinstance(tr, dict):
            tr = {"error": "transcriber returned non-dict"}
        if "error" in tr or not isinstance(tr.get("words"), list):
            # Asal wajah log mein aaye (nightly #18: sirf generic
            # "lyric transcription failed" tha, jad chhup gayi thi).
            _detail = str(tr.get("error") or "words nahi aaye")[:240]
            reasons.append(f"lyric transcription failed: {_detail}")
            lyric_result = {"score": None, "matched_words": None, "expected_words": None, "missing_lines": []}
        else:
            lyric_result = _lyric_match(expected_lines or [], tr["words"])
            if expected_lines is None:
                lyric_result["score"] = None

    if expected_lines is not None and lyric_result is not None and lyric_result.get("score") is not None:
        if lyric_result["score"] < _LYRIC_MATCH_WAIT:
            reasons.append("lyric match too low "
                           f"({lyric_result['score']:.2f}, "
                           f"{lyric_result.get('matched_words')}/"
                           f"{lyric_result.get('expected_words')} shabd)")
        elif lyric_result["score"] < _LYRIC_MATCH_PASS:
            reasons.append("lyric match not high enough "
                           f"({lyric_result['score']:.2f}, "
                           f"{lyric_result.get('matched_words')}/"
                           f"{lyric_result.get('expected_words')} shabd)")
        if lyric_result.get("missing_lines"):
            reasons.append(
                "lyric line coverage kam (line gayi nahi lagi): "
                + ", ".join(lyric_result["missing_lines"][:4]))
    elif expected_lines is not None and not lyric_injected:
        reasons.append("lyric match not verified")

    # 26 Dec: naya naap median smoothing karta hai, isliye vibrato
    # wali voiced-jaisi tone bhi f0_std<0.2 par pure_tone lag sakti
    # hai. Par asal ASR bina-prompt transcript mein expected lyric
    # >=0.85 exact mile toh woh test tone ho hi nahi sakta — shabd
    # asal mein gaye gaye hain. Lyric saboot pure-tone shak ko
    # hatata hai; lyric kamzor ho toh pure-tone gate waisa hi hai.
    _pre_lyric = (lyric_result or {}).get("score") \
        if isinstance(lyric_result, dict) else None
    if pure_tone and _is_number(_pre_lyric) \
            and _pre_lyric >= _LYRIC_MATCH_PASS \
            and (lyric_result or {}).get("extra_gate_pass") is not False:
        pure_tone = False
        reasons = [r for r in reasons
                   if "pure tone" not in r]
        warnings.append(
            "pitch near-constant tha par ordered lyric match "
            f"{_pre_lyric:.2f} mazboot hai — pure-tone shak hata")

    do_reject = False
    if pure_tone:
        # no lyric match against a single sustained note
        if lyric_result is None or (lyric_result.get("score") or 0.0) < _LYRIC_MATCH_WAIT:
            do_reject = True
            reasons.append("test tone is not a song")
    if confidence < _MEDIAN_CONFIDENCE_LOW and voiced_ratio <= 0.05:
        do_reject = True
        reasons.append("insufficient singing evidence")
    # Jad-fix 17 Dec + calibration 26 Dec: ordered lyric transcript
    # >=0.85 mazboot saboot hai ki shabd asal mein gaye gaye hain —
    # confidence akela sahi gaana na roke. Shart sakht: pure_tone
    # nahi, vocal_present, confidence >= calibrated floor 0.35
    # (sabse kam asal gaana naye naap par 0.385 tha, noise 0.00),
    # lyric score >= pass seema. Galat/khaali/instrumental gaana
    # lyric score se hi rukega. Run #85 ka gaana (lyric 0.85,
    # purana confidence 0.43) purane 0.45 floor par ruka tha.
    _lyric_score = (lyric_result or {}).get("score") \
        if isinstance(lyric_result, dict) else None
    lyric_evidence_strong = (
        isinstance(_lyric_score, (int, float))
        and not isinstance(_lyric_score, bool)
        and _lyric_score >= _LYRIC_MATCH_PASS
        and (lyric_result or {}).get("extra_gate_pass") is not False
        and voiced_ratio > 0.1 and not pure_tone
        and confidence >= _LYRIC_EVIDENCE_CONF_FLOOR)
    if lyric_evidence_strong and confidence < _MEDIAN_CONFIDENCE_HIGH:
        warnings.append(
            f"DSP singing confidence {confidence:.2f} kam hai par "
            f"ordered lyric match {_lyric_score:.2f} mazboot saboot "
            "hai — confidence akela gate nahi")
    elif confidence < _MEDIAN_CONFIDENCE_LOW:
        reasons.append("singing evidence uncertain on full mix — "
                       "human review needed")
    elif confidence < _MEDIAN_CONFIDENCE_HIGH:
        reasons.append(
            f"singing confidence {confidence:.2f} is below "
            f"{_MEDIAN_CONFIDENCE_HIGH:.2f}; human vocal review needed")

    status = "VOCAL_OK"
    if do_reject:
        status = "REJECT"
    elif confidence < _MEDIAN_CONFIDENCE_HIGH \
            and not lyric_evidence_strong:
        status = "WAITING_FOR_VOCAL_REVIEW"
    elif expected_lines is not None and (lyric_result is None or lyric_result["score"] is None):
        status = "WAITING_FOR_VOCAL_REVIEW"
        reasons.append("lyric match not verified")
    elif lyric_result is not None and lyric_result["score"] is not None and lyric_result["score"] < _LYRIC_MATCH_PASS:
        status = "WAITING_FOR_VOCAL_REVIEW"
    elif lyric_result is not None and lyric_result.get("missing_lines"):
        status = "WAITING_FOR_VOCAL_REVIEW"
    elif lyric_result is not None and \
            lyric_result.get("extra_gate_pass") is False:
        # C6: sahi linein + galat extra line = pass nahi.
        status = "WAITING_FOR_VOCAL_REVIEW"
        reasons.append(
            "extra ajnabee shabd zyada hain "
            f"({lyric_result.get('extra_words')} extra, "
            f"ratio {lyric_result.get('extra_ratio')})")
    elif expected_lines is None and allow_unverified_lyrics is not True:
        status = "WAITING_FOR_VOCAL_REVIEW"
        reasons.append("lyric match not verified on first master basis")
    elif status == "VOCAL_OK" and reasons:
        status = "WAITING_FOR_VOCAL_REVIEW"

    if pure_tone:
        confidence = min(confidence, 0.2)
    vocal_present = True if voiced_ratio > 0.1 else False
    return {
        "status": status,
        "vocal_present": vocal_present,
        "singing_confidence": confidence,
        "tts_risk": tts_risk,
        "vocal_activity_ratio": voiced_ratio,
        "pitch": pitch,
        "lyric_match": lyric_result,
        "reasons": reasons,
        "warnings": warnings,
    }
