"""Key health jaanch (18 Dec 2026, Rishabh: saari key chal rahi hai
ek baar dekh lena, jaise Madhav mein hai waise).

Madhav tareeka: har route primary -> backup -> limit par agla, aur
key ki haalat pehle se saaf dikhe. Ye module har zaroori key ki
maujoodgi + pakka format (jahan prefix pakka hai) jaanchta hai.
Secret value kabhi print/log nahi hoti -- sirf naam aur haalat.
Run kabhi nahi rokta: missing lazmi key ::warning:: banegi, chain
apne fallback se chalegi, wajah log mein sabse pehle dikhegi.
"""
import os
import sys

# (naam, lazmi?, pakka prefix ya None, route)
KEYS = (
    ("GEMINI_API_KEY", True, None, "vision/script primary"),
    ("ZHIPU_API_KEY", True, None, "vision backup"),
    ("NVIDIA_API_KEY", True, "nvapi-", "vision/text backup"),
    ("OPENROUTER_API_KEY", True, "sk-or-", "vision backup"),
    ("GROQ_API_KEY", True, "gsk_", "script/whisper primary"),
    ("CLOUDFLARE_API_TOKEN", True, None, "photo FLUX primary"),
    ("CLOUDFLARE_ACCOUNT_ID", True, None, "photo FLUX primary"),
    ("AGNES_API_KEY", False, None, "photo backup (free, quota par)"),
    ("KAGGLE_USERNAME", True, None, "gaana primary"),
    ("KAGGLE_KEY", True, None, "gaana primary"),
    ("HF_TOKEN", True, "hf_", "gaana backup"),
    ("SUPABASE_URL", True, "https://", "sync/Approval"),
    ("SUPABASE_SERVICE_ROLE_KEY", True, None, "sync/Approval"),
    ("TELEGRAM_BOT_TOKEN", True, None, "alert"),
    ("TELEGRAM_CHAT_ID", True, None, "alert"),
    ("YOUTUBE_API_KEY", True, None, "research"),
    ("GOOGLE_CLIENT_ID", True, None, "YouTube upload"),
    ("GOOGLE_CLIENT_SECRET", True, None, "YouTube upload"),
    ("YT_REFRESH_SNAP", True, None, "YouTube SnapBakchod"),
    ("YT_REFRESH_RAMTECH", True, None, "YouTube RamTech"),
    ("YT_REFRESH_EDITING", True, None, "YouTube FrameWala"),
    ("IG_TOKEN_SNAP", True, None, "Instagram SnapBakchod"),
    ("IG_TOKEN_RAMTECH", True, None, "Instagram RamTech"),
    ("IG_TOKEN_EDITING", True, None, "Instagram FrameWala"),
    ("PIXABAY_API_KEY", False, None, "B-roll primary (Rishabh: baad mein)"),
    ("PEXELS_API_KEY", False, None, "B-roll backup (key paused)"),
    ("META_TOKEN_ISSUED_AT", False, None, "IG token umar jaanch"),
    ("SUPABASE_STATE_ROW_ID", False, None, "sync row (auto milti hai)"),
    ("TG_ARCHIVE_CHAT_ID", False, None, "Telegram archive (band hai)"),
)


def key_health(env=None):
    """Har key ki haalat: ok / missing / format_shak. Value kabhi nahi."""
    env = os.environ if env is None else env
    out = []
    for name, lazmi, prefix, route in KEYS:
        raw = str(env.get(name) or "")
        val = raw.strip()
        if not val:
            haalat = "missing"
        elif raw != val or len(val) < 8:
            haalat = "format_shak"
        elif prefix and not val.startswith(prefix):
            haalat = "format_shak"
        else:
            haalat = "ok"
        out.append({"name": name, "lazmi": lazmi, "route": route,
                    "haalat": haalat,
                    # B32: maujoodgi live saboot nahi hai.
                    "verified": False,
                    "sach": "present-unverified"
                    if haalat == "ok" else haalat})
    return out


def report_lines(env=None):
    lines = []
    for row in key_health(env):
        tag = "KEY_HEALTH"
        if row["haalat"] != "ok" and row["lazmi"]:
            tag = "::warning::KEY_HEALTH"
        lines.append("%s %s=%s (%s)%s" % (
            tag, row["name"], row["haalat"], row["route"],
            "" if row["lazmi"] else " [optional]"))
    lazmi_bad = [r["name"] for r in key_health(env)
                 if r["lazmi"] and r["haalat"] != "ok"]
    lines.append("KEY_HEALTH_SUMMARY lazmi_kharab=%s" % (
        ",".join(lazmi_bad) if lazmi_bad else "koi-nahi"))
    return lines


if __name__ == "__main__":
    for line in report_lines():
        print(line)
    sys.exit(0)
