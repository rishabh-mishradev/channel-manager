# pipeline/tests/test_transcript_shuruaat_17dec.py
"""Transcript shuruaat galat aaye toh sahi gaana na ruke (17 Dec live jad).

Live run #35-37: gaana bana, Hindi transcript aaya, vocal score
0.90 ke aas-paas, par alignment ruk gaya. Jad: gaane ki shuruaat
ke chhote shabd (abhi/liye) ACE intro ke neeche dab jaate hain ya
Whisper chhod deta hai; alignment har line mein sirf 1 chhoot deta
tha aur dusre missing shabd par break karke line ke baaki mile
shabd bhi nahi ginta tha. Saath mein greedy talaash poore
transcript mein jaati thi — garbled shuruaat par shabd aage ki
repeat se uthkar chain derail kar sakta tha.

Fix: missing par break nahi, line ke kam se kam 2/3 shabd milein
toh pass (26 Dec se shared line_is_sung niyam), talaash seemit
window mein. Galat/khaali gaana phir bhi
WAITING (vocal score 0.85 gate alag se bhi hai).
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from song_lyric_alignment import align_reference_lyrics
from song_vocal_quality import _lyric_match

LINES = [
    "Abhi shok ke liye likhta hu",
    "Kabhi jarurat ban jayegi",
    "Aaj lafzon mein bayaan karta hoon,",
    "Kal yehi mohabbat ban jayegi",
]


def _words(text, step=2.0):
    return [{"word": w, "start": i * step, "end": i * step + 1.5}
            for i, w in enumerate(text.split())]


def _check(name, text, want_status):
    words = _words(text)
    a = align_reference_lyrics(LINES, words, 120.0)
    m = _lyric_match(LINES, words)
    print(f"{name}: score={m['score']:.2f} "
          f"{m['matched_words']}/{m['expected_words']} "
          f"align={a['status']} problems={a['problems']}")
    assert a["status"] == want_status, (name, a)
    return a, m


def main():
    # #35 asal transcript jaisa: shuruaat ke 2 chhote shabd gayab,
    # baaki poora sahi. Pehle WAITING tha, ab ALIGNED.
    a, m = _check(
        "shuruaat-2-gayab-devanagari",
        "शौक के लिखता हूँ कभी जरूरत बन जाएगी आज लफ्ज़ों में "
        "बयान करता हूँ कल यही मोहब्बत बन जाएगी",
        "ALIGNED")
    assert m["score"] >= 0.85
    # Pehli line ka samay mile hue pehle shabd se banta hai,
    # jhoothi timing invent nahi hoti.
    assert a["lines"][0]["start"] == 0.0
    # Nightly #39: har expected shabd ki timing hai; gayab
    # shabd matched=False, display asal lyric shabd hai —
    # transcript ka shabd caption mein nahi ghusta.
    assert a["lines"][0]["words"][0]["display_word"] == "Abhi"
    assert a["lines"][0]["words"][0]["matched"] is False
    assert a["lines"][0]["words"][1]["display_word"] == "shok"
    assert a["lines"][0]["words"][1]["matched"] is True

    # Shuruaat ke 2 shabd galat sune gaye, baaki sahi.
    _check("shuruaat-2-galat",
           "yeh dil ke liye likhta hu kabhi jarurat ban jayegi "
           "aaj lafzon mein bayaan karta hoon kal yehi mohabbat "
           "ban jayegi",
           "ALIGNED")

    # Shuruaat mein extra bakwaas shabd (intro hallucination).
    _check("shuruaat-extra",
           "la la na na abhi shok ke liye likhta hu kabhi jarurat "
           "ban jayegi aaj lafzon mein bayaan karta hoon kal yehi "
           "mohabbat ban jayegi",
           "ALIGNED")

    # Chorus pehle, phir poora gaana — window talaash repeat se
    # derail na kare, asal kram mile.
    _check("chorus-pehle",
           "kal yehi mohabbat ban jayegi abhi shok ke liye likhta "
           "hu kabhi jarurat ban jayegi aaj lafzon mein bayaan "
           "karta hoon kal yehi mohabbat ban jayegi",
           "ALIGNED")

    # Pehli line aadhi hi gayab (2/6 mile) — ye asal kharab
    # gaana hai, WAITING hi rahe, score bhi 0.85 se neeche.
    a, m = _check("line1-aadhi-gayab",
                  "likhta hu kabhi jarurat ban jayegi aaj lafzon "
                  "mein bayaan karta hoon kal yehi mohabbat ban "
                  "jayegi",
                  "WAITING_FOR_LYRIC_ALIGNMENT")
    assert m["score"] < 0.85

    # Galat gaana: shabd hi alag hain — WAITING, score kam.
    a, m = _check("galat-gaana",
                  "tere bina zindagi se koi shikwa nahi shikwa "
                  "nahi tere bina zindagi bhi lekin zindagi nahi",
                  "WAITING_FOR_LYRIC_ALIGNMENT")
    assert m["score"] < 0.35

    # Khaali transcript — WAITING.
    a = align_reference_lyrics(LINES, [], 120.0)
    assert a["status"] == "WAITING_FOR_LYRIC_ALIGNMENT", a

    # Chhoti line (4 shabd) mein 2 chhoot: 26 Dec line_is_sung
    # calibration ke baad 2/4 gayi hui line mani jati hai
    # (run #86: 3/5 par achha gaana ruk gaya tha), global score
    # 19/21 bhi pass hai — ALIGNED. Asal chhooti line (0-1
    # shabd) upar wale case mein ab bhi WAITING hai.
    _check("chhoti-line-2-chhoot",
           "abhi shok ke liye likhta hu jarurat jayegi aaj "
           "lafzon mein bayaan karta hoon kal yehi mohabbat ban "
           "jayegi",
           "ALIGNED")

    # Aam shabd (ban) ek line mein gayab ho toh agli line wala
    # ban uthakar chain derail na kare — baaki line sahi milein.
    _check("ban-gayab-derail-nahi",
           "abhi shok ke liye likhta hu kabhi jarurat jayegi aaj "
           "lafzon mein bayaan karta hoon kal yehi mohabbat ban "
           "jayegi",
           "ALIGNED")

    print("SAB PASS")


if __name__ == "__main__":
    main()
