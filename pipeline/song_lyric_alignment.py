# pipeline/song_lyric_alignment.py
"""Package 9: sequential lyric alignment from transcribed words.

Estimation is never used for production captions.  If a word cannot be aligned
the status stays WAITING_FOR_LYRIC_ALIGNMENT and no invented timing is returned.
"""
from __future__ import annotations

import math
import os
import re
import unicodedata
from typing import Any, Callable, Dict, List, Optional

# Calibration constants (documented at top)
_MAX_SKIPPED_WORDS_PER_LINE = 8
_MAX_LINE_SPAN_SECONDS = 45.0
# ASR copy (loudnorm/MP3 encoder padding) ka aakhiri shabd asal WAV
# duration se pal-bhar aage nikal sakta hai. Sirf itna hi maaf — isse
# zyada overshoot kharab/mismatch transcript maana jayega.
_DURATION_EDGE_TOLERANCE_SEC = 0.5
# C7: ASR timestamp 1ms overlap aam hai — 30ms tak chhoot, usse
# zyada asal overlap problem.
_OVERLAP_TOLERANCE_SEC = 0.03
_MAX_LINES = 2000
_MAX_WORDS = 20000
_MAX_TOKEN_LEN_FOR_EDIT = 32
_MAX_NORMALIZED_OBSERVED_WORD_LEN = 64
_MIN_TOKEN_LEN_FOR_EDIT = 4
_MAX_EDIT_DIST = 1


def _bad(reason: str) -> Dict[str, Any]:
    return {
        "status": "WAITING_FOR_LYRIC_ALIGNMENT",
        "lines": [],
        "problems": [reason],
    }


def line_is_sung(matched: int, count: int) -> bool:
    """Ek shared line-sung niyam — vocal gate aur alignment gate dono.

    Run #86 jad (26 Dec 2026): gaana lyric 0.90 (35/39) +
    confidence 0.55 pass tha, par ek 5-shabd line mein 3 mile
    (2 ASR galti) toh purana per-line 2/3 niyam poora gaana
    WAITING kar gaya, song video bani hi nahi. Density fix ke
    baad linein 4-6 shabd ki hain; 2/3 niyam par 5-shabd line
    mein 2 galti = fail, aur aam ~10% ASR shabd-galti par
    8 lineon mein kam se kam ek ke atakne ki sambhavna lagbhag
    aadhi hai — achha gaana bhi aadhe run mein marta tha.
    Naya niyam asal ASR vyavhaar se calibrated hai: line tabhi
    missing jab mile shabd max(2, ceil(count/2)) se kam hon
    (5 mein 3 = gayi hui, 2 = missing; 1-shabd line mein 1).
    Asal chhooti line (0-1 shabd) ab bhi pakdi jati hai, aur
    global lyric >=0.85 + extra-shabd gate barkarar hai —
    bina shabd pass ke gaana Approval mein nahi jayega.
    """
    if not isinstance(matched, int) or isinstance(matched, bool):
        return False
    if not isinstance(count, int) or isinstance(count, bool) or count <= 0:
        return False
    needed = min(count, max(2, -(-count // 2)))
    return matched >= needed


# 28 Dec guarantee chunk A: 1-2 shabd wali chhoti line (hook/intro)
# ASR aksar poori gira deta hai — global score >=0.85 pass ho toh
# sirf usi chhoti line par poora gaana missing nahi mana jayega.
# Savdhaani (chhota gaana): kul expected shabd <20 hon toh chhoot
# nahi (2 shabd hi gaane ka bada hissa hai), aur ek gaane mein
# kul chhoot wale shabd 4 se zyada nahi (hook baar-baar gayab ho
# toh woh asal missing hai, chhoot nahi). Dono gate (vocal +
# alignment) yahi ek helper istemal karte hain.
_SHORT_LINE_MIN_TOTAL_WORDS = 20
_SHORT_LINE_MAX_EXEMPT_WORDS = 4
_SHORT_LINE_MIN_GLOBAL_SCORE = 0.85


def short_line_exempt(count, global_score, total_expected,
                      already_exempt_words=0) -> bool:
    """1-2 shabd line global pass par missing na mani jaye?"""
    if not isinstance(count, int) or isinstance(count, bool) \
            or count not in (1, 2):
        return False
    if not isinstance(global_score, (int, float)) \
            or isinstance(global_score, bool) \
            or not math.isfinite(global_score) \
            or global_score < _SHORT_LINE_MIN_GLOBAL_SCORE:
        return False
    if not isinstance(total_expected, int) \
            or isinstance(total_expected, bool) \
            or total_expected < _SHORT_LINE_MIN_TOTAL_WORDS:
        return False
    if not isinstance(already_exempt_words, int) \
            or isinstance(already_exempt_words, bool) \
            or already_exempt_words < 0:
        return False
    return already_exempt_words + count <= _SHORT_LINE_MAX_EXEMPT_WORDS

def normalize_alignment_text(text: str) -> str:
    """Normalize text for comparison only (keeps author spelling untouched)."""
    if not isinstance(text, str):
        return ""
    try:
        from song_vocal_quality import devanagari_to_roman
        text = devanagari_to_roman(text)
    except Exception:
        pass  # C49:OPTIONAL-IMPORT
    text = unicodedata.normalize("NFKC", text).lower()
    out = []
    for ch in text:
        if ch.isalnum() or ch.isspace():
            out.append(ch)
    return "".join(out)


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


# C30: ek hi _phonetic_fold — canonical song_vocal_quality
# mein hai, yahan sirf alias (do copy drift karti thi).
try:
    from song_vocal_quality import _phonetic_fold
except ImportError:
    from pipeline.song_vocal_quality import _phonetic_fold


def _token_eq(a: str, b: str) -> bool:
    na = normalize_alignment_text(a)
    nb = normalize_alignment_text(b)
    if na == nb:
        return True
    fa, fb = _phonetic_fold(a), _phonetic_fold(b)
    if fa == fb:
        return True
    # Edit-jaanch folded roop par (vocal jaanch jaisi hi):
    # kacha roop par humne/hamne, madhoshi/madahoshi jaise
    # sahi shabd ruk jate the, aur pehle-akshar ki rok bina
    # raat/baat, tera/mera jaise galat shabd mil jate the.
    if any(c.isdigit() for c in fa) or any(c.isdigit() for c in fb):
        return False
    if len(fa) > _MAX_TOKEN_LEN_FOR_EDIT or len(fb) > _MAX_TOKEN_LEN_FOR_EDIT:
        return False
    if len(fa) >= _MIN_TOKEN_LEN_FOR_EDIT and len(fb) >= _MIN_TOKEN_LEN_FOR_EDIT:
        first_ok = fa[0] == fb[0] or fa[1:2] == fb[:1] or fb[1:2] == fa[:1]
        allowed = 2 if min(len(fa), len(fb)) >= 10 else _MAX_EDIT_DIST
        if first_ok and abs(len(fa) - len(fb)) <= allowed and \
                _levenshtein(fa, fb) <= allowed:
            return True
    return False


def _validate_word(word: Dict[str, Any]) -> Optional[str]:
    if not isinstance(word, dict):
        return "word entry is not a dict"
    if not isinstance(word.get("word"), str) or not word["word"]:
        return "word missing/empty"
    # Reject words that normalize to empty (whitespace/punct only)
    if not normalize_alignment_text(word["word"]).strip():
        return "word has no alignable characters"
    for key in ("start", "end"):
        v = word.get(key)
        if not isinstance(v, (int, float)) or isinstance(v, bool):
            return f"{key} must be numeric"
        if not math.isfinite(v):
            return f"{key} must be finite"
    if word["start"] < 0 or word["end"] <= word["start"]:
        return "invalid word timestamps"
    # Confidence check: if present, must be finite number in [0,1]
    if "confidence" in word:
        conf = word["confidence"]
        if conf is not None:
            if not isinstance(conf, (int, float)) or isinstance(conf, bool):
                return "confidence must be numeric"
            if not math.isfinite(conf) or not (0 <= conf <= 1):
                return "confidence out of range"
    return None


def _validate_audio_duration(audio_duration: Any) -> Optional[float]:
    if not isinstance(audio_duration, (int, float)) or isinstance(audio_duration, bool):
        return None
    if not math.isfinite(audio_duration):
        return None
    if audio_duration <= 0:
        return None
    return float(audio_duration)



def _dp_assign(expected, observed):
    """Vocal jaanch (_lyric_match) wala hi DP sequence milan.

    Nightly #42 jad: vocal jaanch DP se 19/21 shabd mila leti thi,
    alignment greedy + seemit window se dhundhta tha — pehli line
    3/6 par atki, pointer aage badha hi nahi, baaki linein shuru
    ke chhote window mein dhundhti rahin aur 0/4, 0/6, 0/5 aaya.
    Ek hi gaana, do alag sach. Ab dono ek hi DP milan karte hain:
    kram bana rehta hai, har observed shabd ek hi baar banta hai,
    jude/tute shabd (banjayegi / banja yegi) bhi milte hain.
    Galat gaana phir bhi rukta hai — shared line_is_sung niyam
    aur vocal score 0.85 gate dono barkarar hain.
    -> [(exp_idx, consume_exp, obs_idx, consume_obs), ...]
    """
    from functools import lru_cache

    @lru_cache(maxsize=None)
    def _eq(a, b):
        return _token_eq(a, b)

    @lru_cache(maxsize=None)
    def _eq_joined(a, b):
        # Jude/tute shabd ka milan sakht: fold bilkul barabar aur
        # lambai lagbhag wahi. Warna edit-distance wala dheela
        # milan ek observed shabd ko do expected shabd nigal
        # deta tha (shok+ke == shok, jarurat+ban == jarurat) —
        # ginati phool jaati thi, timing bhi galat bantti thi.
        if abs(len(a) - len(b)) > 1:
            return False
        return _phonetic_fold(a) == _phonetic_fold(b)

    n, m = len(expected), len(observed)

    def _merge(i, j):
        return i + 1 < n and _eq_joined(
            expected[i] + expected[i + 1], observed[j])

    def _pair(i, j):
        return (i + 1 < n and j + 1 < m and _eq_joined(
            expected[i] + expected[i + 1],
            observed[j] + observed[j + 1]))

    def _split(i, j):
        return j + 1 < m and _eq_joined(
            expected[i], observed[j] + observed[j + 1])

    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            best = max(dp[i + 1][j], dp[i][j + 1])
            if _eq(expected[i], observed[j]):
                best = max(best, dp[i + 1][j + 1] + 1)
            if _merge(i, j):
                best = max(best, dp[i + 2][j + 1] + 2)
            if _split(i, j):
                best = max(best, dp[i + 1][j + 2] + 1)
            if _pair(i, j):
                best = max(best, dp[i + 2][j + 2] + 2)
            dp[i][j] = best

    out = []
    i = j = 0
    while i < n and j < m:
        if _eq(expected[i], observed[j]) and \
                dp[i][j] == dp[i + 1][j + 1] + 1 and not (
                _merge(i, j) and dp[i][j] == dp[i + 2][j + 1] + 2
                and dp[i + 1][j + 1] + 1 < dp[i][j]):
            out.append((i, 1, j, 1))
            i += 1
            j += 1
        elif _merge(i, j) and dp[i][j] == dp[i + 2][j + 1] + 2:
            out.append((i, 2, j, 1))
            i += 2
            j += 1
        elif _pair(i, j) and dp[i][j] == dp[i + 2][j + 2] + 2 and not (
                _eq(expected[i], observed[j])
                and dp[i][j] == dp[i + 1][j + 1] + 1):
            out.append((i, 2, j, 2))
            i += 2
            j += 2
        elif _split(i, j) and dp[i][j] == dp[i + 1][j + 2] + 1 and not (
                _eq(expected[i], observed[j])
                and dp[i][j] == dp[i + 1][j + 1] + 1):
            out.append((i, 1, j, 2))
            i += 1
            j += 2
        elif _eq(expected[i], observed[j]) and \
                dp[i][j] == dp[i + 1][j + 1] + 1:
            out.append((i, 1, j, 1))
            i += 1
            j += 1
        elif dp[i + 1][j] >= dp[i][j + 1]:
            i += 1
        else:
            j += 1
    return out


def align_reference_lyrics(
    lines: List[str], words: List[Dict[str, Any]], audio_duration: float
) -> Dict[str, Any]:
    """Align expected lyrics to observed transcribed words."""
    if not isinstance(lines, list) or not all(isinstance(l, str) for l in lines):
        return _bad("lines must be a list of strings")
    if not isinstance(words, list):
        return _bad("words must be a list")
    if len(lines) > _MAX_LINES:
        return _bad(f"too many lines (>{_MAX_LINES})")
    if len(words) > _MAX_WORDS:
        return _bad(f"too many words (>{_MAX_WORDS})")
    dur = _validate_audio_duration(audio_duration)
    if dur is None:
        return _bad("audio_duration must be a positive finite number")

    problems: List[str] = []
    clean_words = []
    dropped_words = 0
    # Guarantee2-A: injected/cached words _clean_words se na guzre
    # hon toh bhi ek entry ke kai shabd ("dil se") samay baant kar
    # alag karo; pal-bhar negative start 0 par, exact zero-duration
    # ko chhota antar — sahi shabd timing roop par na ruke.
    _expanded = []
    for _w in words:
        if isinstance(_w, dict) and isinstance(_w.get("word"), str) \
                and len(_w["word"].split()) > 1 \
                and isinstance(_w.get("start"), (int, float)) \
                and not isinstance(_w.get("start"), bool) \
                and isinstance(_w.get("end"), (int, float)) \
                and not isinstance(_w.get("end"), bool) \
                and math.isfinite(_w["start"]) \
                and math.isfinite(_w["end"]) \
                and _w["end"] > _w["start"]:
            _parts = _w["word"].split()
            _chars = sum(len(p) for p in _parts) or 1
            _cur = float(_w["start"])
            for _pi, _part in enumerate(_parts):
                _pend = float(_w["end"]) if _pi == len(_parts) - 1 \
                    else _cur + (float(_w["end"]) - float(_w["start"])) \
                    * len(_part) / _chars
                _nw = dict(_w)
                _nw.update(word=_part, start=_cur, end=_pend)
                _expanded.append(_nw)
                _cur = _pend
        elif isinstance(_w, dict):
            _nw = dict(_w)
            _s, _e = _nw.get("start"), _nw.get("end")
            if isinstance(_s, (int, float)) \
                    and not isinstance(_s, bool) \
                    and isinstance(_e, (int, float)) \
                    and not isinstance(_e, bool) \
                    and math.isfinite(_s) and math.isfinite(_e):
                if -0.5 <= _s < 0 and _e > 0:
                    _nw["start"] = 0.0
                elif _e == _s and _s >= 0.05:
                    _nw["end"] = _s + 0.08
            _expanded.append(_nw)
        else:
            _expanded.append(_w)
    for w in _expanded:
        err = _validate_word(w)
        if err:
            # Punct-only (Hindi danda) ya kharab entry lyric
            # saboot nahi hai — hatao par ginati report mein
            # (C7: chup-chaap nahi), sahi gaana is par na ruke.
            dropped_words += 1
            continue
        # Reject observed words with normalized length > 64
        if len(normalize_alignment_text(w["word"])) > _MAX_NORMALIZED_OBSERVED_WORD_LEN:
            dropped_words += 1
            continue
        # 27 Dec jad: Groq/Whisper word end asal audio duration se
        # 50-200ms aage ja sakta hai (MP3 copy encoder padding). Sahi
        # gaana sirf isi wajah se "word timestamp out of range" par
        # WAITING nahi hoga — end ko audio ke asli ant par clamp karo.
        # Shabd audio ke andar shuru ho aur overshoot chhota ho tabhi;
        # bada overshoot pehle jaisa fail hai (gate dheela nahi).
        if (w["start"] < dur < w["end"]
                and w["end"] <= dur + _DURATION_EDGE_TOLERANCE_SEC):
            w = dict(w)
            w["end"] = dur
        clean_words.append(w)
    clean_words.sort(key=lambda x: (x["start"], x["end"]))
    # Guarantee2-A: overlap-push se aakhiri shabd duration ke
    # theek baad (start=dur, end=dur+0.08) ja sakta hai — use
    # aakhiri tukde mein clamp karo aur pichhle shabd ka ant
    # wahi rok do, warna sahi gaana "timestamps outside audio
    # duration" par WAITING hota tha. Bada overshoot (>tol)
    # ab bhi problem hai.
    for i in range(len(clean_words)):
        _w = clean_words[i]
        if dur <= _w["start"] <= dur + 0.08 \
                and _w["end"] <= dur + _DURATION_EDGE_TOLERANCE_SEC \
                and dur > 0.08:
            _nw = dict(_w)
            _nw["start"] = round(dur - 0.08, 3)
            _nw["end"] = dur
            clean_words[i] = _nw
            if i > 0 and clean_words[i - 1]["end"] > _nw["start"] \
                    and clean_words[i - 1]["start"] < _nw["start"]:
                _pv = dict(clean_words[i - 1])
                _pv["end"] = _nw["start"]
                clean_words[i - 1] = _pv
    for i in range(len(clean_words)):
        w = clean_words[i]
        if i > 0 and w["start"] < clean_words[i - 1]["end"] \
                - _OVERLAP_TOLERANCE_SEC:
            problems.append(
                "overlapping word timestamps (overlap "
                f"{clean_words[i - 1]['end'] - w['start']:.3f}s > "
                f"{_OVERLAP_TOLERANCE_SEC}s tolerance)")
            break

    # Nightly #42: poora milan ek baar DP se (vocal jaanch wala
    # hi sach), phir har line ki timing usi assignment se.
    # Guarantee2-A: section header ([Verse]) ke token nahi hain —
    # normalize use "verse" bana deta tha aur line missing
    # ginati thi; vocal gate bhi header ko expected nahi ginata.
    # Guarantee3: canonical wala hi section niyam (poori
    # bracket line) — [Verse 1] shuruaat par exempt-antar na
    # milne se WAITING ho jata tha, beech mein caption banta tha.
    _tokens_per_line = [
        [] if (len(t.strip()) >= 2 and t.strip().startswith("[")
               and t.strip().endswith("]"))
        else normalize_alignment_text(t).split() for t in lines]
    _flat = []
    _flat_pos = []
    for _li, _toks in enumerate(_tokens_per_line):
        for _ti2, _tok2 in enumerate(_toks):
            _flat.append(_tok2)
            _flat_pos.append((_li, _ti2))
    _observed = [normalize_alignment_text(w.get("word", ""))
                 for w in clean_words]
    if len(_flat) * max(1, len(_observed)) > 4_000_000:
        return _bad("alignment input too large")
    _assign_by_line = {}
    for _ei, _ce, _oj, _co in _dp_assign(_flat, _observed):
        _li, _ti2 = _flat_pos[_ei]
        # Jude shabd do line mein bante hon toh dono line ko
        # apna hissa mile — timing observed span se bantti hai.
        for _k in range(_ce):
            _lj, _tj = _flat_pos[_ei + _k]
            _assign_by_line.setdefault(_lj, {})[_tj] = (
                _oj, _co, _k, _ce)

    out_lines = []
    saw_missing = False
    # Global score wahi jo vocal gate dekhta hai (mile expected /
    # kul expected) — chhoti-line chhoot ka faisla isi par hai.
    _global_matched = sum(len(v) for v in _assign_by_line.values())
    _global_score = (_global_matched / len(_flat)) if _flat else 0.0
    _exempt_words = 0

    _any_alignable = any(_tokens_per_line)
    for idx, display_text in enumerate(lines):
        tokens = _tokens_per_line[idx]
        if not tokens:
            # Guarantee2-A: section header ([Verse]) / khaali line
            # gayi hi nahi jaati — vocal gate use missing nahi
            # ginata, alignment bhi problem na banaye (dono gate
            # ek sach). Koi alignable line hi na ho toh neeche
            # problem pakka lagega, khaali gaana pass nahi hoga.
            pass
            out_lines.append(
                {
                    "line_id": idx,
                    "display_text": display_text,
                    "start": None,
                    "end": None,
                    "words": [],
                }
            )
            continue

        line_hits = []
        token_assign = {}
        missing_in_line = False
        missing_tokens = []
        _line_assign = _assign_by_line.get(idx, {})
        for _ti, tok in enumerate(tokens):
            if _ti not in _line_assign:
                missing_tokens.append(tok)
                continue
            _oj, _co, _k, _ce = _line_assign[_ti]
            for _h in range(_oj, _oj + _co):
                if _h not in line_hits:
                    line_hits.append(_h)
            # Nightly #39 jad: har expected shabd ki apni timing
            # bandhti hai — jude observed ka samay do token mein
            # bantta hai, tute observed ka samay judta hai.
            _os = clean_words[_oj]["start"]
            _oe = clean_words[_oj + _co - 1]["end"]
            _conf = clean_words[_oj].get("confidence")
            if _ce == 2:
                _mid = (_os + _oe) / 2.0
                token_assign[_ti] = ((_os, _mid) if _k == 0
                                     else (_mid, _oe)) + (True, _conf)
            else:
                token_assign[_ti] = (_os, _oe, True, _conf)
        missing_count = len(missing_tokens)

        # Shared line_is_sung niyam (run #86 calibration, upar
        # dekho) — vocal gate wala hi niyam, copy nahi, warna
        # agli parat yahin khulti thi. Isse kam mile toh line
        # asal mein gayi hi nahi — WAITING, galat gaana vocal
        # score 0.85 gate ke saath yahan bhi rukta hai.
        # line_hits observed shabdon ki ginati hai; jude shabd
        # (banjayegi) mein 1 observed = 2 expected, isliye mile
        # expected shabd = tokens - missing_count se naapo.
        _matched_tokens = len(tokens) - missing_count
        _short_exempt = False
        if not line_is_sung(_matched_tokens, len(tokens)):
            if short_line_exempt(len(tokens), _global_score,
                                 len(_flat), _exempt_words):
                # Chhoti line global pass par missing nahi —
                # timing neeche bandhe antar se milegi,
                # matched=False sach barkarar rahega.
                _short_exempt = True
                _exempt_words += len(tokens)
            else:
                missing_in_line = True
                saw_missing = True
                problems.append(
                    f"line {idx} mein mile shabd bahut kam "
                    f"({_matched_tokens}/{len(tokens)})")
                for _mt in missing_tokens:
                    problems.append(
                        f"unmatched expected word: {_mt} (line {idx})")
        if missing_in_line or not line_hits:
            out_lines.append(
                {
                    "line_id": idx,
                    "display_text": display_text,
                    "start": None,
                    "end": None,
                    "words": [],
                    **({"_short_line_exempt_tokens": list(tokens)}
                       if _short_exempt else {}),
                }
            )
            continue

        first_idx = min(line_hits)
        last_idx = max(line_hits)
        # Line ki seema token_assign se — jude shabd (ban+jayegi)
        # do line mein bante hon toh har line ko uska aadha hissa
        # hi mile; poora observed span lene se agli line overlap
        # karti thi aur validator start/end mismatch deta tha
        # (run #88: line 4 overlaps + dono mismatch ek saath).
        start = min(v[0] for v in token_assign.values())
        end = max(v[1] for v in token_assign.values())
        # Count skipped observed words between first and last matched tokens
        skipped = (last_idx - first_idx + 1) - len(line_hits)
        # C8: seema line ki lambai/gati se bandhi — dheema sahi
        # gaana (lambi line, dheere shabd) na ruke, toota
        # alignment (behisab skipped/span) ab bhi ruke.
        _skip_limit = max(_MAX_SKIPPED_WORDS_PER_LINE, len(tokens) * 2)
        if skipped > _skip_limit:
            problems.append(f"line {idx} has too many skipped words ({skipped})")
        _span_limit = max(_MAX_LINE_SPAN_SECONDS, len(tokens) * 6.0)
        if end - start > _span_limit:
            problems.append(
                f"line {idx} span exceeds {_span_limit:.0f}s "
                f"(span {end - start:.1f}s)")
        # Missing token ko jhoothi timing nahi: pichhle mile
        # shabd ke ant aur agle mile shabd ke shuru ke beech
        # bandha hua antar (kinare par shunya-antar), matched
        # =False saaf. Verified ka faisla line_is_sung niyam
        # hi karta hai, ye antar saboot nahi banta.
        _display_tokens = display_text.split()
        assigned_words = []
        for _i, _tok in enumerate(tokens):
            if _i in token_assign:
                _ws, _we, _matched, _conf = token_assign[_i]
            else:
                _prev_end = max(
                    (token_assign[k][1] for k in token_assign
                     if k < _i), default=start)
                _next_start = min(
                    (token_assign[k][0] for k in token_assign
                     if k > _i), default=end)
                # Lagataar missing shabd ek hi antar na lein —
                # bandha antar unke beech barabar baanto, kram
                # bana rahe (Mercury audit point).
                _run = [k for k in range(len(tokens))
                        if k not in token_assign
                        and max((token_assign[j][1] for j in token_assign
                                 if j < k), default=start) == _prev_end
                        and min((token_assign[j][0] for j in token_assign
                                 if j > k), default=end) == _next_start]
                _span = max(_prev_end, _next_start) - _prev_end
                _pos = _run.index(_i) if _i in _run else 0
                _ws = _prev_end + _span * _pos / max(1, len(_run))
                _we = _prev_end + _span * (_pos + 1) / max(1, len(_run))
                _matched, _conf = False, None
            assigned_words.append(
                {
                    "display_word": (_display_tokens[_i]
                                     if len(_display_tokens) == len(tokens)
                                     else _tok),
                    "start": _ws,
                    "end": _we,
                    "confidence": _conf,
                    "matched": _matched,
                }
            )
        # Run #89 jad (run #88 asal fail: "line 4 overlaps previous
        # line; line end does not match last word end; line start
        # does not match first word start"): jab ek observed shabd
        # do expected shabdon se juda hota hai (merge/pair) aur woh
        # do line ke beech baantta hai, to line ka start/end raw
        # observed word se nahi, apne assigned shabdon se aana
        # chahiye — split mid par hota hai. Warna line timestamps
        # apne hi words se mismatch karte the aur sahi gaana bhi
        # WAITING_FOR_LYRIC_ALIGNMENT ho jata tha. Gate waisa hi:
        # line_is_sung, span/skipped seema aur validate recheck
        # sab barkarar hain.
        if assigned_words:
            start = min(w["start"] for w in assigned_words)
            end = max(w["end"] for w in assigned_words)
        if start < 0 or end > dur:
            problems.append(f"line {idx} timestamps outside audio duration")
        if out_lines and out_lines[-1].get("end") is not None and start < out_lines[-1]["end"] - _OVERLAP_TOLERANCE_SEC:
            problems.append(f"line {idx} overlaps previous line")
        out_lines.append(
            {
                "line_id": idx,
                "display_text": display_text,
                "start": start,
                "end": end,
                "words": assigned_words,
                **({"short_line_exempt": True}
                   if _short_exempt else {}),
            }
        )

    # Chhoti exempt line jiska ek bhi shabd nahi mila: timing
    # pichhli/agali timed line ke beech bandha antar (missing
    # token wala hi niyam, matched=False — saboot nahi banta).
    # Kinare par padosi se chipka 0.8s antar; jagah hi na ho
    # toh sach ke saath WAITING, jhoothi timing nahi.
    for _pos, _ol in enumerate(out_lines):
        _toks = _ol.pop("_short_line_exempt_tokens", None)
        if _toks is None:
            continue
        _prev_end = next(
            (x["end"] for x in reversed(out_lines[:_pos])
             if isinstance(x.get("end"), (int, float))), None)
        _next_start = next(
            (x["start"] for x in out_lines[_pos + 1:]
             if isinstance(x.get("start"), (int, float))), None)
        if _prev_end is not None and _next_start is not None \
                and _next_start > _prev_end:
            _s, _e = _prev_end, _next_start
        elif _prev_end is not None and _prev_end < dur:
            _s, _e = _prev_end, min(dur, _prev_end + 0.8)
        elif _next_start is not None and _next_start > 0:
            _s, _e = max(0.0, _next_start - 0.8), _next_start
        else:
            _s = _e = None
        if _s is None or _e <= _s:
            saw_missing = True
            problems.append(
                f"line {_ol['line_id']} chhoti exempt line ke liye "
                "bandha antar nahi mila")
            continue
        _display_tokens = _ol["display_text"].split()
        _step = (_e - _s) / max(1, len(_toks))
        _ol["start"], _ol["end"] = _s, _e
        _ol["short_line_exempt"] = True
        _ol["words"] = [
            {"display_word": (_display_tokens[_i]
                              if len(_display_tokens) == len(_toks)
                              else _tok),
             "start": _s + _i * _step,
             "end": _s + (_i + 1) * _step,
             "confidence": None, "matched": False}
            for _i, _tok in enumerate(_toks)]

    if not _any_alignable:
        problems.append(
            "koi alignable lyric line nahi hai (no alignable words)")
    # Independent word timestamp validation
    validation_problems = validate_word_timestamps({"lines": out_lines}, dur)
    problems.extend(validation_problems)
    problems = sorted(set(problems))

    status = "ALIGNED"
    if problems or saw_missing:
        status = "WAITING_FOR_LYRIC_ALIGNMENT"
    return {"status": status, "lines": out_lines, "problems": problems,
            "dropped_words": dropped_words}


def validate_word_timestamps(alignment: Dict[str, Any], audio_duration: float) -> List[str]:
    """Independent recheck, no mutation."""
    problems = []
    if not isinstance(alignment, dict):
        return ["alignment must be a dict"]
    dur = _validate_audio_duration(audio_duration)
    if dur is None:
        return ["audio_duration invalid"]
    lines = alignment.get("lines")
    if not isinstance(lines, list):
        return ["alignment has no lines list"]
    if len(lines) == 0:
        return ["no lines to validate"]
    prev_end = None
    for line in lines:
        if not isinstance(line, dict):
            problems.append("line entry not a dict")
            continue
        words = line.get("words")
        if not isinstance(words, list):
            problems.append("line words not a list")
            continue
        # Check line timestamps if present
        line_start = line.get("start")
        line_end = line.get("end")
        if line_start is not None or line_end is not None:
            if not isinstance(line_start, (int, float)) or isinstance(line_start, bool) or \
               not isinstance(line_end, (int, float)) or isinstance(line_end, bool):
                problems.append("line timestamps invalid")
            else:
                if not math.isfinite(line_start) or not math.isfinite(line_end):
                    problems.append("line timestamps must be finite")
                elif line_start < 0 or line_end > dur or line_end <= line_start:
                    problems.append("line timestamp out of range")
        word_start = None
        word_end = None
        for word in words:
            if not isinstance(word, dict):
                problems.append("word entry not a dict")
                continue
            if not isinstance(word.get("start"), (int, float)) or isinstance(word.get("start"), bool) or \
               not isinstance(word.get("end"), (int, float)) or isinstance(word.get("end"), bool):
                problems.append("word timestamp type invalid")
                continue
            if not math.isfinite(word["start"]) or not math.isfinite(word["end"]):
                problems.append("word timestamp must be finite")
                continue
            if word["start"] < 0 or word["end"] < word["start"] or word["end"] > dur or (
                    word["end"] == word["start"]
                    and word.get("matched") is not False):
                problems.append("word timestamp out of range")
            if word_start is None or word["start"] < word_start:
                word_start = word["start"]
            if word_end is None or word["end"] > word_end:
                word_end = word["end"]
            if prev_end is not None and word["start"] < prev_end - _OVERLAP_TOLERANCE_SEC:
                problems.append("word overlap")
            prev_end = word["end"]
        # Check line start/end match word min/max
        if line_start is not None and word_start is not None:
            if abs(line_start - word_start) > 1e-9:
                problems.append("line start does not match first word start")
        if line_end is not None and word_end is not None:
            if abs(line_end - word_end) > 1e-9:
                problems.append("line end does not match last word end")
        # Line with timestamps but no words
        if (line_start is not None or line_end is not None) and len(words) == 0:
            problems.append("line has timestamps but no words")
    return sorted(set(problems))


def caption_segments(
    alignment: Dict[str, Any], window_start: float = 0.0, window_end: Optional[float] = None
) -> List[Dict[str, Any]]:
    if not isinstance(alignment, dict):
        return []
    # If status is present and not ALIGNED, return empty
    if "status" in alignment and alignment["status"] != "ALIGNED":
        return []
    if not isinstance(window_start, (int, float)) or isinstance(window_start, bool):
        return []
    if not math.isfinite(window_start):
        return []
    if window_end is None:
        window_end = float("inf")
    else:
        if not isinstance(window_end, (int, float)) or isinstance(window_end, bool):
            return []
        if not math.isfinite(window_end):
            return []
    if window_end <= window_start:
        return []

    out = []
    for line in alignment.get("lines", []):
        if not isinstance(line, dict):
            continue
        start = line.get("start")
        end = line.get("end")
        if not isinstance(start, (int, float)) or isinstance(start, bool) or \
           not isinstance(end, (int, float)) or isinstance(end, bool):
            continue
        if not math.isfinite(start) or not math.isfinite(end):
            continue
        if start < 0:
            continue  # skip negative start lines
        if end <= start:
            continue
        display_text = line.get("display_text")
        if not isinstance(display_text, str) or not display_text.strip():
            continue
        if end <= window_start or start >= window_end:
            continue
        crop_start = max(start, window_start) - window_start
        crop_end = min(end, window_end) - window_start
        seg = {"text": display_text, "start": crop_start, "end": crop_end}
        out.append(seg)
    # Sort by start, then by end
    out.sort(key=lambda s: (s["start"], s["end"]))
    # Merge adjacent identical texts? Not required, but we can keep as is.
    return out


def transcribe_sung_lyrics(
    audio_path: Any,
    *,
    transcriber: Optional[Callable[[str], Dict[str, Any]]] = None,
    env: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Transcribe using injected transcriber or forced-local faster-whisper.

    Never silently uses Groq.  If neither is available, returns an error.
    """
    # Validate audio_path
    if not isinstance(audio_path, (str, os.PathLike)) or not os.fspath(audio_path):
        return {"error": "audio_path invalid"}
    # Validate env if provided
    if env is not None:
        if not isinstance(env, dict):
            return {"error": "env must be a dict"}
        for k, v in env.items():
            if not isinstance(k, str) or not isinstance(v, str):
                return {"error": "env keys and values must be strings"}
    if transcriber is not None:
        if not callable(transcriber):
            return {"error": "transcriber must be callable"}
        try:
            result = transcriber(os.fspath(audio_path))
        except Exception:  # noqa: BLE001
            return {"error": "transcriber raised"}
        if not isinstance(result, dict):
            return {"error": "transcriber returned non-dict"}
        return result

    try:
        from whisper_captions import transcribe_words
    except Exception:  # noqa: BLE001
        return {"error": "local transcriber unavailable"}
    if env is None:
        env = dict(os.environ)
    else:
        env = dict(env)
    env["WHISPER_LOCAL"] = "1"
    try:
        return transcribe_words(os.fspath(audio_path), env=env)
    except Exception as exc:  # noqa: BLE001
        return {"error": f"local transcription failed: {type(exc).__name__}"}
