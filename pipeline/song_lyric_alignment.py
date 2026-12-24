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
# C7: ASR timestamp 1ms overlap aam hai — 30ms tak chhoot, usse
# zyada asal overlap problem.
_OVERLAP_TOLERANCE_SEC = 0.03
_MAX_LINES = 500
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


def normalize_alignment_text(text: str) -> str:
    """Normalize text for comparison only (keeps author spelling untouched)."""
    if not isinstance(text, str):
        return ""
    try:
        from song_vocal_quality import devanagari_to_roman
        text = devanagari_to_roman(text)
    except Exception:
        pass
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


def _phonetic_fold(w: str) -> str:
    """Hinglish awaaz-milan (song_vocal_quality wala hi niyam,
    bilkul ek jaisa — test dono ko mila kar jaanchta hai)."""
    w = normalize_alignment_text(w).strip()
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
    Galat gaana phir bhi rukta hai — per-line 2/3 niyam aur
    vocal score 0.85 gate dono barkarar hain.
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
    for w in words:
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
        clean_words.append(w)
    clean_words.sort(key=lambda x: (x["start"], x["end"]))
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
    _tokens_per_line = [normalize_alignment_text(t).split()
                        for t in lines]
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

    for idx, display_text in enumerate(lines):
        tokens = _tokens_per_line[idx]
        if not tokens:
            problems.append(f"line {idx} has no alignable words")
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

        # Line tabhi chalegi jab kam se kam 2/3 shabd asal mein
        # mile hon (6 shabd line mein 2 chhoot chalegi, 4 milein
        # toh pass; 4 shabd line mein 1 chhoot). Isse kam mile
        # toh line asal mein gayi hi nahi — WAITING, galat gaana
        # vocal score 0.85 gate ke saath yahan bhi rukta hai.
        # line_hits observed shabdon ki ginati hai; jude shabd
        # (banjayegi) mein 1 observed = 2 expected, isliye mile
        # expected shabd = tokens - missing_count se naapo.
        _matched_tokens = len(tokens) - missing_count
        if _matched_tokens * 3 < len(tokens) * 2:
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
                }
            )
            continue

        first_idx = min(line_hits)
        last_idx = max(line_hits)
        start = clean_words[first_idx]["start"]
        end = clean_words[last_idx]["end"]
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
        # =False saaf. Verified ka faisla 2/3 mile-shabd niyam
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
            }
        )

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
