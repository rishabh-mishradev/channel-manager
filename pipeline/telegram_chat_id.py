"""TELEGRAM_CHAT_ID nikalne ka surakshit tool — token kabhi print nahi.

Raasta (Rishabh ke liye):
  1. Telegram mein Channel Manager bot ko /start ya "hi" bhejo.
  2. Token sirf env se do (command-line par kabhi nahi — shell history /
     process list mein dikh jata hai):
       TELEGRAM_BOT_TOKEN=<bot-token> python3 pipeline/telegram_chat_id.py
     GitHub Actions mein yahi token Secret se env mein aata hai.
  3. Jo chat id mile, use GitHub Secret TELEGRAM_CHAT_ID mein daalo.
     Chat mein / code mein value mat chipkao.

Suraksha: token sirf request URL ke andar jata hai; output, error aur
exception — kahin print nahi hota (error mein URL aa jaye toh redact).
getUpdates padhna hi hai, offset nahi bhejte — matlab updates "confirm"
nahi hote, bot ka koi message khaaya nahi jata. Webhook laga ho toh
getUpdates khaali aayega; ye tool webhook hatata NAHI (woh Rishabh ka
faisla hai), sirf bata deta hai.
"""
import argparse, json, os, sys, urllib.error, urllib.request

API = "https://api.telegram.org"


def _redact(text, token):
    return str(text).replace(token, "<token-redacted>") if token else str(text)


def extract_chats(updates):
    """getUpdates ke result[] se chat list — har chat ek baar, sabse
    taaza message pehle. Pure function, network nahi (test aasan)."""
    chats = {}
    for upd in updates or []:
        for key in ("message", "edited_message", "channel_post",
                    "edited_channel_post", "my_chat_member", "chat_member"):
            node = upd.get(key) or {}
            chat = node.get("chat") or {}
            if chat.get("id") is None:
                continue
            date = node.get("date") or 0
            prev = chats.get(chat["id"])
            if prev is None or date >= prev["last_date"]:
                chats[chat["id"]] = {
                    "chat_id": chat["id"],
                    "type": chat.get("type", "?"),
                    "name": (chat.get("title") or chat.get("first_name")
                             or chat.get("username") or ""),
                    "username": chat.get("username", ""),
                    "last_date": date,
                }
        cb = (upd.get("callback_query") or {}).get("message") or {}
        chat = cb.get("chat") or {}
        if chat.get("id") is not None and chat["id"] not in chats:
            chats[chat["id"]] = {"chat_id": chat["id"],
                                 "type": chat.get("type", "?"),
                                 "name": chat.get("title") or chat.get("first_name", ""),
                                 "username": chat.get("username", ""),
                                 "last_date": cb.get("date") or 0}
    return sorted(chats.values(), key=lambda c: -c["last_date"])


def fetch_chats(token, opener=None):
    """(chats, error) — error mein token kabhi nahi."""
    if not token:
        return None, ("TELEGRAM_BOT_TOKEN env mein nahi hai. Token command "
                      "par mat likho; env se do:\n"
                      "  TELEGRAM_BOT_TOKEN=<bot-token> "
                      "python3 pipeline/telegram_chat_id.py")
    url = f"{API}/bot{token}/getUpdates?limit=100"
    try:
        if opener is not None:
            data = opener(url)
        else:
            with urllib.request.urlopen(url, timeout=30) as r:
                data = json.loads(r.read())
    except urllib.error.HTTPError as e:
        hint = ("token galat lagta hai (BotFather se dobara jaancho)"
                if e.code in (401, 404) else
                "webhook laga ho toh getUpdates band rehta hai"
                if e.code == 409 else "Telegram ne mana kiya")
        return None, f"Telegram HTTP {e.code} — {hint}. Token print nahi kiya gaya."
    except Exception as e:  # URL mein token hai — exception seedha kabhi nahi
        return None, f"network fail: {_redact(e, token)}"
    if not data.get("ok"):
        return None, ("Telegram jawab ok nahi: "
                      + _redact(data.get("description", "?"), token))
    return extract_chats(data.get("result")), None


def main(argv=None, opener=None, env=None):
    env = os.environ if env is None else env
    ap = argparse.ArgumentParser(
        description="Bot ko message bhej chuke chats ki id nikalo "
                    "(token env TELEGRAM_BOT_TOKEN se, print kabhi nahi)")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--private-only", action="store_true",
                    help="sirf private chat (Rishabh ki apni) dikhao")
    args = ap.parse_args(argv)
    chats, error = fetch_chats(env.get("TELEGRAM_BOT_TOKEN"), opener=opener)
    if error:
        print(error, file=sys.stderr)
        return 2
    if args.private_only:
        chats = [c for c in chats if c["type"] == "private"]
    if not chats:
        print("Koi chat nahi mili. Pehle Telegram mein bot ko /start ya "
              "'hi' bhejo, phir ye dobara chalao.\n"
              "(Webhook laga ho toh bhi khaali aata hai — ye tool webhook "
              "nahi hatata.)", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps({"chats": chats}, ensure_ascii=False, indent=2))
    else:
        for c in chats:
            who = c["name"] + (f" (@{c['username']})" if c["username"] else "")
            print(f"TELEGRAM_CHAT_ID={c['chat_id']}  [{c['type']}] {who}")
        print("\nUpar wali id GitHub Secret TELEGRAM_CHAT_ID mein daalo. "
              "Token kahin print nahi hua.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
