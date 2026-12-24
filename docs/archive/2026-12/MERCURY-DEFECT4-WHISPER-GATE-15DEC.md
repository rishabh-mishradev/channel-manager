# Mercury Defect-4 — whisper_captions.py full gate (15 Dec 2026)

Duplicate check: caption loud-block pehle hi apply ho chuka tha (batch 2, test_defect4_apply_batch2 17/17). Ye draft uske upar bacha hissa hai — transcription + caption hardening. Asal pipeline mein apply NAHI kiya (apply worker alag chal raha hai).

## Mercury kaam (kul 36,862 token, 3 round: 13,313 + 12,528 + 11,021)
- _clean_words: non-list/non-dict/non-str word, bool/NaN/inf/negative/huge time reject; control/NUL/newline strip; sort-then-overlap-cut; cap 20,000 words / 500 chars / 4 ghante.
- Groq: whitespace/CRLF/control wali key invalid (opener call nahi, key echo nahi); WHISPER_MODEL/LANGUAGE CRLF injection band (strict pattern, fallback default/omit); multipart filename sanitized; response non-dict/text non-str safe; real urlopen response cap 8MB; opener exception mein key scrub.
- Local: WHISPER_LOCAL_MODEL path-traversal pattern reject; exception mein path/env leak nahi (type name hi).
- transcribe_words: non-str/dir/zero path error; env None=os.environ, non-Mapping fail-closed; opener par local skip barkarar.
- caption_video: out .mp4 lazmi, parent exist, out==input/audio reject, out symlink reject, words wrong-type error; temp render + verify + os.replace, fail par purani out file barkarar, temp litter nahi; loud-block (-40 dB), audio mux -map 0:v/1:a + loudnorm + -shortest, route naam, result["audio"] label — sab barkarar.
- status: bad env par crash nahi, key value kabhi nahi, model sanitized.

## Jaanch (sach)
- Pehla draft Muse probe 25/27 — 2 chook: sort overlap-cut ke BAAD tha (unsorted words galat shift), CRLF wali key sanitize hokar accept ho rahi thi. Corrected round ke baad 27/27.
- Corrected draft repo test mein FAIL: caption_video env=None (default) par "env mapping nahi hai" — test_word_caption_burn toota. Teesra round: env None=os.environ + collections.abc.Mapping har jagah.
- Final: Muse probe 27/27 PASS; repo tests draft copy par — test_backend_def Whisper (3) + test_word_caption_burn OK (4 tests), test_defect4_apply_batch2 17/17 PASS. Asal Groq network run nahi hua (stub opener hi), faster-whisper installed nahi isliye local route asal run nahi.

## Apply-ready
Haan, poori file replacement. Interface/constants/route/return-shape purane code se mile. Apply par upar wale repo tests dobara chalana.

## Draft file (pipeline/whisper_captions.py replacement)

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
"""
import json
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
_MAX_RESP_BYTES = 8 * 1024 * 1024  # 8MB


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


def _clean_words(raw):
    """[{word,start,end}] saaf: invalid hatao, samay badhta kram, overlap kato.
    Ek samay par ek shabd — lyrics do baar kabhi nahi (Rishabh ka niyam).
    Hardened: non-list, non-dict, non-str word, non-finite times,
    negative, huge, control chars, caps on count/length."""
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
        # strip control chars, NUL, newlines
        wrd = re.sub(r"[\x00-\x1f\x7f]", "", wrd)
        if not wrd:
            continue
        if len(wrd) > _MAX_WORD_LEN:
            continue

        # times: must be finite numbers >=0 and end>start
        try:
            start = float(w["start"])
            end = float(w["end"])
        except (KeyError, TypeError, ValueError):
            continue
        if isinstance(start, bool) or isinstance(end, bool):
            continue
        if start != start or end != end or end in (float("inf"), float("-inf")) or start in (float("inf"), float("-inf")):
            continue
        if start < 0 or end <= start:
            continue
        if end > _MAX_SECONDS:
            continue  # reject beyond sane cap

        valid.append({"word": wrd, "start": round(start, 3),
                      "end": round(end, 3)})
        if len(valid) >= _MAX_WORDS:
            break
    # Sort first by (start, end) — fixes unsorted input
    valid.sort(key=lambda x: (x["start"], x["end"]))
    # Now apply overlap-cutting in sorted order
    words = []
    for item in valid:
        start = item["start"]
        end = item["end"]
        if words and start < words[-1]["end"]:
            start = words[-1]["end"]
            if end <= start:
                end = start + 0.08
        words.append({"word": item["word"], "start": start, "end": end})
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


def _groq_words(path, env, opener=None):
    key, key_err = _resolve_groq_key(env)
    if key is None:
        return None, key_err
    # key is never echoed in errors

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
        # validate model
        model = env.get("WHISPER_MODEL") if isinstance(env, Mapping) else None
        if isinstance(model, str) and _SAFE_HEADER.match(model):
            model_val = model.strip()
        else:
            model_val = GROQ_MODEL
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
    text = d.get("text")
    if not isinstance(text, str):
        text = ""
    if "words" not in d or not isinstance(d["words"], list):
        return None, "Whisper ne shabd-timing nahi di (awaaz saaf hai?)"
    words = _clean_words(d["words"])
    if not words:
        return None, "Whisper ne shabd-timing nahi di (awaaz saaf hai?)"
    return {"words": words, "text": text,
            "route": "groq-whisper", "model": fields[0][1]}, None


def _local_words(path, env):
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
    return {"words": words, "text": " ".join(w["word"] for w in words),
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

    if not audio_path:
        try:
            info = probe(video_path)
        except Exception as e:
            return {"error": f"probe fail: {e}"}
        if not isinstance(info, dict) or not info.get("has_audio"):
            return {"error": "video me audio track nahi hai"}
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
              "bytes": os.path.getsize(out_mp4)}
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
    # validate model name with same rule as groq (invalid -> default)
    model = env.get("WHISPER_MODEL") if isinstance(env, Mapping) else None
    if isinstance(model, str) and _SAFE_HEADER.match(model):
        groq_model = model.strip()
    else:
        groq_model = GROQ_MODEL
    groq_key, _ = _resolve_groq_key(env)
    return {"groq_key": groq_key is not None,
            "groq_model": groq_model,
            "local_faster_whisper": local,
            "note": ("Groq pehla raasta (nightly key maujood); local sirf "
                     "installed ho tab" if not local else
                     "dono raaste taiyaar")}
```

Agla gap: legacy make_* scripts review (docs/MERCURY-LEGACY-MAKE-SCRIPTS-REVIEW-15DEC.md) ke fixes, ya Phase 3 lane.
Kuch post/deploy/push nahi hua, posting taale band.
