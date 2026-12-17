# pipeline/tests/test_nightly42_alignment_jad_17dec.py
"""Nightly #42 jad: gaana sahi, jaanch galat.

Live saboot: vocal_qa VOCAL_OK, lyric_match 19/21 (0.9048),
missing_lines khaali — par alignment line-wise 3/6, 0/4, 0/6, 0/5
bolkar gaana blocked. Jad do hisso mein thi:
1. Vocal jaanch DP sequence milan karti thi, alignment greedy +
   seemit window se dhundhta tha. Pehli line atki toh pointer
   aage badha hi nahi, baaki linein shuru ke chhote window mein
   dhundhti rahin aur sab 0 aaya — cascade.
2. Jude shabd ka dheela milan ek observed shabd ko do expected
   shabd nigal deta tha (shok+ke == shok, jarurat+ban == jarurat),
   ginati phool jaati thi.

Fix: alignment bhi wahi DP milan karta hai, jude/tute milan
sakht hai (fold barabar + lambai lagbhag wahi). Per-line 2/3
niyam aur vocal score 0.85 gate barkarar — galat gaana rukta hai.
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
FULL = ("abhi shok ke liye likhta hu kabhi jarurat ban jayegi "
        "aaj lafzon mein bayaan karta hoon kal yehi mohabbat "
        "ban jayegi")


def _words(text, step=2.0):
    return [{"word": w, "start": i * step, "end": i * step + 1.5}
            for i, w in enumerate(text.split())]


def _check(name, text, want_status):
    words = _words(text)
    a = align_reference_lyrics(LINES, words, 600.0)
    m = _lyric_match(LINES, words)
    print(f"{name}: score={m['score']:.3f} "
          f"{m['matched_words']}/{m['expected_words']} "
          f"align={a['status']} problems={a['problems']}")
    assert a["status"] == want_status, (name, a)
    return a, m


def main():
    # #42 wala asal pattern: 2 shabd gayab (abhi, hu), beech mein
    # filler/repeat shabd. Vocal 19/21, alignment pehle cascade
    # se 0/4, 0/6, 0/5 bolta tha — ab ALIGNED, ek hi sach.
    a, m = _check(
        "nightly42-sahi-gaana",
        "shok ke liye likhta " + "la " * 10 +
        "kabhi jarurat ban jayegi aaj lafzon mein bayaan karta "
        "hoon kal yehi mohabbat ban jayegi",
        "ALIGNED")
    assert m["matched_words"] == 19 and m["expected_words"] == 21
    assert abs(m["score"] - 0.9048) < 0.001
    assert m["missing_lines"] == []
    # Har line ki timing asal mile shabdon se bandhi hai.
    assert a["lines"][1]["start"] is not None
    assert a["lines"][3]["end"] is not None
    assert all(item["matched_words"] * 3 >= item["expected_words"] * 2
               for item in m["line_matches"])

    # Lamba intro (filler shabd) phir poora gaana — ALIGNED.
    _check("intro-lamba", "la " * 15 + FULL, "ALIGNED")

    # Chorus beech mein repeat, phir asal kram — ALIGNED.
    _check(
        "chorus-repeat-beech",
        "abhi shok ke liye likhta hu kal yehi mohabbat ban jayegi "
        "kal yehi mohabbat ban jayegi kabhi jarurat ban jayegi "
        "aaj lafzon mein bayaan karta hoon kal yehi mohabbat "
        "ban jayegi",
        "ALIGNED")

    # Jude shabd (banjayegi) aur tute shabd (banja yegi) — dono
    # asal jude/tute roop hain, ALIGNED hi rahein.
    _check(
        "jude-banjayegi",
        "abhi shok ke liye likhta hu kabhi jarurat banjayegi "
        "aaj lafzon mein bayaan karta hoon kal yehi mohabbat "
        "banjayegi",
        "ALIGNED")
    _check(
        "tute-banja-yegi",
        "abhi shok ke liye likhta hu kabhi jarurat banja yegi "
        "aaj lafzon mein bayaan karta hoon kal yehi mohabbat "
        "banja yegi",
        "ALIGNED")

    # Ek observed shabd do expected shabd nahi niglega:
    # shok+ke == shok wala phula hua milan band. Ginati ek sach —
    # vocal 18/21, alignment line 0 mein 3/6, baaki linein poori
    # mili (cascade nahi), phir bhi WAITING kyunki line aadhi
    # gayab hai. Gate kamzor nahi hua.
    a, m = _check(
        "nigalna-band",
        "shok liye likhta " + "la " * 10 +
        "kabhi jarurat ban jayegi aaj lafzon mein bayaan karta "
        "hoon kal yehi mohabbat ban jayegi",
        "WAITING_FOR_LYRIC_ALIGNMENT")
    assert m["matched_words"] == 18, m
    assert m["missing_lines"] == [LINES[0]], m
    assert any("line 0" in p and "3/6" in p for p in a["problems"])
    assert not any("line 1" in p and "mile shabd" in p
                   for p in a["problems"])
    assert not any("line 3" in p and "mile shabd" in p
                   for p in a["problems"])

    # Galat gaana — WAITING, score kam.
    a, m = _check(
        "galat-gaana",
        "tere bina zindagi se koi shikwa nahi shikwa nahi tere "
        "bina zindagi bhi lekin zindagi nahi",
        "WAITING_FOR_LYRIC_ALIGNMENT")
    assert m["score"] < 0.35

    # Aadha gaana (sirf pehli 2 line) — WAITING.
    _check(
        "aadha-gaana",
        "abhi shok ke liye likhta hu kabhi jarurat ban jayegi",
        "WAITING_FOR_LYRIC_ALIGNMENT")

    print("SAB PASS")


if __name__ == "__main__":
    main()
