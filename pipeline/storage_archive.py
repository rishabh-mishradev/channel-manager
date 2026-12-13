"""Storage routing — HYBRID PAKKA (Rishabh ki haan, 13 Dec shaam).
Supabase=text/logs, Telegram bot=<50MB reel/song, Drive/MEGA=assets
aur badi/long file, YouTube=sirf asal upload/preview. Papa ka B2 alag.
2 saal wala niyam rahega: purana data saaf, master Telegram/Drive par.

Sahi limit (audit ne 2GB/file bot se kaha tha — woh galat hai):
- Telegram cloud Bot API: upload 50MB, download 20MB.
- 2GB sirf local Bot API server ya khud app se bhejne par.
- Papa ka B2 sirf Papa ka — yahan kabhi nahi.
"""
import json, os, urllib.request, uuid

ROUTES = {
    "text": "Supabase (scripts/prompts/analytics/schedule — 500MB DB free)",
    "video_final": "Private Telegram channel (document mode, zero compression; "
                   "bot se 50MB tak, bada ho toh local Bot API server/app se 2GB)",
    "assets": "Google Drive 15GB (thumbnail/logo/LUT/stem); MEGA backup par "
              "transfer/inactivity limit dhyaan se",
    "code": "GitHub private repo (Rishabh ke naam, hamesha private)",
    "preview": "Private YouTube godam — sirf preview/analysis copy, master nahi",
    "raw": "Laptop par NAHI (Rishabh ka niyam) — raw bada footage alag faisla lagega",
}

def route_for(filename, size_bytes=None):
    ext = os.path.splitext(filename)[1].lower()
    if ext in (".md", ".json", ".txt", ".sql", ".csv"):
        return "text", ROUTES["text"]
    if ext in (".mp4", ".mov", ".mp3", ".wav"):
        if size_bytes is not None and size_bytes >= 50 * 1024 * 1024:
            return "assets", "50MB+ file — Drive/MEGA (Telegram bot limit 50MB, YouTube sirf upload/preview)"
        return "video_final", ROUTES["video_final"]
    return "assets", ROUTES["assets"]

def telegram_archive(path, caption=""):
    """Final MP4/MP3 private channel mein document mode (compression nahi).
    Token/chat env se: TG_BOT_TOKEN, TG_ARCHIVE_CHAT_ID."""
    token, chat = os.environ.get("TG_BOT_TOKEN"), os.environ.get("TG_ARCHIVE_CHAT_ID")
    if not token or not chat:
        raise RuntimeError("TG_BOT_TOKEN/TG_ARCHIVE_CHAT_ID env mein nahi hai")
    size = os.path.getsize(path)
    if size > 50 * 1024 * 1024:
        raise RuntimeError(f"{size//1048576}MB > 50MB bot limit — local Bot API "
                           "server ya app se bhejo, ya halki send-copy banao")
    boundary = uuid.uuid4().hex
    with open(path, "rb") as f:
        data = f.read()
    body = b""
    for name, val in (("chat_id", chat), ("caption", caption[:1024])):
        body += (f"--{boundary}\r\nContent-Disposition: form-data; "
                 f"name=\"{name}\"\r\n\r\n{val}\r\n").encode()
    body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"document\"; "
             f"filename=\"{os.path.basename(path)}\"\r\n"
             "Content-Type: application/octet-stream\r\n\r\n").encode() + data
    body += f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendDocument", data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read())

if __name__ == "__main__":
    import sys
    for p in sys.argv[1:]:
        print(p, "->", route_for(p)[1])
