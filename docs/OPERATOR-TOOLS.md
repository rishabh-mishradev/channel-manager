# Operator tools — caller-0 faisla (24 Dec 2026, C46)

Do module pipeline se import nahi hote. Ye dead code nahi hain; ye
Rishabh ke haath se chalane wale tool hain, isliye caller-0 jaan-boojh
kar hai. Katauti isliye NAHI ki gayi:

| Tool | Kaam | Kab chalega |
|---|---|---|
| `pipeline/telegram_chat_id.py` (406 line) | Bot ke getUpdates se chat id nikalna, token kabhi print nahi | `TELEGRAM_CHAT_ID` secret daalna baaki hai (MASTER-CHECKLIST #06); alerts tabhi on honge. `telegram_alert.py` wahi env padhta hai. |
| `pipeline/youtube_auth.py` (712 line) | Desktop OAuth se channel ka refresh token lena, seedha GitHub Secret `YT_REFRESH_<CHANNEL>` mein | Token expire/revoke ho ya naya channel (FrameWala) jude tab dobara auth. Posting taala band hai, isliye abhi chalana nahi hai. |

Niyam (test `pipeline/tests/test_c46_c49_repo_health_24dec.py` pakadta hai):

- Dono mein `if __name__ == "__main__":` guard rahega.
- Koi production module inhe import nahi karega — pipeline mein ghusana
  ho toh pehle is file mein faisla badlo.
- Token/secret print kabhi nahi (dono ke hardening test barkarar).
- Naya caller-0 module bane toh ya toh is soochi mein wajah ke saath
  aaye, ya katauti ho — bina wajah wala caller-0 dead code mana jayega.
