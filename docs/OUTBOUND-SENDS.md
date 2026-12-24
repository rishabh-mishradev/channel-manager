# Bahar-send soochi (C38, 24 Dec 2026)

Asal sach `pipeline/telegram_alert.py` ki `OUTBOUND_SENDS` soochi hai;
ye file usi ki nakal hai, test dono ko milata hai.

| Naam | Module | Gate | Posting taala |
|---|---|---|---|
| telegram_alert | telegram_alert.send_alert | TELEGRAM_ALERTS_ENABLED=true + token/chat | nahi |
| telegram_archive | storage_archive.telegram_archive | TELEGRAM_BOT_TOKEN + TG_ARCHIVE_CHAT_ID secret | nahi |
| posting | posting.post_approved_item | POSTING_ENABLED + Final OK + per-post APPROVED | haan |
| comment_dm_reply | comment_dm_engine.send_reply | posting taala + APPROVED reply + kill-switch | haan |

Telegram send posting taale se bahar hai — ye chhupa nahi hai:
alert sirf `TELEGRAM_ALERTS_ENABLED=true` par jata hai (nightly mein
abhi false), archive sirf secret set hone par. Posting dono taalon
(POSTING_ENABLED + app Final OK) ke bina kabhi nahi.
