"""17 Dec regression: Hindi shabd sahi, alignment ruka.

Jad: जाएगी transliteration "jaaegee" banta hai, roman "jayegi"
se _token_eq kabhi sach nahi hota tha (fold jayegi->jayagi,
jaaegee->jaigi). "ban jayegi" wali har line apni ek-chhoot
jayegi par hi kharch kar deti thi; dusri chhoti ASR galti par
alignment WAITING ho jata tha, vocal score pass hone par bhi.
Saath mein: danda-only shabd aur pehla shabd chhutna bhi sahi
gaana rok dete the. Galat gaana ab bhi rukna chahiye.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from song_lyric_alignment import align_reference_lyrics, _token_eq, _phonetic_fold
from song_vocal_quality import _lyric_match

LINES = ["Abhi shok ke liye likhta hu",
         "Kabhi jarurat ban jayegi",
         "Aaj lafzon mein bayaan karta hoon,",
         "Kal yehi mohabbat ban jayegi"]
DEV = ("अभी शोक के लिए लिखता हूं कभी ज़रूरत बन जाएगी "
       "आज लफ़्ज़ों में बयान करता हूं कल यही मोहब्बत बन जाएगी")


def words(text, step=2.5):
    return [{"word": w, "start": i * step, "end": i * step + 2.0}
            for i, w in enumerate(text.split())]


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        raise SystemExit(1)


# Jad wala joda ab milta hai, dono fold ek jaise
check("jayegi == jaaegee token", _token_eq("jayegi", "जाएगी"))
check("fold jayegi == fold jaaegee",
      _phonetic_fold("jayegi") == _phonetic_fold("jaaegee"))
check("jayega == jaaega", _token_eq("jayega", "जाएगा"))
# Purane jode toote nahi
for a, b in [("abhi", "अभी"), ("liye", "लिए"), ("likhta", "लिखता"),
             ("hu", "हूं"), ("kabhi", "कभी"), ("jarurat", "ज़रूरत"),
             ("lafzon", "लफ़्ज़ों"), ("mein", "में"), ("bayaan", "बयान"),
             ("karta", "करता"), ("yehi", "यही"), ("mohabbat", "मोहब्बत")]:
    check(f"purana joda {a}", _token_eq(a, b))

# Perfect Devanagari transcript ALIGNED (ab asal milan se)
r = align_reference_lyrics(LINES, words(DEV), 60.0)
check("perfect dev ALIGNED", r["status"] == "ALIGNED")

# Jayegi line mein ek aur shabd chhute toh bhi ALIGNED
w = words(DEV)
del w[7]  # ज़रूरत chhuta, jayegi ab asal mein milta hai
r = align_reference_lyrics(LINES, w, 60.0)
check("jayegi line + ek chhuta ALIGNED", r["status"] == "ALIGNED")

# Danda-only shabd sahi gaana nahi rokta
w = words(DEV)
w.append({"word": "।", "start": 52.5, "end": 53.0})
r = align_reference_lyrics(LINES, w, 60.0)
check("danda shabd ALIGNED", r["status"] == "ALIGNED")

# Pehla shabd chhute toh bhi ALIGNED (baaki line mili hai)
r = align_reference_lyrics(LINES, words(DEV)[1:], 60.0)
check("pehla shabd chhuta ALIGNED", r["status"] == "ALIGNED")

# Galat gaana ab bhi WAITING, score bhi kam
GIB = "the quick brown fox jumps over the lazy dog and runs away fast"
r = align_reference_lyrics(LINES, words(GIB), 60.0)
check("galat gaana WAITING",
      r["status"] == "WAITING_FOR_LYRIC_ALIGNMENT")
check("galat gaana score kam", _lyric_match(LINES, words(GIB))["score"] < 0.35)

# 26 Dec line_is_sung calibration: 4-shabd line mein 2 chhute
# (2/4) ab gayi hui line hai (run #86), par 3 chhute (1/4)
# asal chhooti line hai — WAITING hi rahe.
w = words(DEV)
del w[7]
del w[7]
del w[7]  # ज़रूरत + बन + जाएगी teeno chhute, sirf कभी bacha
r = align_reference_lyrics(LINES, w, 60.0)
check("teen chhute WAITING",
      r["status"] == "WAITING_FOR_LYRIC_ALIGNMENT")

print("SAB PASS")
