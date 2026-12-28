"""17 Dec regression: low lyric match retries transcription in Hindi.

The live log exposed a lyric-match failure but did not preserve the
transcript. This test proves the language-mismatch recovery and that
wrong/empty transcription still cannot pass the lyric gate.
"""
import os
import sys
import tempfile
from types import SimpleNamespace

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

import song_vocal_quality

calls = []


def fake_transcribe(path, env=None, opener=None):
    lang = (env or {}).get("WHISPER_LANGUAGE")
    calls.append((lang, bool((env or {}).get("WHISPER_PROMPT"))))
    if lang == "hi":
        return {"words": words(DEV), "text": DEV, "route": "fake"}
    return {"words": words(GIBBERISH), "text": GIBBERISH, "route": "fake"}


def fake_pitch(_samples, channels=1):
    return {"voiced_ratio": 0.95, "median_f0_hz": 220.0,
            "f0_std_semitones": 2.0, "sustained_note_ratio": 0.9,
            "frame_count": 100, "avg_jitter_st": 0.2,
            "movement_ratio": 0.8}


orig_transcribe = whisper_captions.transcribe_words
orig_run = song_vocal_quality.subprocess.run
orig_pitch = song_vocal_quality._analyze_pitch
try:
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        f.write(b"RIFF" + b"\x00" * 100)
        audio = f.name
    report = {"status": "PASS", "rms_dbfs": -14.0, "problems": [],
              "duration_seconds": 30.0}
    whisper_captions.transcribe_words = fake_transcribe
    song_vocal_quality.subprocess.run = lambda *a, **k: SimpleNamespace(
        returncode=0, stdout=b"\x00\x00" * 16000)
    song_vocal_quality._analyze_pitch = fake_pitch

    recovered = generation_jobs._verify_song_vocals(
        audio, LINES, {}, audio_report=report)

    # Sahi Hindi transcript passes the real lyric validator and alignment;
    # high pitch confidence alone cannot make unrelated words pass.
    check("Hindi recovery passes real lyric and alignment gates",
          recovered["status"] == "VOCAL_OK"
          and recovered["vocal_verified"] is True
          and recovered["lyric_alignment_verified"] is True)
    check(f"language retry is bounded and prompt-free: {calls}",
          calls == [("en", False), ("hi", False)])

    # Run #79: moderate score gets the Hindi route, but a prompted pass
    # (WHISPER_PROMPT expected lyrics) gate ko pass nahi kara sakta — ASR se
    # wahi shabd wapas bulwana proof nahi hai. Gate bina-prompt par khadi hai.
    calls.clear()
    expected_roman = " ".join(" ".join(LINES).replace(",", "").split())
    def fake_moderate(path, env=None, opener=None):
        lang = (env or {}).get("WHISPER_LANGUAGE")
        prompted = bool((env or {}).get("WHISPER_PROMPT"))
        calls.append((lang, prompted))
        if prompted:
            return {"words": words(DEV), "text": DEV, "route": "fake"}
        if lang == "hi":
            partial = " ".join(DEV.split()[:14])
        else:
            partial = " ".join(expected_roman.split()[:10])
        return {"words": words(partial), "text": partial, "route": "fake"}

    whisper_captions.transcribe_words = fake_moderate
    moderate_recovered = generation_jobs._verify_song_vocals(
        audio, LINES, {}, audio_report=report)
    check("moderate score: Hindi route, prompted pass band",
          moderate_recovered["status"] == "WAITING_FOR_VOCAL_REVIEW"
          and calls == [("en", False), ("hi", False)])

    # A transient retry shares the same total request budget: one initial,
    # one retry, one language fallback, and no prompt request.
    calls.clear()
    def fake_transient(path, env=None, opener=None):
        lang = (env or {}).get("WHISPER_LANGUAGE")
        calls.append((lang, bool((env or {}).get("WHISPER_PROMPT"))))
        if len(calls) == 1:
            return {"error": "HTTP 503"}
        partial = (" ".join(expected_roman.split()[:13]) if lang == "en"
                   else " ".join(DEV.split()[:14]))
        return {"words": words(partial), "text": partial, "route": "fake"}

    whisper_captions.transcribe_words = fake_transient
    capped = generation_jobs._verify_song_vocals(
        audio, LINES, {}, audio_report=report)
    check("transient retry stays inside three-request cap",
          capped["status"] == "WAITING_FOR_VOCAL_REVIEW"
          and calls == [("en", False), ("en", False), ("hi", False)])

    # A weak transcript cannot be promoted by prompting with the answer.
    calls.clear()
    def fake_subthreshold(path, env=None, opener=None):
        lang = (env or {}).get("WHISPER_LANGUAGE")
        prompted = bool((env or {}).get("WHISPER_PROMPT"))
        calls.append((lang, prompted))
        partial = " ".join(DEV.split()[:10])
        return {"words": words(partial), "text": partial, "route": "fake"}

    whisper_captions.transcribe_words = fake_subthreshold
    weak = generation_jobs._verify_song_vocals(
        audio, LINES, {}, audio_report=report)
    check("sub-0.60 evidence cannot trigger lyric-prompt pass",
          weak["status"] == "WAITING_FOR_VOCAL_REVIEW"
          and calls == [("en", False), ("hi", False)])

    calls.clear()
    whisper_captions.transcribe_words = lambda *a, **k: {
        "words": words(GIBBERISH), "text": GIBBERISH, "route": "fake"}
    wrong = generation_jobs._verify_song_vocals(
        audio, LINES, {}, audio_report=report)
    check("wrong transcript remains unverified",
          wrong["status"] == "WAITING_FOR_VOCAL_REVIEW"
          and wrong["vocal_verified"] is False
          and wrong["lyric_alignment_verified"] is False)

    whisper_captions.transcribe_words = lambda *a, **k: {
        "words": [], "text": "", "route": "fake"}
    empty_words = generation_jobs._verify_song_vocals(
        audio, LINES, {}, audio_report=report)
    # 28 Dec guarantee chunk A: empty-words ASR infra wait hai,
    # gaane ki koshish nahi jalegi — phir bhi unverified rahega.
    check("empty word list infra wait, unverified",
          empty_words["status"] == "WAITING_FOR_FREE_QUOTA"
          and empty_words["vocal_verified"] is False)

    whisper_captions.transcribe_words = lambda *a, **k: {
        "error": "Whisper ne shabd-timing nahi di"}
    no_transcription = generation_jobs._verify_song_vocals(
        audio, LINES, {}, audio_report=report)
    check("transcription empty-words infra wait, unverified",
          no_transcription["status"] == "WAITING_FOR_FREE_QUOTA"
          and no_transcription["vocal_verified"] is False)
finally:
    whisper_captions.transcribe_words = orig_transcribe
    song_vocal_quality.subprocess.run = orig_run
    song_vocal_quality._analyze_pitch = orig_pitch
    if "audio" in locals():
        os.unlink(audio)

print("ALL PASS")
