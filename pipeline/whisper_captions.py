"""Whisper shabd-timing — asal wiring (14 Dec 2026, backend d).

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
import json, os, subprocess, tempfile, urllib.error, urllib.request, uuid

GROQ_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
GROQ_MODEL = "whisper-large-v3-turbo"
MAX_BYTES = 24 * 1024 * 1024          # Groq seema 25MB, buffer ke saath


def _clean_words(raw):
    """[{word,start,end}] saaf: khaali hatao, samay badhta kram, overlap kato.
    Ek samay par ek shabd — lyrics do baar kabhi nahi (Rishabh ka niyam)."""
    words = []
    for w in raw or []:
        text = str(w.get("word") or "").strip()
        try:
            start, end = float(w["start"]), float(w["end"])
        except (KeyError, TypeError, ValueError):
            continue
        if not text or end <= start:
            continue
        if words and start < words[-1]["end"]:
            start = words[-1]["end"]
            if end <= start:
                end = start + 0.08
        words.append({"word": text, "start": round(start, 3),
                      "end": round(end, 3)})
    return words


def _halki_copy(path):
    """25MB+ file ki 16kHz mono mp3 copy (Whisper ke liye kaafi).
    (path, temp_hai) — ffmpeg na ho/fail ho toh (None, False)."""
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
    if os.path.getsize(tmp) == 0 or os.path.getsize(tmp) > MAX_BYTES:
        os.unlink(tmp)
        return None, False
    return tmp, True


def _groq_words(path, env, opener=None):
    key = env.get("GROQ_API_KEY")
    if not key:
        return None, "GROQ_API_KEY env mein nahi"
    send_path, is_temp = path, False
    if os.path.getsize(path) > MAX_BYTES:
        send_path, is_temp = _halki_copy(path)
        if not send_path:
            return None, ("file 25MB se badi hai aur ffmpeg halki copy "
                          "nahi bani — chhota audio do")
    try:
        boundary = uuid.uuid4().hex
        fields = [("model", env.get("WHISPER_MODEL") or GROQ_MODEL),
                  ("response_format", "verbose_json"),
                  ("timestamp_granularities[]", "word")]
        lang = (env.get("WHISPER_LANGUAGE") or "").strip()
        if lang:
            fields.append(("language", lang))
        body = b""
        for name, val in fields:
            body += (f"--{boundary}\r\nContent-Disposition: form-data; "
                     f'name="{name}"\r\n\r\n{val}\r\n').encode()
        with open(send_path, "rb") as f:
            data = f.read()
        fname = os.path.basename(send_path).replace('"', "")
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
                d = json.loads(r.read())
    except urllib.error.HTTPError as e:
        return None, f"Groq Whisper HTTP {e.code} (quota/key jaancho)"
    except Exception as e:  # key header mein hai, exception mein nahi aati
        return None, f"Groq Whisper fail: {type(e).__name__}"
    finally:
        if is_temp:
            try:
                os.unlink(send_path)
            except OSError:
                pass
    words = _clean_words(d.get("words"))
    if not words:
        return None, "Whisper ne shabd-timing nahi di (awaaz saaf hai?)"
    return {"words": words, "text": d.get("text", ""),
            "route": "groq-whisper", "model": fields[0][1]}, None


def _local_words(path, env):
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return None, ("faster-whisper installed nahi hai "
                      "(pip install faster-whisper; model pehli baar "
                      "download hoga)")
    model_name = env.get("WHISPER_LOCAL_MODEL") or "base"
    try:
        model = WhisperModel(model_name, device="cpu", compute_type="int8")
        segments, _info = model.transcribe(
            path, word_timestamps=True,
            language=(env.get("WHISPER_LANGUAGE") or None))
        raw = [{"word": w.word, "start": w.start, "end": w.end}
               for seg in segments for w in (seg.words or [])]
    except Exception as e:
        return None, f"local Whisper fail: {type(e).__name__}: {e}"[:240]
    words = _clean_words(raw)
    if not words:
        return None, "local Whisper ne shabd nahi diye"
    return {"words": words, "text": " ".join(w["word"] for w in words),
            "route": "faster-whisper-local", "model": model_name}, None


def transcribe_words(audio_path, env=None, opener=None):
    """Awaaz -> {words, text, route, model} ya {error: wajah}.
    Kram: WHISPER_LOCAL=1 ho toh local pehle, warna Groq pehle,
    Groq fail ho toh local (installed ho tab) — wajah dono ki milegi."""
    env = env if env is not None else os.environ
    if not audio_path or not os.path.isfile(audio_path):
        return {"error": f"audio file nahi mili: {audio_path}"}
    if os.path.getsize(audio_path) == 0:
        return {"error": f"audio file khaali hai: {audio_path}"}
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
    if not video_path or not os.path.isfile(video_path):
        return {"error": f"video file nahi mili: {video_path}"}
    route = "diye-hue-words"
    if not words:
        tr = transcribe_words(audio_path or video_path, env=env,
                              opener=opener)
        if tr.get("error"):
            return tr
        words, route = tr["words"], tr["route"]
    words = _clean_words(words)
    if not words:
        return {"error": "caption ke liye shabd hi nahi mile"}
    info = probe(video_path)
    with tempfile.TemporaryDirectory(prefix="caption-") as td:
        ass = os.path.join(td, "words.ass")
        word_captions_ass(words, ass)
        # subtitles filter path escape: : aur \ aur ' khaas hain
        ass_esc = ass.replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
        cmd = ["ffmpeg", "-y", "-v", "error", "-i", video_path,
               "-vf", f"subtitles='{ass_esc}'",
               "-c:v", "libx264", "-crf", "18", "-preset", "medium",
               "-pix_fmt", "yuv420p"]
        if info.get("has_audio"):
            cmd += ["-af", loudnorm_filter(), "-c:a", "aac", "-b:a", "160k",
                    "-ar", "48000"]
        else:
            cmd += ["-an"]
        cmd += ["-movflags", "+faststart", out_mp4]
        try:
            subprocess.run(cmd, check=True, capture_output=True, text=True,
                           timeout=1200)
        except Exception as e:
            detail = getattr(e, "stderr", "") or str(e)
            return {"error": f"caption burn fail: {detail[-240:]}"}
    if not os.path.isfile(out_mp4) or os.path.getsize(out_mp4) == 0:
        return {"error": "caption wali file bani hi nahi"}
    return {"file": out_mp4, "words": len(words), "route": route,
            "bytes": os.path.getsize(out_mp4)}


def status(env=None):
    """Kaunsa Whisper raasta taiyaar hai (value kabhi nahi)."""
    env = env if env is not None else os.environ
    try:
        import faster_whisper  # noqa: F401
        local = True
    except ImportError:
        local = False
    return {"groq_key": bool(env.get("GROQ_API_KEY")),
            "groq_model": env.get("WHISPER_MODEL") or GROQ_MODEL,
            "local_faster_whisper": local,
            "note": ("Groq pehla raasta (nightly key maujood); local sirf "
                     "installed ho tab" if not local else
                     "dono raaste taiyaar")}
