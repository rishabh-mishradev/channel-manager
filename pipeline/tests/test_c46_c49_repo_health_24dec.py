"""C46-C49 (24 Dec 2026): operator tool faisla, docs archive,
source-grep budget aur except:pass wajah-code — vyavhaar test.

Ginati tools/repo_health_audit.py deta hai, budget
tools/repo_health_budget.json mein hai; badhat fail hai.
"""
import os
import sys

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import repo_health_audit as audit
import telegram_chat_id as tg
import youtube_auth as ya

# C46: dono operator tool asal chalte hain (pure hisse), katauti nahi.
chats = tg.extract_chats([{"message": {
    "date": 1700000000,
    "chat": {"id": 12345, "type": "private", "first_name": "R"}}}])
assert chats and chats[0]["chat_id"] == 12345, chats
assert ya.secret_name("snap") == "YT_REFRESH_SNAP"
blocked = False
try:
    ya.secret_name("../snap")
except SystemExit:
    blocked = True
assert blocked, "traversal block hona chahiye tha"
assert audit.operator_tool_problems() == [], \
    audit.operator_tool_problems()

# C47/C48/C49: ginati budget ke andar, har except:pass par wajah.
now, problems = audit.check()
assert problems == [], problems
assert now["except_pass_prod"] == now["except_pass_prod_annotated"]
assert now["docs_live_md"] <= 12, now
assert now["docs_archive_files"] >= 500, now
print("c46-c49 repo-health PASS", now)
