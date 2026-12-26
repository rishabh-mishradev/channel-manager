# pipeline/tests/test_lyric_match_fuzzy_16dec.py
"""Live shape: ACE gaana bana, Whisper roman transcript spelling
badal kar aaya (zaroorat/bayan/yahi/shock), exact milan ne sahi
gaana rok diya. Fuzzy awaaz-milan pass kare, galat gaana phir bhi
fail ho, alignment ek chhuta shabd sah le."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from song_vocal_quality import _lyric_match, _phonetic_fold
from song_lyric_alignment import align_reference_lyrics
import whisper_captions

LINES = ["Abhi shok ke liye likhta hu",
         "Kabhi jarurat ban jayegi",
         "Aaj lafzon mein bayaan karta hoon,",
         "Kal yehi mohabbat ban jayegi"]


def words(text, step=0.5):
    return [{"word": w, "start": i * step, "end": i * step + 0.4}
            for i, w in enumerate(text.split())]


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        raise SystemExit(1)


# Whisper jaisa bikhra transcript: shock/zaroorat/bayan/yahi/lafzo
tr = words("abhi shock ke liye likhta hoon kabhi zaroorat ban "
           "jayegi aaj lafzo mein bayan karta hun kal yahi "
           "mohabbat ban jayegi")
r = _lyric_match(LINES, tr)
check(f"bikhra sahi transcript pass ({r['score']:.2f})",
      r["score"] >= 0.85)

# Galat gaana: dusre shabd, score neeche hi rahe
r2 = _lyric_match(LINES, words(
    "dil diya gallan karange naal naal beh ke akh naal akh nu "
    "mila ke dil diya gallan"))
check(f"galat gaana fail ({r2['score']:.2f})", r2["score"] < 0.60)

# Aadha gaana (sirf pehli 2 line) pass nahi
r3 = _lyric_match(LINES, words(
    "abhi shok ke liye likhta hu kabhi jarurat ban jayegi"))
check(f"aadha gaana pass nahi ({r3['score']:.2f})", r3["score"] < 0.85)

check("fold jarurat=zaroorat",
      _phonetic_fold("jarurat") == _phonetic_fold("zaroorat"))
check("fold bayaan=bayan",
      _phonetic_fold("bayaan") == _phonetic_fold("bayan"))

# Alignment: ek shabd chhuta (lafzon) phir bhi ALIGNED
al = align_reference_lyrics(LINES, words(
    "abhi shok ke liye likhta hu kabhi jarurat ban jayegi "
    "aaj mein bayaan karta hoon kal yehi mohabbat ban jayegi",
    step=1.0), 30.0)
check(f"alignment 1 chhuta shabd ALIGNED ({al['status']})",
      al["status"] == "ALIGNED")

# Alignment: 26 Dec line_is_sung calibration ke baad 6-shabd
# line mein 3/6 gayi hui hai (run #86), par 2/6 asal chhooti
# line hai -> fail hi rahe.
al2 = align_reference_lyrics(LINES, words(
    "abhi shok ke liye likhta hu kabhi jarurat ban jayegi "
    "aaj karta kal yehi mohabbat ban jayegi",
    step=1.0), 30.0)
check("alignment line 2/6 fail",
      al2["status"] == "WAITING_FOR_LYRIC_ALIGNMENT")

# Whisper prompt seemit + saaf
check("prompt cap", len(whisper_captions._whisper_prompt(
    {"WHISPER_PROMPT": "x " * 900})) <= 800)
check("prompt khaali None",
      whisper_captions._whisper_prompt({}) is None)
print("ALL PASS")
