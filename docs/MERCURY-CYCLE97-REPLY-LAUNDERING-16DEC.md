# Mercury Cycle97 — replies migrate laundering (16 Dec 2026, 07:40 IST run)

## Bug (node reproduce, asal migrate())
Cycle95 generation_jobs aur Cycle96 post band hue, par migrate() ki
replies branch mein String() laundering bacha tha:
- channel=["ramtech"] array hi reh jata tha (CHANNELS[["ramtech"]]
  truthy); channel="evil" chup-chaap "snap"
- platform="evil"/["instagram"] chup-chaap "youtube"
- comment_id=["c1"] -> "c1"; dedup_key=["abc123"] -> "abc123"
  (replyLedger dedupe + approveReply ledger match isi key par hai)
- status="APPROVED" + approved_at=[timestamp] nakli approval saboot;
  status="SENT" + sent_at=[timestamp] nakli sent saboot
- draft/text/author/kind/action/reply_error/created bhi String() se

## Mercury audit
6533 completion token, high severity, verdict **READY-WITH-CONDITIONS**:
sentinel dedup_key ledger se match nahi karega (fail-closed, sahi —
guard ki zaroorat nahi, nightly dedupe mein bhi asal draft key sentinel
se nahi takrayegi); SENT/APPROVED ko PENDING reset NAHI (dobara bhejna
zyada khatarnak, sentinel timestamp kharab saboot ke roop mein bache);
platform "both" reply ke liye invalid, document karo; sentinel channel
par renderReplies (`CHANNELS[r.channel].name` unguarded tha) aur
ansPending guard zaroori — dono jagah guard lagaya. needs_approval
"false" string par true hi rahega (safe direction). cleanId malformed
id par uid deta hai, comment_id fallback surakshit.

## Fix (app.js + deploy/app.js identical)
- channel `_cleanChannelField`, platform naya
  `_cleanReplyPlatformField` (absent -> "youtube" legacy,
  youtube/instagram as-is, baaki sentinel)
- comment_id `_cleanFpStr(_fpFallback(r.comment_id, cleanId(r.id)))`
  — malformed primary par id fallback nahi, sentinel
- author/text/draft/kind/action/dedup_key/approved_at/sent_at/
  reply_error `_cleanFpStr`; created `_cleanFpStr(r.created, today())`
- status allowlist + needs_approval barkarar; normal reply
  byte-identical, absent par purane default
- renderReplies + ansPending channel-name guard

## Test
`pipeline/tests/test_cycle97_reply_laundering_16dec.py` — ALL PASS
(dono copy 15-15). Cycle80–96 regression PASS, node --check OK,
app.js == deploy/app.js.

Kuch post/push/deploy nahi; posting 17 Dec + Rishabh final OK tak band.
ChatGPT lane ~02:40 IST se cloud-browser sign-in par atki (Package
16/18 + RamTech kit verify pending, duplicate nahi); Copilot aakhiri
nishaan 15 Dec COPILOT-CONTINUE doc, laptop par Rishabh chalata hai.
