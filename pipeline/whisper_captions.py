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

Transcript cache (17 Dec): ek hi gaane par dobara transcription nahi.
Audio ke sha256 + model/language/prompt/local-route ke hash se cache
file banti hai — default audio ke paas `.whisper-cache/` mein,
WHISPER_CACHE_DIR se artifact wali jagah bhi de sakte ho.
WHISPER_CACHE=0 se band. Hit/miss/corrupt/store-fail ki wajah
stderr log + result ke cache/cache_wajah mein milti hai. Cache
kharab ho ya likhna fail ho toh asal transcription fallback barkarar
hai; error kabhi cache nahi hota (agli baar phir koshish hogi).
Local Whisper transcript cache mein KABHI nahi jayega (28 Dec
guarantee chunk A): cache key route nahi jaanti, isliye Groq quota
par gira local base transcript cache ho jaye toh quota khulne ke
baad bhi wahi zeher transcript har run gate ko atkayega. Local
result store band hai aur purana cached local route bhi hit nahi
mana jayega — Groq dobara chalega.
"""
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import uuid
from collections.abc import Mapping

GROQ_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
GROQ_MODEL = "whisper-large-v3-turbo"
WHISPER_DAY_CAP = 100
_WHISPER_DAY_CALLS = []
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
# (ZWNJ U+200C / ZWJ U+200D rakhe: Devanagari shaping inhi se banti hai)
_UNSAFE_CHARS = re.compile(
    r"[\x00-\x1f\x7f"
    r"\u200b\u200e\u200f"
    r"\u202a-\u202e"
    r"\u2060-\u206f"
    r"\ufeff\u061c]"
)
_ASS_OVERRIDE = re.compile(r"\{[^}]*\}")


try:  # C30: ek canonical _scrub (secret_scrub)
    from secret_scrub import partial as _scrub_partial, scrub as _scrub_canon
except ImportError:
    from pipeline.secret_scrub import partial as _scrub_partial, scrub as _scrub_canon
_scrub = _scrub_partial(_scrub_canon, profile='whisper')


def _env_get(env, key):
    """Mapping .get exception de toh None (status/transcribe crash na ho)."""
    if not isinstance(env, Mapping):
        return None
    try:
        return env.get(key)
    except Exception:
        return None


def _safe_env_value(env, key):
    """Return str value if it is a non-empty string; else None."""
    val = _env_get(env, key)
    if isinstance(val, str) and val.strip():
        return val.strip()
    return None


def _whisper_prompt(env):
    """WHISPER_PROMPT (umeed wale lyrics) — seemit, saaf karke.
    Prompt sirf dusri koshish mein jata hai (generation_jobs
    two-pass): pehle bina prompt asal saboot, phir prompt se
    spelling sudhaar. Instrumental par prompt akela saboot
    kabhi nahi banta."""
    val = _safe_env_value(env, "WHISPER_PROMPT")
    if not val:
        return None
    val = " ".join(val.split())[:800]
    return val or None


def _groq_error_detail(err, key):
    """HTTPError ki asal wajah (error.message/type/code) saaf karke do.
    Pehle sirf code number rehta tha, body phenk diya jata tha — 403 par
    pata hi nahi chalta tha permission hai, model hai ya account rok.
    Key kabhi nahi dikhegi, lambai seemit rahegi."""
    try:
        raw = err.read(4096)
    except Exception:
        raw = b""
    detail = ""
    if raw:
        try:
            body = json.loads(raw.decode("utf-8", "replace"))
            e = body.get("error") if isinstance(body, dict) else None
            if isinstance(e, dict):
                parts = [str(e.get(k) or "") for k in ("type", "code", "message")]
                detail = ": ".join(p for p in parts if p and p != "None")
            elif isinstance(e, str):
                detail = e
        except Exception:
            detail = raw.decode("utf-8", "replace")
    detail = _UNSAFE_CHARS.sub(" ", detail)
    detail = re.sub(r"\s+", " ", detail).strip()
    detail = _scrub(detail, key)
    return detail[:300]


def _resolve_groq_key(env):
    """Validate GROQ_API_KEY. Returns (key_or_None, error_str)."""
    val = _env_get(env, "GROQ_API_KEY")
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
    val = _env_get(env, "WHISPER_MODEL")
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
        # Guarantee2-A: ASR copy padding se pehla shabd pal-bhar
        # negative (-0.2s) aa sakta hai — 0 par clamp karo, shabd
        # phenko mat. Bada negative ab bhi reject hai.
        if -0.5 <= start < 0 and end > 0:
            start = 0.0
        if start < 0 or end < start:
            continue
        if end > _MAX_SECONDS:
            continue  # reject beyond sane cap
        # Guarantee2-A: exact zero-duration shabd (Whisper aam
        # roop) ko chhota antar do; sub-ms rounding dust
        # (0.0004->0.00049) ab bhi reject hai kyunki asal
        # duration 5ms se bhi kam hai.
        if end == start:
            if start < 0.05:
                continue
            end = start + 0.08
        # Round before validating duration (fixes zero-duration after rounding)
        _raw_dur = end - start
        start = round(start, 3)
        end = round(end, 3)
        if end <= start:
            if _raw_dur < 0.005:
                continue
            end = round(start + 0.08, 3)
        # Guarantee2-A: lamba kheencha shabd (sustained note /
        # segment timestamp galti, 15-60s) phenkne se poori line
        # missing ginati thi — end 15s par clamp karo, shabd
        # saboot bacha rahe. Absurd (>60s) ab bhi reject hai.
        if end - start > 60.0:
            continue
        if end - start > _MAX_WORD_DURATION:
            end = round(start + _MAX_WORD_DURATION, 3)

        # Guarantee2-A: ek entry mein kai shabd ("dil se") —
        # samay akshar-lambai ke hisaab se baant kar alag entry
        # banao, warna gate use ek token maan kar dono shabd
        # missing ginata tha.
        _parts = wrd.split()
        if len(_parts) > 1:
            _total_chars = sum(len(p) for p in _parts) or 1
            _cur = start
            for _pi, _part in enumerate(_parts):
                if _pi == len(_parts) - 1:
                    _pend = end
                else:
                    _pend = round(
                        _cur + (end - start) * len(_part)
                        / _total_chars, 3)
                    if _pend <= _cur:
                        _pend = round(_cur + 0.01, 3)
                valid.append({"word": _part, "start": round(_cur, 3),
                              "end": _pend})
                _cur = _pend
                if len(valid) >= _MAX_WORDS:
                    break
        else:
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


def _budget_remaining_s(env):
    """transcribe_words ke kul budget mein bacha samay (ya None).

    Output-pipe jaanch 28 Dec: budget sirf route ke beech jaancha
    jata tha — Groq route ke andar halki copy 600s x 3 bitrate aur
    HTTP 180s budget se bandhe hi nahi the, deadline paar step-kill
    jeeta gaana gum kar sakta tha. Deadline env mein monotonic
    roop mein aata hai; recursive retry (model/original) wahi
    deadline share karega."""
    import time as _t
    raw = _env_get(env, "_WHISPER_DEADLINE_MONO")
    try:
        deadline = float(raw)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(deadline) or deadline <= 0:
        return None
    return deadline - _t.monotonic()


def _halki_copy(path, env=None):
    """ASR copy: 16kHz mono + highpass + loudnorm (timing barkarar,
    trim nahi — alignment timestamps na bigdein). ACE full-mix mein
    bass/music awaaz dabata tha, transcript shuruaat garbled aati
    thi (17 Dec). Returns (path, is_temp) or (None, False)."""
    # C10: bitrate seedhi — 64k par cap paar ho toh 32k/16k mono
    # speech copy; Groq bada model hi chalega, tiny par girna
    # sirf tab jab compressed copy bhi cap mein na aaye.
    for _br in ("64k", "32k", "16k"):
        _rem = _budget_remaining_s(env)
        if _rem is not None and _rem < 5:
            return None, False
        _timeout = 600 if _rem is None else max(5.0, min(600.0, _rem))
        fd, tmp = tempfile.mkstemp(suffix=".mp3", prefix="whisper-")
        os.close(fd)
        try:
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-i", path, "-vn",
                 "-af", "highpass=f=80,loudnorm=I=-16:TP=-1.5:LRA=11",
                 "-ac", "1", "-ar", "16000", "-b:a", _br, tmp],
                check=True, capture_output=True, timeout=_timeout)
            size = os.path.getsize(tmp)
        except Exception:
            size = 0
        if 0 < size <= MAX_BYTES:
            return tmp, True
        try:
            os.unlink(tmp)
        except OSError:
            pass  # C49:CLEANUP
    return None, False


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
    # 18 Dec: din cap 100 asal ginati se (cache hit yahan aata hi nahi)
    import time as _time
    _now = _time.time()
    _day = [t for t in _WHISPER_DAY_CALLS if _now - t < 86400]
    if len(_day) >= WHISPER_DAY_CAP:
        return None, f"Whisper din cap {WHISPER_DAY_CAP} khatm — local fallback chalega"
    # B16: Groq key text+whisper ek ginati (provider_quota shared).
    # Ginati asal call se pehle par key pakki hone ke BAAD —
    # key-na-ho par kharch jhootha nahi ginega.
    try:
        import provider_quota as _pq16
        if not _pq16.shared_call_allow("groq", WHISPER_DAY_CAP):
            return None, "Groq kul din cap khatm (text+whisper) — local fallback chalega"
    except ImportError:
        _pq16 = None
    key, key_err = _resolve_groq_key(env)
    if key is None:
        return None, key_err
    # Guarantee3: ginati asal HTTP call se theek pehle jalegi
    # (neeche) — key/model/copy fail par pehle hi din-cap
    # jal jata tha aur asal wajah "cap khatm" ke peeche chhup
    # jati thi, har take par wahi repeat.
    # key is never echoed in errors

    if os.path.islink(path):
        return None, "audio file symlink nahi ho sakti"

    # Model pehle jaancho — galat model par file read/ffmpeg copy bekaar
    # na ho (apply-lane sudhaar; pehle ye check copy ke baad tha).
    model_val, model_err = _resolve_groq_model(env)
    if model_err:
        return None, model_err

    # path may be str; assume function validates
    try:
        size = os.path.getsize(path)
    except OSError:
        return None, "audio file read nahi ho sakti"

    # Hamesha ASR copy bhejo (loudnorm/highpass); copy fail ho aur
    # asal file seema ke andar ho toh asal file hi fallback hai.
    if _safe_env_value(env, "_ASR_ORIGINAL"):
        send_path, is_temp = (path, False) if size <= MAX_BYTES \
            else _halki_copy(path, env)
    else:
        send_path, is_temp = _halki_copy(path, env)
    if not send_path:
        if size > MAX_BYTES:
            return None, ("file 25MB se badi hai aur ffmpeg halki copy "
                          "nahi bani — chhota audio do")
        send_path, is_temp = path, False
    try:
        boundary = uuid.uuid4().hex
        fields = [("model", model_val),
                  ("response_format", "verbose_json"),
                  ("timestamp_granularities[]", "word")]
        lang = _safe_env_value(env, "WHISPER_LANGUAGE")
        if lang and _SAFE_HEADER.match(lang):
            fields.append(("language", lang))
        # note: language omitted if invalid/empty
        _prompt = _whisper_prompt(env)
        if _prompt:
            fields.append(("prompt", _prompt))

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
        _rem_call = _budget_remaining_s(env)
        if _rem_call is not None and _rem_call < 5:
            return None, ("Whisper kul budget paar — Groq call "
                          "deadline ke andar nahi samaati")
        # Asal call yahi hai — ginati ab jalegi, pehle nahi.
        if _pq16 is not None:
            _pq16.shared_call_record("groq")
        _WHISPER_DAY_CALLS.append(_time.time())
        headers = {"Authorization": f"Bearer {key}",
                   "Content-Type": f"multipart/form-data; boundary={boundary}",
                   # Python-urllib default UA Cloudflare par 403 kha sakta
                   # hai (api.groq.com ke peeche Cloudflare hai) — asal
                   # pehchan bhejo, chhupao mat.
                   "User-Agent": "channel-manager/1.0",
                   "Accept": "application/json"}
        if opener is not None:
            d = opener(GROQ_URL, body, headers)
        else:
            req = urllib.request.Request(GROQ_URL, data=body, headers=headers)
            # B31: kul samay seema, 600s latka nahi.
            try:
                _wtimeout = max(10.0, min(600.0, float(
                    _safe_env_value(env, "WHISPER_TIMEOUT_S")
                    or 180)))
            except Exception:
                _wtimeout = 180.0
            _rem_http = _budget_remaining_s(env)
            if _rem_http is not None:
                _wtimeout = max(5.0, min(_wtimeout, _rem_http))
            with urllib.request.urlopen(req, timeout=_wtimeout) as r:
                raw = r.read(_MAX_RESP_BYTES + 1)
                if len(raw) > _MAX_RESP_BYTES:
                    raise ValueError("response too large")
                try:
                    d = json.loads(raw)
                except ValueError:
                    raise ValueError("invalid JSON response")
    except urllib.error.HTTPError as e:
        # Asal wajah body se, key scrub karke — sirf code se jad nahi milti.
        detail = _groq_error_detail(e, key)
        # Turbo model par permission/model rok ho toh ek baar
        # whisper-large-v3 se koshish — dono free tier model hain.
        # Gehri jaanch 17 Dec: 404 = turbo model mara/gayab —
        # large-v3 fallback, seedha local tiny nahi.
        if (e.code in (400, 403, 404) and model_val == GROQ_MODEL
                and not _safe_env_value(env, "_WHISPER_MODEL_RETRIED")):
            env2 = dict(env) if isinstance(env, Mapping) else {}
            env2["WHISPER_MODEL"] = "whisper-large-v3"
            env2["_WHISPER_MODEL_RETRIED"] = "1"
            result, err2 = _groq_words(path, env2, opener=opener)
            if result is not None:
                return result, None
            return None, (f"Groq Whisper HTTP {e.code}: {detail or 'wajah nahi mili'}"
                          f" | whisper-large-v3 bhi fail: {err2}")[:400]
        hint = {401: "key galat/revoke", 403: "permission/model/account rok",
                429: "quota/rate limit"}.get(e.code, "Groq taraf se rok")
        return None, (f"Groq Whisper HTTP {e.code} ({hint}): "
                      f"{detail or 'wajah body mein nahi mili'}")[:400]
    except Exception as e:
        # scrub any possible key leak from exception message
        msg = _scrub(str(e), key)
        return None, f"Groq Whisper fail: {type(e).__name__}: {msg}"[:240]
    finally:
        if is_temp:
            try:
                os.unlink(send_path)
            except OSError:
                pass  # C49:CLEANUP

    if not isinstance(d, dict):
        return None, "Groq Whisper response galat format"
    if "words" not in d or not isinstance(d["words"], list):
        return None, "Whisper ne shabd-timing nahi di (awaaz saaf hai?)"
    words = _clean_words(d["words"])
    if not words:
        # ASR copy se khaali transcript aaya toh asal file par ek
        # baar (Mercury audit) — loudnorm kabhi ulta pad sakta hai.
        if is_temp and not _safe_env_value(env, "_ASR_ORIGINAL"):
            env2 = dict(env) if isinstance(env, Mapping) else {}
            env2["_ASR_ORIGINAL"] = "1"
            result, err2 = _groq_words(path, env2, opener=opener)
            if result is not None:
                return result, None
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
        # B31: local transcribe kul budget ke andar thread mein —
        # dheema model anant nahi atkayega, wajah saaf milegi.
        import threading as _th31
        _box31 = {}
        def _run31():
            try:
                model = WhisperModel(model_name, device="cpu",
                                     compute_type="int8")
                lang = _safe_env_value(env, "WHISPER_LANGUAGE")
                segments, _info = model.transcribe(
                    path, word_timestamps=True, language=lang,
                    initial_prompt=_whisper_prompt(env))
                _box31["raw"] = [
                    {"word": w.word, "start": w.start, "end": w.end}
                    for seg in segments for w in (seg.words or [])]
            except Exception as _e31:
                _box31["err"] = _e31
        try:
            _budget31 = max(5.0, float(
                env.get("WHISPER_TOTAL_BUDGET_S") or 600))
        except Exception:
            _budget31 = 600.0
        _rem_local = _budget_remaining_s(env)
        if _rem_local is not None:
            _budget31 = max(5.0, min(_budget31, _rem_local))
        _th = _th31.Thread(target=_run31, daemon=True)
        _th.start()
        _th.join(_budget31)
        if _th.is_alive():
            return None, (f"local Whisper kul budget "
                          f"{_budget31:.0f}s paar — ruka wajah ke saath")
        if "err" in _box31:
            raise _box31["err"]
        raw = _box31.get("raw") or []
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
            "route": "faster-whisper-local", "model": model_name,
            # B31: tiny/base fallback item mein saaf nishan.
            "local_fallback": True,
            "fallback_model": model_name}, None


# --- Transcript cache (17 Dec) -------------------------------------------
_CACHE_VERSION = 1
_CACHE_MAX_BYTES = 8 * 1024 * 1024


def _cache_log(wajah):
    print(f"[whisper-cache] {wajah}", file=sys.stderr, flush=True)


def _cache_enabled(env):
    val = _env_get(env, "WHISPER_CACHE")
    return not (isinstance(val, str)
                and val.strip().lower() in ("0", "false", "off", "no"))


def _cache_dir(audio_path, env):
    """Cache folder: WHISPER_CACHE_DIR warna audio ke paas .whisper-cache.
    Symlink folder reject (personal file leak ka raasta na bane)."""
    custom = _safe_env_value(env, "WHISPER_CACHE_DIR")
    folder = custom or os.path.join(
        os.path.dirname(os.path.abspath(audio_path)), ".whisper-cache")
    if os.path.islink(folder):
        return None, "cache folder symlink hai"
    return folder, None


def _cache_key(audio_path, env):
    """Audio bytes + transcription-shartein (model/language/prompt/
    local-route) ka hash. Prompt badle toh key badlegi — two-pass
    spelling wala dusra pass purana bina-prompt transcript nahi uthayega."""
    h = hashlib.sha256()
    with open(audio_path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    model_val, _err = _resolve_groq_model(env)
    shartein = {
        "v": _CACHE_VERSION,
        "audio_sha256": h.hexdigest(),
        "model": model_val or str(_env_get(env, "WHISPER_MODEL")),
        "language": _safe_env_value(env, "WHISPER_LANGUAGE") or "",
        "prompt": _whisper_prompt(env) or "",
        "local_first": _env_get(env, "WHISPER_LOCAL") == "1",
        "local_model": _safe_env_value(env, "WHISPER_LOCAL_MODEL") or "",
    }
    key = hashlib.sha256(json.dumps(
        shartein, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    return key


def _cache_load(cache_path, key):
    """(result, wajah) — hit par result, warna None + miss ki wajah.
    Kharab/jhootha cache kabhi istemal nahi: hash, words, text sab
    dobara jaanche jate hain."""
    if os.path.islink(cache_path):
        return None, "cache file symlink hai — istemal nahi"
    if not os.path.isfile(cache_path):
        return None, "cache file nahi mili (pehli baar hai)"
    try:
        if os.path.getsize(cache_path) > _CACHE_MAX_BYTES:
            return None, "cache file seema se badi hai"
        with open(cache_path, encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        return None, f"cache file kharab hai ({type(e).__name__})"
    if not isinstance(data, dict) or data.get("version") != _CACHE_VERSION:
        return None, "cache version galat hai"
    if data.get("key") != key:
        return None, "cache hash audio/sharton se nahi milta"
    words = _clean_words(data.get("words"))
    if not words:
        return None, "cache mein sahi shabd nahi hain"
    text = data.get("text")
    if not isinstance(text, str):
        return None, "cache text galat hai"
    text, text_err = _bound_text(text, words)
    if text_err:
        return None, "cache text aur words ka milan nahi hai"
    route, model = data.get("route"), data.get("model")
    if not (isinstance(route, str) and _SAFE_MODEL.match(route)
            and isinstance(model, str) and _SAFE_MODEL.match(model)):
        return None, "cache route/model galat hai"
    if route == "faster-whisper-local":
        # Purana zeher cache: local transcript hit nahi mana
        # jayega, asal (Groq) transcription dobara chalegi.
        return None, ("cache local Whisper transcript hai — "
                      "istemal nahi, Groq dobara chalega")
    return {"words": words, "text": text, "route": route,
            "model": model}, "hash mil gaya"


def _cache_store(cache_path, key, result):
    """Atomic likho (aadhi file kabhi nahi). (ok, wajah).
    Local Whisper transcript kabhi store nahi (zeher cache)."""
    if isinstance(result, dict) and (
            result.get("route") == "faster-whisper-local"
            or result.get("local_fallback") is True):
        return False, ("local Whisper transcript cache mein nahi "
                       "jayega (zeher cache band)")
    if os.path.islink(cache_path):
        return False, "cache file symlink hai — likha nahi"
    folder = os.path.dirname(cache_path)
    try:
        os.makedirs(folder, exist_ok=True)
        if os.path.islink(folder):
            return False, "cache folder symlink hai — likha nahi"
        payload = {"version": _CACHE_VERSION, "key": key,
                   "words": result["words"], "text": result["text"],
                   "route": result["route"], "model": result["model"]}
        fd, tmp = tempfile.mkstemp(suffix=".tmp", prefix="whisper-",
                                   dir=folder)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False)
            os.replace(tmp, cache_path)
        except Exception:
            try:
                os.unlink(tmp)
            except OSError:
                pass  # C49:CLEANUP
            raise
    except Exception as e:
        return False, f"cache likhna fail ({type(e).__name__})"
    return True, "transcript cache mein bach gaya"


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

    # Transcript cache: hash mile toh dobara transcription nahi.
    cache_path = cache_key = None
    cache_wajah = "WHISPER_CACHE band hai"
    if _cache_enabled(env):
        folder, folder_err = _cache_dir(audio_path, env)
        if folder_err:
            cache_wajah = folder_err
        else:
            try:
                cache_key = _cache_key(audio_path, env)
                cache_path = os.path.join(
                    folder, f"whisper-{cache_key}.json")
                hit, cache_wajah = _cache_load(cache_path, cache_key)
            except Exception as e:
                hit, cache_path = None, None
                cache_wajah = f"cache hash fail ({type(e).__name__})"
            if hit:
                hit["cache"] = "hit"
                hit["cache_wajah"] = cache_wajah
                _cache_log(f"hit — {cache_wajah}, dobara transcription "
                           f"nahi hui ({os.path.basename(cache_path)})")
                return hit
        _cache_log(f"miss — {cache_wajah}, transcription chalegi")

    kram = ([_local_words, _groq_words] if env.get("WHISPER_LOCAL") == "1"
            else [_groq_words, _local_words])
    # B31: kul samay budget — dheema route dusre ko anant nahi rokega.
    import time as _t31
    try:
        _budget31 = max(5.0, float(
            env.get("WHISPER_TOTAL_BUDGET_S") or 600))
    except Exception:
        _budget31 = 600.0
    _deadline31 = _t31.monotonic() + _budget31
    # Deadline route ke andar bhi jayega (halki copy/HTTP/local
    # thread wahi bandhenge) — sirf route ke beech jaanch kaafi
    # nahi thi. Cache key upar asal env se bani hai, is internal
    # key se nahi badlegi.
    _route_env = dict(env)
    _route_env["_WHISPER_DEADLINE_MONO"] = repr(_deadline31)
    wajah = []
    for fn in kram:
        if _t31.monotonic() >= _deadline31:
            wajah.append(
                f"whisper kul budget {_budget31:.0f}s khatm — "
                "baaki route nahi chalaya")
            break
        if fn is _groq_words:
            result, err = fn(audio_path, _route_env, opener=opener)
        else:
            if opener is not None:
                continue        # test stub sirf Groq raaste ke liye hai
            result, err = fn(audio_path, _route_env)
        if result:
            if cache_path:
                ok, store_wajah = _cache_store(
                    cache_path, cache_key, result)
                if ok:
                    result["cache"] = "miss-stored"
                elif result.get("route") == "faster-whisper-local" \
                        or result.get("local_fallback") is True:
                    result["cache"] = "miss-local-no-store"
                else:
                    result["cache"] = "miss-store-fail"
                result["cache_wajah"] = f"{cache_wajah}; {store_wajah}"
                _cache_log(f"{result['cache']} — {store_wajah} "
                           f"({os.path.basename(cache_path)})")
            else:
                # band hai toh "off", hash/folder fail hai toh alag naam —
                # wajah jhoothi na lage (Mercury audit 17 Dec)
                result["cache"] = ("off" if not _cache_enabled(env)
                                   else "miss-no-store")
                result["cache_wajah"] = cache_wajah
            return result
        wajah.append(err)
    _cache_log("error cache nahi hua — agli baar phir koshish hogi")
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
        pass  # C49:SAMEFILE-GUARD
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
            pass  # C49:SAMEFILE-GUARD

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
            pass  # C49:CLEANUP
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
