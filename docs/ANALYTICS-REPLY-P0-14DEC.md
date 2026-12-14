# Analytics + Reply P0 (14 Dec)
- Per-channel adapter: 3 YT refresh exchange + 3 IG token loop (analytics_api.pull_all_channels)
- metrics_by_post_id map (external id pehle, ek-matra title baad), state posts mein apply
- retention (pehle-3s) aur avg_percentage_viewed alag field har jagah (CSV/API/app)
- nightlyReplyDrafts Reply UI + queue mein, dedupe id/dedup_key/ledger
- Reply sender: APPROVED bina nahi, posting taale, ledger sent/attempting duplicate rok, SENT confirmation par
- Tests: analytics-reply-p0 PASS, tab-qa 28/28, baaki suite pass
