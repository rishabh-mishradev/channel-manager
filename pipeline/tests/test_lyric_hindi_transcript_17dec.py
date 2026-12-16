# pipeline/tests/test_lyric_hindi_transcript_17dec.py
"""Live shape 17 Dec: gaana Kaggle se bana/download hua, lyric
score 0.00 (0/21). Jad: ACE vocal_language=hi par Whisper ko
language=en zabardasti mila — Hindi gaya hua angrezi bakwaas
transcript bana, ek shabd nahi mila. Ilaaj: score <0.35 par
language=hi dusri koshish bina prompt, Devanagari transcript
ka roman milan. Galat/instrumental gaana phir bhi pass na ho."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from song_vocal_quality import _lyric_match, devanagari_to_roman
from song_lyric_alignment import align_reference_lyrics
import generation_jobs
import whisper_captions

LINES = ["Abhi shok ke liye likhta hu",
         "Kabhi jarurat ban jayegi",
         "Aaj lafzon mein bayaan karta hoon,",
         "Kal yehi mohabbat ban jayegi"]
DEV = ("अभी शोक के लिए लिखता हूं कभी ज़रूरत बन जाएगी "
       "आज लफ़्ज़ों में बयान करता हूं कल यही मोहब्बत बन जाएगी")
GIBBERISH = "the quick brown fox jumps over the lazy dog and runs away"


def words(text, step=1.0):
    return [{"word": w, "start": i * step, "end": i * step + 0.8}
            for i, w in enumerate(text.split())]


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        raise SystemExit(1)


# Devanagari transcript roman lyrics se mile
m = _lyric_match(LINES, words(DEV))
check(f"devanagari transcript score {m['score']:.2f} >= 0.85",
      m["score"] >= 0.85 and m["matched_words"] >= 18)

# Angrezi bakwaas (en zabardasti wala live shape) 0 hi rahe
m = _lyric_match(LINES, words(GIBBERISH))
check("english gibberish score 0", m["score"] == 0.0)

# Transliteration ke khaas shabd
check("zaroorat transliteration",
      devanagari_to_roman("ज़रूरत").startswith("jaroorat"))
check("roman text untouched",
      devanagari_to_roman("Abhi shok") == "Abhi shok")

# Alignment Devanagari words par ALIGNED
r = align_reference_lyrics(LINES, words(DEV), 30.0)
check("devanagari alignment ALIGNED", r["status"] == "ALIGNED")

# _verify_song_vocals: en bakwaas ke baad hi koshish khud chale,
# prompt kabhi na jaye jab bina-prompt score <0.35 ho
calls = []


def fake_transcribe(path, env=None, opener=None):
    lang = (env or {}).get("WHISPER_LANGUAGE")
    calls.append((lang, bool((env or {}).get("WHISPER_PROMPT"))))
    if lang == "hi":
        return {"words": words(DEV), "text": DEV, "route": "fake"}
    return {"words": words(GIBBERISH), "text": GIBBERISH, "route": "fake"}


orig = whisper_captions.transcribe_words
whisper_captions.transcribe_words = fake_transcribe
# validate_song_vocals asal pitch jaanch nakli wav par pehle hi
# rok deta hai; yahan sirf transcriber raasta jaanchna hai.
import song_vocal_quality
_orig_validate = song_vocal_quality.validate_song_vocals
def _fake_validate(path, expected_lines=None, transcriber=None,
                   audio_report=None):
    tr = transcriber(path)
    return {"status": "WAITING_FOR_VOCAL_REVIEW",
            "reasons": ["lyric match too low (0.00, 0/21 shabd)"]}
song_vocal_quality.validate_song_vocals = _fake_validate
try:
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        f.write(b"RIFF" + b"\x00" * 100)
        audio = f.name
    report = {"status": "PASS", "rms_dbfs": -14.0, "problems": [],
              "duration_seconds": 30.0,
              "pitch": {"voiced_ratio": 0.8, "median_f0_hz": 220.0,
                        "f0_std_semitones": 2.0,
                        "sustained_note_ratio": 0.1},
              "vocal_activity_ratio": 0.8}
    # validate_song_vocals asal pitch jaanch bhi karta hai; yahan
    # sirf transcriber raasta jaanchna hai isliye audio_report
    # ke saath bhi nateeja WAITING ho sakta hai — asal baat ye
    # hai ki hi koshish chali aur prompt nahi gaya.
    out = generation_jobs._verify_song_vocals(
        audio, LINES, {}, audio_report=report)
finally:
    whisper_captions.transcribe_words = orig
    song_vocal_quality.validate_song_vocals = _orig_validate
    os.unlink(audio)

check(f"hi dusri koshish chali {calls}",
      any(lang == "hi" for lang, _ in calls))
check("prompt kabhi nahi gaya (score <0.35 tha)",
      not any(prompt for _, prompt in calls))

print("ALL PASS")
