# Packages data (17 Dec 2026)

ChatGPT packages (FrameWala 1-16, SnapBakchod 01-18 corrected,
RamTech 17 kits) ke asal script yahan structured JSON mein aayenge.
Abhi ye khaali templates hain — asal package content ChatGPT chats
mein hai, yahan nakli script nahi bhara gaya.

Format: har file entries ki list. Har entry:
package_id, channel, kind, topic, hook, script (lines), caption, tags.
Poora schema: docs/PACKAGE-INGEST-17DEC.md

Ingest tabhi chalega jab PACKAGE_INGEST_ENABLED=true ho (default band).
