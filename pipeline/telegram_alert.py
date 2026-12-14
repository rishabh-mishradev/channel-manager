"""Telegram alert — approval/error khabar Rishabh tak.

Dry-run default: TELEGRAM_ALERTS_ENABLED=true + TELEGRAM_BOT_TOKEN +
TELEGRAM_CHAT_ID teeno hon tabhi asal message jata hai; warna network
call bilkul nahi, payload wapas milta hai jaanch ke liye.
Chat ID paane ka raasta: bot ko "hi" bhejo (ho chuka hai), phir
getUpdates se chat id nikal kar GitHub Secret TELEGRAM_CHAT_ID mein
daalo — value code/chat mein kabhi nahi.
Madhav alert bot alag hai, ye Channel Manager bot hai — untouched.

14 Dec sudhaar (backend e): pehle network fail par exception upar
phat-ta tha (nightly ruk sakta tha) aur error mein token wala URL aa
sakta tha. Ab: fail = {dry_run: False, error: wajah} token-redact ke
saath, 429 par ek baar ruk kar dobara, text 4096 seema ke andar kata.
Alert kabhi main kaam nahi rokega.
"""
import json, os, time, urllib.error, urllib.request

_MAX_TEXT = 4096          # Telegram sendMessage seema


def _env(env):
    return env if env is not None else os.environ


def alert_gate(env=None):
    env = _env(env)
    if env.get("TELEGRAM_ALERTS_ENABLED", "false").strip().lower() != "true":
        return False, "TELEGRAM_ALERTS_ENABLED=false — dry-run"
    if not env.get("TELEGRAM_BOT_TOKEN"):
        return False, "TELEGRAM_BOT_TOKEN env mein nahi"
    if not env.get("TELEGRAM_CHAT_ID"):
        return False, "TELEGRAM_CHAT_ID env mein nahi — bot ko hi bhej kar getUpdates se lo"
    return True, "alert chalu hai"


def send_alert(text, kind="info", env=None, opener=None, sleep=time.sleep):
    """kind: approval | error | info. Dry-run mein payload dict wapas.
    opener(url, payload_dict)->dict test ke liye; asal mein urllib."""
    env = _env(env)
    full = f"[Channel Manager:{kind}] {text}"
    if len(full) > _MAX_TEXT:
        full = full[:_MAX_TEXT - 20] + "…[kata gaya]"
    payload = {"chat_id": env.get("TELEGRAM_CHAT_ID", "<chat-id>"),
               "text": full}
    ok, wajah = alert_gate(env)
    if not ok:
        return {"dry_run": True, "wajah": wajah, "payload": payload}
    token = env["TELEGRAM_BOT_TOKEN"]

    def _once():
        if opener is not None:
            return opener(
                f"https://api.telegram.org/bot{token}/sendMessage", payload)
        req = urllib.request.Request(
            f"https://api.telegram.org/bot{token}/sendMessage",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())

    for koshish in (1, 2):
        try:
            result = _once()
        except urllib.error.HTTPError as e:
            if e.code == 429 and koshish == 1:
                sleep(5)                # rate-limit: thoda ruk kar ek baar
                continue
            return {"dry_run": False,
                    "error": f"Telegram HTTP {e.code} — alert nahi gaya "
                             "(token/chat-id jaancho)"}
        except Exception as e:          # URL mein token hai — redact pakka
            return {"dry_run": False,
                    "error": "Telegram alert fail: "
                             + str(e).replace(token, "<token>")[:200]}
        if isinstance(result, dict) and result.get("ok") is False:
            return {"dry_run": False,
                    "error": "Telegram ne mana kiya: "
                             + str(result.get("description", "?"))[:200]}
        return {"dry_run": False, "result": result}
    return {"dry_run": False, "error": "Telegram 429 — alert nahi gaya"}


if __name__ == "__main__":
    import sys
    print(json.dumps(send_alert(" ".join(sys.argv[1:]) or "test alert"),
                     ensure_ascii=False, indent=2))
