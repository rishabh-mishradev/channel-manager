# pipeline/song_vocal_quality.py
"""Package 7: vocal/singing-quality gate for song masters.

This module is intentionally honest.  It does not claim source separation.
It uses a simple autocorrelation pitch tracker as DSP evidence and a set of
documented heuristic weights to produce ``singing_confidence``.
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
_ANALYZE_MAX_SEC = 90.0
_ANALYZE_MAX_FRAMES = 7000
_SUSTAIN_MIN_SEC = 0.25
_SUSTAIN_THRESHOLD_FRAMES = int(_SUSTAIN_MIN_SEC * _PCM_RATE / _HOP_N)
_MEDIAN_CONFIDENCE_LOW = 0.40
_MEDIAN_CONFIDENCE_HIGH = 0.75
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


def _analyze_pitch(samples: array.array) -> Dict[str, Any]:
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
    kabhi nahi badalta. song_lyric_alignment wala fold bhi
    bilkul yahi hai, test dono ko mila kar jaanchta hai."""
    w = _normalize_word(w)
    # Chhote shabd ke pakke roop: wah/woh ek hi hai
    if w == "wah":
        return "wo"
    if w == "doo":
        return "do"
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


def _lyric_match(expected_lines: List[str], words: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Sequence-aware lyric matching.

    Returns a dict with keys: score, matched_words, expected_words, missing_lines.
    Fail-closed: returns score=None for malformed input.
    """
    if not isinstance(expected_lines, list) or not isinstance(words, list):
        return {"score": None, "matched_words": None, "expected_words": None, "missing_lines": []}

    if not all(isinstance(line, str) for line in expected_lines):
        return {"score": None, "matched_words": None, "expected_words": None, "missing_lines": []}

    for w in words:
        if not isinstance(w, dict) or not isinstance(w.get("word"), str):
            return {"score": None, "matched_words": None, "expected_words": None, "missing_lines": []}

    expected_words: List[str] = []
    line_word_counts: List[int] = []
    for line in expected_lines:
        line_words = _normalize_word(line).split()
        expected_words.extend(line_words)
        line_word_counts.append(len(line_words))

    observed_words = [_normalize_word(w["word"]) for w in words if w["word"].strip()]

    if not expected_words:
        return {"score": 0.0, "matched_words": 0, "expected_words": 0, "missing_lines": list(expected_lines)}

    # Fuzzy sequence milan (DP): exact shabd hi nahi, awaaz-milan
    # wala shabd bhi ginna hai — gaya hua Hinglish Whisper par
    # spelling badal kar aata hai, sahi gaana fail ho jata tha.
    _n, _m = len(expected_words), len(observed_words)
    # Jude/tute shabd bhi milen: Whisper "ban jayegi" ko
    # "banjayegi" ya "banja yegi" likh sakta hai — sahi
    # gaana is par na ruke.
    # Jude/tute shabd ka milan sakht (alignment wala hi niyam):
    # fold barabar + lambai lagbhag wahi, warna ek observed
    # shabd do expected shabd nigal kar ginati phula deta tha
    # (shok+ke == shok) aur vocal/alignment alag sach bolte the.
    def _joined_match(_a, _b):
        return (abs(len(_a) - len(_b)) <= 1
                and _phonetic_fold(_a) == _phonetic_fold(_b))

    def _merge_match(_i, _j):
        return _i + 1 < _n and _joined_match(
            expected_words[_i] + expected_words[_i + 1],
            observed_words[_j])

    def _pair_match(_i, _j):
        return _i + 1 < _n and _j + 1 < _m and _joined_match(
            expected_words[_i] + expected_words[_i + 1],
            observed_words[_j] + observed_words[_j + 1])

    def _split_match(_i, _j):
        return _j + 1 < _m and _joined_match(
            expected_words[_i],
            observed_words[_j] + observed_words[_j + 1])

    _dp = [[0] * (_m + 1) for _ in range(_n + 1)]
    for _i in range(_n - 1, -1, -1):
        for _j in range(_m - 1, -1, -1):
            _best = max(_dp[_i + 1][_j], _dp[_i][_j + 1])
            if _token_match(expected_words[_i], observed_words[_j]):
                _best = max(_best, _dp[_i + 1][_j + 1] + 1)
            if _merge_match(_i, _j):
                _best = max(_best, _dp[_i + 2][_j + 1] + 2)
            if _split_match(_i, _j):
                _best = max(_best, _dp[_i + 1][_j + 2] + 1)
            if _pair_match(_i, _j):
                _best = max(_best, _dp[_i + 2][_j + 2] + 2)
            _dp[_i][_j] = _best
    matched_expected_indices = set()
    _i = _j = 0
    while _i < _n and _j < _m:
        if _merge_match(_i, _j) and \
                _dp[_i][_j] == _dp[_i + 2][_j + 1] + 2:
            matched_expected_indices.update((_i, _i + 1))
            _i += 2
            _j += 1
        elif _pair_match(_i, _j) and \
                _dp[_i][_j] == _dp[_i + 2][_j + 2] + 2 and \
                not (_token_match(expected_words[_i], observed_words[_j])
                     and _dp[_i][_j] == _dp[_i + 1][_j + 1] + 1):
            matched_expected_indices.update((_i, _i + 1))
            _i += 2
            _j += 2
        elif _split_match(_i, _j) and \
                _dp[_i][_j] == _dp[_i + 1][_j + 2] + 1 and \
                not (_token_match(expected_words[_i], observed_words[_j])
                     and _dp[_i][_j] == _dp[_i + 1][_j + 1] + 1):
            matched_expected_indices.add(_i)
            _i += 1
            _j += 2
        elif _token_match(expected_words[_i], observed_words[_j]) and \
                _dp[_i][_j] == _dp[_i + 1][_j + 1] + 1:
            matched_expected_indices.add(_i)
            _i += 1
            _j += 1
        elif _dp[_i + 1][_j] >= _dp[_i][_j + 1]:
            _i += 1
        else:
            _j += 1

    matched_total = len(matched_expected_indices)
    score = matched_total / len(expected_words)

    missing_lines = []
    idx = 0
    for line, count in zip(expected_lines, line_word_counts):
        if count == 0:
            continue
        line_matched = sum(1 for i in range(idx, idx + count) if i in matched_expected_indices)
        if line_matched / count < 0.5:
            missing_lines.append(line)
        idx += count

    return {
        "score": score,
        "matched_words": matched_total,
        "expected_words": len(expected_words),
        "missing_lines": missing_lines,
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
        "-ac",
        "1",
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

    max_samples = int(_ANALYZE_MAX_SEC * _PCM_RATE)
    if len(samples) > max_samples:
        samples = samples[:max_samples]

    pitch = _analyze_pitch(samples)
    reasons: List[str] = []
    warnings = ["no stem separation was performed"]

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

    # singing confidence, documented weights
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
    elif confidence > 0.7:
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
    elif expected_lines is not None and not lyric_injected:
        reasons.append("lyric match not verified")

    do_reject = False
    if pure_tone:
        # no lyric match against a single sustained note
        if lyric_result is None or (lyric_result.get("score") or 0.0) < _LYRIC_MATCH_WAIT:
            do_reject = True
            reasons.append("test tone is not a song")
    if confidence < _MEDIAN_CONFIDENCE_LOW and voiced_ratio <= 0.05:
        do_reject = True
        reasons.append("insufficient singing evidence")
    # Jad-fix 17 Dec: ACE full-mix par DSP singing_confidence
    # uncalibrated heuristic hai (asal gaana 0.582 aaya). Ordered
    # lyric transcript >=0.85 usse kahin mazboot saboot hai ki
    # shabd asal mein gaye gaye hain — confidence akela sahi
    # gaana na roke. Shart sakht: pure_tone nahi, vocal_present,
    # confidence >=0.45, lyric score >= pass seema. Galat/khaali/
    # instrumental gaana lyric score se hi rukega.
    _lyric_score = (lyric_result or {}).get("score") \
        if isinstance(lyric_result, dict) else None
    lyric_evidence_strong = (
        isinstance(_lyric_score, (int, float))
        and not isinstance(_lyric_score, bool)
        and _lyric_score >= _LYRIC_MATCH_PASS
        and voiced_ratio > 0.1 and not pure_tone
        and confidence >= 0.45)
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
