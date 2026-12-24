# MERCURY — whisper_captions semantic hardening (15 Dec 2026)

Draft only — asal pipeline apply **nahi** kiya. Unapplied draft gin-ti: ye **10va** hai (9 pehle + ye). Rishabh niyam: 10 ho gaye, ab pehle apply lane chalegi, Mercury ko naya gap nahi jab tak ye 10 code mein na jud jayein.

## Gap (probe se sabit, untouched, repeat nahi)
`pipeline/whisper_captions.py`:
- `_clean_words` bool time accept: `start=True` -> 1.0 (bool check `float()` ke baad tha, kabhi kaam nahi karta); string time `"1.5"` bhi accept.
- Rounding ke baad zero-duration accept: `0.0004..0.00049` -> dono `0.0`, `end<=start` phir bhi shabd rehta tha.
- Ek shabd `0..14400s` (4 ghante) accept — absurd word duration par cap nahi.
- Word mein bidi U+202E, zero-width U+200B (sirf-zwsp "shabd" bhi), ASS override `{\an8}` barkarar — caption spoofing/injection.
- Duplicate same word+same timing teen baar -> teeno rehte the, samay aage dhakel kar (lyrics do baar nahi wala niyam tootta tha); overlap chain mein float dust `1.1600000000000001`.
- `transcribe_words` symlink audio accept karke uska content Groq ko bhej deta tha (probe: symlink -> secret.txt, content multipart body mein gaya) — personal file leak ka raasta.
- Groq response `text` unbounded: 1,000,000 char waisa hi wapas; words se milan bhi nahi.
- `WHISPER_MODEL=" whisper-large "` par chupchaap default, `status()` bhi wahi bolta tha — canonical niyam nahi tha.

## Mercury rounds (low, max 65536, ek-ek call, kul 42,387 token)
- R1 (42,387): module + test ek hi round mein sahi; koi corrected round nahi laga. Muse probe + regression se jaancha.

## Jaanch (offline /tmp overlay, network-zero, asal pipeline untouched)
- Naya test **19/19 PASS**.
- Muse probe dobara sahi: bool/round-zero/huge-duration/zwsp reject, bidi+ASS saaf `abc`, duplicate triple ek, symlink par opener call hi nahi hua, 1M-char text milan-fail error, normal Devanagari Groq route (opener stub) barkarar, 10s legit shabd barkarar, signature sab purane jaise.
- Regression overlay (overlay pehle PYTHONPATH mein): `test_backend_def` + `test_defect4_apply_batch2_15dec` + `test_apply_batch6_15dec` chalaye, tail TOTAL 17 pass 0 fail (script-style suite).
- Diff jaanch: badlav sirf upar ke gap par; `caption_video` probe/QA/loud-block/atomic/loudnorm untouched, sirf audio symlink rok judi. Video symlink rok is draft mein nahi hai.

## Apply-ready
Poori file replacement + naya test `pipeline/tests/test_whisper_captions_hardening_15dec.py`, phir poori suite laptop samet.

## Behaviour badlav owner ko batana hai
- Boolean/string timestamp wale shabd drop honge; rounding-zero-duration drop.
- 15s se lamba ek shabd drop (dheema khinchta shabd edge case).
- Exact duplicate word+timing ek hi rahega.
- Symlink audio reject — asal file ka path dena hoga.
- Galat `WHISPER_MODEL` par Groq route fail (pehle chupchaap default chalta tha); space wala model canonical hokar chalega; `status()` mein `groq_model: None` + `groq_model_invalid` aayega.
- Groq `text` seemit (500k / words-anupaat) aur words se milan na ho toh error — asal Groq text/words milan ka calibration NOT VERIFIED, galat reject sambhav hai.
- Caption shabd se bidi/zero-width/ASS override saaf honge.

## NOT VERIFIED
Asal Groq API, faster-whisper local raasta, `caption_video` end-to-end render, 15s cap aur text-milan calibration asal gaane par. Kuch post/deploy/push/network/secrets/migration nahi, posting taale band.

## Mercury notes
Gap band kaise hue:

1. **Bool/string times** — `_clean_words` ab float conversion se PEHLE type check karta hai: `bool` aur non-int/float (jaise string) dono reject. Pehle `float(True)` → 1.0 ban jata tha aur bool check baad mein kabhi nahi lagta tha.
2. **Rounding ke baad zero-duration** — Rounding ab duration validation se pehle hota hai. `start=0.0004, end=0.00049` → dono 0.0 → `end <= start` → reject.
3. **Absurd word duration** — Naya `_MAX_WORD_DURATION = 15.0` (seconds). 4 ghante ka ek shabd ab reject. Ye cap sirf ek shabd ki lambai par hai, total audio cap (`_MAX_SECONDS = 14400`) waisa hi hai.
4. **Bidi/zero-width/ASS spoofing** — `_UNSAFE_CHARS` regex U+200B-200F, U+202A-202E, U+2060-206F, U+FEFF, U+061C, control chars hata deta hai; `_ASS_OVERRIDE` regex `{...}` sequences (jaise `{\an8}`) hata deta hai. Sirf zwsp wala "shabd" khali ho jata hai → drop.
5. **Duplicate + float dust** — Exact `(word, start, end)` triples dedup (set se). Overlap-chain mein har start/end 3 decimal par round hota hai, isliye `1.1600000000000001` jaisi dust nahi bachti.
6. **Symlink audio leak** — `transcribe_words`, `_groq_words`, `_local_words`, aur `caption_video` ke `audio_path` mein `os.path.islink` check. Symlink → error, content kabhi Groq ko nahi jata.
7. **Unbounded text + mismatch** — `_bound_text`: text `_MAX_TEXT_CHARS` (500K) par cap, aur words ke total length ke 50x (min 1000) par bhi cap. Phir pehle 20 words mein se koi bhi normalized text mein na mile toh `"text aur words ka milan nahi hai"` error.
8. **WHISPER_MODEL inconsistency** — Naya `_resolve_groq_model`: strip + `_SAFE_HEADER` validate. `_groq_words` invalid model par error deta hai (silent default nahi). `status` bhi wahi niyam use karta hai — invalid par `groq_model=None` + `groq_model_invalid=True`.

Behaviour badlav (owner ko batana):
- Invalid `WHISPER_MODEL` ab Groq route ko fail kar deta hai (pehle chupchaap default chalta tha). Status ab sach bolta hai.
- 15s se lamba ek shabd drop hota hai (pehle 4 ghante tak accept).
- Boolean/string timestamps ab reject.
- Exact duplicate word+timing triples collapse ho jate hain.
- Symlink audio files reject.
- Groq response text bounded aur words se verify hota hai.
- Caption words se bidi/zero-width/ASS override sequences sanitize hote hain.

NOT VERIFIED:
- Real Groq API behaviour (tests network-zero hain, sirf opener stub).
- faster-whisper local path (no network, import fail ho sakta hai).
- `caption_video` end-to-end render (sirf audio symlink check add hua; baaki behaviour unchanged).
- 15s word-duration cap se bahut dheeme/khinchte hue shabd galat drop ho sakte hain (edge case).

## Draft module — pipeline/whisper_captions.py (poori replacement)
```python
"""Whisper shabd-timing — hardened wiring (hardened version).

Pehle sirf clip_engine.word_captions_ass tha jo taiyaar [{word,start,end}]
maangta tha; awaaz se shabd nikalne wala code kahin nahi tha. Ab do raaste:

1. Groq Whisper API (pehla) — GROQ_API_KEY pehle se nightly GitHub Secret
   mein hai (dynamic prompt wala hi key; alag key nahi). Model
   whisper-large-v3-turbo, verbose_json + word timestamp. Free tier par
   chalta hai, card nahi. File seema 25MB — badi ho toh ffmpeg se
   16kHz mono mp3 halki copy khud banti hai (asal file chhuti nahi).
2. Local faster-whisper (agar machine par installed ho) — WHISPER_LOCAL=1
   ya Groq key na ho aur package maujood ho. Model pehli baar download
   hoga (tiny ~75MB / base ~145MB), GH Actions par ye roz download
   minutes khayega isliye nightly mein Groq hi pehla raasta hai.

Dono na hon toh saaf {"error": wajah} — nakli timing kabhi nahi.
Awaaz bahar sirf Groq transcription ko jati hai jab ye function bulaya
jaye; bank/WhatsApp/document wala niyam yahan bhi hai — sirf reel ki
apni awaaz/gaana bhejo, personal recording nahi.

Hardening (15 Dec):
- _clean_words: bool/string times reject, rounding ke baad zero-duration
  reject, absurd word duration (>15s) reject, bidi/zero-width/ASS override
  strip, duplicate (word,start,end) triples dedup, float dust round.
- transcribe_words/_groq_words/_local_words: symlink audio reject.
- Groq text bounded (_MAX_TEXT_CHARS + words-ratio) aur words se milan
  jaancha jata hai.
- WHISPER_MODEL canonical strip + validate; _groq_words aur status dono
  ek jaise niyam use karte hain.
"""
import json
import math
import os
import re
import subprocess
import tempfile
import urllib.error
import urllib.request
import uuid
from collections.abc import Mapping

GROQ_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
GROQ_MODEL = "whisper-large-v3-turbo"
MAX_BYTES = 24 * 1024 * 1024          # Groq seema 25MB, buffer ke saath

# Safe patterns
_SAFE_MODEL = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_SAFE_HEADER = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_MAX_WORDS = 20000
_MAX_WORD_LEN = 500
_MAX_SECONDS = 4 * 3600  # 4 hours
_MAX_WORD_DURATION = 15.0  # ek shabd ki adhiktam lambai (seconds)
_MAX_RESP_BYTES = 8 * 1024 * 1024  # 8MB
_MAX_TEXT_CHARS = 500_000  # transcription text ki seema

# Unsafe formatting/control/bidi/zero-width chars
_UNSAFE_CHARS = re.compile(
    r"[\x00-\x1f\x7f"
    r"\u200b\u200c\u200d\u200e\u200f"
    r"\u202a-\u202e"
    r"\u2060-\u206f"
    r"\ufeff\u061c]"
)
_ASS_OVERRIDE = re.compile(r"\{[^}]*\}")


def _scrub(text, secret):
    if secret and isinstance(secret, str) and secret:
        text = text.replace(secret, "[REDACTED]")
    return text


def _safe_env_value(env, key):
    """Return str value if it is a non-empty string; else None."""
    val = env.get(key) if isinstance(env, Mapping) else None
    if isinstance(val, str) and val.strip():
        return val.strip()
    return None


def _resolve_groq_key(env):
    """Validate GROQ_API_KEY. Returns (key_or_None, error_str)."""
    val = env.get("GROQ_API_KEY") if isinstance(env, Mapping) else None
    if not isinstance(val, str):
        return None, "GROQ_API_KEY env mein nahi"
    key = val.strip()
    if not key:
        return None, "GROQ_API_KEY env mein nahi"
    # Reject any whitespace or control character anywhere
    if re.search(r"[\s\x00-\x1f\x7f]", key):
        return None, "GROQ_API_KEY galat format mein hai"
    return key, None


def _resolve_groq_model(env):
    """Resolve WHISPER_MODEL canonically. Returns (model_or_None, err)."""
    val = env.get("WHISPER_MODEL") if isinstance(env, Mapping) else None
    if val is None:
        return GROQ_MODEL, None
    if not isinstance(val, str):
        return None, "WHISPER_MODEL string hona chahiye"
    model = val.strip()
    if not model:
        return None, "WHISPER_MODEL khaali hai"
    if not _SAFE_HEADER.match(model):
        return None, "WHISPER_MODEL galat format mein hai"
    return model, None


def _clean_words(raw):
    """[{word,start,end}] saaf: invalid hatao, samay badhta kram, overlap kato.
    Ek samay par ek shabd — lyrics do baar kabhi nahi (Rishabh ka niyam).
    Hardened: non-list, non-dict, non-str word, non-finite times,
    negative, huge, control chars, caps on count/length, bool/str times,
    rounding-zero-duration, absurd word duration, bidi/zero-width/ASS
    spoofing, duplicate (word,start,end) triples."""
    if not isinstance(raw, list):
        return []
    valid = []
    for w in raw:
        if not isinstance(w, dict):
            continue
        # word: must be a string, non-empty after strip
        wrd = w.get("word")
        if not isinstance(wrd, str):
            continue
        wrd = wrd.strip()
        if not wrd:
            continue
        # strip unsafe formatting/control/bidi/zero-width chars
        wrd = _UNSAFE_CHARS.sub("", wrd)
        # strip ASS override sequences like {\an8}
        wrd = _ASS_OVERRIDE.sub("", wrd)
        wrd = wrd.strip()
        if not wrd:
            continue
        if len(wrd) > _MAX_WORD_LEN:
            continue

        # times: must be real numbers (int/float, not bool, not str)
        start_raw = w.get("start")
        end_raw = w.get("end")
        if isinstance(start_raw, bool) or isinstance(end_raw, bool):
            continue
        if not isinstance(start_raw, (int, float)) or not isinstance(end_raw, (int, float)):
            continue
        start = float(start_raw)
        end = float(end_raw)
        if not math.isfinite(start) or not math.isfinite(end):
            continue
        if start < 0 or end <= start:
            continue
        if end > _MAX_SECONDS:
            continue  # reject beyond sane cap
        # Round before validating duration (fixes zero-duration after rounding)
        start = round(start, 3)
        end = round(end, 3)
        if end <= start:
            continue
        # absurd single-word duration cap
        if end - start > _MAX_WORD_DURATION:
            continue

        valid.append({"word": wrd, "start": start, "end": end})
        if len(valid) >= _MAX_WORDS:
            break
    # Sort first by (start, end) — fixes unsorted input
    valid.sort(key=lambda x: (x["start"], x["end"]))
    # Deduplicate exact (word, start, end) triples
    seen = set()
    uniq = []
    for item in valid:
        key = (item["word"], item["start"], item["end"])
        if key in seen:
            continue
        seen.add(key)
        uniq.append(item)
    valid = uniq
    # Now apply overlap-cutting in sorted order
    words = []
    for item in valid:
        start = item["start"]
        end = item["end"]
        if words and start < words[-1]["end"]:
            start = words[-1]["end"]
            if end <= start:
                end = round(start + 0.08, 3)
            else:
                end = round(end, 3)
        words.append({"word": item["word"], "start": round(start, 3),
                      "end": round(end, 3)})
    return words


def _halki_copy(path):
    """25MB+ file ki 16kHz mono mp3 copy (Whisper ke liye kaafi).
    Returns (path, is_temp) or (None, False)."""
    fd, tmp = tempfile.mkstemp(suffix=".mp3", prefix="whisper-")
    os.close(fd)
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", path, "-vn",
             "-ac", "1", "-ar", "16000", "-b:a", "64k", tmp],
            check=True, capture_output=True, timeout=600)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        return None, False
    # race-safe getsize
    try:
        size = os.path.getsize(tmp)
    except OSError:
        return None, False
    if size == 0 or size > MAX_BYTES:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        return None, False
    return tmp, True


def _bound_text(text, words):
    """Text ki lambai seemit karo aur words se milan jaancho.
    Returns (text, error_or_None)."""
    if not isinstance(text, str):
        return "", None
    if len(text) > _MAX_TEXT_CHARS:
        text = text[:_MAX_TEXT_CHARS]
    if words:
        words_total = sum(len(w["word"]) for w in words)
        if words_total > 0:
            bound = max(words_total * 50, 1000)
            if len(text) > bound:
                text = text[:bound]
        if text:
            t = re.sub(r"[^\w ]", " ", text.lower())
            t = re.sub(r"\s+", " ", t).strip()
            found = 0
            checked = 0
            for w in words[:20]:
                wrd = re.sub(r"[^\w ]", " ", w["word"].lower()).strip()
                if not wrd:
                    continue
                checked += 1
                if wrd in t:
                    found += 1
            if checked and found == 0:
                return text, "text aur words ka milan nahi hai"
    return text, None


def _groq_words(path, env, opener=None):
    key, key_err = _resolve_groq_key(env)
    if key is None:
        return None, key_err
    # key is never echoed in errors

    if os.path.islink(path):
        return None, "audio file symlink nahi ho sakti"

    # path may be str; assume function validates
    try:
        size = os.path.getsize(path)
    except OSError:
        return None, "audio file read nahi ho sakti"

    send_path, is_temp = path, False
    if size > MAX_BYTES:
        send_path, is_temp = _halki_copy(path)
        if not send_path:
            return None, ("file 25MB se badi hai aur ffmpeg halki copy "
                          "nahi bani — chhota audio do")
    try:
        boundary = uuid.uuid4().hex
        # validate model canonically (strip + pattern)
        model_val, model_err = _resolve_groq_model(env)
        if model_err:
            return None, model_err
        fields = [("model", model_val),
                  ("response_format", "verbose_json"),
                  ("timestamp_granularities[]", "word")]
        lang = _safe_env_value(env, "WHISPER_LANGUAGE")
        if lang and _SAFE_HEADER.match(lang):
            fields.append(("language", lang))
        # note: language omitted if invalid/empty

        body = b""
        for name, val in fields:
            body += (f"--{boundary}\r\nContent-Disposition: form-data; "
                     f'name="{name}"\r\n\r\n{val}\r\n').encode()
        with open(send_path, "rb") as f:
            data = f.read()
        base = os.path.basename(send_path)
        # sanitize filename: strip quotes, CRLF, backslash, non-ASCII
        fname = re.sub(r'["\r\n\\]', "", base)
        fname = fname.encode("ascii", "ignore").decode("ascii") or "audio"
        body += (f"--{boundary}\r\nContent-Disposition: form-data; "
                 f'name="file"; filename="{fname}"\r\n'
                 "Content-Type: application/octet-stream\r\n\r\n"
                 ).encode() + data
        body += f"\r\n--{boundary}--\r\n".encode()
        headers = {"Authorization": f"Bearer {key}",
                   "Content-Type": f"multipart/form-data; boundary={boundary}"}
        if opener is not None:
            d = opener(GROQ_URL, body, headers)
        else:
            req = urllib.request.Request(GROQ_URL, data=body, headers=headers)
            with urllib.request.urlopen(req, timeout=600) as r:
                raw = r.read(_MAX_RESP_BYTES + 1)
                if len(raw) > _MAX_RESP_BYTES:
                    raise ValueError("response too large")
                try:
                    d = json.loads(raw)
                except ValueError:
                    raise ValueError("invalid JSON response")
    except urllib.error.HTTPError as e:
        # include code only, never body/key
        return None, f"Groq Whisper HTTP {e.code} (quota/key jaancho)"
    except Exception as e:
        # scrub any possible key leak from exception message
        msg = _scrub(str(e), key)
        return None, f"Groq Whisper fail: {type(e).__name__}: {msg}"[:240]
    finally:
        if is_temp:
            try:
                os.unlink(send_path)
            except OSError:
                pass

    if not isinstance(d, dict):
        return None, "Groq Whisper response galat format"
    if "words" not in d or not isinstance(d["words"], list):
        return None, "Whisper ne shabd-timing nahi di (awaaz saaf hai?)"
    words = _clean_words(d["words"])
    if not words:
        return None, "Whisper ne shabd-timing nahi di (awaaz saaf hai?)"
    text = d.get("text")
    if not isinstance(text, str):
        text = ""
    text, text_err = _bound_text(text, words)
    if text_err:
        return None, text_err
    return {"words": words, "text": text,
            "route": "groq-whisper", "model": fields[0][1]}, None


def _local_words(path, env):
    if os.path.islink(path):
        return None, "audio file symlink nahi ho sakti"
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return None, ("faster-whisper installed nahi hai "
                      "(pip install faster-whisper; model pehli baar "
                      "download hoga)")
    model_name = _safe_env_value(env, "WHISPER_LOCAL_MODEL") or "base"
    # validate against safe pattern, no path traversal
    if not _SAFE_MODEL.match(model_name) or ".." in model_name or "/" in model_name or "\\" in model_name:
        return None, "local Whisper model naam invalid hai"
    try:
        model = WhisperModel(model_name, device="cpu", compute_type="int8")
        lang = _safe_env_value(env, "WHISPER_LANGUAGE")
        segments, _info = model.transcribe(
            path, word_timestamps=True,
            language=lang)
        raw = [{"word": w.word, "start": w.start, "end": w.end}
               for seg in segments for w in (seg.words or [])]
    except Exception as e:
        msg = _scrub(str(e), model_name)
        return None, f"local Whisper fail: {type(e).__name__}: {msg}"[:240]
    words = _clean_words(raw)
    if not words:
        return None, "local Whisper ne shabd nahi diye"
    text = " ".join(w["word"] for w in words)
    if len(text) > _MAX_TEXT_CHARS:
        text = text[:_MAX_TEXT_CHARS]
    return {"words": words, "text": text,
            "route": "faster-whisper-local", "model": model_name}, None


def transcribe_words(audio_path, env=None, opener=None):
    """Awaaz -> {words, text, route, model} ya {error: wajah}.
    Kram: WHISPER_LOCAL=1 ho toh local pehle, warna Groq pehle,
    Groq fail ho toh local (installed ho tab) — wajah dono ki milegi."""
    if env is None:
        env = os.environ
    elif not isinstance(env, Mapping):
        return {"error": "env mapping nahi hai"}

    # Validate audio_path type and existence
    if not isinstance(audio_path, str) or not audio_path:
        return {"error": "audio file nahi mili: invalid path"}
    if not os.path.isfile(audio_path):
        # reject symlink to missing or directory
        if os.path.isdir(audio_path):
            return {"error": "audio file nahi mili: directory hai"}
        return {"error": f"audio file nahi mili: {audio_path}"}
    # reject symlink (personal file leak ka raasta)
    if os.path.islink(audio_path):
        return {"error": "audio file symlink nahi ho sakti"}
    try:
        if os.path.getsize(audio_path) == 0:
            return {"error": f"audio file khaali hai: {audio_path}"}
    except OSError:
        return {"error": f"audio file nahi mili: {audio_path}"}

    kram = ([_local_words, _groq_words] if env.get("WHISPER_LOCAL") == "1"
            else [_groq_words, _local_words])
    wajah = []
    for fn in kram:
        if fn is _groq_words:
            result, err = fn(audio_path, env, opener=opener)
        else:
            if opener is not None:
                continue        # test stub sirf Groq raaste ke liye hai
            result, err = fn(audio_path, env)
        if result:
            return result
        wajah.append(err)
    return {"error": "Whisper nahi chala — " + "; ".join(wajah)}


def caption_video(video_path, out_mp4, audio_path=None, words=None,
                  env=None, opener=None):
    """Video par ek-line word caption burn + loudnorm -14 LUFS.
    words na diye hon toh audio_path (ya video ki apni awaaz) Whisper se.
    Nateeja dict; fail par {error} aur aadhi file nahi chhodta."""
    from clip_engine import word_captions_ass, loudnorm_filter, probe

    if env is None:
        env = os.environ
    elif not isinstance(env, Mapping):
        return {"error": "env mapping nahi hai"}

    # Validate video_path and out_mp4
    if not isinstance(video_path, str) or not video_path:
        return {"error": "video file nahi mili: invalid path"}
    if not os.path.isfile(video_path):
        return {"error": f"video file nahi mili: {video_path}"}
    if not isinstance(out_mp4, str) or not out_mp4:
        return {"error": "output file path invalid"}
    if not out_mp4.lower().endswith(".mp4"):
        return {"error": "output file .mp4 hona chahiye"}
    out_dir = os.path.dirname(os.path.abspath(out_mp4)) or "."
    if not os.path.isdir(out_dir):
        return {"error": "output directory maujood nahi hai"}
    # reject symlink output
    if os.path.islink(out_mp4):
        return {"error": "output symlink nahi ho sakti"}
    # out must not equal video or audio (samefile/realpath)
    try:
        if os.path.exists(out_mp4) and os.path.samefile(out_mp4, video_path):
            return {"error": "output video jaisi nahi ho sakti"}
    except OSError:
        pass
    if audio_path:
        if not isinstance(audio_path, str) or not audio_path:
            return {"error": "audio file nahi mili: invalid path"}
        if not os.path.isfile(audio_path) or os.path.getsize(audio_path) == 0:
            return {"error": f"audio file nahi mili: {audio_path}"}
        if os.path.islink(audio_path):
            return {"error": "audio file symlink nahi ho sakti"}
        try:
            if os.path.samefile(out_mp4, audio_path):
                return {"error": "output audio jaisi nahi ho sakti"}
        except OSError:
            pass

    # words type check: None or list; empty list means transcribe (falsy)
    if words is not None and not isinstance(words, list):
        return {"error": "words list hona chahiye"}

    route = "diye-hue-words"
    if not words:
        tr_source = audio_path or video_path
        tr = transcribe_words(tr_source, env=env, opener=opener)
        if tr.get("error"):
            return tr
        words, route = tr["words"], tr["route"]

    words = _clean_words(words)
    if not words:
        return {"error": "caption ke liye shabd hi nahi mile"}

    # WP6: duration hamesha probe; has_audio sirf audio_path na ho
    # tab (silent intermediate + alag audio chalega)
    try:
        _vinfo = probe(video_path)
    except Exception as e:
        return {"error": f"probe fail: {e}"}
    if not isinstance(_vinfo, dict):
        return {"error": "video probe non-dict hai"}
    _vdur = _vinfo.get("duration")
    if isinstance(_vdur, bool) or not isinstance(_vdur, (int, float)) \
            or _vdur != _vdur or _vdur in (float("inf"), float("-inf")) \
            or _vdur <= 0:
        return {"error": "video duration invalid hai"}
    duration_sec = float(_vdur)
    if not audio_path and not _vinfo.get("has_audio"):
        return {"error": "video me audio track nahi hai"}
    try:
        from pacing import caption_qa as _caption_qa
        _qa = _caption_qa(words, duration_sec)
    except Exception as e:
        return {"error": f"caption QA fail: {e}"}
    if not isinstance(_qa, dict) or _qa.get("ok") is not True:
        _probs = _qa.get("problems") if isinstance(_qa, dict) else None
        return {"error": "caption QA fail: " + "; ".join(
            str(x) for x in (_probs or ["unknown"]))[:300],
            "caption_qa": _qa if isinstance(_qa, dict) else None,
            "duration_sec": duration_sec}
    # Silent track loud-block
    try:
        from media_probe import _run_volumedetect as _vd
        _mv, _mean = _vd(audio_path or video_path, [])
    except Exception as e:
        return {"error": f"audio loudness probe fail: {e}"}
    if not isinstance(_mv, (int, float)) or isinstance(_mv, bool) \
            or _mv != _mv or _mv in (float("inf"), float("-inf")) \
            or _mv < -40.0:
        return {"error": f"audio silent hai (max_volume {_mv} dB) — "
                         "khamosh captioned video band"}

    # Render to temp file in same directory, then atomically replace
    fd, tmp_out = tempfile.mkstemp(suffix=".tmp.mp4", prefix="caption-", dir=out_dir)
    os.close(fd)
    try:
        with tempfile.TemporaryDirectory(prefix="caption-") as td:
            ass = os.path.join(td, "words.ass")
            word_captions_ass(words, ass)
            ass_esc = ass.replace("\\", "/").replace(":", "\\:").replace("'", "\\'")

            cmd = ["ffmpeg", "-y", "-v", "error", "-i", video_path]
            if audio_path:
                cmd += ["-i", audio_path]
            cmd += ["-vf", f"subtitles='{ass_esc}'",
                    "-c:v", "libx264", "-crf", "18", "-preset", "medium",
                    "-pix_fmt", "yuv420p"]
            if audio_path:
                cmd += ["-af", loudnorm_filter(), "-c:a", "aac", "-b:a", "160k",
                        "-ar", "48000",
                        "-map", "0:v", "-map", "1:a", "-shortest"]
            else:
                cmd += ["-af", loudnorm_filter(), "-c:a", "aac", "-b:a", "160k",
                        "-ar", "48000"]
            cmd += ["-movflags", "+faststart", tmp_out]

            try:
                subprocess.run(cmd, check=True, capture_output=True, text=True,
                               timeout=1200)
            except Exception as e:
                stderr = getattr(e, "stderr", "") or str(e)
                # truncate and scrub env secrets
                stderr = stderr[-240:]
                for k in ("GROQ_API_KEY", "WHISPER_MODEL", "WHISPER_LANGUAGE",
                          "WHISPER_LOCAL_MODEL"):
                    val = env.get(k) if isinstance(env, Mapping) else None
                    if isinstance(val, str) and val:
                        stderr = stderr.replace(val, "[REDACTED]")
                return {"error": f"caption burn fail: {stderr}"}

        # verify output: exists, non-zero, has video+audio streams via probe
        if not os.path.isfile(tmp_out) or os.path.getsize(tmp_out) == 0:
            return {"error": "caption wali file bani hi nahi"}
        try:
            info = probe(tmp_out)
            if not isinstance(info, dict) or not info.get("has_video") or not info.get("has_audio"):
                return {"error": "output me video/audio stream nahi hai"}
            dur = info.get("duration", 0)
            if not isinstance(dur, (int, float)) or dur <= 0:
                return {"error": "output duration invalid"}
        except Exception as e:
            return {"error": f"output probe fail: {e}"}

        # atomic replace
        os.replace(tmp_out, out_mp4)
    except Exception as e:
        try:
            os.unlink(tmp_out)
        except OSError:
            pass
        # scrub secrets
        msg = _scrub(str(e), env.get("GROQ_API_KEY") if isinstance(env, Mapping) else None)
        return {"error": f"caption process fail: {msg}"[:240]}

    if not os.path.isfile(out_mp4) or os.path.getsize(out_mp4) == 0:
        return {"error": "caption wali file bani hi nahi"}

    result = {"file": out_mp4, "words": len(words), "route": route,
              "bytes": os.path.getsize(out_mp4),
              "caption_qa": _qa, "duration_sec": duration_sec}
    if audio_path:
        result["audio"] = "audio_path"  # label, asal path nahi
    return result


def status(env=None):
    """Kaunsa Whisper raasta taiyaar hai (value kabhi nahi)."""
    if env is None:
        env = os.environ
    if not isinstance(env, Mapping):
        env = {}  # fail closed, but never crash, never include values
    try:
        import faster_whisper  # noqa: F401
        local = True
    except ImportError:
        local = False
    # validate model name with same rule as groq (canonical strip)
    model_val, model_err = _resolve_groq_model(env)
    groq_key, _ = _resolve_groq_key(env)
    result = {"groq_key": groq_key is not None,
              "groq_model": model_val,
              "local_faster_whisper": local,
              "note": ("Groq pehla raasta (nightly key maujood); local sirf "
                       "installed ho tab" if not local else
                       "dono raaste taiyaar")}
    if model_err:
        result["groq_model_invalid"] = True
        result["groq_model_error"] = model_err
    return result
```

## Draft test — pipeline/tests/test_whisper_captions_hardening_15dec.py
```python
"""Hardening tests for whisper_captions (15 Dec).
Network-zero: sab Groq calls opener stub se. Koi asal key nahi."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import whisper_captions as wc


class TestCleanWordsHardening(unittest.TestCase):
    def test_rejects_bool_times(self):
        raw = [{"word": "hi", "start": True, "end": 1.0}]
        self.assertEqual(wc._clean_words(raw), [])

    def test_rejects_string_times(self):
        raw = [{"word": "hi", "start": "1.5", "end": "2.0"}]
        self.assertEqual(wc._clean_words(raw), [])

    def test_rejects_zero_duration_after_rounding(self):
        raw = [{"word": "hi", "start": 0.0004, "end": 0.00049}]
        self.assertEqual(wc._clean_words(raw), [])

    def test_rejects_absurd_word_duration(self):
        raw = [{"word": "hi", "start": 0.0, "end": 14400.0}]
        self.assertEqual(wc._clean_words(raw), [])

    def test_strips_bidi_zero_width_ass(self):
        raw = [
            {"word": "he\u202Ello", "start": 0.0, "end": 0.5},
            {"word": "\u200b", "start": 0.0, "end": 0.5},
            {"word": "{\\an8}evil", "start": 0.0, "end": 0.5},
        ]
        words = wc._clean_words(raw)
        self.assertEqual([w["word"] for w in words], ["hello", "evil"])

    def test_dedup_identical_triples(self):
        raw = [
            {"word": "hello", "start": 0.0, "end": 0.5},
            {"word": "hello", "start": 0.0, "end": 0.5},
            {"word": "hello", "start": 0.0, "end": 0.5},
        ]
        words = wc._clean_words(raw)
        self.assertEqual(len(words), 1)

    def test_no_float_dust_in_overlap_chain(self):
        raw = [
            {"word": "a", "start": 0.0, "end": 1.16},
            {"word": "b", "start": 1.1599999, "end": 2.0},
            {"word": "c", "start": 2.0000001, "end": 3.0},
        ]
        words = wc._clean_words(raw)
        for w in words:
            self.assertEqual(round(w["start"], 3), w["start"])
            self.assertEqual(round(w["end"], 3), w["end"])
        for i in range(1, len(words)):
            self.assertGreaterEqual(words[i]["start"], words[i - 1]["end"])

    def test_overlap_cut_normal(self):
        raw = [
            {"word": "a", "start": 0.0, "end": 1.0},
            {"word": "b", "start": 0.5, "end": 1.5},
        ]
        words = wc._clean_words(raw)
        self.assertEqual(words[0], {"word": "a", "start": 0.0, "end": 1.0})
        self.assertEqual(words[1], {"word": "b", "start": 1.0, "end": 1.5})

    def test_overlap_push_end_extension(self):
        raw = [
            {"word": "a", "start": 0.0, "end": 1.0},
            {"word": "b", "start": 0.9, "end": 0.95},
        ]
        words = wc._clean_words(raw)
        self.assertEqual(words[1]["start"], 1.0)
        self.assertEqual(words[1]["end"], 1.08)

    def test_devanagari_preserved(self):
        raw = [{"word": "नमस्ते", "start": 0.0, "end": 0.5}]
        words = wc._clean_words(raw)
        self.assertEqual(words[0]["word"], "नमस्ते")


class TestTranscribeSymlink(unittest.TestCase):
    def test_rejects_symlink_audio(self):
        with tempfile.TemporaryDirectory() as td:
            secret = os.path.join(td, "secret.txt")
            with open(secret, "w") as f:
                f.write("TOP SECRET")
            link = os.path.join(td, "audio.mp3")
            os.symlink(secret, link)

            def opener(*args):
                raise AssertionError("opener should not be called")

            result = wc.transcribe_words(
                link, env={"GROQ_API_KEY": "testkey123"}, opener=opener)
            self.assertIn("error", result)
            self.assertIn("symlink", result["error"])


class TestGroqWordsHardening(unittest.TestCase):
    @staticmethod
    def _make_audio(td):
        p = os.path.join(td, "audio.mp3")
        with open(p, "wb") as f:
            f.write(b"\x00" * 100)
        return p

    def test_bounds_huge_text(self):
        with tempfile.TemporaryDirectory() as td:
            p = self._make_audio(td)

            def opener(url, body, headers):
                return {"text": "hello " * 100000,
                        "words": [{"word": "hello", "start": 0.0,
                                   "end": 0.5}]}

            result, err = wc._groq_words(
                p, {"GROQ_API_KEY": "testkey123"}, opener=opener)
            self.assertIsNone(err)
            self.assertLessEqual(len(result["text"]), 1000)

    def test_rejects_text_words_mismatch(self):
        with tempfile.TemporaryDirectory() as td:
            p = self._make_audio(td)

            def opener(url, body, headers):
                return {"text": "A" * 1000,
                        "words": [{"word": "hello", "start": 0.0,
                                   "end": 0.5}]}

            result, err = wc._groq_words(
                p, {"GROQ_API_KEY": "testkey123"}, opener=opener)
            self.assertIsNone(result)
            self.assertIn("milan", err)

    def test_transcribe_words_groq_route_with_opener(self):
        with tempfile.TemporaryDirectory() as td:
            p = self._make_audio(td)

            def opener(url, body, headers):
                return {"text": "hello world",
                        "words": [{"word": "hello", "start": 0.0,
                                   "end": 0.5},
                                  {"word": "world", "start": 0.5,
                                   "end": 1.0}]}

            result = wc.transcribe_words(
                p, env={"GROQ_API_KEY": "testkey123"}, opener=opener)
            self.assertIn("words", result)
            self.assertEqual(result["route"], "groq-whisper")
            self.assertEqual(result["model"], wc.GROQ_MODEL)


class TestModelResolution(unittest.TestCase):
    def test_strips_whitespace_in_model(self):
        model, err = wc._resolve_groq_model(
            {"WHISPER_MODEL": " whisper-large "})
        self.assertIsNone(err)
        self.assertEqual(model, "whisper-large")

    def test_rejects_invalid_model(self):
        model, err = wc._resolve_groq_model(
            {"WHISPER_MODEL": " bad model!"})
        self.assertIsNone(model)
        self.assertIsNotNone(err)

    def test_status_consistent(self):
        env = {"GROQ_API_KEY": "testkey123",
               "WHISPER_MODEL": " whisper-large "}
        st = wc.status(env)
        self.assertEqual(st["groq_model"], "whisper-large")
        self.assertNotIn("groq_model_invalid", st)

        env2 = {"GROQ_API_KEY": "testkey123",
                "WHISPER_MODEL": " bad model!"}
        st2 = wc.status(env2)
        self.assertIsNone(st2["groq_model"])
        self.assertTrue(st2.get("groq_model_invalid"))

    def test_groq_words_rejects_invalid_model(self):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "audio.mp3")
            with open(p, "wb") as f:
                f.write(b"\x00" * 100)

            def opener(*args):
                raise AssertionError("opener should not be called")

            result, err = wc._groq_words(
                p,
                {"GROQ_API_KEY": "testkey123",
                 "WHISPER_MODEL": " bad model!"},
                opener=opener)
            self.assertIsNone(result)
            self.assertIn("WHISPER_MODEL", err)

    def test_groq_words_uses_stripped_model(self):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "audio.mp3")
            with open(p, "wb") as f:
                f.write(b"\x00" * 100)
            captured = {}

            def opener(url, body, headers):
                captured["body"] = body
                return {"text": "hello",
                        "words": [{"word": "hello", "start": 0.0,
                                   "end": 0.5}]}

            result, err = wc._groq_words(
                p,
                {"GROQ_API_KEY": "testkey123",
                 "WHISPER_MODEL": " whisper-large "},
                opener=opener)
            self.assertIsNone(err)
            self.assertEqual(result["model"], "whisper-large")
            body_str = captured["body"].decode("utf-8", "ignore")
            self.assertIn('name="model"\r\n\r\nwhisper-large', body_str)
            self.assertNotIn('name="model"\r\n\r\n whisper-large', body_str)


if __name__ == "__main__":
    unittest.main()
```
