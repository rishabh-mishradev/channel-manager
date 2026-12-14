"""Storage routing — HYBRID PAKKA (Rishabh ki haan, 13 Dec shaam).
Supabase=text/logs, Telegram bot=<50MB reel/song, Drive/MEGA=assets
aur badi/long file, YouTube=sirf asal upload/preview. Papa ka B2 alag.
2 saal wala niyam rahega: purana data saaf, master Telegram/Drive par.

Sahi limit (audit ne 2GB/file bot se kaha tha — woh galat hai):
- Telegram cloud Bot API: upload 50MB, download 20MB.
- 2GB sirf local Bot API server ya khud app se bhejne par.
- Papa ka B2 sirf Papa ka — yahan kabhi nahi.

14 Dec sudhaar (backend e) — pehle archive asal mein chal hi nahi sakta
tha: ye file TG_BOT_TOKEN/TG_ARCHIVE_CHAT_ID maangti thi jabki workflow
TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID deta tha, aur ARCHIVE_ENABLED
workflow mein tha hi nahi. Ab dono naam chalte hain (archive channel
alag ho toh TG_ARCHIVE_CHAT_ID / TELEGRAM_ARCHIVE_CHAT_ID pehle),
50MB+ video ki halki send-copy khud banti hai (master Drive par,
caption mein saaf likha), error mein token redact, aur generation_jobs
done file par archive_file bulata hai (ARCHIVE_ENABLED taale ke peeche).
"""
import json, os, subprocess, tempfile, urllib.request, uuid

ROUTES = {
    "text": "Supabase (scripts/prompts/analytics/schedule — 500MB DB free)",
    "video_final": "Private Telegram channel (document mode, zero compression; "
                   "bot se 50MB tak, bada ho toh halki send-copy yahan, "
                   "master Drive/MEGA par)",
    "assets": "Google Drive 15GB (thumbnail/logo/LUT/stem); MEGA backup par "
              "transfer/inactivity limit dhyaan se",
    "code": "GitHub private repo (Rishabh ke naam, hamesha private)",
    "preview": "Private YouTube godam — sirf preview/analysis copy, master nahi",
    "raw": "Laptop par NAHI (Rishabh ka niyam) — raw bada footage alag faisla lagega",
}
BOT_LIMIT = 50 * 1024 * 1024


def route_for(filename, size_bytes=None):
    ext = os.path.splitext(filename)[1].lower()
    if ext in (".md", ".json", ".txt", ".sql", ".csv"):
        return "text", ROUTES["text"]
    if ext in (".mp4", ".mov", ".mp3", ".wav"):
        if size_bytes is not None and size_bytes >= BOT_LIMIT:
            return "assets", ("50MB+ file — master Drive/MEGA; Telegram par "
                              "sirf halki send-copy jayegi (bot limit 50MB)")
        return "video_final", ROUTES["video_final"]
    return "assets", ROUTES["assets"]


def _creds(env):
    """(token, chat_id, chat_source) — purane+workflow dono naam."""
    env = env if env is not None else os.environ
    token = env.get("TG_BOT_TOKEN") or env.get("TELEGRAM_BOT_TOKEN")
    for name in ("TG_ARCHIVE_CHAT_ID", "TELEGRAM_ARCHIVE_CHAT_ID",
                 "TELEGRAM_CHAT_ID"):
        if env.get(name):
            return token, env[name], name
    return token, None, None


def archive_status(env=None):
    env = env if env is not None else os.environ
    token, chat, src = _creds(env)
    return {"enabled": env.get("ARCHIVE_ENABLED", "").strip().lower() == "true",
            "token": bool(token), "chat_id": bool(chat),
            "chat_source": src,
            "note": ("archive taiyaar" if token and chat else
                     "TELEGRAM_BOT_TOKEN + TG_ARCHIVE_CHAT_ID (private "
                     "archive channel) GitHub Secret chahiye")}


def _send_copy(path):
    """50MB+ video ki 720p halki copy (Telegram ke liye). Master
    chhuta nahi. (tmp_path) ya None."""
    fd, tmp = tempfile.mkstemp(suffix=".mp4", prefix="tg-copy-")
    os.close(fd)
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", path,
             "-vf", "scale=-2:min(1280\\,ih)", "-c:v", "libx264",
             "-crf", "28", "-preset", "veryfast", "-c:a", "aac",
             "-b:a", "96k", "-movflags", "+faststart", tmp],
            check=True, capture_output=True, timeout=1800)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        return None
    if os.path.getsize(tmp) == 0 or os.path.getsize(tmp) > BOT_LIMIT:
        os.unlink(tmp)
        return None
    return tmp


def telegram_archive(path, caption="", env=None, opener=None):
    """Final MP4/MP3 private channel mein document mode (compression nahi;
    50MB+ par halki send-copy, caption mein saaf). Token/chat env se —
    TG_* ya TELEGRAM_* dono naam. opener(url, body, headers)->dict test
    ke liye. Fail par RuntimeError, token kabhi error mein nahi."""
    token, chat, _src = _creds(env)
    if not token or not chat:
        raise RuntimeError(
            "Telegram archive creds nahi — TELEGRAM_BOT_TOKEN + "
            "TG_ARCHIVE_CHAT_ID (ya TELEGRAM_CHAT_ID) GitHub Secret jaancho")
    send_path, is_copy = path, False
    if os.path.getsize(path) > BOT_LIMIT:
        send_path = _send_copy(path)
        if not send_path:
            raise RuntimeError(
                f"{os.path.getsize(path)//1048576}MB > 50MB bot limit aur "
                "halki send-copy bhi nahi bani — master Drive/MEGA par "
                "haath se daalo")
        is_copy = True
        caption = (caption + " [halki send-copy; master Drive/MEGA par]"
                   ).strip()
    try:
        boundary = uuid.uuid4().hex
        with open(send_path, "rb") as f:
            data = f.read()
        body = b""
        for name, val in (("chat_id", chat), ("caption", caption[:1024])):
            body += (f"--{boundary}\r\nContent-Disposition: form-data; "
                     f"name=\"{name}\"\r\n\r\n{val}\r\n").encode()
        fname = os.path.basename(path).replace('"', "")
        body += (f"--{boundary}\r\nContent-Disposition: form-data; "
                 f'name="document"; filename="{fname}"\r\n'
                 "Content-Type: application/octet-stream\r\n\r\n"
                 ).encode() + data
        body += f"\r\n--{boundary}--\r\n".encode()
        url = f"https://api.telegram.org/bot{token}/sendDocument"
        headers = {"Content-Type": f"multipart/form-data; boundary={boundary}"}
        if opener is not None:
            result = opener(url, body, headers)
        else:
            req = urllib.request.Request(url, data=body, headers=headers)
            with urllib.request.urlopen(req, timeout=300) as r:
                result = json.loads(r.read())
    except Exception as e:
        raise RuntimeError(
            "telegram archive fail: "
            + str(e).replace(token, "<token>")[:240]) from None
    finally:
        if is_copy:
            try:
                os.unlink(send_path)
            except OSError:
                pass
    if isinstance(result, dict):
        result = dict(result)
        result["send_copy"] = is_copy
    return result


def archive_file(path, caption="", manifest_path=None, env=None,
                 opener=None):
    """Hybrid storage asal kadam: route tay + Telegram archive (taala
    khula ho toh) + manifest entry. Drive/MEGA par bot-API nahi hai
    isliye wahan haath se daalna saaf likha jayega, jhootha 'uploaded'
    nahi. Papa B2 kabhi nahi. ARCHIVE_ENABLED=true ke bina sirf
    manifest/route, network bilkul nahi."""
    env = env if env is not None else os.environ
    size = os.path.getsize(path)
    kind, route = route_for(path, size)
    entry = {"file": os.path.basename(path), "bytes": size, "kind": kind,
             "route": route, "status": "route-only (ARCHIVE_ENABLED band)"}
    if env.get("ARCHIVE_ENABLED", "").strip().lower() == "true":
        ext = os.path.splitext(path)[1].lower()
        if kind == "video_final" or (kind == "assets"
                                     and ext in (".mp4", ".mov")):
            try:
                res = telegram_archive(path, caption, env=env,
                                       opener=opener)
                entry["status"] = ("telegram send-copy ho gayi (master "
                                   "Drive/MEGA par)" if res.get("send_copy")
                                   else "telegram-archive ho gaya")
                entry["telegram_message_id"] = (
                    res.get("result") or {}).get("message_id")
            except Exception as e:
                entry["status"] = f"telegram fail: {e}"[:300]
        elif kind == "text":
            entry["status"] = "Supabase sync app se hota hai (text/logs)"
        else:
            entry["status"] = "Drive/MEGA par haath se daalo (bot API nahi) — master yahi hai"
    if manifest_path:
        try:
            with open(manifest_path, encoding="utf-8") as f:
                old = json.load(f)
            if not isinstance(old, list):
                old = []
        except Exception:
            old = []
        old.append(entry)
        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump(old, f, ensure_ascii=False, indent=2)
    return entry


if __name__ == "__main__":
    import sys
    for p in sys.argv[1:]:
        print(p, "->", route_for(p)[1])
    print(json.dumps(archive_status(), ensure_ascii=False, indent=2))
