"""Telegram alert — approval/error khabar Rishabh tak.

Dry-run default: TELEGRAM_ALERTS_ENABLED=true + TELEGRAM_BOT_TOKEN +
TELEGRAM_CHAT_ID teeno hon tabhi asal message jata hai; warna network
call bilkul nahi, payload wapas milta hai jaanch ke liye.
Chat ID paane ka raasta: bot ko "hi" bhejo (ho chuka hai), phir
getUpdates se chat id nikal kar GitHub Secret TELEGRAM_CHAT_ID mein
daalo — value code/chat mein kabhi nahi.
Madhav alert bot alag hai, ye Channel Manager bot hai — untouched.
"""
import json, os, urllib.request

def alert_gate():
    if os.environ.get("TELEGRAM_ALERTS_ENABLED", "false").strip().lower() != "true":
        return False, "TELEGRAM_ALERTS_ENABLED=false — dry-run"
    if not os.environ.get("TELEGRAM_BOT_TOKEN"):
        return False, "TELEGRAM_BOT_TOKEN env mein nahi"
    if not os.environ.get("TELEGRAM_CHAT_ID"):
        return False, "TELEGRAM_CHAT_ID env mein nahi — bot ko hi bhej kar getUpdates se lo"
    return True, "alert chalu hai"

def send_alert(text, kind="info"):
    """kind: approval | error | info. Dry-run mein payload dict wapas."""
    payload = {"chat_id": os.environ.get("TELEGRAM_CHAT_ID", "<chat-id>"),
               "text": f"[Channel Manager:{kind}] {text}"}
    ok, wajah = alert_gate()
    if not ok:
        return {"dry_run": True, "wajah": wajah, "payload": payload}
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return {"dry_run": False, "result": json.loads(r.read())}

if __name__ == "__main__":
    import sys
    print(json.dumps(send_alert(" ".join(sys.argv[1:]) or "test alert"),
                     ensure_ascii=False, indent=2))
